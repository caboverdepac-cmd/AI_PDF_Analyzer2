import csv
from pathlib import Path

csv_path = Path(__file__).resolve().parent / "analytics" / "rc2_production_evaluation" / "human_review_packets_177.csv"
backup_path = csv_path.with_suffix(".before_test_reviews_backup.csv")

backup_path.write_text(csv_path.read_text(encoding="utf-8-sig"), encoding="utf-8-sig")

rows = []
with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
    reader = csv.DictReader(f)
    fieldnames = reader.fieldnames
    rows = list(reader)

for row in rows[:3]:
    row["review_status"] = "COMPLETED"
    row["overall_correctness"] = "CORRECT"
    row["category_specific_correctness"] = "YES"
    row["evidence_support"] = "YES"
    row["clinical_safety"] = "NO_SAFETY_ISSUE"
    row["reviewer_name_or_initials"] = "MC"
    row["review_date"] = "2026-06-07"

with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print("Marked first 3 rows as COMPLETED.")
print(f"Backup created: {backup_path}")
