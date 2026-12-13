from pathlib import Path
from pypdf import PdfReader

files = [
    Path(r"C:\Users\felix\Downloads\Obexgate gir 2026 002 addendum 3 response.pdf"),
    Path(r"C:\Users\felix\Downloads\Obexgate gir 2026 002 addendum 2 ·.pdf"),
    Path(r"C:\Users\felix\Downloads\Obex 2026-002 partner comms channel.pdf"),
]

fallback_files = [
    Path(r"C:\Users\felix\Downloads\Obexgate 2026-002 partner comms channel.pdf"),
    Path(r"C:\Users\felix\Downloads\Obexgate gir 2026 002 addendum 1.pdf"),
    Path(r"C:\Users\felix\Downloads\Obexgate governance incident record-2026-002.pdf"),
    Path(r"C:\Users\felix\Downloads\Governance Incident AGENT TRANSCRIPTS.pdf"),
    Path(r"C:\Users\felix\Downloads\Audit Prompts.pdf"),
    Path(r"C:\Users\felix\Downloads\Obexgate governance incident record-2026-001.pdf"),
]

for f in files + fallback_files:
    if not f.exists():
        continue
    reader = PdfReader(str(f))
    text = " ".join((page.extract_text() or "") for page in reader.pages)
    print(f"{f.name}\tpages={len(reader.pages)}\tchars={len(text)}")
