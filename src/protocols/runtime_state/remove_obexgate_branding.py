from pathlib import Path
roots = [
    Path(r"C:\Users\felix\Desktop\workshop_assets\form_assets"),
    Path(r"C:\Users\felix\Desktop\Orin\deliverables\workshop_two_part"),
]
repls = {
    "OBEXGATE": "AI GOVERNANCE WORKSHOP",
    "OBEX Gate": "AI Governance Workshop",
    "OBEX": "AIG",
    "Runtime governance that decides before it acts and proves after.": "AI governance materials for workshop use.",
    "No proof - no bind - no effect": "Evidence first. Decisions accountable.",
    "trust-receipt": "governance-record",
    "trust receipt": "governance record",
    "Trust Receipt": "Governance Record",
    "trust_receipt": "governance_record",
}
changed = []
for root in roots:
    if not root.exists():
        continue
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".html", ".css", ".md", ".json"}:
            text = path.read_text(encoding="utf-8")
            new = text
            for old, replacement in repls.items():
                new = new.replace(old, replacement)
            if new != text:
                path.write_text(new, encoding="utf-8")
                changed.append(str(path))
print("changed", len(changed))
for p in changed[:20]:
    print(p)
if len(changed) > 20:
    print("...")
