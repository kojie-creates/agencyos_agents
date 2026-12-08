import csv
import html
import json
import re
import shutil
from pathlib import Path

src = Path(r"C:\Users\felix\Desktop\workshop_assets")
out = src / "form_assets"
out.mkdir(parents=True, exist_ok=True)

image_sources = [
    Path(r"C:\Users\felix\Desktop\Screenshots\Orin_Screenshots\Screenshot 2026-06-12 230745.png"),
    Path(r"C:\Users\felix\Desktop\Screenshots\Orin_Screenshots\Screenshot 2026-06-12 230756.png"),
]
ref_dir = out / "reference_images"
ref_dir.mkdir(exist_ok=True)
for i, path in enumerate(image_sources, start=1):
    if path.exists():
        shutil.copy2(path, ref_dir / f"trust_receipt_reference_{i}.png")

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
        "title": "AI Decision Map Form",
        "subtitle": "Decision pathway and authority record",
        "overview": ["industry", "scenario_name", "decision_objective", "ai_role", "human_authority"],
        "sections": [
            ("Decision Overview", ["industry", "scenario_name", "decision_objective", "decision_point", "action_taken", "consequence"]),
            ("Inputs And Authority", ["information_inputs", "ai_role", "human_authority"]),
            ("Evidence And Feedback", ["feedback_loop", "evidence_point"]),
        ],
    },
    "control_to_evidence_trace": {
        "title": "Control-To-Evidence Trace Form",
        "subtitle": "Risk, control, monitoring, and proof record",
        "overview": ["industry", "scenario_name", "risk", "control", "control_owner"],
        "sections": [
            ("Risk And Control", ["industry", "scenario_name", "risk", "control", "control_owner"]),
            ("Triggers And Validation", ["monitoring_signal", "incident_trigger", "change_trigger", "validation_check"]),
            ("Evidence And Review", ["audit_evidence", "framework_reference_lite", "skeptical_reviewer_question"]),
        ],
    },
    "governance_surface_maps": {
        "title": "Governance Surface Map Form",
        "subtitle": "Data, model, application, supplier, human oversight, and evidence record",
        "overview": ["industry", "scenario_name", "evidence_need"],
        "sections": [
            ("Scenario", ["industry", "scenario_name"]),
            ("Governance Surfaces", ["data_governance_need", "model_governance_need", "application_governance_need", "agent_governance_need", "supplier_governance_need", "human_oversight_need"]),
            ("Evidence", ["evidence_need"]),
        ],
    },
    "launch_plans_30_60_90": {
        "title": "30/60/90 Launch Plan Form",
        "subtitle": "First governance-cycle launch record",
        "overview": ["industry", "scenario_name", "success_evidence"],
        "sections": [
            ("Scenario", ["industry", "scenario_name"]),
            ("Launch Windows", ["first_30_days", "next_60_days", "next_90_days"]),
            ("Success Evidence", ["success_evidence"]),
        ],
    },
    "mini_ai_inventory_entries": {
        "title": "Mini AI Inventory Form",
        "subtitle": "System ownership, use, dependencies, controls, and monitoring record",
        "overview": ["industry", "scenario_name", "system_name", "responsible_owner", "risk_level"],
        "sections": [
            ("System Overview", ["industry", "scenario_name", "system_name", "business_purpose", "responsible_owner", "risk_level"]),
            ("System Composition", ["data_sources", "model_or_ai_capability", "application_or_workflow", "agent_behavior", "suppliers_or_external_dependencies", "affected_users"]),
            ("Controls And Monitoring", ["controls", "monitoring_needs", "open_governance_questions"]),
        ],
    },
    "scenario_cards": {
        "title": "Scenario Card Form",
        "subtitle": "Workshop scenario intake and discussion record",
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
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")

def unique_values(rows, col):
    vals = []
    for row in rows:
        v = (row.get(col) or "").strip()
        if v and v not in vals:
            vals.append(v)
    return vals

def example_text(rows, col):
    vals = unique_values(rows, col)
    if not vals:
        return ""
    return vals[0]

def field_html(col, rows):
    vals = unique_values(rows, col)
    label = html.escape(titleize(col))
    example = html.escape(example_text(rows, col))
    field_id = html.escape(col)
    long_field = any(len(v) > 65 or ";" in v for v in vals[:3]) or col in {"starter_question", "skeptical_reviewer_question", "open_governance_questions"}
    if 1 < len(vals) <= 8 and not long_field:
        options = "\n".join(f'<option value="{html.escape(v)}">{html.escape(v)}</option>' for v in vals)
        control = f'<select id="{field_id}" name="{field_id}"><option value="">Select or enter in notes</option>{options}</select>'
    elif long_field:
        control = f'<textarea id="{field_id}" name="{field_id}" placeholder="Example: {example}"></textarea>'
    else:
        control = f'<input id="{field_id}" name="{field_id}" placeholder="Example: {example}" />'
    return f'''<label class="field"><span>{label}</span>{control}</label>'''

def mini_value(col, rows):
    val = example_text(rows, col)
    return html.escape(val if len(val) <= 70 else val[:67] + "...")

css = r'''
:root {
  --ink: #071d3a;
  --muted: #5d6677;
  --paper: #f7f4ed;
  --panel: #fffdf8;
  --rule: #ded2bd;
  --gold: #c98719;
  --gold-soft: #f2e6d1;
  --valid: #188751;
  --navy: #081020;
}

* { box-sizing: border-box; }

body {
  margin: 0;
  background: var(--navy);
  color: var(--ink);
  font-family: Inter, Arial, sans-serif;
}

.shell {
  max-width: 1120px;
  margin: 32px auto;
  padding: 0 24px;
}

.receipt-card {
  background: var(--paper);
  border: 1px solid var(--rule);
  border-radius: 8px;
  box-shadow: 0 20px 70px rgba(0,0,0,.24);
  padding: 30px 34px 28px;
}

.header {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 24px;
  border-bottom: 1px solid var(--rule);
  padding-bottom: 18px;
  margin-bottom: 24px;
}

.brand-row {
  display: flex;
  gap: 12px;
  align-items: center;
}

.logo-mark {
  width: 74px;
  height: 44px;
  border: 1px solid #eadcc5;
  background: #fff;
  display: grid;
  place-items: center;
  color: var(--gold);
  font-weight: 800;
  font-size: 12px;
  letter-spacing: .08em;
}

.brand-title {
  font-weight: 800;
  letter-spacing: .02em;
  font-size: 20px;
}

.brand-subtitle, .form-subtitle, .ref-date { color: var(--muted); font-size: 13px; }

.ref-block { text-align: right; font-size: 12px; line-height: 1.5; }
.ref-code { font-weight: 800; color: var(--ink); }

.hero {
  display: grid;
  grid-template-columns: minmax(0,1fr) 220px;
  gap: 24px;
  align-items: start;
  margin-bottom: 22px;
}

h1 {
  font-family: Georgia, 'Times New Roman', serif;
  font-size: 38px;
  line-height: 1.05;
  margin: 0 0 8px;
  color: var(--ink);
}

.outcome-box {
  border: 1px solid #e4c486;
  border-radius: 10px;
  padding: 16px 18px;
  background: #fffaf1;
}

.outcome-box .label { color: var(--muted); font-size: 12px; text-transform: uppercase; }
.outcome-box .value { color: var(--gold); font-size: 22px; font-weight: 800; margin-top: 4px; }

.section-title {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 24px 0 14px;
  font-size: 14px;
  font-weight: 800;
  text-transform: uppercase;
  color: var(--ink);
}

.section-title:before {
  content: '';
  width: 4px;
  height: 18px;
  border-radius: 3px;
  background: var(--gold);
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.metric {
  min-height: 64px;
}

.metric-label, .field span {
  color: var(--muted);
  display: block;
  font-size: 12px;
  margin-bottom: 6px;
  text-transform: uppercase;
}

.metric-value {
  color: var(--gold);
  font-weight: 700;
  overflow-wrap: anywhere;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 18px;
}

.field textarea,
.field input,
.field select {
  width: 100%;
  border: 1px solid #d8cdb9;
  background: var(--panel);
  border-radius: 7px;
  padding: 10px 11px;
  min-height: 42px;
  color: var(--ink);
  font: inherit;
}

.field textarea { min-height: 92px; resize: vertical; }
.field:has(textarea) { grid-column: span 2; }

.note-box {
  margin: 22px 0;
  border: 1px solid #e5d9c8;
  border-radius: 10px;
  padding: 13px 16px;
  background: var(--panel);
  color: var(--muted);
  font-size: 13px;
}

.footer {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  border-top: 1px solid var(--rule);
  margin-top: 28px;
  padding-top: 16px;
  color: var(--muted);
  font-size: 12px;
}

.nav-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.nav-list a {
  display: block;
  padding: 14px 16px;
  border: 1px solid var(--rule);
  border-radius: 8px;
  background: var(--panel);
  color: var(--ink);
  text-decoration: none;
  font-weight: 700;
}

.print-actions { margin: 18px 0 0; text-align: right; }
.button {
  display: inline-block;
  border: 1px solid var(--gold);
  color: var(--gold);
  background: transparent;
  border-radius: 8px;
  padding: 9px 14px;
  font-weight: 700;
  text-decoration: none;
}

@media (max-width: 760px) {
  .header, .hero, .overview-grid, .form-grid, .nav-list { grid-template-columns: 1fr; }
  .field:has(textarea) { grid-column: span 1; }
  h1 { font-size: 30px; }
  .shell { padding: 0 12px; margin: 16px auto; }
  .receipt-card { padding: 22px 18px; }
}

@media print {
  body { background: white; }
  .shell { margin: 0; max-width: none; padding: 0; }
  .receipt-card { box-shadow: none; border-radius: 0; }
  .print-actions { display: none; }
  .field textarea, .field input, .field select { background: #fff; }
}
'''
(out / "styles.css").write_text(css, encoding="utf-8")

manifest = []

for csv_name in csv_files:
    path = src / csv_name
    stem = path.stem
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        columns = reader.fieldnames or []
    cfg = section_rules[stem]
    ref = f"FORM {stem.upper()}"
    date = "Generated from workshop CSV values"
    overview_cols = [c for c in cfg["overview"] if c in columns]
    overview = "\n".join(f'''<div class="metric"><div class="metric-label">{html.escape(titleize(c))}</div><div class="metric-value">{mini_value(c, rows)}</div></div>''' for c in overview_cols)
    sections = []
    used = set()
    for title, cols in cfg["sections"]:
        valid = [c for c in cols if c in columns]
        used.update(valid)
        fields = "\n".join(field_html(c, rows) for c in valid)
        sections.append(f'''<div class="section-title">{html.escape(title)}</div><div class="form-grid">{fields}</div>''')
    rest = [c for c in columns if c not in used]
    if rest:
        fields = "\n".join(field_html(c, rows) for c in rest)
        sections.append(f'''<div class="section-title">Additional Fields</div><div class="form-grid">{fields}</div>''')
    html_doc = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(cfg["title"])}</title>
<link rel="stylesheet" href="styles.css" />
</head>
<body>
<main class="shell">
  <section class="receipt-card">
    <header class="header">
      <div class="brand-row">
        <div class="logo-mark">OBEX</div>
        <div>
          <div class="brand-title">OBEXGATE</div>
          <div class="brand-subtitle">Workshop Governance Form</div>
        </div>
      </div>
      <div class="ref-block">
        <div class="ref-code">{html.escape(ref)}</div>
        <div class="ref-date">{html.escape(date)}</div>
      </div>
    </header>

    <div class="hero">
      <div>
        <h1>{html.escape(cfg["title"])}</h1>
        <div class="form-subtitle">{html.escape(cfg["subtitle"])}</div>
      </div>
      <aside class="outcome-box">
        <div class="label">Outcome</div>
        <div class="value">DRAFT</div>
        <div class="brand-subtitle">Participant completion record</div>
      </aside>
    </div>

    <div class="section-title">Record Overview</div>
    <div class="overview-grid">{overview}</div>

    <div class="note-box">This form adapts the trust-receipt visual pattern for workshop use. It is educational material, not legal, clinical, financial, or compliance advice.</div>

    {''.join(sections)}

    <footer class="footer">
      <span>Runtime governance that decides before it acts and proves after.</span>
      <span>No proof - no bind - no effect</span>
    </footer>
  </section>
  <div class="print-actions"><button class="button" onclick="window.print()">Print / Save PDF</button></div>
</main>
</body>
</html>
'''
    out_name = f"{stem}_form.html"
    (out / out_name).write_text(html_doc, encoding="utf-8")
    manifest.append({"source_csv": str(path), "form": str(out / out_name), "columns": columns, "rows_sampled_for_examples": len(rows)})

cards = "\n".join(f'<a href="{Path(m["form"]).name}">{html.escape(Path(m["form"]).stem.replace("_", " ").title())}</a>' for m in manifest)
index = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Workshop Form Assets</title>
<link rel="stylesheet" href="styles.css" />
</head>
<body>
<main class="shell">
  <section class="receipt-card">
    <header class="header">
      <div class="brand-row"><div class="logo-mark">OBEX</div><div><div class="brand-title">OBEXGATE</div><div class="brand-subtitle">Form Asset Index</div></div></div>
      <div class="ref-block"><div class="ref-code">FORM ASSETS</div><div class="ref-date">Generated from workshop CSV files</div></div>
    </header>
    <h1>Workshop Form Assets</h1>
    <div class="note-box">Open a form, complete it in browser, then use Print / Save PDF.</div>
    <div class="nav-list">{cards}</div>
  </section>
</main>
</body>
</html>
'''
(out / "index.html").write_text(index, encoding="utf-8")
(out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(out)
for p in sorted(out.glob("*.html")):
    print(p.name, p.stat().st_size)
print("manifest.json", (out / "manifest.json").stat().st_size)
