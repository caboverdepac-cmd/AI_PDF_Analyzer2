import csv
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent

SCORECARD_DIR = PROJECT_ROOT / "provider_accuracy_scorecards"

OUTPUT_FILE = (
    PROJECT_ROOT
    / "provider_accuracy_trends.csv"
)


def latest_scorecard():
    files = list(
        SCORECARD_DIR.glob(
            "provider_accuracy_scorecard_*.txt"
        )
    )

    if not files:
        return None

    files.sort(
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )

    return files[0]


def parse_scorecard(path):
    values = {}

    with open(path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    for line in lines:

        if ":" not in line:
            continue

        key, value = line.split(":", 1)

        values[key.strip()] = value.strip()

    return values


def append_trend_row(data):
    file_exists = OUTPUT_FILE.exists()

    with open(
        OUTPUT_FILE,
        "a",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.writer(f)

        if not file_exists:
            writer.writerow([
                "timestamp",
                "total_reviewed",
                "correct_matches",
                "possible_underbills",
                "possible_overbills",
                "family_mismatches",
                "missing_provider_em",
                "accuracy_percent",
            ])

        writer.writerow([
            datetime.now().isoformat(),
            data.get("Total Reviewed", ""),
            data.get("Correct Matches", ""),
            data.get("Possible Underbills", ""),
            data.get("Possible Overbills", ""),
            data.get("Family Mismatches", ""),
            data.get("Missing Provider E/M", ""),
            data.get("Accuracy %", ""),
        ])


def main():
    scorecard = latest_scorecard()

    if not scorecard:
        print("No scorecard found.")
        return

    print(f"Using scorecard:\n{scorecard}")

    data = parse_scorecard(scorecard)

    append_trend_row(data)

    print()
    print("Trend record added:")
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()