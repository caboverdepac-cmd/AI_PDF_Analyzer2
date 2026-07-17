import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = PROJECT_ROOT / "core"
INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"

sys.path.insert(0, str(CORE_DIR))

from audit_api import run_unified_audit


def main():
    print()
    print("Audit API Test Runner")
    print("=" * 100)

    if not INPUT_NOTE.exists():
        print("ERROR: Input note not found:")
        print(INPUT_NOTE)
        return

    note_text = INPUT_NOTE.read_text(encoding="utf-8", errors="ignore")

    result = run_unified_audit(note_text)

    print()
    print("Final Status")
    print("-" * 100)
    print(result.get("status", ""))

    print()
    print("Summary")
    print("-" * 100)

    summary = result.get("summary", {})
    for key, value in summary.items():
        print(f"{key}: {value}")

    print()
    print("Engine Status")
    print("-" * 100)

    engines = result.get("engines", {})
    for key, value in engines.items():
        print(f"{key}: {value.get('status')}")

    print()
    print("=" * 100)
    print("Audit API test complete.")


if __name__ == "__main__":
    main()