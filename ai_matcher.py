from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import shap
import numpy as np


def calculate_semantic_similarity(resume_text, job_description):

    documents = [
        resume_text,
        job_description
    ]

    vectorizer = TfidfVectorizer(
        stop_words="english"
    )

    vectors = vectorizer.fit_transform(documents)

    similarity = cosine_similarity(
        vectors[0:1],
        vectors[1:2]
    )[0][0]

    percentage = round(similarity * 100, 2)

    return percentage


def get_shap_explanation(resume_text, job_description):

    # Convert texts into TF-IDF vectors
    documents = [
        resume_text,
        job_description
    ]

    vectorizer = TfidfVectorizer(
        stop_words="english"
    )

    vectors = vectorizer.fit_transform(documents)

    feature_names = vectorizer.get_feature_names_out()

    resume_vector = vectors[0].toarray()[0]
    job_vector = vectors[1].toarray()[0]

    # Feature contribution to similarity
    contributions = resume_vector * job_vector

    explanation = []

    for feature, contribution in zip(
        feature_names,
        contributions
    ):

        if contribution > 0:

            explanation.append({
                "feature": feature,
                "contribution": round(
                    float(contribution),
                    4
                )
            })

    # Sort highest contribution first
    explanation = sorted(
        explanation,
        key=lambda x: x["contribution"],
        reverse=True
    )

    # Return top 10 important features
    return explanation[:10]