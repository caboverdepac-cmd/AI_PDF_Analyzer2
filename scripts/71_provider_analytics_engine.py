import csv
from collections import Counter
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BATCH_ROOT = PROJECT_ROOT / "output" / "batch_unified_audits"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_analytics"


def find_latest_summary_csv():
    csv_files = sorted(
        BATCH_ROOT.glob("batch_unified_audit_*/batch_unified_audit_summary_*.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not csv_files:
        return None

    return csv_files[0]


def read_csv(path):
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def count_column(rows, column):
    counter = Counter()
    for row in rows:
        value = row.get(column, "").strip()
        if value:
            counter[value] += 1
        else:
            counter["BLANK"] += 1
    return counter


def count_codes(rows, column):
    counter = Counter()

    for row in rows:
        raw = row.get(column, "").strip()
        if not raw:
            continue

        parts = [item.strip() for item in raw.split(",") if item.strip()]
        for item in parts:
            counter[item] += 1

    return counter


def percent(part, total):
    if total == 0:
        return "0.0%"
    return f"{(part / total) * 100:.1f}%"


def add_counter_section(lines, title, counter, total=None):
    lines.append("")
    lines.append(title)
    lines.append("-" * 100)

    if not counter:
        lines.append("No data.")
        return

    if total is None:
        total = sum(counter.values())

    for key, value in counter.most_common():
        lines.append(f"{key:<45} {value:<8} {percent(value, total)}")


def build_report(summary_csv, rows):
    total_notes = len(rows)

    final_status_counts = count_column(rows, "final_status")
    mdm_counts = count_column(rows, "mdm_level")
    recommended_cpt_counts = count_column(rows, "recommended_cpt")
    icd_status_counts = count_column(rows, "icd_status")
    procedure_status_counts = count_column(rows, "procedure_status")
    modifier_status_counts = count_column(rows, "modifier_status")
    cpt_code_counts = count_codes(rows, "cpt_codes_found")
    icd_code_counts = count_codes(rows, "icd_codes_seen")
    engine_error_counts = count_column(rows, "engine_errors")

    review_needed = sum(
        1 for row in rows
        if "REVIEW" in row.get("final_status", "").upper()
        or "ERROR" in row.get("final_status", "").upper()
    )

    completed = total_notes - review_needed

    lines = []

    lines.append("Provider Analytics Engine")
    lines.append("=" * 100)
    lines.append(f"Source batch CSV: {summary_csv}")
    lines.append(f"Run time:         {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("Overall Summary")
    lines.append("-" * 100)
    lines.append(f"Total notes audited:       {total_notes}")
    lines.append(f"Completed / no review:     {completed} ({percent(completed, total_notes)})")
    lines.append(f"Review or error flagged:   {review_needed} ({percent(review_needed, total_notes)})")

    add_counter_section(lines, "Final Audit Status", final_status_counts, total_notes)
    add_counter_section(lines, "MDM Level Distribution", mdm_counts, total_notes)
    add_counter_section(lines, "Recommended CPT Distribution", recommended_cpt_counts, total_notes)
    add_counter_section(lines, "ICD Review Status", icd_status_counts, total_notes)
    add_counter_section(lines, "Procedure Audit Status", procedure_status_counts, total_notes)
    add_counter_section(lines, "Modifier Audit Status", modifier_status_counts, total_notes)
    add_counter_section(lines, "CPT Codes Found", cpt_code_counts)
    add_counter_section(lines, "ICD Codes Seen", icd_code_counts)

    lines.append("")
    lines.append("Engine Errors")
    lines.append("-" * 100)

    meaningful_errors = {
        key: value for key, value in engine_error_counts.items()
        if key not in {"", "BLANK"}
    }

    if meaningful_errors:
        for key, value in Counter(meaningful_errors).most_common():
            lines.append(f"{key:<45} {value}")
    else:
        lines.append("No engine errors detected.")

    lines.append("")
    lines.append("=" * 100)
    lines.append("Analytics complete.")

    return "\n".join(lines)


def write_status_csv(rows, output_path):
    fieldnames = [
        "filename",
        "mdm_level",
        "recommended_cpt",
        "icd_status",
        "procedure_status",
        "modifier_status",
        "final_status",
        "engine_errors",
        "detail_report",
    ]

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow({
                "filename": row.get("filename", ""),
                "mdm_level": row.get("mdm_level", ""),
                "recommended_cpt": row.get("recommended_cpt", ""),
                "icd_status": row.get("icd_status", ""),
                "procedure_status": row.get("procedure_status", ""),
                "modifier_status": row.get("modifier_status", ""),
                "final_status": row.get("final_status", ""),
                "engine_errors": row.get("engine_errors", ""),
                "detail_report": row.get("detail_report", ""),
            })


def main():
    print()
    print("Provider Analytics Engine")
    print("=" * 100)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    summary_csv = find_latest_summary_csv()

    if summary_csv is None:
        print()
        print("No batch unified audit summary CSV found.")
        print("Run this first:")
        print("  python scripts\\70_batch_unified_audit.py")
        return

    rows = read_csv(summary_csv)

    if not rows:
        print()
        print("Summary CSV was found, but it contains no rows.")
        print(summary_csv)
        return

    report = build_report(summary_csv, rows)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    report_path = OUTPUT_DIR / f"provider_analytics_report_{timestamp}.txt"
    csv_path = OUTPUT_DIR / f"provider_analytics_status_export_{timestamp}.csv"

    report_path.write_text(report, encoding="utf-8")
    write_status_csv(rows, csv_path)

    print(report)
    print()
    print(f"Saved analytics report: {report_path}")
    print(f"Saved status CSV:       {csv_path}")


if __name__ == "__main__":
    main()