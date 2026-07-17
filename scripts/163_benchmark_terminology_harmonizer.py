from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


SCRIPT_NAME = "163_benchmark_terminology_harmonizer.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_INVENTORY_JSON = BENCHMARK_DIR / "benchmark_reporting_inventory_162.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_terminology_harmonization_163.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_terminology_harmonization_163.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "163_benchmark_terminology_harmonizer_report.txt"


TERMINOLOGY_MAP = [
    {
        "legacy_label": "Candidates Found",
        "source_script": "132_benchmark_candidate_output_adapter.py",
        "harmonized_label": "Explicit Adapter-Discovered Candidates",
        "meaning": (
            "Benchmark cases where Script 132 identified an explicit candidate through "
            "the adapter-discovery path."
        ),
        "rc1_instruction": (
            "Do not interpret this as the total number of scoring-ready benchmark cases."
        ),
    },
    {
        "legacy_label": "Candidates Missing",
        "source_script": "132_benchmark_candidate_output_adapter.py",
        "harmonized_label": "Cases Without Explicit Adapter-Discovered Candidates",
        "meaning": (
            "Benchmark cases where Script 132 did not identify an explicit adapter-discovered "
            "candidate, even though the case may still contain a canonical scoring-ready payload."
        ),
        "rc1_instruction": (
            "Do not interpret this as a scoring failure or benchmark failure."
        ),
    },
    {
        "legacy_label": "Candidates Found",
        "source_script": "133_benchmark_candidate_scoring_engine.py",
        "harmonized_label": "Scoring-Ready Benchmark Candidates",
        "meaning": (
            "Benchmark cases where Script 133 found the scoring-ready candidate payload needed "
            "to run benchmark scoring."
        ),
        "rc1_instruction": (
            "This is the count relevant to benchmark scoring completeness."
        ),
    },
    {
        "legacy_label": "Benchmark Cases Scored",
        "source_script": "133_benchmark_candidate_scoring_engine.py",
        "harmonized_label": "Benchmark Cases Successfully Scored",
        "meaning": (
            "Benchmark cases that completed scoring through Script 133."
        ),
        "rc1_instruction": (
            "This count should align with the active benchmark corpus expected for RC1."
        ),
    },
    {
        "legacy_label": "Production Validation PASSED",
        "source_script": "137_production_validation_harness.py",
        "harmonized_label": "Production Validation Passed",
        "meaning": (
            "The production validation harness completed successfully using the expected "
            "benchmark inputs and scoring outputs."
        ),
        "rc1_instruction": (
            "Use this as a release gate indicator, not as a replacement for candidate terminology."
        ),
    },
    {
        "legacy_label": "Post-Merge Regression PASSED",
        "source_script": "152_post_merge_regression_rerun_harness.py",
        "harmonized_label": "Post-Merge Regression Passed",
        "meaning": (
            "The post-merge benchmark pipeline rerun completed successfully."
        ),
        "rc1_instruction": (
            "Use this as a stability confirmation after benchmark expansion."
        ),
    },
]


def load_json(path: Path) -> Any:
    if not path.exists():
        return None

    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception as exc:
        return {
            "json_load_error": str(exc),
            "path": str(path),
        }


def build_harmonization() -> Dict[str, Any]:
    inventory = load_json(INPUT_INVENTORY_JSON)

    input_exists = INPUT_INVENTORY_JSON.exists()
    input_status = None
    script_132_summary: Dict[str, Any] = {}
    script_133_summary: Dict[str, Any] = {}
    validation_summary: Dict[str, Any] = {}

    if isinstance(inventory, dict):
        input_status = inventory.get("status")
        script_132_summary = inventory.get("script_132", {})
        script_133_summary = inventory.get("script_133", {})
        validation_summary = inventory.get("validation_reports", {})

    warnings: List[str] = []
    if not input_exists:
        warnings.append(
            "Script 162 inventory JSON was not found. Terminology map was still generated from static RC1 definitions."
        )

    harmonization = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "script": SCRIPT_NAME,
        "status": "PASSED_WITH_WARNINGS" if warnings else "PASSED",
        "mode": "READ_ONLY_TERMINOLOGY_HARMONIZATION",
        "safety": {
            "existing_scripts_modified": False,
            "benchmark_logic_modified": False,
            "scoring_logic_modified": False,
            "schema_modified": False,
            "production_files_modified": False,
        },
        "input_inventory": {
            "path": str(INPUT_INVENTORY_JSON),
            "exists": input_exists,
            "status": input_status,
        },
        "terminology_map": TERMINOLOGY_MAP,
        "script_162_observed_counts": {
            "script_132": {
                "terminology": script_132_summary.get("terminology"),
                "json_record_count": script_132_summary.get("json_record_count"),
                "report_candidates_found": script_132_summary.get("report_candidates_found"),
                "report_candidates_missing": script_132_summary.get("report_candidates_missing"),
                "candidate_detection": script_132_summary.get("candidate_detection"),
            },
            "script_133": {
                "terminology": script_133_summary.get("terminology"),
                "json_record_count": script_133_summary.get("json_record_count"),
                "report_benchmark_cases_scored": script_133_summary.get("report_benchmark_cases_scored"),
                "report_candidates_found": script_133_summary.get("report_candidates_found"),
                "candidate_detection": script_133_summary.get("candidate_detection"),
            },
            "validation_reports": validation_summary,
        },
        "rc1_guidance": {
            "primary_finding": (
                "Candidate-related labels should distinguish explicit adapter-discovered candidates "
                "from scoring-ready benchmark candidates."
            ),
            "do_not_change": [
                "Do not modify Script 132 output schema.",
                "Do not modify Script 133 scoring logic.",
                "Do not modify benchmark case JSON schema.",
                "Do not reinterpret Script 132 missing explicit candidates as benchmark failures.",
            ],
            "recommended_reporting_language": [
                "Use 'Explicit Adapter-Discovered Candidates' for Script 132 candidate-found counts.",
                "Use 'Cases Without Explicit Adapter-Discovered Candidates' for Script 132 candidate-missing counts.",
                "Use 'Scoring-Ready Benchmark Candidates' for Script 133 candidate-found counts.",
                "Use 'Benchmark Cases Successfully Scored' for Script 133 scored-case counts.",
            ],
        },
        "warnings": warnings,
    }

    return harmonization


def write_jsonl(path: Path, harmonization: Dict[str, Any]) -> None:
    records = [
        {
            "record_type": "terminology_map",
            "data": harmonization["terminology_map"],
        },
        {
            "record_type": "observed_counts",
            "data": harmonization["script_162_observed_counts"],
        },
        {
            "record_type": "rc1_guidance",
            "data": harmonization["rc1_guidance"],
        },
    ]

    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(harmonization: Dict[str, Any]) -> str:
    lines: List[str] = []

    lines.append("Benchmark Terminology Harmonizer 163")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {harmonization['generated']}")
    lines.append(f"Script:    {harmonization['script']}")
    lines.append(f"Status:    {harmonization['status']}")
    lines.append(f"Mode:      {harmonization['mode']}")
    lines.append("")

    lines.append("Safety")
    lines.append("-" * 100)
    for key, value in harmonization["safety"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")
    lines.append("")

    lines.append("Input Inventory")
    lines.append("-" * 100)
    input_inventory = harmonization["input_inventory"]
    lines.append(f"Path:   {input_inventory['path']}")
    lines.append(f"Exists: {input_inventory['exists']}")
    lines.append(f"Status: {input_inventory['status']}")
    lines.append("")

    lines.append("Terminology Map")
    lines.append("-" * 100)
    for item in harmonization["terminology_map"]:
        lines.append(f"Source Script:      {item['source_script']}")
        lines.append(f"Legacy Label:       {item['legacy_label']}")
        lines.append(f"Harmonized Label:   {item['harmonized_label']}")
        lines.append(f"Meaning:            {item['meaning']}")
        lines.append(f"RC1 Instruction:    {item['rc1_instruction']}")
        lines.append("")

    lines.append("Observed Counts From Script 162")
    lines.append("-" * 100)
    observed = harmonization["script_162_observed_counts"]

    s132 = observed["script_132"]
    lines.append("Script 132")
    lines.append(f"  Terminology:                    {s132.get('terminology')}")
    lines.append(f"  JSON record count:              {s132.get('json_record_count')}")
    lines.append(f"  Explicit candidates found:      {s132.get('report_candidates_found')}")
    lines.append(f"  Explicit candidates missing:    {s132.get('report_candidates_missing')}")
    lines.append(f"  Candidate detection:            {s132.get('candidate_detection')}")
    lines.append("")

    s133 = observed["script_133"]
    lines.append("Script 133")
    lines.append(f"  Terminology:                    {s133.get('terminology')}")
    lines.append(f"  JSON record count:              {s133.get('json_record_count')}")
    lines.append(f"  Benchmark cases scored:         {s133.get('report_benchmark_cases_scored')}")
    lines.append(f"  Scoring-ready candidates found: {s133.get('report_candidates_found')}")
    lines.append(f"  Candidate detection:            {s133.get('candidate_detection')}")
    lines.append("")

    lines.append("RC1 Guidance")
    lines.append("-" * 100)
    guidance = harmonization["rc1_guidance"]
    lines.append(guidance["primary_finding"])
    lines.append("")
    lines.append("Do Not Change")
    for item in guidance["do_not_change"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("Recommended Reporting Language")
    for item in guidance["recommended_reporting_language"]:
        lines.append(f"- {item}")
    lines.append("")

    if harmonization["warnings"]:
        lines.append("Warnings")
        lines.append("-" * 100)
        for warning in harmonization["warnings"]:
            lines.append(warning)
        lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    return "\n".join(lines)


def main() -> int:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    harmonization = build_harmonization()

    OUTPUT_JSON.write_text(
        json.dumps(harmonization, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    write_jsonl(OUTPUT_JSONL, harmonization)
    OUTPUT_REPORT.write_text(build_report(harmonization), encoding="utf-8")

    print("")
    print("Benchmark Terminology Harmonizer 163")
    print("=" * 80)
    print(f"Status: {harmonization['status']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
