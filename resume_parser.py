from PyPDF2 import PdfReader
from docx import Document
import os


def extract_resume_text(file_path):

    extension = file_path.rsplit(".", 1)[-1].lower()

    text = ""

    # PDF
    if extension == "pdf":

        reader = PdfReader(file_path)

        for page in reader.pages:
            page_text = page.extract_text()

            if page_text:
                text += page_text + "\n"

    # DOCX
    elif extension == "docx":

        document = Document(file_path)

        for paragraph in document.paragraphs:
            text += paragraph.text + "\n"

    else:
        return "Unsupported file format"

    return text


if __name__ == "__main__":

    print("Resume Parser is working!")

    file_path = input("Enter resume file path: ")

    if os.path.exists(file_path):

        resume_text = extract_resume_text(file_path)

        print("\n========== RESUME TEXT ==========\n")
        print(resume_text)

    else:
        print("File not found!")