import json
from pathlib import Path
from datetime import datetime


SCRIPT_NAME = "156_scoring_input_contract_auditor.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

SCRIPT_133 = SCRIPTS_DIR / "133_benchmark_candidate_scoring_engine.py"
INPUT_132 = BENCHMARK_DIR / "benchmark_cases_with_candidates_132.json"

OUTPUT_JSON = BENCHMARK_DIR / "scoring_input_contract_audit_156.json"
OUTPUT_REPORT = BENCHMARK_DIR / "156_scoring_input_contract_auditor_report.txt"


SEARCH_TERMS = [
    "candidate_found",
    "candidate",
    "candidates",
    "clinical_evidence",
    "clinical_context",
    "expected",
    "benchmark_case_id",
    "raw_record",
]


def load_json(path):
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def preview_value(value, limit=500):
    text = json.dumps(value, indent=2, ensure_ascii=False)
    if len(text) > limit:
        return text[:limit] + "..."
    return text


def find_relevant_source_lines(source_text):
    lines = source_text.splitlines()
    matches = []

    for index, line in enumerate(lines, start=1):
        lowered = line.lower()
        if any(term.lower() in lowered for term in SEARCH_TERMS):
            matches.append({
                "line": index,
                "text": line.rstrip(),
            })

    return matches


def summarize_record(record):
    if not isinstance(record, dict):
        return {
            "type": type(record).__name__,
            "keys": [],
            "preview": preview_value(record),
        }

    summary = {
        "type": "dict",
        "keys": sorted(record.keys()),
        "top_level_preview": {},
    }

    for key in sorted(record.keys()):
        value = record.get(key)
        if isinstance(value, dict):
            summary["top_level_preview"][key] = {
                "type": "dict",
                "keys": sorted(value.keys()),
            }
        elif isinstance(value, list):
            summary["top_level_preview"][key] = {
                "type": "list",
                "length": len(value),
            }
        else:
            summary["top_level_preview"][key] = value

    return summary


def build_report(result):
    lines = []

    lines.append("Scoring Input Contract Auditor 156")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Files Audited")
    lines.append("-" * 100)
    lines.append(f"Script 133: {SCRIPT_133}")
    lines.append(f"Script 132 output: {INPUT_132}")
    lines.append("")

    lines.append("Script 132 Output Summary")
    lines.append("-" * 100)
    lines.append(f"Record count: {result['input_132_record_count']}")
    lines.append(f"First record keys: {', '.join(result['first_record_summary']['keys'])}")
    lines.append("")

    lines.append("First Record Structure")
    lines.append("-" * 100)
    lines.append(preview_value(result["first_record_summary"], limit=3000))
    lines.append("")

    lines.append("Candidate-Related Lines Found in Script 133")
    lines.append("-" * 100)
    for item in result["script_133_relevant_lines"]:
        lines.append(f"{item['line']:>4}: {item['text']}")
    lines.append("")

    lines.append("Interpretation")
    lines.append("-" * 100)
    lines.append(
        "Script 133 scored 20 records but found 0 candidates, which means Script 132 now includes all cases "
        "but does not preserve the candidate structure Script 133 expects."
    )
    lines.append(
        "Use this report to identify the exact field names Script 133 uses to detect a candidate."
    )
    lines.append(
        "Next step should be a complete replacement of Script 132 that preserves Script 133's expected contract "
        "while still adapting all 20 benchmark cases."
    )
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main():
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    source_133 = read_text(SCRIPT_133)
    input_132 = load_json(INPUT_132)

    if isinstance(input_132, list):
        records = input_132
    elif isinstance(input_132, dict):
        records = []
        for value in input_132.values():
            if isinstance(value, list):
                records = value
                break
    else:
        records = []

    first_record = records[0] if records else None

    result = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED",
        "input_132_record_count": len(records),
        "first_record_summary": summarize_record(first_record),
        "script_133_relevant_lines": find_relevant_source_lines(source_133),
    }

    OUTPUT_JSON.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    OUTPUT_REPORT.write_text(build_report(result), encoding="utf-8")

    print("")
    print("Scoring Input Contract Auditor 156")
    print("=" * 80)
    print(f"Status: {result['status']}")
    print(f"Script 132 records inspected: {result['input_132_record_count']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
