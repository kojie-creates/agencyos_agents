from pathlib import Path
from pypdf import PdfReader

files = [
    Path(r"C:\Users\felix\Downloads\Governance Incident AGENT TRANSCRIPTS.pdf"),
    Path(r"C:\Users\felix\Downloads\Audit Prompts.pdf"),
    Path(r"C:\Users\felix\Downloads\Obexgate governance incident record-2026-001.pdf"),
]

outdir = Path(r"C:\Users\felix\Desktop\Orin\runtime_state\scratch\incident_pdf\extracted")
outdir.mkdir(parents=True, exist_ok=True)

for f in files:
    reader = PdfReader(str(f))
    chunks = []
    for i, page in enumerate(reader.pages, 1):
        chunks.append(f"\n\n===== PAGE {i} =====\n")
        chunks.append(page.extract_text() or "")
    text = "".join(chunks)
    out = outdir / (f.stem.replace(" ", "_") + ".txt")
    out.write_text(text, encoding="utf-8")
    print(f"{f.name}\tpages={len(reader.pages)}\tchars={len(text)}\tout={out}")
