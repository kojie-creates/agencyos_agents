import pathlib
import pdfplumber

pdf_path = pathlib.Path(r"C:\Users\felix\Downloads\Obexgate governance incident record-2026-001-2.pdf")

with pdfplumber.open(pdf_path) as pdf:
    print("pages", len(pdf.pages))
    for i, page in enumerate(pdf.pages):
        text = page.extract_text() or ""
        print(f"---PAGE {i + 1}---")
        print(text[:3000])
