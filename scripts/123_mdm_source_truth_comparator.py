from pathlib import Path
import json
import re
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "mdm_trace_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
TXT_OUT = OUTPUT_DIR / f"mdm_source_truth_comparator_{RUN_ID}.txt"

SEARCH_DIRS = [
    PROJECT_ROOT / "output",
    PROJECT_ROOT / "analytics",
]

MDM_LEVELS = ["STRAIGHTFORWARD", "MINIMAL", "LOW", "MODERATE", "HIGH"]


def read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def normalize(value):
    if value is None:
        return ""

    text = str(value).strip().upper()

    if "STRAIGHTFORWARD" in text:
        return "MINIMAL"
    if "MINIMAL" in text:
        return "MINIMAL"
    if "LOW" in text:
        return "LOW"
    if "MODERATE" in text:
        return "MODERATE"
    if "HIGH" in text:
        return "HIGH"

    return ""


def extract_json_fields(path):
    try:
        data = json.loads(read_text(path))
    except Exception:
        return []

    results = []

    def walk(obj, prefix=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                new_prefix = f"{prefix}.{key}" if prefix else str(key)
                walk(value, new_prefix)
        elif isinstance(obj, list):
            for index, value in enumerate(obj):
                walk(value, f"{prefix}[{index}]")
        else:
            lower = prefix.lower()
            if any(k in lower for k in ["mdm", "overall", "problem", "data", "risk", "justification"]):
                results.append((prefix, obj, normalize(obj)))

    walk(data)

    return results


def find_candidate_files():
    files = []

    for root in SEARCH_DIRS:
        if not root.exists():
            continue

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            lower = str(path).lower()

            if any(skip in lower for skip in [".venv", "__pycache__", "node_modules"]):
                continue

            if path.suffix.lower() not in [".json", ".txt"]:
                continue

            text = read_text(path)
            upper = text.upper()

            if "MDM" in upper or "MEDICAL DECISION" in upper:
                files.append(path)

    return sorted(files)


def extract_structured_mdm_from_text(text):
    compact = re.sub(r"\s+", " ", text).strip()

    patterns = [
        r"Problems\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Data\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Risk\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Overall\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Problems\s+(Straightforward|Minimal|Low|Moderate|High).*?Data\s+(Straightforward|Minimal|Low|Moderate|High).*?Risk\s+(Straightforward|Minimal|Low|Moderate|High).*?Overall\s+(Straightforward|Minimal|Low|Moderate|High)",
    ]

    for pattern in patterns:
        match = re.search(pattern, compact, flags=re.I | re.S)
        if match:
            return {
                "problems": normalize(match.group(1)),
                "data": normalize(match.group(2)),
                "risk": normalize(match.group(3)),
                "overall": normalize(match.group(4)),
            }

    return None


def loose_87_style_extract(text):
    upper = text.upper()

    if "HIGH" in upper:
        return "HIGH"
    if "MODERATE" in upper:
        return "MODERATE"
    if "LOW" in upper:
        return "LOW"
    if "STRAIGHTFORWARD" in upper:
        return "MINIMAL"

    return ""


def find_files_with_truth_conflict():
    findings = []

    for path in find_candidate_files():
        text = read_text(path)

        structured = extract_structured_mdm_from_text(text)
        loose = loose_87_style_extract(text)

        json_fields = []
        if path.suffix.lower() == ".json":
            json_fields = extract_json_fields(path)

        manifest_overalls = [
            (field_path, value, normalized)
            for field_path, value, normalized in json_fields
            if "mdm_overall" in field_path.lower()
        ]

        if structured or manifest_overalls:
            finding = {
                "file": str(path.relative_to(PROJECT_ROOT)),
                "loose_87_style": loose,
                "structured": structured,
                "manifest_overalls": manifest_overalls,
                "json_fields": json_fields,
            }

            conflict = False

            if structured and loose and structured["overall"] != loose:
                conflict = True

            for _, _, normalized in manifest_overalls:
                if structured and normalized and normalized != structured["overall"]:
                    conflict = True

            if conflict:
                findings.append(finding)

    return findings


def write_report(findings):
    lines = []

    lines.append("MDM Source Truth Comparator")
    lines.append("=" * 100)
    lines.append(f"Project Root: {PROJECT_ROOT}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("Compare loose MDM extraction against structured Problems/Data/Risk/Overall extraction.")
    lines.append("This helps confirm whether manifest mdm_overall is being inflated by broad text scanning.")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Conflicting files found: {len(findings)}")
    lines.append("")

    for finding in findings:
        lines.append("")
        lines.append("=" * 100)
        lines.append(f"File: {finding['file']}")
        lines.append(f"Loose 87-style extraction: {finding['loose_87_style']}")

        structured = finding["structured"]
        if structured:
            lines.append(
                "Structured MDM: "
                f"Problems={structured['problems']} | "
                f"Data={structured['data']} | "
                f"Risk={structured['risk']} | "
                f"Overall={structured['overall']}"
            )
        else:
            lines.append("Structured MDM: Not found")

        if finding["manifest_overalls"]:
            lines.append("Manifest mdm_overall fields:")
            for field_path, value, normalized in finding["manifest_overalls"]:
                lines.append(f"  {field_path} = {value} -> {normalized}")

        important_fields = [
            row for row in finding["json_fields"]
            if row[2] in MDM_LEVELS
        ]

        if important_fields:
            lines.append("Other MDM-like JSON fields:")
            for field_path, value, normalized in important_fields[:30]:
                lines.append(f"  {field_path} = {value} -> {normalized}")

    lines.append("")
    lines.append("Output")
    lines.append("-" * 100)
    lines.append(str(TXT_OUT))

    TXT_OUT.write_text("\n".join(lines), encoding="utf-8")


def main():
    print("")
    print("MDM Source Truth Comparator")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print("")

    findings = find_files_with_truth_conflict()
    write_report(findings)

    print("Summary")
    print("-" * 100)
    print(f"Conflicting files found: {len(findings)}")
    print("")
    print("Output")
    print("-" * 100)
    print(TXT_OUT)
    print("")


if __name__ == "__main__":
    main()