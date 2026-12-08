from pathlib import Path
import csv
import re
root = Path(r"C:\Users\felix\Desktop\workshop_assets")
out = root / "form_assets"
files = ["ai_decision_maps", "control_to_evidence_trace", "governance_surface_maps", "launch_plans_30_60_90", "mini_ai_inventory_entries", "scenario_cards"]
for stem in files:
    with (root / f"{stem}.csv").open(encoding="utf-8-sig", newline="") as f:
        cols = next(csv.reader(f))
    text = (out / f"{stem}_form.html").read_text(encoding="utf-8")
    missing = [c for c in cols if f'name="{c}"' not in text]
    print(stem, "columns", len(cols), "missing", missing)
all_html = "".join(p.read_text(encoding="utf-8") for p in out.glob("*.html"))
print("bad_glyph_hits", bool(re.search("[\u2013\u2014\ufffd]", all_html)))
