import html
import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews"
OUTPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews_html"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write_text(path: Path, text: str):
    path.write_text(text, encoding="utf-8")


def find_latest_polished_review():
    candidates = list(INPUT_DIR.glob("executive_provider_review_polished_*.txt"))
    if not candidates:
        raise FileNotFoundError("No polished executive provider review found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def extract_header_value(text: str, label: str):
    pattern = rf"^{re.escape(label)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def extract_block(text: str, heading: str):
    pattern = rf"{re.escape(heading)}\n(?P<body>.*?)(?=\n[A-Z][A-Z /-]+\n|\nEVIDENCE SOURCES\n|\Z)"
    match = re.search(pattern, text, flags=re.DOTALL)
    return match.group("body").strip() if match else ""


def parse_review_items(report_text: str):
    parts = re.split(r"\nReview Item\s+\d+\n", report_text)
    items = []

    for part in parts[1:]:
        patient_match = re.search(r"^Patient:\s*(.+)$", part, flags=re.MULTILINE)
        if not patient_match:
            continue

        item = {
            "patient": patient_match.group(1).strip(),
            "dob": extract_header_value(part, "DOB"),
            "dos": extract_header_value(part, "DOS"),
            "encounter_id": extract_header_value(part, "Encounter ID"),
            "note_id": extract_header_value(part, "Note ID"),
            "audit_finding": extract_block(part, "AUDIT FINDING"),
            "current_coding": extract_block(part, "CURRENT CODING"),
            "recommended_coding": extract_block(part, "RECOMMENDED CODING"),
            "clinical_summary": extract_block(part, "CLINICAL SUMMARY"),
            "coding_interpretation": extract_block(part, "CODING INTERPRETATION"),
            "defensibility": extract_block(part, "DEFENSIBILITY DISCUSSION"),
            "provider_recommendation": extract_block(part, "PROVIDER RECOMMENDATION"),
            "evidence_sources": extract_block(part, "EVIDENCE SOURCES"),
        }

        items.append(item)

    return items


def classify_finding(finding: str):
    lower = finding.lower()

    if "overcoding" in lower or "compliance" in lower:
        return "red", "Overcoding / Compliance Review"

    if "undercoding" in lower:
        return "orange", "Potential Undercoding"

    if "modifier" in lower:
        return "yellow", "Modifier Review"

    return "green", "No E/M Change"


def paragraphize(text: str):
    text = text.strip()
    if not text:
        return "<p class='muted'>Not available.</p>"

    paragraphs = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    return "\n".join(f"<p>{html.escape(p)}</p>" for p in paragraphs)


def code_block(text: str):
    text = text.strip()
    if not text:
        return "<pre>Not available.</pre>"
    return f"<pre>{html.escape(text)}</pre>"


def build_item_card(item, index):
    color, label = classify_finding(item["audit_finding"])

    return f"""
    <section class="card {color}">
      <div class="card-header">
        <div>
          <div class="item-label">Review Item {index}</div>
          <h2>{html.escape(item["patient"])}</h2>
          <div class="meta">
            DOB: {html.escape(item["dob"])} &nbsp; | &nbsp;
            DOS: {html.escape(item["dos"])} &nbsp; | &nbsp;
            Note ID: {html.escape(item["note_id"])}
          </div>
        </div>
        <div class="badge {color}">{html.escape(label)}</div>
      </div>

      <div class="grid two">
        <div>
          <h3>Current Coding</h3>
          {code_block(item["current_coding"])}
        </div>
        <div>
          <h3>Recommended Coding</h3>
          {code_block(item["recommended_coding"])}
        </div>
      </div>

      <details open>
        <summary>Clinical Summary</summary>
        {paragraphize(item["clinical_summary"])}
      </details>

      <details open>
        <summary>Coding Interpretation</summary>
        {paragraphize(item["coding_interpretation"])}
      </details>

      <details>
        <summary>Defensibility Discussion</summary>
        {paragraphize(item["defensibility"])}
      </details>

      <div class="recommendation">
        <h3>Provider Recommendation</h3>
        {paragraphize(item["provider_recommendation"])}
      </div>

      <details>
        <summary>Evidence Sources</summary>
        {code_block(item["evidence_sources"])}
      </details>
    </section>
    """


def build_summary_counts(items):
    counts = {
        "green": 0,
        "yellow": 0,
        "orange": 0,
        "red": 0,
    }

    for item in items:
        color, _ = classify_finding(item["audit_finding"])
        counts[color] += 1

    return counts


def build_html(report_path: Path, report_text: str):
    items = parse_review_items(report_text)
    counts = build_summary_counts(items)

    run_id = extract_header_value(report_text, "Run ID")
    batch_id = extract_header_value(report_text, "Batch ID")
    source_file = extract_header_value(report_text, "Source File")
    created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    cards = "\n".join(build_item_card(item, idx) for idx, item in enumerate(items, start=1))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Executive Provider Coding Review</title>
<style>
:root {{
  --bg: #f6f7f9;
  --card: #ffffff;
  --text: #1f2937;
  --muted: #6b7280;
  --border: #d1d5db;
  --green: #16a34a;
  --yellow: #ca8a04;
  --orange: #ea580c;
  --red: #dc2626;
}}

body {{
  margin: 0;
  padding: 0;
  background: var(--bg);
  color: var(--text);
  font-family: Arial, Helvetica, sans-serif;
  line-height: 1.45;
}}

.container {{
  max-width: 1180px;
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
  font-size: 28px;
}}

header p {{
  margin: 4px 0;
  color: #d1d5db;
}}

.summary {{
  display: grid;
  grid-template-columns: repeat(5, 1fr);
  gap: 14px;
  margin-bottom: 24px;
}}

.stat {{
  background: var(--card);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 18px;
}}

.stat .number {{
  font-size: 28px;
  font-weight: bold;
}}

.stat .label {{
  color: var(--muted);
  font-size: 13px;
}}

.card {{
  background: var(--card);
  border: 1px solid var(--border);
  border-left-width: 8px;
  border-radius: 16px;
  padding: 22px;
  margin-bottom: 22px;
  box-shadow: 0 4px 12px rgba(0,0,0,0.04);
}}

.card.green {{ border-left-color: var(--green); }}
.card.yellow {{ border-left-color: var(--yellow); }}
.card.orange {{ border-left-color: var(--orange); }}
.card.red {{ border-left-color: var(--red); }}

.card-header {{
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  border-bottom: 1px solid var(--border);
  padding-bottom: 14px;
  margin-bottom: 16px;
}}

.item-label {{
  color: var(--muted);
  font-size: 13px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}}

h2 {{
  margin: 4px 0;
  font-size: 24px;
}}

h3 {{
  margin-bottom: 8px;
}}

.meta {{
  color: var(--muted);
  font-size: 14px;
}}

.badge {{
  color: white;
  padding: 8px 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: bold;
  white-space: nowrap;
}}

.badge.green {{ background: var(--green); }}
.badge.yellow {{ background: var(--yellow); }}
.badge.orange {{ background: var(--orange); }}
.badge.red {{ background: var(--red); }}

.grid.two {{
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
}}

pre {{
  background: #f3f4f6;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 12px;
  white-space: pre-wrap;
  font-family: Consolas, Monaco, monospace;
}}

details {{
  margin-top: 14px;
  border-top: 1px solid #e5e7eb;
  padding-top: 12px;
}}

summary {{
  cursor: pointer;
  font-weight: bold;
  font-size: 16px;
}}

.recommendation {{
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 12px;
  padding: 14px;
  margin-top: 16px;
}}

.muted {{
  color: var(--muted);
}}

footer {{
  color: var(--muted);
  font-size: 13px;
  margin-top: 30px;
}}

@media print {{
  body {{ background: white; }}
  .container {{ max-width: none; padding: 0; }}
  header {{ border-radius: 0; }}
  .card {{ box-shadow: none; page-break-inside: avoid; }}
}}

@media (max-width: 900px) {{
  .summary {{
    grid-template-columns: 1fr 1fr;
  }}
  .grid.two {{
    grid-template-columns: 1fr;
  }}
  .card-header {{
    flex-direction: column;
  }}
}}
</style>
</head>
<body>
<div class="container">

<header>
  <h1>Executive Provider Coding Review</h1>
  <p><strong>Created:</strong> {html.escape(created)}</p>
  <p><strong>Run ID:</strong> {html.escape(run_id)} &nbsp; | &nbsp; <strong>Batch ID:</strong> {html.escape(batch_id)}</p>
  <p><strong>Source File:</strong> {html.escape(source_file)}</p>
  <p><strong>Source Review:</strong> {html.escape(str(report_path))}</p>
</header>

<section class="summary">
  <div class="stat">
    <div class="number">{len(items)}</div>
    <div class="label">Review Items</div>
  </div>
  <div class="stat">
    <div class="number">{counts["orange"]}</div>
    <div class="label">Potential Undercoding</div>
  </div>
  <div class="stat">
    <div class="number">{counts["red"]}</div>
    <div class="label">Overcoding / Compliance</div>
  </div>
  <div class="stat">
    <div class="number">{counts["yellow"]}</div>
    <div class="label">Modifier Review</div>
  </div>
  <div class="stat">
    <div class="number">{counts["green"]}</div>
    <div class="label">No E/M Change</div>
  </div>
</section>

{cards}

<footer>
  Generated by AI_PDF_Analyzer Script 109. This dashboard is intended for provider review and coding quality improvement. Final coding decisions require human review and payer-specific validation.
</footer>

</div>
</body>
</html>
"""


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        report_path = Path(sys.argv[1])
    else:
        report_path = find_latest_polished_review()

    if not report_path.exists():
        print(f"ERROR: Input report not found: {report_path}")
        sys.exit(1)

    report_text = read_text(report_path)
    html_text = build_html(report_path, report_text)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"executive_provider_review_dashboard_{timestamp}.html"
    write_text(output_path, html_text)

    print("Executive Provider Review HTML Dashboard")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {report_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open dashboard with:")
    print(f'start "" "{output_path}"')


if __name__ == "__main__":
    main()
