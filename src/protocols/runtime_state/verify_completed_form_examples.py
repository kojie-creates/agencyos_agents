from pathlib import Path
import json
import re
root = Path(r"C:\Users\felix\Desktop\workshop_assets\form_assets\completed_examples")
manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
missing = [m for m in manifest if not Path(m["example"]).exists()]
texts = "".join(p.read_text(encoding="utf-8") for p in root.rglob("*.html"))
print("manifest_entries", len(manifest))
print("missing_files", len(missing))
print("bad_glyph_hits", bool(re.search("[\u2013\u2014\ufffd]", texts)))
print("completed_hits", texts.count("COMPLETED"))
