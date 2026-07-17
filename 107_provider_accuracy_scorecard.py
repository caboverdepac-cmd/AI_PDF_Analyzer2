import csv
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent

VALIDATION_DIR = PROJECT_ROOT / "provider_accuracy_validation"
OUTPUT_DIR = PROJECT_ROOT / "provider_accuracy_scorecards"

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


def calculate_scorecard(rows):
    scorecard = {
        "total_reviewed": 0,
        "correct": 0,
        "possible_underbill": 0,
        "possible_overbill": 0,
        "family_mismatch": 0,
        "missing_provider_em": 0,
        "unknown": 0,
    }

    for row in rows:
        scorecard["total_reviewed"] += 1

        category = (
            row.get("accuracy_category", "")
            .strip()
            .upper()
        )

        if category == "MATCH":
            scorecard["correct"] += 1

        elif category == "POSSIBLE_UNDERBILL":
            scorecard["possible_underbill"] += 1

        elif category == "POSSIBLE_OVERBILL":
            scorecard["possible_overbill"] += 1

        elif category == "FAMILY_MISMATCH":
            scorecard["family_mismatch"] += 1

        elif category == "MISSING_PROVIDER_EM":
            scorecard["missing_provider_em"] += 1

        else:
            scorecard["unknown"] += 1

    return scorecard


def calculate_accuracy(scorecard):
    reviewed = scorecard["total_reviewed"]

    if reviewed == 0:
        return 0.0

    return round(
        (scorecard["correct"] / reviewed) * 100,
        2
    )


def write_scorecard(scorecard, source_csv):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_file = (
        OUTPUT_DIR /
        f"provider_accuracy_scorecard_{timestamp}.txt"
    )

    accuracy = calculate_accuracy(scorecard)

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("PROVIDER ACCURACY SCORECARD\n")
        f.write("=" * 50 + "\n\n")

        f.write(f"Source CSV:\n{source_csv}\n\n")

        f.write(f"Total Reviewed: {scorecard['total_reviewed']}\n")
        f.write(f"Correct Matches: {scorecard['correct']}\n")
        f.write(
            f"Possible Underbills: "
            f"{scorecard['possible_underbill']}\n"
        )
        f.write(
            f"Possible Overbills: "
            f"{scorecard['possible_overbill']}\n"
        )
        f.write(
            f"Family Mismatches: "
            f"{scorecard['family_mismatch']}\n"
        )
        f.write(
            f"Missing Provider E/M: "
            f"{scorecard['missing_provider_em']}\n"
        )
        f.write(
            f"Unknown Categories: "
            f"{scorecard['unknown']}\n"
        )

        f.write("\n")
        f.write(f"Accuracy %: {accuracy}\n")

    return output_file, accuracy


def main():
    csv_path = find_latest_validation_csv()

    if not csv_path:
        print("No provider validation CSV found.")
        return

    print(f"Using validation file:\n{csv_path}")

    rows = load_rows(csv_path)

    scorecard = calculate_scorecard(rows)

    output_file, accuracy = write_scorecard(
        scorecard,
        csv_path,
    )

    print()
    print("Provider Accuracy Scorecard")
    print("-" * 40)

    print(
        f"Total Reviewed: "
        f"{scorecard['total_reviewed']}"
    )

    print(
        f"Correct Matches: "
        f"{scorecard['correct']}"
    )

    print(
        f"Possible Underbills: "
        f"{scorecard['possible_underbill']}"
    )

    print(
        f"Possible Overbills: "
        f"{scorecard['possible_overbill']}"
    )

    print(
        f"Family Mismatches: "
        f"{scorecard['family_mismatch']}"
    )

    print(
        f"Missing Provider E/M: "
        f"{scorecard['missing_provider_em']}"
    )

    print(
        f"Unknown Categories: "
        f"{scorecard['unknown']}"
    )

    print()
    print(f"Accuracy %: {accuracy}")

    print()
    print("Scorecard written to:")
    print(output_file)


if __name__ == "__main__":
    main()