import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = PROJECT_ROOT / "core"

sys.path.insert(0, str(CORE_DIR))

from analytics_api import get_provider_statistics


def print_distribution(title, data):
    print()
    print(title)
    print("-" * 100)

    if not data:
        print("No data.")
        return

    for key, value in sorted(data.items(), key=lambda item: item[1], reverse=True):
        print(f"{key:<45} {value}")


def main():
    print()
    print("Analytics API Test Runner")
    print("=" * 100)

    stats = get_provider_statistics()

    print()
    print("Overall")
    print("-" * 100)
    print(f"Total notes: {stats['total_notes']}")

    review = stats["review_rate"]
    print(f"Review count: {review['review_count']}")
    print(f"Review rate:  {review['review_rate']}%")

    print_distribution("Final Status Distribution", stats["final_status_distribution"])
    print_distribution("MDM Distribution", stats["mdm_distribution"])
    print_distribution("Recommended CPT Distribution", stats["recommended_cpt_distribution"])
    print_distribution("ICD Status Distribution", stats["icd_status_distribution"])
    print_distribution("Procedure Status Distribution", stats["procedure_status_distribution"])
    print_distribution("Modifier Status Distribution", stats["modifier_status_distribution"])
    print_distribution("CPT Code Distribution", stats["cpt_code_distribution"])
    print_distribution("ICD Code Distribution", stats["icd_code_distribution"])

    print()
    print("=" * 100)
    print("Analytics API test complete.")


if __name__ == "__main__":
    main()