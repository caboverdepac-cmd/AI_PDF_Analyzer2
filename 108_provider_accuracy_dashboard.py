import csv
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent

VALIDATION_DIR = PROJECT_ROOT / "provider_accuracy_validation"
OUTPUT_DIR = PROJECT_ROOT / "provider_accuracy_dashboards"

OUTPUT_DIR.mkdir(exist_ok=True)


def find_latest_validation_csv():
    files = list(
        VALIDATION_DIR.glob("provider_accuracy_validation_*.csv")
    )

    if not files:
        return None

    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0]


def load_rows(csv_path):
    rows = []

    with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        for row in reader:
            rows.append(row)

    return rows


def summarize(rows):
    stats = {
        "total": 0,
        "correct": 0,
        "possible_underbill": 0,
        "possible_overbill": 0,
        "family_mismatch": 0,
        "missing_provider_em": 0,
        "unknown": 0,
    }

    for row in rows:
        stats["total"] += 1

        category = (
            row.get("accuracy_category", "")
            .strip()
            .upper()
        )

        if category == "MATCH":
            stats["correct"] += 1

        elif category == "POSSIBLE_UNDERBILL":
            stats["possible_underbill"] += 1

        elif category == "POSSIBLE_OVERBILL":
            stats["possible_overbill"] += 1

        elif category == "FAMILY_MISMATCH":
            stats["family_mismatch"] += 1

        elif category == "MISSING_PROVIDER_EM":
            stats["missing_provider_em"] += 1

        else:
            stats["unknown"] += 1

    return stats


def accuracy_percent(stats):
    total = stats["total"]

    if total == 0:
        return 0.0

    return round(
        (stats["correct"] / total) * 100,
        2
    )


def build_html(rows, stats):
    accuracy = accuracy_percent(stats)

    html = []

    html.append("<html>")
    html.append("<head>")
    html.append("<title>Provider Accuracy Dashboard</title>")

    html.append("""
    <style>
        body{
            font-family:Arial,Helvetica,sans-serif;
            margin:40px;
        }

        table{
            border-collapse:collapse;
            width:100%;
        }

        th,td{
            border:1px solid #cccccc;
            padding:8px;
            text-align:left;
        }

        th{
            background:#f0f0f0;
        }

        .correct{
            background:#dff0d8;
        }

        .questionable{
            background:#fcf8e3;
        }

        .manual{
            background:#f2dede;
        }
    </style>
    """)

    html.append("</head>")
    html.append("<body>")

    html.append("<h1>Provider Accuracy Dashboard</h1>")

    html.append("<h2>Summary</h2>")

    html.append("<table>")
    html.append("<tr><th>Metric</th><th>Value</th></tr>")

    html.append(
        f"<tr><td>Total Reviewed</td><td>{stats['total']}</td></tr>"
    )

    html.append(
        f"<tr><td>Correct Matches</td><td>{stats['correct']}</td></tr>"
    )

    html.append(
        f"<tr><td>Possible Underbills</td><td>{stats['possible_underbill']}</td></tr>"
    )

    html.append(
        f"<tr><td>Possible Overbills</td><td>{stats['possible_overbill']}</td></tr>"
    )

    html.append(
        f"<tr><td>Family Mismatches</td><td>{stats['family_mismatch']}</td></tr>"
    )

    html.append(
        f"<tr><td>Missing Provider E/M</td><td>{stats['missing_provider_em']}</td></tr>"
    )

    html.append(
        f"<tr><td>Accuracy %</td><td>{accuracy}</td></tr>"
    )

    html.append("</table>")

    html.append("<br>")
    html.append("<h2>Encounter Detail</h2>")

    html.append("<table>")

    html.append("""
    <tr>
        <th>Patient</th>
        <th>Encounter</th>
        <th>Provider E/M</th>
        <th>AI E/M</th>
        <th>Category</th>
        <th>Status</th>
        <th>Notes</th>
    </tr>
    """)

    for row in rows:

        status = row.get("validation_status", "")

        css = ""

        if status == "Correct":
            css = "correct"

        elif status == "Needs manual review":
            css = "manual"

        else:
            css = "questionable"

        html.append(
            f"""
            <tr class="{css}">
                <td>{row.get('patient','')}</td>
                <td>{row.get('encounter_id','')}</td>
                <td>{row.get('provider_em','')}</td>
                <td>{row.get('ai_recommended_em','')}</td>
                <td>{row.get('accuracy_category','')}</td>
                <td>{row.get('validation_status','')}</td>
                <td>{row.get('comparison_note','')}</td>
            </tr>
            """
        )

    html.append("</table>")
    html.append("</body>")
    html.append("</html>")

    return "\n".join(html)


def main():
    csv_path = find_latest_validation_csv()

    if not csv_path:
        print("No validation CSV found.")
        return

    print(f"Using validation CSV:\n{csv_path}")

    rows = load_rows(csv_path)

    stats = summarize(rows)

    html = build_html(rows, stats)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_file = (
        OUTPUT_DIR /
        f"provider_accuracy_dashboard_{timestamp}.html"
    )

    output_file.write_text(
        html,
        encoding="utf-8"
    )

    print()
    print("Dashboard written to:")
    print(output_file)


if __name__ == "__main__":
    main()