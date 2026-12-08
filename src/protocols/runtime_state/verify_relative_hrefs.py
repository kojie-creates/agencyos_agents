from pathlib import Path
import re
root = Path(r"C:\Users\felix\Desktop\workshop_assets\form_assets")
htmls = list(root.rglob("*.html"))
bad = []
missing = []
pat = re.compile(r'href="([^"]+)"')
for p in htmls:
    for href in pat.findall(p.read_text(encoding="utf-8")):
        if href.startswith(("http:", "https:", "#", "javascript:")):
            continue
        if ":" in href or href.startswith("/"):
            bad.append((str(p.relative_to(root)), href))
            continue
        target = (p.parent / href).resolve()
        if not target.exists():
            missing.append((str(p.relative_to(root)), href))
print("html_files", len(htmls))
print("bad_absolute_hrefs", len(bad))
print("missing_href_targets", len(missing))
print("first_bad", bad[:5])
print("first_missing", missing[:5])
