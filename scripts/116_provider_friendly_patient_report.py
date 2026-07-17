from pathlib import Path
import json
import html
import sys
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def esc(value):
    if value is None:
        return ""
    return html.escape(str(value))

def find_provider_summary_for_note(note_id):
    summary_root = PROJECT_ROOT / "output" / "provider_action_summaries"
    matches = []

    for path in summary_root.glob("*/provider_action_summary.json"):
        try:
            data = load_json(path)
        except Exception:
            continue

        for item in data.get("all_encounters", []) + data.get("action_items", []):
            if item.get("note_id") == note_id:
                matches.append((path, data, item))

    if not matches:
        raise FileNotFoundError(f"No provider_action_summary.json found containing note_id: {note_id}")

    matches.sort(key=lambda x: x[0].stat().st_mtime, reverse=True)
    return matches[0]

def read_text_file(path_string):
    if not path_string:
        return ""
    path = Path(path_string)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")

def extract_section(text, start_label, stop_labels):
    if not text or start_label not in text:
        return []

    after = text.split(start_label, 1)[1]
    stop_index = len(after)

    for stop in stop_labels:
        idx = after.find(stop)
        if idx != -1:
            stop_index = min(stop_index, idx)

    section = after[:stop_index]
    lines = []
    for line in section.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("-"):
            lines.append(line.lstrip("-").strip())
    return lines

def build_report(note_id):
    summary_path, summary_data, item = find_provider_summary_for_note(note_id)

    patient = item.get("patient_name") or item.get("patient") or "Unknown Patient"
    dob = item.get("dob", "")
    dos = item.get("dos", "")
    account = item.get("account_number", "")
    encounter_id = item.get("encounter_id", "")

    documented_em = item.get("documented_em", "")
    recommended_em = item.get("recommended_em", "")
    mdm = item.get("mdm_overall", "")
    modifier_25 = item.get("modifier_25", "")
    change_type = item.get("change_type", "Coding Review")
    reason = item.get("reason", "")

    documented_cpts = item.get("documented_cpts", [])
    recommended_cpts = item.get("recommended_cpts", [])
    documented_icds = item.get("documented_icds", [])
    recommended_icds = item.get("recommended_icds", [])

    source_manifest = item.get("source_manifest", "")
    manifest = {}
    encounter_justification_text = ""

    if source_manifest and Path(source_manifest).exists():
        manifest = load_json(source_manifest)
        evidence_sources = manifest.get("evidence_sources", {})
        encounter_justification_text = read_text_file(evidence_sources.get("encounter_justification"))

    problems = extract_section(
        encounter_justification_text,
        "Problems Addressed",
        ["Procedure Documentation", "Data Reviewed", "Risk", "MDM Assessment"]
    )

    data_reviewed = extract_section(
        encounter_justification_text,
        "Data Reviewed",
        ["Risk", "MDM Assessment", "CPT Guideline Evidence"]
    )

    risk = extract_section(
        encounter_justification_text,
        "Risk",
        ["MDM Assessment", "CPT Guideline Evidence", "Coder-Facing Justification"]
    )

    output_dir = PROJECT_ROOT / "output" / "provider_friendly_reports"
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{note_id}_provider_friendly_report.html"

    def badge_list(values):
        if not values:
            return "<span class='muted'>None found</span>"
        return "".join(f"<span class='badge'>{esc(v)}</span>" for v in values)

    html_text = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{esc(patient)} - Provider Review</title>
<style>
body {{
    font-family: Arial, sans-serif;
    background: #f5f7fa;
    margin: 0;
    padding: 24px;
    color: #111827;
}}
.container {{
    max-width: 1200px;
    margin: auto;
}}
.header {{
    background: white;
    border-radius: 16px;
    padding: 26px;
    box-shadow: 0 2px 10px rgba(0,0,0,0.08);
    margin-bottom: 20px;
}}
.patient-name {{
    font-size: 38px;
    font-weight: 900;
    margin-bottom: 10px;
}}
.meta {{
    font-size: 16px;
    color: #4b5563;
}}
.grid {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
    margin-bottom: 20px;
}}
.card {{
    background: white;
    border-radius: 16px;
    padding: 20px;
    box-shadow: 0 2px 10px rgba(0,0,0,0.08);
}}
.card-title {{
    font-size: 12px;
    color: #6b7280;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    margin-bottom: 8px;
}}
.card-value {{
    font-size: 30px;
    font-weight: 900;
}}
.section {{
    background: white;
    border-radius: 16px;
    padding: 22px;
    box-shadow: 0 2px 10px rgba(0,0,0,0.08);
    margin-bottom: 20px;
}}
.section h2 {{
    margin-top: 0;
    font-size: 23px;
}}
.review {{
    background: #eff6ff;
    border-left: 7px solid #3b82f6;
}}
.good {{
    background: #ecfdf5;
    border-left: 7px solid #10b981;
}}
.warning {{
    background: #fff7ed;
    border-left: 7px solid #f97316;
}}
.badge {{
    display: inline-block;
    background: #e5e7eb;
    border-radius: 999px;
    padding: 7px 11px;
    margin: 4px;
    font-weight: 700;
}}
table {{
    width: 100%;
    border-collapse: collapse;
}}
th, td {{
    border-bottom: 1px solid #e5e7eb;
    padding: 11px;
    text-align: left;
    vertical-align: top;
}}
th {{
    color: #374151;
}}
.columns {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
}}
.muted {{
    color: #6b7280;
}}
.small {{
    font-size: 13px;
    color: #6b7280;
}}
ul {{
    margin-top: 8px;
}}
li {{
    margin-bottom: 6px;
}}
</style>
</head>
<body>
<div class="container">

<div class="header">
    <div class="patient-name">{esc(patient)}</div>
    <div class="meta">
        DOB: {esc(dob)} &nbsp; | &nbsp;
        DOS: {esc(dos)} &nbsp; | &nbsp;
        Account: {esc(account)} &nbsp; | &nbsp;
        Encounter: {esc(encounter_id)} &nbsp; | &nbsp;
        Note ID: {esc(note_id)}
    </div>
</div>

<div class="grid">
    <div class="card">
        <div class="card-title">Documented E/M</div>
        <div class="card-value">{esc(documented_em)}</div>
    </div>
    <div class="card">
        <div class="card-title">Analyzer E/M</div>
        <div class="card-value">{esc(recommended_em)}</div>
    </div>
    <div class="card">
        <div class="card-title">MDM</div>
        <div class="card-value">{esc(mdm)}</div>
    </div>
    <div class="card">
        <div class="card-title">Modifier 25</div>
        <div class="card-value">{esc(modifier_25)}</div>
    </div>
</div>

<div class="section review">
    <h2>Provider-Facing Summary</h2>
    <p><strong>Review Type:</strong> {esc(change_type)}</p>
    <p><strong>Analyzer Reason:</strong> {esc(reason)}</p>
    <p><strong>Practical Interpretation:</strong> This should be reviewed, but it should not automatically be treated as undercoding when the documented E/M and analyzer E/M are from different families, such as new patient versus established patient.</p>
</div>

<div class="section">
    <h2>Why the Analyzer Selected {esc(recommended_em)}</h2>
    <div class="columns">
        <div>
            <h3>Problems</h3>
            <ul>
                {''.join(f'<li>{esc(x)}</li>' for x in problems) if problems else '<li class="muted">No problems extracted from justification report.</li>'}
            </ul>
        </div>
        <div>
            <h3>Data</h3>
            <ul>
                {''.join(f'<li>{esc(x)}</li>' for x in data_reviewed) if data_reviewed else '<li class="muted">No data elements extracted from justification report.</li>'}
            </ul>
        </div>
        <div>
            <h3>Risk</h3>
            <ul>
                {''.join(f'<li>{esc(x)}</li>' for x in risk) if risk else '<li class="muted">No risk elements extracted from justification report.</li>'}
            </ul>
        </div>
    </div>
</div>

<div class="section">
    <h2>Coding Comparison</h2>
    <table>
        <tr>
            <th>Category</th>
            <th>Documented</th>
            <th>Analyzer Recommended</th>
        </tr>
        <tr>
            <td>E/M</td>
            <td>{esc(documented_em)}</td>
            <td>{esc(recommended_em)}</td>
        </tr>
        <tr>
            <td>CPT Codes</td>
            <td>{badge_list(documented_cpts)}</td>
            <td>{badge_list(recommended_cpts)}</td>
        </tr>
        <tr>
            <td>ICD Codes</td>
            <td>{badge_list(documented_icds)}</td>
            <td>{badge_list(recommended_icds)}</td>
        </tr>
    </table>
</div>

<div class="section good">
    <h2>Provider Takeaway</h2>
    <ul>
        <li>Patient identity and encounter details are now visible at the top.</li>
        <li>The E/M comparison is clear.</li>
        <li>The modifier 25 result is visible and supported.</li>
        <li>The report now explains why the encounter needs review.</li>
    </ul>
</div>

<div class="section warning">
    <h2>Still Needs Future Cleanup</h2>
    <ul>
        <li>Manifest should include demographics directly.</li>
        <li>Script 88 should remove duplicate JSON keys.</li>
        <li>Data ordered needs better MDM extraction, especially labs, imaging, sleep study, and FNA orders.</li>
        <li>Dashboard CPT frequency table should count only actual encounter CPTs.</li>
    </ul>
</div>

<div class="section">
    <h2>Source Files</h2>
    <p class="small">Provider Summary: {esc(summary_path)}</p>
    <p class="small">Manifest: {esc(source_manifest)}</p>
    <p class="small">Generated: {esc(datetime.now().isoformat(timespec="seconds"))}</p>
</div>

</div>
</body>
</html>
"""

    out_path.write_text(html_text, encoding="utf-8")
    print("Provider-friendly report created:")
    print(out_path)
    print("")
    print("Open with:")
    print(f'start "" "{out_path}"')

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("python scripts\\116_provider_friendly_patient_report.py NOTE_ID")
        sys.exit(1)

    build_report(sys.argv[1])