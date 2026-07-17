import csv
import html
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent

VALIDATION_DIR = PROJECT_ROOT / "provider_accuracy_validation"
REVIEW_DIR = PROJECT_ROOT / "provider_review_decisions"
DASHBOARD_DIR = PROJECT_ROOT / "provider_case_review_dashboards"

REVIEW_DIR.mkdir(exist_ok=True)
DASHBOARD_DIR.mkdir(exist_ok=True)

DECISION_OPTIONS = [
    "NEEDS_REVIEW",
    "AI_CORRECT",
    "PROVIDER_CORRECT",
    "BOTH_REASONABLE",
    "FALSE_POSITIVE",
]


def find_latest_validation_csv():
    files = list(VALIDATION_DIR.glob("provider_accuracy_validation_*.csv"))

    if not files:
        return None

    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0]


def load_rows(csv_path):
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def safe(value):
    return html.escape(str(value or ""))


def write_review_template(rows, timestamp):
    output_file = REVIEW_DIR / f"review_decisions_template_{timestamp}.csv"

    fieldnames = [
        "patient",
        "encounter_id",
        "note_id",
        "provider_em",
        "ai_em",
        "accuracy_category",
        "reviewer_decision",
        "reviewer_notes",
        "review_timestamp",
        "source_manifest_json",
    ]

    with open(output_file, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow({
                "patient": row.get("patient", ""),
                "encounter_id": row.get("encounter_id", ""),
                "note_id": row.get("note_id", ""),
                "provider_em": row.get("provider_em", ""),
                "ai_em": row.get("ai_recommended_em", ""),
                "accuracy_category": row.get("accuracy_category", ""),
                "reviewer_decision": "NEEDS_REVIEW",
                "reviewer_notes": "",
                "review_timestamp": "",
                "source_manifest_json": row.get("manifest_json", ""),
            })

    return output_file


def build_dashboard(rows, validation_csv, review_template):
    option_html = "".join(
        f"<option value='{safe(option)}'>{safe(option)}</option>"
        for option in DECISION_OPTIONS
    )

    parts = []

    parts.append("<html>")
    parts.append("<head>")
    parts.append("<title>Case Review Dashboard</title>")

    parts.append("""
    <style>
        body {
            font-family: Arial, Helvetica, sans-serif;
            margin: 40px;
            background: #fafafa;
        }

        h1, h2 {
            color: #222;
        }

        .meta {
            background: #ffffff;
            border: 1px solid #cccccc;
            padding: 12px;
            margin-bottom: 24px;
        }

        .case-card {
            background: #ffffff;
            border: 1px solid #cccccc;
            border-left: 8px solid #999999;
            margin-bottom: 20px;
            padding: 16px;
        }

        .POSSIBLE_UNDERBILL {
            border-left-color: #d9534f;
        }

        .POSSIBLE_OVERBILL {
            border-left-color: #f0ad4e;
        }

        .FAMILY_MISMATCH {
            border-left-color: #5bc0de;
        }

        .MISSING_PROVIDER_EM {
            border-left-color: #777777;
        }

        .MATCH {
            border-left-color: #5cb85c;
        }

        table {
            border-collapse: collapse;
            width: 100%;
            margin-top: 10px;
        }

        th, td {
            border: 1px solid #dddddd;
            padding: 8px;
            text-align: left;
            vertical-align: top;
        }

        th {
            background: #f0f0f0;
            width: 220px;
        }

        select, textarea {
            width: 100%;
            box-sizing: border-box;
        }

        textarea {
            min-height: 70px;
        }

        .instruction {
            background: #fff8dc;
            border: 1px solid #e0c878;
            padding: 12px;
            margin-bottom: 24px;
        }
    </style>
    """)

    parts.append("</head>")
    parts.append("<body>")

    parts.append("<h1>Case Review Dashboard</h1>")

    parts.append("<div class='meta'>")
    parts.append(f"<p><b>Validation CSV:</b> {safe(validation_csv)}</p>")
    parts.append(f"<p><b>Review Template CSV:</b> {safe(review_template)}</p>")
    parts.append("</div>")

    parts.append("<div class='instruction'>")
    parts.append("<b>Important:</b> This HTML dashboard is for review display. Record final reviewer decisions in the generated CSV template.")
    parts.append("</div>")

    for row in rows:
        category = row.get("accuracy_category", "UNKNOWN")

        parts.append(f"<div class='case-card {safe(category)}'>")
        parts.append(f"<h2>{safe(row.get('patient'))} — {safe(row.get('encounter_id'))}</h2>")

        parts.append("<table>")
        parts.append(f"<tr><th>Patient</th><td>{safe(row.get('patient'))}</td></tr>")
        parts.append(f"<tr><th>Encounter ID</th><td>{safe(row.get('encounter_id'))}</td></tr>")
        parts.append(f"<tr><th>Note ID</th><td>{safe(row.get('note_id'))}</td></tr>")
        parts.append(f"<tr><th>Provider E/M</th><td>{safe(row.get('provider_em'))} ({safe(row.get('provider_em_family'))})</td></tr>")
        parts.append(f"<tr><th>AI Recommended E/M</th><td>{safe(row.get('ai_recommended_em'))} ({safe(row.get('ai_em_family'))})</td></tr>")
        parts.append(f"<tr><th>Provider CPTs</th><td>{safe(row.get('provider_cpts'))}</td></tr>")
        parts.append(f"<tr><th>AI Recommended CPTs</th><td>{safe(row.get('ai_recommended_cpts'))}</td></tr>")
        parts.append(f"<tr><th>MDM Overall</th><td>{safe(row.get('mdm_overall'))}</td></tr>")
        parts.append(f"<tr><th>Modifier 25</th><td>{safe(row.get('modifier_25'))}</td></tr>")
        parts.append(f"<tr><th>Accuracy Category</th><td>{safe(row.get('accuracy_category'))}</td></tr>")
        parts.append(f"<tr><th>Comparison Note</th><td>{safe(row.get('comparison_note'))}</td></tr>")
        parts.append(f"<tr><th>Manifest JSON</th><td>{safe(row.get('manifest_json'))}</td></tr>")
        parts.append(f"<tr><th>Reviewer Decision</th><td><select>{option_html}</select></td></tr>")
        parts.append("<tr><th>Reviewer Notes</th><td><textarea placeholder='Enter reviewer notes in the CSV template.'></textarea></td></tr>")
        parts.append("</table>")

        parts.append("</div>")

    parts.append("</body>")
    parts.append("</html>")

    return "\n".join(parts)


def main():
    validation_csv = find_latest_validation_csv()

    if not validation_csv:
        print("No validation CSV found.")
        return

    rows = load_rows(validation_csv)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    review_template = write_review_template(rows, timestamp)

    dashboard_html = build_dashboard(
        rows,
        validation_csv,
        review_template,
    )

    dashboard_path = DASHBOARD_DIR / f"case_review_dashboard_{timestamp}.html"

    dashboard_path.write_text(dashboard_html, encoding="utf-8")

    print("Case Review Dashboard created:")
    print(dashboard_path)

    print()
    print("Review decisions template created:")
    print(review_template)

    print()
    print("Open dashboard with:")
    print(f'ii "{dashboard_path}"')

    print()
    print("Open review template with:")
    print(f'notepad "{review_template}"')


if __name__ == "__main__":
    main()