import csv
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BATCH_ROOT = PROJECT_ROOT / "output" / "batch_unified_audits"


def find_latest_batch_summary():
    csv_files = sorted(
        BATCH_ROOT.glob("batch_unified_audit_*/batch_unified_audit_summary_*.csv"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not csv_files:
        return None

    return csv_files[0]


def read_summary_csv(csv_path=None):
    if csv_path is None:
        csv_path = find_latest_batch_summary()

    if csv_path is None:
        return []

    csv_path = Path(csv_path)

    if not csv_path.exists():
        return []

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def count_column(rows, column_name):
    counter = Counter()

    for row in rows:
        value = row.get(column_name, "").strip()
        if not value:
            value = "BLANK"

        counter[value] += 1

    return dict(counter)


def count_split_codes(rows, column_name):
    counter = Counter()

    for row in rows:
        raw = row.get(column_name, "").strip()

        if not raw:
            continue

        for item in raw.split(","):
            code = item.strip()
            if code:
                counter[code] += 1

    return dict(counter)


def get_review_rate(rows):
    total = len(rows)

    if total == 0:
        return {
            "total": 0,
            "review_count": 0,
            "review_rate": 0.0,
        }

    review_count = 0

    for row in rows:
        final_status = row.get("final_status", "").upper()

        if "REVIEW" in final_status or "ERROR" in final_status:
            review_count += 1

    return {
        "total": total,
        "review_count": review_count,
        "review_rate": round((review_count / total) * 100, 1),
    }


def get_provider_statistics(csv_path=None):
    rows = read_summary_csv(csv_path)

    return {
        "total_notes": len(rows),
        "review_rate": get_review_rate(rows),
        "final_status_distribution": count_column(rows, "final_status"),
        "mdm_distribution": count_column(rows, "mdm_level"),
        "recommended_cpt_distribution": count_column(rows, "recommended_cpt"),
        "icd_status_distribution": count_column(rows, "icd_status"),
        "procedure_status_distribution": count_column(rows, "procedure_status"),
        "modifier_status_distribution": count_column(rows, "modifier_status"),
        "cpt_code_distribution": count_split_codes(rows, "cpt_codes_found"),
        "icd_code_distribution": count_split_codes(rows, "icd_codes_seen"),
        "rows": rows,
    }


def print_distribution(title, data):
    print()
    print(title)
    print("-" * 80)

    if not data:
        print("No data.")
        return

    for key, value in sorted(data.items(), key=lambda item: item[1], reverse=True):
        print(f"{key:<45} {value}")


if __name__ == "__main__":
    stats = get_provider_statistics()

    print()
    print("Analytics API Test")
    print("=" * 80)

    print()
    print(f"Total notes: {stats['total_notes']}")

    review = stats["review_rate"]
    print(f"Review count: {review['review_count']}")
    print(f"Review rate:  {review['review_rate']}%")

    print_distribution(
        "Final Status Distribution",
        stats["final_status_distribution"],
    )

    print_distribution(
        "MDM Distribution",
        stats["mdm_distribution"],
    )

    print_distribution(
        "Recommended CPT Distribution",
        stats["recommended_cpt_distribution"],
    )

    print_distribution(
        "ICD Status Distribution",
        stats["icd_status_distribution"],
    )