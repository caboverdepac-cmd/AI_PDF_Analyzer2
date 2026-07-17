import json
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "analytics" / "provider_feedback"
OUTPUT_DIR = PROJECT_ROOT / "analytics" / "provider_feedback_dashboards"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def find_latest_analytics_json():
    candidates = list(INPUT_DIR.glob("provider_agreement_analytics_*.json"))
    if not candidates:
        raise FileNotFoundError("No provider agreement analytics JSON found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def pct(value):
    if value is None:
        return "Not available"
    return f"{value}%"


def metric_card(label, value):
    return f"""
    <div class="card">
      <div class="metric">{value}</div>
      <div class="label">{label}</div>
    </div>
    """


def group_table(title, group_data):
    rows = ""

    for group, metrics in group_data.items():
        rows += f"""
        <tr>
          <td>{group}</td>
          <td>{metrics.get("total", 0)}</td>
          <td>{metrics.get("reviewed", 0)}</td>
          <td>{metrics.get("pending", 0)}</td>
          <td>{metrics.get("agree", 0)}</td>
          <td>{metrics.get("disagree", 0)}</td>
          <td>{metrics.get("needs_review", 0)}</td>
          <td>{pct(metrics.get("agreement_rate_percent"))}</td>
        </tr>
        """

    return f"""
    <section>
      <h2>{title}</h2>
      <table>
        <thead>
          <tr>
            <th>Group</th>
            <th>Total</th>
            <th>Reviewed</th>
            <th>Pending</th>
            <th>Agree</th>
            <th>Disagree</th>
            <th>Needs Review</th>
            <th>Agreement Rate</th>
          </tr>
        </thead>
        <tbody>
          {rows}
        </tbody>
      </table>
    </section>
    """


def build_html(analytics_path: Path, analytics):
    overall = analytics.get("overall", {})

    reviewed = overall.get("reviewed", 0)
    pending = overall.get("pending", 0)
    total = overall.get("total", 0)

    if reviewed == 0:
        status_message = (
            "No completed provider reviews are available yet. "
            "This dashboard is ready and will populate after Provider Response values are entered, imported, and analyzed."
        )
    else:
        status_message = (
            "Provider review data is available. Agreement metrics are calculated from completed reviews only."
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Provider Accuracy Dashboard</title>
<style>
body {{
  margin: 0;
  background: #f5f7fb;
  color: #1f2937;
  font-family: Arial, Helvetica, sans-serif;
}}

.container {{
  max-width: 1150px;
  margin: 0 auto;
  padding: 28px;
}}

header {{
  background: #111827;
  color: white;
  padding: 28px;
  border-radius: 16px;
  margin-bottom: 24px;
}}

header h1 {{
  margin: 0 0 8px 0;
}}

header p {{
  margin: 4px 0;
  color: #d1d5db;
}}

.notice {{
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  padding: 16px;
  border-radius: 12px;
  margin-bottom: 24px;
}}

.grid {{
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 14px;
  margin-bottom: 24px;
}}

.card {{
  background: white;
  border: 1px solid #d1d5db;
  border-radius: 14px;
  padding: 18px;
}}

.metric {{
  font-size: 28px;
  font-weight: bold;
}}

.label {{
  color: #6b7280;
  font-size: 13px;
}}

section {{
  background: white;
  border: 1px solid #d1d5db;
  border-radius: 14px;
  padding: 18px;
  margin-bottom: 24px;
}}

table {{
  width: 100%;
  border-collapse: collapse;
}}

th {{
  background: #111827;
  color: white;
  text-align: left;
  padding: 9px;
  font-size: 13px;
}}

td {{
  border: 1px solid #d1d5db;
  padding: 8px;
  font-size: 13px;
}}

tr:nth-child(even) {{
  background: #f9fafb;
}}

footer {{
  color: #6b7280;
  font-size: 13px;
  margin-top: 30px;
}}

@media (max-width: 900px) {{
  .grid {{
    grid-template-columns: 1fr 1fr;
  }}
}}
</style>
</head>
<body>
<div class="container">

<header>
  <h1>Provider Accuracy Dashboard</h1>
  <p><strong>Generated:</strong> {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>
  <p><strong>Source Analytics:</strong> {analytics_path}</p>
</header>

<div class="notice">
  {status_message}
</div>

<div class="grid">
  {metric_card("Total Recommendations", total)}
  {metric_card("Reviewed", reviewed)}
  {metric_card("Pending", pending)}
  {metric_card("Agreement Rate", pct(overall.get("agreement_rate_percent")))}
  {metric_card("Agree", overall.get("agree", 0))}
  {metric_card("Disagree", overall.get("disagree", 0))}
  {metric_card("Needs Review", overall.get("needs_review", 0))}
  {metric_card("Disagreement Rate", pct(overall.get("disagreement_rate_percent")))}
</div>

{group_table("By Finding Type", analytics.get("by_finding_type", {}))}

{group_table("By E/M Change Type", analytics.get("by_em_change_type", {}))}

{group_table("By Reviewer", analytics.get("by_reviewer", {}))}

<footer>
Generated by AI_PDF_Analyzer Script 117. Agreement metrics depend on completed provider feedback imports.
</footer>

</div>
</body>
</html>
"""


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        analytics_path = Path(sys.argv[1])
    else:
        analytics_path = find_latest_analytics_json()

    if not analytics_path.exists():
        print(f"ERROR: Analytics JSON not found: {analytics_path}")
        sys.exit(1)

    analytics = read_json(analytics_path)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"provider_accuracy_dashboard_{timestamp}.html"

    output_path.write_text(build_html(analytics_path, analytics), encoding="utf-8")

    print("Provider Accuracy Dashboard")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {analytics_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open dashboard with:")
    print(f'explorer "{OUTPUT_DIR}"')


if __name__ == "__main__":
    main()
