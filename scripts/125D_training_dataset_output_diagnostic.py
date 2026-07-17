from pathlib import Path
from datetime import datetime
import json

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

EXPECTED_FILES = [
    TRAINING_DIR / "rebuilt_training_examples.json",
    TRAINING_DIR / "rebuilt_training_examples.txt",
    TRAINING_DIR / "125C_125B_evidence_evaluation_report.txt",
]

LIKELY_INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_exfrom pathlib import Path
from datetime import datetime
import json

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

EXPECTED_FILES = [
    TRAINING_DIR / "rebuilt_training_examples.json",
    TRAINING_DIR / "rebuilt_training_examples.txt",
    TRAINING_DIR / "125C_125B_evidence_evaluation_report.txt",
]

LIKELY_INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_examples.json",
    TRAINING_DIR / "review_decisions.json",
    TRAINING_DIR / "review_required_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.txt",
]

OUTPUT_REPORT = TRAINING_DIR / "125D_training_dataset_output_diagnostic_report.txt"


def file_info(path: Path) -> str:
    if not path.exists():
        return f"MISSING: {path}"

    stat = path.stat()
    size = stat.st_size
    modified = datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")

    return f"FOUND: {path}\n  Size: {size} bytes\n  Modified: {modified}"


def preview_text_file(path: Path, max_lines: int = 25) -> list[str]:
    lines = []
    if not path.exists() or not path.is_file():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for index, line in enumerate(f):
                if index >= max_lines:
                    break
                lines.append(line.rstrip("\n"))
    except Exception as exc:
        lines.append(f"[ERROR READING FILE: {exc}]")

    return lines


def inspect_json_file(path: Path) -> list[str]:
    lines = []
    if not path.exists():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)

        lines.append(f"JSON type: {type(data).__name__}")

        if isinstance(data, list):
            lines.append(f"List length: {len(data)}")
            if data:
                lines.append(f"First item type: {type(data[0]).__name__}")
                if isinstance(data[0], dict):
                    lines.append(f"First item keys: {', '.join(sorted(data[0].keys()))}")
        elif isinstance(data, dict):
            lines.append(f"Top-level keys: {', '.join(sorted(data.keys()))}")

    except Exception as exc:
        lines.append(f"[ERROR PARSING JSON: {exc}]")

    return lines


def find_related_files() -> list[Path]:
    if not TRAINING_DIR.exists():
        return []

    related = []
    keywords = [
        "rebuilt",
        "125B",
        "125C",
        "125D",
        "evidence",
        "training",
        "sanitized",
    ]

    for path in TRAINING_DIR.rglob("*"):
        if path.is_file():
            name_lower = path.name.lower()
            if any(keyword.lower() in name_lower for keyword in keywords):
                related.append(path)

    return sorted(related)


def find_related_scripts() -> list[Path]:
    if not SCRIPTS_DIR.exists():
        return []

    related = []
    keywords = [
        "125",
        "training",
        "sanitize",
        "rebuild",
        "evidence",
    ]

    for path in SCRIPTS_DIR.glob("*.py"):
        name_lower = path.name.lower()
        if any(keyword.lower() in name_lower for keyword in keywords):
            related.append(path)

    return sorted(related)


def main() -> None:
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)

    report = []

    report.append("125D Training Dataset Output Diagnostic")
    report.append("=" * 100)
    report.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    report.append(f"Project Root: {PROJECT_ROOT}")
    report.append(f"Training Dir: {TRAINING_DIR}")
    report.append("")

    report.append("Expected 125B / 125C Output Files")
    report.append("-" * 100)
    for path in EXPECTED_FILES:
        report.append(file_info(path))
        report.append("")
    report.append("")

    report.append("Likely Required Input Files")
    report.append("-" * 100)
    for path in LIKELY_INPUT_FILES:
        report.append(file_info(path))
        if path.suffix.lower() == ".json" and path.exists():
            for line in inspect_json_file(path):
                report.append(f"  {line}")
        report.append("")
    report.append("")

    report.append("Related Files Found In analytics\\training_dataset")
    report.append("-" * 100)
    related_files = find_related_files()
    if not related_files:
        report.append("No related files found.")
    else:
        for path in related_files:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Related Scripts Found In scripts")
    report.append("-" * 100)
    related_scripts = find_related_scripts()
    if not related_scripts:
        report.append("No related scripts found.")
    else:
        for path in related_scripts:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Preview Of Text-Like Training Files")
    report.append("-" * 100)
    for path in related_files:
        if path.suffix.lower() in [".txt", ".md", ".log"]:
            report.append(f"Preview: {path}")
            preview = preview_text_file(path, max_lines=20)
            if not preview:
                report.append("  [No preview available]")
            else:
                for line in preview:
                    report.append(f"  {line}")
            report.append("")

    report.append("Diagnostic Interpretation")
    report.append("-" * 100)

    rebuilt_json = TRAINING_DIR / "rebuilt_training_examples.json"
    rebuilt_txt = TRAINING_DIR / "rebuilt_training_examples.txt"

    if not rebuilt_json.exists() and not rebuilt_txt.exists():
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: Expected 125B rebuilt output files do not exist.")
        report.append("Meaning: Script 125C could not validly evaluate 125B rebuilt evidence outputs.")
        report.append("Next step: Inspect whether the 125B script exists and rerun or repair it before Script 126.")
    elif rebuilt_json.exists() and rebuilt_json.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.json exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    elif rebuilt_txt.exists() and rebuilt_txt.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.txt exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    else:
        report.append("RESULT: REVIEW POSSIBLE")
        report.append("Reason: At least one rebuilt output file exists.")
        report.append("Next step: Re-run 125C and inspect the evaluation report.")

    OUTPUT_REPORT.write_text("\n".join(report), encoding="utf-8")

    print("")
    print("125D Training Dataset Output Diagnostic Complete")
    print("=" * 100)
    print(f"Saved report:")
    print(f"  {OUTPUT_REPORT}")from pathlib import Path
from datetime import datetime
import json

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

EXPECTED_FILES = [
    TRAINING_DIR / "rebuilt_training_examples.json",
    TRAINING_DIR / "rebuilt_training_examples.txt",
    TRAINING_DIR / "125C_125B_evidence_evaluation_report.txt",
]

LIKELY_INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_examples.json",
    TRAINING_DIR / "review_decisions.json",
    TRAINING_DIR / "review_required_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.txt",
]

OUTPUT_REPORT = TRAINING_DIR / "125D_training_dataset_output_diagnostic_report.txt"


def file_info(path: Path) -> str:
    if not path.exists():
        return f"MISSING: {path}"

    stat = path.stat()
    size = stat.st_size
    modified = datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")

    return f"FOUND: {path}\n  Size: {size} bytes\n  Modified: {modified}"


def preview_text_file(path: Path, max_lines: int = 25) -> list[str]:
    lines = []
    if not path.exists() or not path.is_file():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for index, line in enumerate(f):
                if index >= max_lines:
                    break
                lines.append(line.rstrip("\n"))
    except Exception as exc:
        lines.append(f"[ERROR READING FILE: {exc}]")

    return lines


def inspect_json_file(path: Path) -> list[str]:
    lines = []
    if not path.exists():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)

        lines.append(f"JSON type: {type(data).__name__}")

        if isinstance(data, list):
            lines.append(f"List length: {len(data)}")
            if data:
                lines.append(f"First item type: {type(data[0]).__name__}")
                if isinstance(data[0], dict):
                    lines.append(f"First item keys: {', '.join(sorted(data[0].keys()))}")
        elif isinstance(data, dict):
            lines.append(f"Top-level keys: {', '.join(sorted(data.keys()))}")

    except Exception as exc:
        lines.append(f"[ERROR PARSING JSON: {exc}]")

    return lines


def find_related_files() -> list[Path]:
    if not TRAINING_DIR.exists():
        return []

    related = []
    keywords = [
        "rebuilt",
        "125B",
        "125C",
        "125D",
        "evidence",
        "training",
        "sanitized",
    ]

    for path in TRAINING_DIR.rglob("*"):
        if path.is_file():
            name_lower = path.name.lower()
            if any(keyword.lower() in name_lower for keyword in keywords):
                related.append(path)

    return sorted(related)


def find_related_scripts() -> list[Path]:
    if not SCRIPTS_DIR.exists():
        return []

    related = []
    keywords = [
        "125",
        "training",
        "sanitize",
        "rebuild",
        "evidence",
    ]

    for path in SCRIPTS_DIR.glob("*.py"):
        name_lower = path.name.lower()
        if any(keyword.lower() in name_lower for keyword in keywords):
            related.append(path)

    return sorted(related)


def main() -> None:
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)

    report = []

    report.append("125D Training Dataset Output Diagnostic")
    report.append("=" * 100)
    report.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    report.append(f"Project Root: {PROJECT_ROOT}")
    report.append(f"Training Dir: {TRAINING_DIR}")
    report.append("")

    report.append("Expected 125B / 125C Output Files")
    report.append("-" * 100)
    for path in EXPECTED_FILES:
        report.append(file_info(path))
        report.append("")
    report.append("")

    report.append("Likely Required Input Files")
    report.append("-" * 100)
    for path in LIKELY_INPUT_FILES:
        report.append(file_info(path))
        if path.suffix.lower() == ".json" and path.exists():
            for line in inspect_json_file(path):
                report.append(f"  {line}")
        report.append("")
    report.append("")

    report.append("Related Files Found In analytics\\training_dataset")
    report.append("-" * 100)
    related_files = find_related_files()
    if not related_files:
        report.append("No related files found.")
    else:
        for path in related_files:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Related Scripts Found In scripts")
    report.append("-" * 100)
    related_scripts = find_related_scripts()
    if not related_scripts:
        report.append("No related scripts found.")
    else:
        for path in related_scripts:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Preview Of Text-Like Training Files")
    report.append("-" * 100)
    for path in related_files:
        if path.suffix.lower() in [".txt", ".md", ".log"]:
            report.append(f"Preview: {path}")
            preview = preview_text_file(path, max_lines=20)
            if not preview:
                report.append("  [No preview available]")
            else:
                for line in preview:
                    report.append(f"  {line}")
            report.append("")

    report.append("Diagnostic Interpretation")
    report.append("-" * 100)

    rebuilt_json = TRAINING_DIR / "rebuilt_training_examples.json"
    rebuilt_txt = TRAINING_DIR / "rebuilt_training_examples.txt"

    if not rebuilt_json.exists() and not rebuilt_txt.exists():
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: Expected 125B rebuilt output files do not exist.")
        report.append("Meaning: Script 125C could not validly evaluate 125B rebuilt evidence outputs.")
        report.append("Next step: Inspect whether the 125B script exists and rerun or repair it before Script 126.")
    elif rebuilt_json.exists() and rebuilt_json.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.json exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    elif rebuilt_txt.exists() and rebuilt_txt.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.txt exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    else:
        report.append("RESULT: REVIEW POSSIBLE")
        report.append("Reason: At least one rebuilt output file exists.")
        report.append("Next step: Re-run 125C and inspect the evaluation report.")

    OUTPUT_REPORT.write_text("\n".join(report), encoding="utf-8")

    print("")
    print("125D Training Dataset Output Diagnostic Complete")
    print("=" * 100)
    print(f"Saved report:")
    print(f"  {OUTPUT_REPORT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()

    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
amples.json",
    TRAINING_DIR / "review_decisions.json",
    TRAINING_DIR / "review_required_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.txt",
]

OUTPUT_REPORT = TRAINING_DIR / "125D_training_dataset_output_diagnostic_report.txt"


def file_info(path: Path) -> str:
    if not path.exists():
        return f"MISSING: {path}"

    stat = path.stat()
    size = stat.st_size
    modified = datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")

    return f"FOUND: {path}\n  Size: {size} bytes\n  Modified: {modified}"


def preview_text_file(path: Path, max_lines: int = 25) -> list[str]:
    lines = []
    if not path.exists() or not path.is_file():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for index, line in enumerate(f):
                if index >= max_lines:
                    break
                lines.append(line.rstrip("\n"))
    except Exception as exc:
        lines.append(f"[ERROR READING FILE: {exc}]")

    return lines


def inspect_json_file(path: Path) -> list[str]:
    lines = []
    if not path.exists():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)

        lines.append(f"JSON type: {type(data).__name__}")

        if isinstance(data, list):
            lines.append(f"List length: {len(data)}")
            if data:
                lines.append(f"First item type: {type(data[0]).__name__}")
                if isinstance(data[0], dict):
                    lines.append(f"First item keys: {', '.join(sorted(data[0].keys()))}")
        elif isinstance(data, dict):
            lines.append(f"Top-level keys: {', '.join(sorted(data.keys()))}")

    except Exception as exc:
        lines.append(f"[ERROR PARSING JSON: {exc}]")

    return lines


def find_related_files() -> list[Path]:
    if not TRAINING_DIR.exists():
        return []

    related = []
    keywords = [
        "rebuilt",
        "125B",
        "125C",
        "125D",
        "evidence",
        "training",
        "sanitized",
    ]

    for path in TRAINING_DIR.rglob("*"):
        if path.is_file():
            name_lower = path.name.lower()
            if any(keyword.lower() in name_lower for keyword in keywords):
                related.append(path)

    return sorted(related)


def find_related_scripts() -> list[Path]:
    if not SCRIPTS_DIR.exists():
        return []

    related = []
    keywords = [
        "125",
        "training",
        "sanitize",
        "rebuild",
        "evidence",
    ]

    for path in SCRIPTS_DIR.glob("*.py"):
        name_lower = path.name.lower()
        if any(keyword.lower() in name_lower for keyword in keywords):
            related.append(path)

    return sorted(related)


def main() -> None:
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)

    report = []

    report.append("125D Training Dataset Output Diagnostic")
    report.append("=" * 100)
    report.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    report.append(f"Project Root: {PROJECT_ROOT}")
    report.append(f"Training Dir: {TRAINING_DIR}")
    report.append("")

    report.append("Expected 125B / 125C Output Files")
    report.append("-" * 100)
    for path in EXPECTED_FILES:
        report.append(file_info(path))
        report.append("")
    report.append("")

    report.append("Likely Required Input Files")
    report.append("-" * 100)
    for path in LIKELY_INPUT_FILES:
        report.append(file_info(path))
        if path.suffix.lower() == ".json" and path.exists():
            for line in inspect_json_file(path):
                report.append(f"  {line}")
        report.append("")
    report.append("")

    report.append("Related Files Found In analytics\\training_dataset")
    report.append("-" * 100)
    related_files = find_related_files()
    if not related_files:
        report.append("No related files found.")
    else:
        for path in related_files:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Related Scripts Found In scripts")
    report.append("-" * 100)
    related_scripts = find_related_scripts()
    if not related_scripts:
        report.append("No related scripts found.")
    else:
        for path in related_scripts:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Preview Of Text-Like Training Files")
    report.append("-" * 100)
    for path in related_files:
        if path.suffix.lower() in [".txt", ".md", ".log"]:
            report.append(f"Preview: {path}")
            preview = preview_text_file(path, max_lines=20)
            if not preview:
                report.append("  [No preview available]")
            else:
                for line in preview:
                    report.append(f"  {line}")
            report.append("")

    report.append("Diagnostic Interpretation")
    report.append("-" * 100)

    rebuilt_json = TRAINING_DIR / "rebuilt_training_examples.json"
    rebuilt_txt = TRAINING_DIR / "rebuilt_training_examples.txt"

    if not rebuilt_json.exists() and not rebuilt_txt.exists():
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: Expected 125B rebuilt output files do not exist.")
        report.append("Meaning: Script 125C could not validly evaluate 125B rebuilt evidence outputs.")
        report.append("Next step: Inspect whether the 125B script exists and rerun or repair it before Script 126.")
    elif rebuilt_json.exists() and rebuilt_json.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.json exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    elif rebuilt_txt.exists() and rebuilt_txt.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.txt exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    else:
        report.append("RESULT: REVIEW POSSIBLE")
        report.append("Reason: At least one rebuilt output file exists.")
        report.append("Next step: Re-run 125C and inspect the evaluation report.")

    OUTPUT_REPORT.write_text("\n".join(report), encoding="utf-8")

    print("")
    print("125D Training Dataset Output Diagnostic Complete")
    print("=" * 100)
    print(f"Saved report:")from pathlib import Path
from datetime import datetime
import json

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

EXPECTED_FILES = [
    TRAINING_DIR / "rebuilt_training_examples.json",
    TRAINING_DIR / "rebuilt_training_examples.txt",
    TRAINING_DIR / "125C_125B_evidence_evaluation_report.txt",
]

LIKELY_INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_examples.json",
    TRAINING_DIR / "review_decisions.json",
    TRAINING_DIR / "review_required_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.json",
    TRAINING_DIR / "sanitized_training_examples.txt",
]

OUTPUT_REPORT = TRAINING_DIR / "125D_training_dataset_output_diagnostic_report.txt"


def file_info(path: Path) -> str:
    if not path.exists():
        return f"MISSING: {path}"

    stat = path.stat()
    size = stat.st_size
    modified = datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds")

    return f"FOUND: {path}\n  Size: {size} bytes\n  Modified: {modified}"


def preview_text_file(path: Path, max_lines: int = 25) -> list[str]:
    lines = []
    if not path.exists() or not path.is_file():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for index, line in enumerate(f):
                if index >= max_lines:
                    break
                lines.append(line.rstrip("\n"))
    except Exception as exc:
        lines.append(f"[ERROR READING FILE: {exc}]")

    return lines


def inspect_json_file(path: Path) -> list[str]:
    lines = []
    if not path.exists():
        return lines

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)

        lines.append(f"JSON type: {type(data).__name__}")

        if isinstance(data, list):
            lines.append(f"List length: {len(data)}")
            if data:
                lines.append(f"First item type: {type(data[0]).__name__}")
                if isinstance(data[0], dict):
                    lines.append(f"First item keys: {', '.join(sorted(data[0].keys()))}")
        elif isinstance(data, dict):
            lines.append(f"Top-level keys: {', '.join(sorted(data.keys()))}")

    except Exception as exc:
        lines.append(f"[ERROR PARSING JSON: {exc}]")

    return lines


def find_related_files() -> list[Path]:
    if not TRAINING_DIR.exists():
        return []

    related = []
    keywords = [
        "rebuilt",
        "125B",
        "125C",
        "125D",
        "evidence",
        "training",
        "sanitized",
    ]

    for path in TRAINING_DIR.rglob("*"):
        if path.is_file():
            name_lower = path.name.lower()
            if any(keyword.lower() in name_lower for keyword in keywords):
                related.append(path)

    return sorted(related)


def find_related_scripts() -> list[Path]:
    if not SCRIPTS_DIR.exists():
        return []

    related = []
    keywords = [
        "125",
        "training",
        "sanitize",
        "rebuild",
        "evidence",
    ]

    for path in SCRIPTS_DIR.glob("*.py"):
        name_lower = path.name.lower()
        if any(keyword.lower() in name_lower for keyword in keywords):
            related.append(path)

    return sorted(related)


def main() -> None:
    TRAINING_DIR.mkdir(parents=True, exist_ok=True)

    report = []

    report.append("125D Training Dataset Output Diagnostic")
    report.append("=" * 100)
    report.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    report.append(f"Project Root: {PROJECT_ROOT}")
    report.append(f"Training Dir: {TRAINING_DIR}")
    report.append("")

    report.append("Expected 125B / 125C Output Files")
    report.append("-" * 100)
    for path in EXPECTED_FILES:
        report.append(file_info(path))
        report.append("")
    report.append("")

    report.append("Likely Required Input Files")
    report.append("-" * 100)
    for path in LIKELY_INPUT_FILES:
        report.append(file_info(path))
        if path.suffix.lower() == ".json" and path.exists():
            for line in inspect_json_file(path):
                report.append(f"  {line}")
        report.append("")
    report.append("")

    report.append("Related Files Found In analytics\\training_dataset")
    report.append("-" * 100)
    related_files = find_related_files()
    if not related_files:
        report.append("No related files found.")
    else:
        for path in related_files:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Related Scripts Found In scripts")
    report.append("-" * 100)
    related_scripts = find_related_scripts()
    if not related_scripts:
        report.append("No related scripts found.")
    else:
        for path in related_scripts:
            report.append(file_info(path))
            report.append("")
    report.append("")

    report.append("Preview Of Text-Like Training Files")
    report.append("-" * 100)
    for path in related_files:
        if path.suffix.lower() in [".txt", ".md", ".log"]:
            report.append(f"Preview: {path}")
            preview = preview_text_file(path, max_lines=20)
            if not preview:
                report.append("  [No preview available]")
            else:
                for line in preview:
                    report.append(f"  {line}")
            report.append("")

    report.append("Diagnostic Interpretation")
    report.append("-" * 100)

    rebuilt_json = TRAINING_DIR / "rebuilt_training_examples.json"
    rebuilt_txt = TRAINING_DIR / "rebuilt_training_examples.txt"

    if not rebuilt_json.exists() and not rebuilt_txt.exists():
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: Expected 125B rebuilt output files do not exist.")
        report.append("Meaning: Script 125C could not validly evaluate 125B rebuilt evidence outputs.")
        report.append("Next step: Inspect whether the 125B script exists and rerun or repair it before Script 126.")
    elif rebuilt_json.exists() and rebuilt_json.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.json exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    elif rebuilt_txt.exists() and rebuilt_txt.stat().st_size == 0:
        report.append("RESULT: FAIL / HOLD")
        report.append("Reason: rebuilt_training_examples.txt exists but is empty.")
        report.append("Next step: Repair 125B evidence reconstruction.")
    else:
        report.append("RESULT: REVIEW POSSIBLE")
        report.append("Reason: At least one rebuilt output file exists.")
        report.append("Next step: Re-run 125C and inspect the evaluation report.")

    OUTPUT_REPORT.write_text("\n".join(report), encoding="utf-8")

    print("")
    print("125D Training Dataset Output Diagnostic Complete")
    print("=" * 100)
    print(f"Saved report:")
    print(f"  {OUTPUT_REPORT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()

    print(f"  {OUTPUT_REPORT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
