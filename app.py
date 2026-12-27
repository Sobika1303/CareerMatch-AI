from flask import Flask, render_template, request, redirect, url_for, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import os
from werkzeug.utils import secure_filename
from resume_parser import extract_resume_text
import json
from sentence_transformers import SentenceTransformer, util
from ai_matcher import calculate_semantic_similarity, get_shap_explanation
import shap
from sklearn.feature_extraction.text import TfidfVectorizer
import re
app = Flask(__name__)
SKILLS = [
    "python",
    "java",
    "c",
    "c++",
    "sql",
    "mysql",
    "mongodb",
    "pandas",
    "numpy",
    "matplotlib",
    "seaborn",
    "machine learning",
    "deep learning",
    "artificial intelligence",
    "data analysis",
    "data analytics",
    "power bi",
    "tableau",
    "excel",
    "django",
    "flask",
    "html",
    "css",
    "javascript",
    "react",
    "git",
    "github",
    "aws",
    "azure",
    "tensorflow",
    "pytorch"
]
# AI Semantic Matching Model
ai_model = SentenceTransformer("all-MiniLM-L6-v2")
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-this")
UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf", "docx"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


def init_db():
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS match_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            match_percentage REAL NOT NULL,
            job_title TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)
    # Add AI score columns if they do not already exist
    try:
         cursor.execute(
              "ALTER TABLE match_history ADD COLUMN ai_match_percentage REAL"
    )
    except sqlite3.OperationalError:
         pass

    try:
         cursor.execute(
              "ALTER TABLE match_history ADD COLUMN final_match_percentage REAL"
    )
    except sqlite3.OperationalError:
         pass
    conn.commit()
    conn.close()


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]

        hashed_password = generate_password_hash(password)

        try:
            conn = sqlite3.connect("users.db")
            cursor = conn.cursor()

            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
                (name, email, hashed_password)
            )

            conn.commit()
            conn.close()

            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            return "Email already registered!"

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("users.db")
        cursor = conn.cursor()

        cursor.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,)
        )

        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user[3], password):

            session["user_id"] = user[0]
            session["user_name"] = user[1]

            return redirect(url_for("dashboard"))

        return "Invalid email or password!"

    return render_template("login.html")


@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute(
        "SELECT filename, uploaded_at FROM resumes WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (session["user_id"],)
    )

    resume = cursor.fetchone()
    
    cursor.execute(
    """
    SELECT
        match_percentage,
        ai_match_percentage,
        final_match_percentage,
        job_title,
        created_at
    FROM match_history
    WHERE user_id = ?
    ORDER BY id DESC
    LIMIT 1
    """,
    (session["user_id"],)
)

    latest_match = cursor.fetchone()
    # Get previous match history

    cursor.execute(
        """
        SELECT job_title, match_percentage, final_match_percentage, created_at
        FROM match_history
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 5
        """,
        (session["user_id"],)
    )

    match_history = cursor.fetchall()
    if latest_match:
     latest_match_percentage = latest_match[0]
     latest_ai_match_percentage = latest_match[1]
     latest_final_match_percentage = latest_match[2]
     latest_job_title = latest_match[3]
     latest_match_date = latest_match[4]

     if latest_match_percentage >= 80:
        ai_insight = "Excellent compatibility! You are strongly aligned with this role. 🚀"
     elif latest_match_percentage >= 60:
        ai_insight = "Good compatibility! Strengthen a few skills to improve your chances. 💪"
     elif latest_match_percentage >= 40:
        ai_insight = "You have a promising start. Focus on the identified skill gaps. 📚"
     else:
        ai_insight = "Keep learning and building projects. Every skill takes you closer to your goal. 🌱"

    else:
     latest_match_percentage = None
     latest_ai_match_percentage = None
     latest_final_match_percentage = None
     latest_job_title = None
     latest_match_date = None
     ai_insight = "Upload your resume and discover where your career can take you. 🚀"
    
    # Get latest resume text
    cursor.execute(
        """
        SELECT filename
        FROM resumes
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (session["user_id"],)
    )

    latest_resume = cursor.fetchone()

    detected_skills = []

    if latest_resume:
        resume_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            latest_resume[0]
        )

        if os.path.exists(resume_path):
            resume_text = extract_resume_text(resume_path)
            resume_lower = resume_text.lower()

            for skill in SKILLS:
              skill_lower = skill.lower().strip()
              pattern = r'(?<!\w)' + re.escape(skill_lower) + r'(?!\w)'

              if re.search(pattern, resume_lower):
                 detected_skills.append(skill_lower)
    conn.close()
    
    if resume:
        resume_uploaded = True
        resume_filename = resume[0]
        resume_date = resume[1]
    else:
        resume_uploaded = False
        resume_filename = None
        resume_date = None
    
    return render_template(
        "dashboard.html",
        name=session["user_name"],
        resume_uploaded=resume_uploaded,
        resume_filename=resume_filename,
        resume_date=resume_date,
        latest_match_percentage=latest_match_percentage,
        latest_job_title=latest_job_title,
        latest_match_date=latest_match_date,
        latest_ai_match_percentage=latest_ai_match_percentage,
        latest_final_match_percentage=latest_final_match_percentage,
        ai_insight=ai_insight,
        detected_skills=detected_skills,
        match_history=match_history
    )

@app.route("/reanalyze")
def reanalyze():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT filename
        FROM resumes
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (session["user_id"],)
    )

    resume = cursor.fetchone()
    conn.close()

    if not resume:
        return redirect(url_for("upload_resume"))

    resume_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        resume[0]
    )

    if not os.path.exists(resume_path):
        return redirect(url_for("upload_resume"))

    resume_text = extract_resume_text(resume_path)

    return render_template(
        "reanalyze.html",
        resume_filename=resume[0],
        resume_text=resume_text
    )
@app.route("/upload", methods=["GET", "POST"])
def upload_resume():

    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        if "resume" not in request.files:
            return "No file selected!"

        file = request.files["resume"]

        if file.filename == "":
            return "No file selected!"

        extension = file.filename.rsplit(".", 1)[-1].lower()

        if extension not in ALLOWED_EXTENSIONS:
            return "Only PDF and DOCX files are allowed!"

        filename = secure_filename(file.filename)

        os.makedirs(
            app.config["UPLOAD_FOLDER"],
            exist_ok=True
        )

        file_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            filename
        )

        file.save(file_path)
        # Save resume information in database
        conn = sqlite3.connect("users.db")
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO resumes (user_id, filename) VALUES (?, ?)",
            (session["user_id"], filename)
        )

        conn.commit()
        conn.close()
        # Extract resume text
        resume_text = extract_resume_text(file_path)

        return render_template(
            "result.html",
            filename=filename,
            resume_text=resume_text
        )
    
        
    return render_template("upload.html")
@app.route("/opportunities")
def opportunities():

    if "user_id" not in session:
        return redirect(url_for("login"))

    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    # Get latest uploaded resume
    cursor.execute(
        """
        SELECT filename
        FROM resumes
        WHERE user_id = ?
        ORDER BY id DESC
        LIMIT 1
        """,
        (session["user_id"],)
    )

    resume = cursor.fetchone()
    conn.close()

    # No resume uploaded
    if not resume:
        return redirect(url_for("upload_resume"))

    # Resume file path
    resume_path = os.path.join(
        app.config["UPLOAD_FOLDER"],
        resume[0]
    )

    # Check file exists
    if not os.path.exists(resume_path):
        return redirect(url_for("upload_resume"))


    # Extract resume text
    resume_text = extract_resume_text(resume_path)
    resume_lower = resume_text.lower()

   # Detect skills from resume
    resume_skills = []

    for skill in SKILLS:
     skill_lower = skill.lower().strip()
     pattern = r'(?<!\w)' + re.escape(skill_lower) + r'(?!\w)'

     if re.search(pattern, resume_lower):
        resume_skills.append(skill_lower)


    # Load job data
    with open("data/jobs.json", "r", encoding="utf-8") as file:
        jobs = json.load(file)

    # Find matching jobs
    recommended_jobs = []

    for job in jobs:

        job_skills = job["skills"]

        matched_job_skills = []

        for skill in job_skills:
            if skill in resume_skills:
                matched_job_skills.append(skill)

        if len(job_skills) > 0:
            job_match_percentage = round(
                (len(matched_job_skills) / len(job_skills)) * 100,
                2
            )
        else:
            job_match_percentage = 0

        # Show reasonably matching opportunities
        if job_match_percentage >= 40:

            job["match_percentage"] = job_match_percentage

            job["matched_skills"] = matched_job_skills

            job["missing_skills"] = [
                skill
                for skill in job_skills
                if skill not in resume_skills
            ]

            job["why_recommended"] = (
                f"This opportunity matches "
                f"{len(matched_job_skills)} out of "
                f"{len(job_skills)} required skills in your resume."
            )

            recommended_jobs.append(job)

    # Highest match first
    recommended_jobs.sort(
        key=lambda x: x["match_percentage"],
        reverse=True
    )
    return render_template(
        "opportunities.html",
        recommended_jobs=recommended_jobs,
        detected_skills=resume_skills,
        resume_filename=resume[0]
    )
@app.route("/job_match", methods=["POST"])
def job_match():

    if "user_id" not in session:
        return redirect(url_for("login"))

    resume_text = request.form["resume_text"]
    job_description = request.form["job_description"]
    job_title = request.form["job_title"]

    resume_lower = resume_text.lower()
    job_lower = job_description.lower()

    # AI semantic similarity
    embeddings = ai_model.encode(
        [resume_text, job_description],
        convert_to_tensor=True
    )

    similarity = util.cos_sim(
        embeddings[0],
        embeddings[1]
    ).item()

    
# Skills found in resume
    resume_skills = []

    for skill in SKILLS:
       skill_lower = skill.lower().strip()
       pattern = r'(?<!\w)' + re.escape(skill_lower) + r'(?!\w)'

       if re.search(pattern, resume_lower):
           resume_skills.append(skill_lower)


    # Skills required by job
    
    required_skills = []

    for skill in SKILLS:
      skill_lower = skill.lower().strip()
      pattern = r'(?<!\w)' + re.escape(skill_lower) + r'(?!\w)'
      if re.search(pattern, job_lower):
        required_skills.append(skill_lower)

    # Matched and missing skills
    matched_skills = [
        skill for skill in required_skills
        if skill in resume_skills
    ]

    missing_skills = [
        skill for skill in required_skills
        if skill not in resume_skills
    ]

    # Skill match percentage
    if required_skills:
        match_percentage = round(
            len(matched_skills) / len(required_skills) * 100,
            2
        )
    else:
        match_percentage = 0

    # Semantic match percentage
    ai_match_percentage = calculate_semantic_similarity(
        resume_text,
        job_description
    )

    # Final hybrid score
    final_match_percentage = round(
        (match_percentage * 0.6)
        + (ai_match_percentage * 0.4),
        2
    )

    # Job status
    if match_percentage >= 80:
        status = "Excellent Match"
    elif match_percentage >= 60:
        status = "Good Match"
    elif match_percentage >= 40:
        status = "Moderate Match"
    else:
        status = "Low Match"

    # Explainable AI
    shap_explanation = get_shap_explanation(
        resume_text,
        job_description
    )

    # Load courses and jobs
    with open("data/courses.json", "r", encoding="utf-8") as file:
        courses = json.load(file)

    with open("data/jobs.json", "r", encoding="utf-8") as file:
        jobs = json.load(file)

    # Recommend suitable jobs and internships
    recommended_jobs = []

    for job in jobs:
        job_skills = job["skills"]

        matched_job_skills = [
            skill for skill in job_skills
            if skill.lower() in resume_skills
        ]

        if job_skills:
            job_match_percentage = round(
                len(matched_job_skills) / len(job_skills) * 100,
                2
            )
        else:
            job_match_percentage = 0

        if job_match_percentage >= 40:
            job["match_percentage"] = job_match_percentage
            job["matched_skills"] = matched_job_skills

            job["missing_skills"] = [
                skill for skill in job_skills
                if skill.lower() not in resume_skills
            ]

            job["why_recommended"] = (
                f"This opportunity matches "
                f"{len(matched_job_skills)} out of "
                f"{len(job_skills)} required skills in your resume."
            )

            recommended_jobs.append(job)

    # Highest match first
    recommended_jobs.sort(
        key=lambda x: x["match_percentage"],
        reverse=True
    )

    # Recommend courses for missing skills
    recommendations = []
    seen_courses = set()

    for missing_skill in missing_skills:
        for course in courses:
            if course["skill"].strip().lower() == missing_skill.strip().lower():

                course_key = (
                    course["skill"].strip().lower(),
                    course["course"].strip().lower(),
                    course["platform"].strip().lower()
                )

                if course_key not in seen_courses:
                    recommendations.append(course)
                    seen_courses.add(course_key)

    # Personalized project suggestions
    skill_projects = {
        "python": {
            "project": "Personal Expense Tracker",
            "description": "Build a Python application to record and summarize expenses."
        },
        "sql": {
            "project": "Student Database Management System",
            "description": "Use SQL queries to store, retrieve, and analyze student records."
        },
        "power bi": {
            "project": "Interactive Sales Dashboard",
            "description": "Create charts and KPIs to analyze sales performance."
        },
        "machine learning": {
            "project": "Student Performance Prediction",
            "description": "Build a model to explore factors associated with student performance."
        },
        "data analysis": {
            "project": "Exploratory Data Analysis",
            "description": "Clean a dataset and discover patterns using Python visualizations."
        },
        "pandas": {
            "project": "Dataset Cleaning Toolkit",
            "description": "Use Pandas to handle missing values, duplicates, and inconsistent data."
        },
        "java": {
            "project": "Library Management System",
            "description": "Build a Java application to manage books and borrowing records."
        },
        "html": {
            "project": "Personal Portfolio Website",
            "description": "Create a webpage to present projects and skills."
        },
        "javascript": {
            "project": "Interactive To-Do App",
            "description": "Build a web app with task creation and completion features."
        },
        "mongodb": {
            "project": "Product Catalog",
            "description": "Store and query product information using MongoDB."
        }
    }

    project_recommendations = []

    for skill in missing_skills:
        project = skill_projects.get(skill.strip().lower())

        if project:
            project_recommendations.append({
                "skill": skill,
                "project": project["project"],
                "description": project["description"]
            })

    # Save match history
    conn = sqlite3.connect("users.db")
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO match_history
        (user_id, match_percentage, job_title)
        VALUES (?, ?, ?)
        """,
        (
            session["user_id"],
            final_match_percentage,
            job_title
        )
    )

    conn.commit()
    conn.close()

    # Display results
    return render_template(
        "job_result.html",
        match_percentage=match_percentage,
        ai_match_percentage=ai_match_percentage,
        final_match_percentage=final_match_percentage,
        status=status,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        recommendations=recommendations,
        recommended_jobs=recommended_jobs,
        shap_explanation=shap_explanation,
        project_recommendations=project_recommendations
    )
    
@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)