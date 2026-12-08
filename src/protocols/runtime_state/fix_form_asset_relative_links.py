from pathlib import Path
import json
import re

form_assets = Path(r"C:\Users\felix\Desktop\workshop_assets\form_assets")
completed = form_assets / "completed_examples"

# Main manifest: paths relative to form_assets/manifest.json.
main_manifest = []
for item in json.loads((form_assets / "manifest.json").read_text(encoding="utf-8")):
    source_name = Path(item["source_csv"]).name
    form_name = Path(item["form"]).name
    main_manifest.append({
        **item,
        "source_csv": f"../{source_name}",
        "form": form_name,
    })
(form_assets / "manifest.json").write_text(json.dumps(main_manifest, indent=2), encoding="utf-8")

# Completed manifest: paths relative to completed_examples/manifest.json.
completed_manifest = []
for item in json.loads((completed / "manifest.json").read_text(encoding="utf-8")):
    source_name = Path(item["source_csv"]).name
    ex = Path(item["example"])
    rel_example = f"{ex.parent.name}/{ex.name}"
    completed_manifest.append({
        **item,
        "source_csv": f"../../{source_name}",
        "example": rel_example,
    })
(completed / "manifest.json").write_text(json.dumps(completed_manifest, indent=2), encoding="utf-8")

# Sub-index files currently link folder/file from inside that same folder. Make them local file links.
for index in completed.glob("*/index.html"):
    folder = index.parent.name
    text = index.read_text(encoding="utf-8")
    text = text.replace(f'href="{folder}/', 'href="')
    index.write_text(text, encoding="utf-8")

print("fixed manifests and sub-index links")
