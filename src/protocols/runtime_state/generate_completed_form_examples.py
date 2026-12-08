import csv
import html
import json
import re
from pathlib import Path

root = Path(r"C:\Users\felix\Desktop\workshop_assets")
out = root / "form_assets"
examples = out / "completed_examples"
examples.mkdir(parents=True, exist_ok=True)

css_path = out / "styles.css"
if css_path.exists():
    css = css_path.read_text(encoding="utf-8")
    if ".completed-value" not in css:
        css += r'''

.completed-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 18px;
}

.completed-field {
  border: 1px solid #e0d4c0;
  background: var(--panel);
  border-radius: 7px;
  padding: 10px 11px;
  min-height: 64px;
}

.completed-field.wide { grid-column: span 2; }

.completed-value {
  color: var(--ink);
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.example-nav {
  margin-top: 18px;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
}

.example-nav a { color: var(--gold); font-weight: 700; text-decoration: none; }

@media (max-width: 760px) {
  .completed-grid { grid-template-columns: 1fr; }
  .completed-field.wide { grid-column: span 1; }
}
'''
        css_path.write_text(css, encoding="utf-8")

csv_files = [
    "ai_decision_maps.csv",
    "control_to_evidence_trace.csv",
    "governance_surface_maps.csv",
    "launch_plans_30_60_90.csv",
    "mini_ai_inventory_entries.csv",
    "scenario_cards.csv",
]

section_rules = {
    "ai_decision_maps": {
        "title": "AI Decision Map Example",
        "subtitle": "Completed decision pathway and authority record",
        "overview": ["industry", "scenario_name", "decision_objective", "ai_role", "human_authority"],
        "sections": [
            ("Decision Overview", ["industry", "scenario_name", "decision_objective", "decision_point", "action_taken", "consequence"]),
            ("Inputs And Authority", ["information_inputs", "ai_role", "human_authority"]),
            ("Evidence And Feedback", ["feedback_loop", "evidence_point"]),
        ],
    },
    "control_to_evidence_trace": {
        "title": "Control-To-Evidence Trace Example",
        "subtitle": "Completed risk, control, monitoring, and proof record",
        "overview": ["industry", "scenario_name", "risk", "control", "control_owner"],
        "sections": [
            ("Risk And Control", ["industry", "scenario_name", "risk", "control", "control_owner"]),
            ("Triggers And Validation", ["monitoring_signal", "incident_trigger", "change_trigger", "validation_check"]),
            ("Evidence And Review", ["audit_evidence", "framework_reference_lite", "skeptical_reviewer_question"]),
        ],
    },
    "governance_surface_maps": {
        "title": "Governance Surface Map Example",
        "subtitle": "Completed governance surface and evidence record",
        "overview": ["industry", "scenario_name", "evidence_need"],
        "sections": [
            ("Scenario", ["industry", "scenario_name"]),
            ("Governance Surfaces", ["data_governance_need", "model_governance_need", "application_governance_need", "agent_governance_need", "supplier_governance_need", "human_oversight_need"]),
            ("Evidence", ["evidence_need"]),
        ],
    },
    "launch_plans_30_60_90": {
        "title": "30/60/90 Launch Plan Example",
        "subtitle": "Completed first governance-cycle launch record",
        "overview": ["industry", "scenario_name", "success_evidence"],
        "sections": [
            ("Scenario", ["industry", "scenario_name"]),
            ("Launch Windows", ["first_30_days", "next_60_days", "next_90_days"]),
            ("Success Evidence", ["success_evidence"]),
        ],
    },
    "mini_ai_inventory_entries": {
        "title": "Mini AI Inventory Example",
        "subtitle": "Completed system ownership, use, dependencies, controls, and monitoring record",
        "overview": ["industry", "scenario_name", "system_name", "responsible_owner", "risk_level"],
        "sections": [
            ("System Overview", ["industry", "scenario_name", "system_name", "business_purpose", "responsible_owner", "risk_level"]),
            ("System Composition", ["data_sources", "model_or_ai_capability", "application_or_workflow", "agent_behavior", "suppliers_or_external_dependencies", "affected_users"]),
            ("Controls And Monitoring", ["controls", "monitoring_needs", "open_governance_questions"]),
        ],
    },
    "scenario_cards": {
        "title": "Scenario Card Example",
        "subtitle": "Completed workshop scenario and discussion record",
        "overview": ["industry", "scenario_name", "decision_supported", "why_it_matters"],
        "sections": [
            ("Scenario Overview", ["industry", "scenario_name", "ai_use_case", "decision_supported"]),
            ("Affected Parties", ["primary_users", "affected_people", "why_it_matters"]),
            ("Discussion Prompt", ["starter_question"]),
        ],
    },
}

label_overrides = {
    "ai_role": "AI role",
    "ai_use_case": "AI use case",
    "framework_reference_lite": "Framework reference",
    "first_30_days": "First 30 days",
    "next_60_days": "Next 60 days",
    "next_90_days": "Next 90 days",
}

def titleize(name):
    return label_overrides.get(name, name.replace("_", " ").title().replace("Ai", "AI"))

def slugify(value):
    value = value or "example"
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:80]

def short(value, limit=74):
    value = value or "-"
    return value if len(value) <= limit else value[:limit-3] + "..."

def value_block(col, value):
    is_wide = len(value or "") > 78 or ";" in (value or "") or col in {"starter_question", "skeptical_reviewer_question", "open_governance_questions"}
    wide = " wide" if is_wide else ""
    return f'''<div class="completed-field{wide}"><div class="metric-label">{html.escape(titleize(col))}</div><div class="completed-value">{html.escape(value or '-') }</div></div>'''

def make_page(stem, row, idx, total, prev_href, next_href):
    cfg = section_rules[stem]
    scenario = row.get("scenario_name") or row.get("system_name") or f"Example {idx}"
    industry = row.get("industry") or "Workshop"
    overview = "\n".join(
        f'''<div class="metric"><div class="metric-label">{html.escape(titleize(c))}</div><div class="metric-value">{html.escape(short(row.get(c,'')))}</div></div>'''
        for c in cfg["overview"] if c in row
    )
    used = set()
    sections_html = []
    for title, cols in cfg["sections"]:
        valid = [c for c in cols if c in row]
        used.update(valid)
        fields = "\n".join(value_block(c, row.get(c, "")) for c in valid)
        sections_html.append(f'''<div class="section-title">{html.escape(title)}</div><div class="completed-grid">{fields}</div>''')
    rest = [c for c in row.keys() if c not in used]
    if rest:
        fields = "\n".join(value_block(c, row.get(c, "")) for c in rest)
        sections_html.append(f'''<div class="section-title">Additional Fields</div><div class="completed-grid">{fields}</div>''')
    nav = []
    if prev_href:
        nav.append(f'<a href="{html.escape(prev_href)}">Previous example</a>')
    else:
        nav.append('<span></span>')
    if next_href:
        nav.append(f'<a href="{html.escape(next_href)}">Next example</a>')
    else:
        nav.append('<span></span>')
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(cfg["title"])} - {html.escape(scenario)}</title>
<link rel="stylesheet" href="../styles.css" />
</head>
<body>
<main class="shell">
  <section class="receipt-card">
    <header class="header">
      <div class="brand-row">
        <div class="logo-mark">OBEX</div>
        <div><div class="brand-title">OBEXGATE</div><div class="brand-subtitle">Completed Workshop Example</div></div>
      </div>
      <div class="ref-block"><div class="ref-code">EX {html.escape(stem.upper())}-{idx:02d}</div><div class="ref-date">{html.escape(industry)} / {html.escape(scenario)}</div></div>
    </header>
    <div class="hero">
      <div><h1>{html.escape(cfg["title"])}</h1><div class="form-subtitle">{html.escape(cfg["subtitle"])}</div></div>
      <aside class="outcome-box"><div class="label">Outcome</div><div class="value">COMPLETED</div><div class="brand-subtitle">Example {idx} of {total}</div></aside>
    </div>
    <div class="section-title">Record Overview</div>
    <div class="overview-grid">{overview}</div>
    <div class="note-box">Completed from source CSV workshop data. Use as a participant example or facilitation reference.</div>
    {''.join(sections_html)}
    <div class="example-nav">{''.join(nav)}</div>
    <footer class="footer"><span>Runtime governance that decides before it acts and proves after.</span><span>No proof - no bind - no effect</span></footer>
  </section>
  <div class="print-actions"><button class="button" onclick="window.print()">Print / Save PDF</button></div>
</main>
</body>
</html>
'''

all_links = []
manifest = []
for csv_name in csv_files:
    path = root / csv_name
    stem = path.stem
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    sub = examples / stem
    sub.mkdir(exist_ok=True)
    file_names = []
    for i, row in enumerate(rows, start=1):
        scenario = row.get("scenario_name") or row.get("system_name") or f"example-{i}"
        file_name = f"{i:02d}-{slugify(scenario)}.html"
        file_names.append(file_name)
    for i, row in enumerate(rows, start=1):
        prev_href = file_names[i-2] if i > 1 else "../index.html"
        next_href = file_names[i] if i < len(file_names) else "../index.html"
        html_doc = make_page(stem, row, i, len(rows), prev_href, next_href)
        (sub / file_names[i-1]).write_text(html_doc, encoding="utf-8")
        manifest.append({"source_csv": str(path), "example": str(sub / file_names[i-1]), "row_number": i})
    links = "\n".join(f'<a href="{stem}/{html.escape(name)}">{html.escape(name.replace(".html", "").replace("-", " ").title())}</a>' for name in file_names)
    (sub / "index.html").write_text(f'''<!doctype html><html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1" /><title>{html.escape(stem)} examples</title><link rel="stylesheet" href="../../styles.css" /></head><body><main class="shell"><section class="receipt-card"><header class="header"><div class="brand-row"><div class="logo-mark">OBEX</div><div><div class="brand-title">OBEXGATE</div><div class="brand-subtitle">Completed Examples</div></div></div><div class="ref-block"><div class="ref-code">{html.escape(stem.upper())}</div><div class="ref-date">{len(rows)} examples</div></div></header><h1>{html.escape(section_rules[stem]["title"])}s</h1><div class="nav-list">{links}</div></section></main></body></html>''', encoding="utf-8")
    all_links.append(f'<a href="{stem}/index.html">{html.escape(section_rules[stem]["title"])}s ({len(rows)})</a>')

(examples / "index.html").write_text(f'''<!doctype html><html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1" /><title>Completed Form Examples</title><link rel="stylesheet" href="../styles.css" /></head><body><main class="shell"><section class="receipt-card"><header class="header"><div class="brand-row"><div class="logo-mark">OBEX</div><div><div class="brand-title">OBEXGATE</div><div class="brand-subtitle">Completed Example Index</div></div></div><div class="ref-block"><div class="ref-code">COMPLETED EXAMPLES</div><div class="ref-date">Generated from CSV rows</div></div></header><h1>Completed Form Examples</h1><div class="note-box">These examples are filled from the workshop CSV data and styled after the trust receipt reference.</div><div class="nav-list">{''.join(all_links)}</div></section></main></body></html>''', encoding="utf-8")
(examples / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(examples)
print("examples", len(manifest))
