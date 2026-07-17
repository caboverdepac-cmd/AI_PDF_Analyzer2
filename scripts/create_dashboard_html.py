import json
import html
from pathlib import Path

RUN_ID = "5_5_2026_A_20260603_020944"
ROOT = Path(__file__).resolve().parent.parent
DASH_DIR = ROOT / "output" / "batch_dashboards" / RUN_ID
JSON_PATH = DASH_DIR / "batch_executive_dashboard.json"
HTML_PATH = DASH_DIR / "batch_executive_dashboard.html"

def esc(x):
    return html.escape("" if x is None else str(x))

data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
summary = data.get("summary_metrics", {})

rows = []
for e in data.get("encounters", []):
    paths = e.get("paths", {})
    defense = "<br>".join(
        f"<a href='{Path(p).as_uri()}'>{esc(Path(p).name)}</a>"
        for p in paths.get("defense_packet_pdfs", [])
    )
    binder = "<br>".join(
        f"<a href='{Path(p).as_uri()}'>{esc(Path(p).name)}</a>"
        for p in paths.get("audit_binder_pdfs", [])
    )
    rows.append(f"""
    <tr>
      <td>{esc(e.get("encounter_id"))}</td>
      <td>{esc(e.get("patient_name"))}</td>
      <td>{esc(e.get("status"))}</td>
      <td>{esc(e.get("recommended_em"))}</td>
      <td>{esc(e.get("modifier_25_status"))}</td>
      <td>{esc(e.get("documentation_score"))}</td>
      <td>{esc(e.get("audit_risk"))}</td>
      <td>{defense}</td>
      <td>{binder}</td>
    </tr>
    """)

opps = []
for item in data.get("top_documentation_opportunities", []):
    opp = str(item.get("opportunity", ""))
    if any(bad in opp.lower() for bad in ["stderr", "returncode", "summary_result", "command"]):
        continue
    opps.append(f"<li><strong>{esc(item.get('count'))}</strong> — {esc(opp)}</li>")

html_doc = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Batch Executive Dashboard</title>
<style>
body {{ font-family: Arial, sans-serif; background:#f4f6f8; margin:0; color:#222; }}
header {{ background:#111827; color:white; padding:28px 36px; }}
main {{ padding:28px 36px; }}
section {{ background:white; padding:22px; margin-bottom:20px; border-radius:12px; box-shadow:0 2px 8px #ddd; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:14px; }}
.card {{ background:#f9fafb; border:1px solid #ddd; padding:16px; border-radius:10px; }}
.value {{ font-size:28px; font-weight:bold; }}
table {{ width:100%; border-collapse:collapse; }}
th,td {{ border-bottom:1px solid #ddd; padding:8px; text-align:left; vertical-align:top; }}
th {{ background:#f3f4f6; }}
a {{ color:#2563eb; }}
</style>
</head>
<body>
<header>
<h1>Batch Executive Dashboard</h1>
<p>Run ID: {esc(data.get("batch_run_id"))}</p>
<p>Created: {esc(data.get("created_at"))}</p>
</header>
<main>
<section>
<h2>Summary Metrics</h2>
<div class="grid">
<div class="card">Total Encounters<div class="value">{esc(summary.get("total_encounters_in_batch"))}</div></div>
<div class="card">Reviewed<div class="value">{esc(summary.get("encounters_reviewed"))}</div></div>
<div class="card">Excluded<div class="value">{esc(summary.get("excluded_encounters"))}</div></div>
<div class="card">Passed<div class="value">{esc(summary.get("passed"))}</div></div>
<div class="card">Failed<div class="value">{esc(summary.get("failed"))}</div></div>
<div class="card">Avg Doc Score<div class="value">{esc(summary.get("documentation_score_average"))}</div></div>
<div class="card">Modifier 25 Supported<div class="value">{esc(summary.get("modifier_25_supported_count"))}</div></div>
<div class="card">Modifier 25 Unsupported<div class="value">{esc(summary.get("modifier_25_unsupported_count"))}</div></div>
</div>
</section>

<section>
<h2>Top Documentation Opportunities</h2>
<ul>
{''.join(opps) if opps else '<li>None found</li>'}
</ul>
</section>

<section>
<h2>Encounter Output Links</h2>
<table>
<thead>
<tr>
<th>Encounter</th><th>Patient</th><th>Status</th><th>E/M</th><th>Modifier 25</th>
<th>Doc Score</th><th>Risk</th><th>Defense Packet</th><th>Audit Binder</th>
</tr>
</thead>
<tbody>
{''.join(rows)}
</tbody>
</table>
</section>
</main>
</body>
</html>
"""

HTML_PATH.write_text(html_doc, encoding="utf-8")
print(f"Created: {HTML_PATH}")