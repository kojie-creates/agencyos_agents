from pathlib import Path
root = Path(r"C:\Users\felix\Desktop\workshop_assets\form_assets\completed_examples")
changed = 0
for p in root.glob("*/*.html"):
    if p.name == "index.html":
        continue
    text = p.read_text(encoding="utf-8")
    new = text.replace('href="../styles.css"', 'href="../../styles.css"')
    if new != text:
        p.write_text(new, encoding="utf-8")
        changed += 1
print("changed", changed)
