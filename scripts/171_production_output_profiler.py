from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "171_production_output_profiler.py"
SCRIPT_NUMBER = 171
MODE = "READ_ONLY_RC2_PRODUCTION_OUTPUT_PROFILING"

INPUT_JSON = PROJECT_ROOT / "analytics" / "rc2_production_evaluation" / "production_sample_170.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"
OUTPUT_JSON = OUTPUT_DIR / "production_profile_171.json"
OUTPUT_JSONL = OUTPUT_DIR / "production_profile_171.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "171_production_output_profiler_report.txt"

STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def count_nested_items(value: Any) -> int:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        return len(value)
    if value is None:
        return 0
    return 1


def get_record_payload(sample_record: Dict[str, Any]) -> Dict[str, Any]:
    payload = sample_record.get("record")
    return payload if isinstance(payload, dict) else {}


def profile_records(sample_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    key_counter: Counter[str] = Counter()
    source_file_counter: Counter[str] = Counter()
    top_level_type_counter: Counter[str] = Counter()
    evidence_counts: List[int] = []
    candidate_counts: List[int] = []
    clinical_context_counts: List[int] = []
    category_hints: Counter[str] = Counter()
    source_directory_counter: Counter[str] = Counter()

    record_profiles: List[Dict[str, Any]] = []

    for sample in sample_records:
        payload = get_record_payload(sample)

        source_file = str(sample.get("source_file", "UNKNOWN"))
        source_file_counter[source_file] += 1

        try:
            source_directory = str(Path(source_file).parent)
        except Exception:
            source_directory = "UNKNOWN"
        source_directory_counter[source_directory] += 1

        keys = sorted(payload.keys())
        for key in keys:
            key_counter[key] += 1
            top_level_type_counter[f"{key}:{type(payload.get(key)).__name__}"] += 1

        evidence_count = count_nested_items(payload.get("evidence"))
        candidate_count = count_nested_items(payload.get("candidates")) + count_nested_items(payload.get("candidate"))
        clinical_context_count = count_nested_items(payload.get("clinical_context"))

        evidence_counts.append(evidence_count)
        candidate_counts.append(candidate_count)
        clinical_context_counts.append(clinical_context_count)

        for hint_key in [
            "category",
            "benchmark_category",
            "clinical_category",
            "case_category",
            "task_type",
            "decision_type",
        ]:
            value = payload.get(hint_key)
            if isinstance(value, str) and value.strip():
                category_hints[value.strip()] += 1

        record_profiles.append(
            {
                "sample_record_id": sample.get("sample_record_id"),
                "sample_position": sample.get("sample_position"),
                "source_file": source_file,
                "top_level_keys": keys,
                "top_level_key_count": len(keys),
                "evidence_count": evidence_count,
                "candidate_count": candidate_count,
                "clinical_context_count": clinical_context_count,
                "has_evidence": evidence_count > 0,
                "has_candidate": candidate_count > 0,
                "has_clinical_context": clinical_context_count > 0,
            }
        )

    def summarize_numbers(values: List[int]) -> Dict[str, Any]:
        if not values:
            return {
                "min": 0,
                "max": 0,
                "average": 0,
                "zero_count": 0,
                "nonzero_count": 0,
            }

        return {
            "min": min(values),
            "max": max(values),
            "average": round(sum(values) / len(values), 2),
            "zero_count": sum(1 for v in values if v == 0),
            "nonzero_count": sum(1 for v in values if v > 0),
        }

    return {
        "record_count": len(sample_records),
        "unique_source_files": len(source_file_counter),
        "unique_source_directories": len(source_directory_counter),
        "source_files": dict(source_file_counter.most_common()),
        "source_directories": dict(source_directory_counter.most_common()),
        "top_level_key_counts": dict(key_counter.most_common()),
        "top_level_key_type_counts": dict(top_level_type_counter.most_common()),
        "category_hints": dict(category_hints.most_common()),
        "evidence_count_summary": summarize_numbers(evidence_counts),
        "candidate_count_summary": summarize_numbers(candidate_counts),
        "clinical_context_count_summary": summarize_numbers(clinical_context_counts),
        "record_profiles": record_profiles,
    }


def determine_status(input_payload: Dict[str, Any], profile: Dict[str, Any]) -> str:
    if not input_payload:
        return STATUS_FAILED

    if profile.get("record_count", 0) <= 0:
        return STATUS_FAILED

    source_dirs = profile.get("source_directories", {})
    if source_dirs and all("benchmark_execution" in source for source in source_dirs):
        return STATUS_REVIEW_REQUIRED

    return STATUS_PASSED


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def build_report(input_payload: Dict[str, Any], profile: Dict[str, Any], status: str) -> str:
    lines: List[str] = []

    lines.append("RC2 Production Output Profiler 171")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {now_iso()}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Mode:      {MODE}")
    lines.append(f"Status:    {status}")
    lines.append("")
    lines.append("Safety")
    lines.append("-" * 100)
    lines.append(f"Read Only                                     {True}")
    lines.append(f"RC1 Scripts Modified                          {False}")
    lines.append(f"Benchmark Files Modified                      {False}")
    lines.append(f"Training Files Modified                       {False}")
    lines.append(f"Production Files Modified                     {False}")
    lines.append(f"Script 132 Modified                           {False}")
    lines.append("")
    lines.append("Input")
    lines.append("-" * 100)
    lines.append(f"Input 170 sample exists                       {INPUT_JSON.exists()}")
    lines.append(f"Input path                                    {INPUT_JSON}")
    lines.append(f"Input 170 status                              {input_payload.get('status', 'UNKNOWN')}")
    lines.append(f"Input 170 final sample size                   {input_payload.get('final_sample_size', 'UNKNOWN')}")
    lines.append("")
    lines.append("Profile Summary")
    lines.append("-" * 100)
    lines.append(f"Records profiled                              {profile.get('record_count', 0)}")
    lines.append(f"Unique source files                           {profile.get('unique_source_files', 0)}")
    lines.append(f"Unique source directories                     {profile.get('unique_source_directories', 0)}")
    lines.append("")
    lines.append("Source Directories")
    lines.append("-" * 100)

    for source, count in profile.get("source_directories", {}).items():
        lines.append(f"{source} | records={count}")

    lines.append("")
    lines.append("Evidence Count Summary")
    lines.append("-" * 100)
    for key, value in profile.get("evidence_count_summary", {}).items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Candidate Count Summary")
    lines.append("-" * 100)
    for key, value in profile.get("candidate_count_summary", {}).items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Clinical Context Count Summary")
    lines.append("-" * 100)
    for key, value in profile.get("clinical_context_count_summary", {}).items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Most Common Top-Level Keys")
    lines.append("-" * 100)
    for key, count in list(profile.get("top_level_key_counts", {}).items())[:30]:
        lines.append(f"{key:45} {count}")

    lines.append("")
    lines.append("Category Hints")
    lines.append("-" * 100)
    category_hints = profile.get("category_hints", {})
    if category_hints:
        for key, count in category_hints.items():
            lines.append(f"{key:45} {count}")
    else:
        lines.append("No explicit category hints detected.")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if status == STATUS_PASSED:
        lines.append("The sampled corpus appears suitable for RC2 production output profiling.")
    elif status == STATUS_REVIEW_REQUIRED:
        lines.append("The profiler completed successfully, but all detected records appear to come from benchmark_execution.")
        lines.append("This is useful for pipeline testing, but it should not yet be treated as real-world production validation.")
    else:
        lines.append("The profiler could not produce a valid profile. Review Script 170 output before continuing.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)

    if status in {STATUS_PASSED, STATUS_REVIEW_REQUIRED}:
        lines.append("Proceed to Script 172 only if you accept the current corpus source.")
        lines.append("For true production validation, update Script 170 to point at real production outputs before building review packets.")
    else:
        lines.append("Do not proceed to Script 172 until Script 171 passes or reaches review-required status.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    input_payload = load_json(INPUT_JSON)
    sample_records = input_payload.get("sample_records", [])

    if not isinstance(sample_records, list):
        sample_records = []

    profile = profile_records(sample_records)
    status = determine_status(input_payload, profile)

    output_payload = {
        "script": SCRIPT_NAME,
        "script_number": SCRIPT_NUMBER,
        "generated": now_iso(),
        "mode": MODE,
        "status": status,
        "rc_phase": "RC2",
        "read_only": True,
        "rc1_scripts_modified": False,
        "script_132_modified": False,
        "input_170_path": str(INPUT_JSON),
        "input_170_status": input_payload.get("status", "UNKNOWN"),
        "profile": profile,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, profile.get("record_profiles", []))

    report = build_report(input_payload=input_payload, profile=profile, status=status)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Production Output Profiler 171")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Records profiled:          {profile.get('record_count', 0)}")
    print(f"Unique source files:       {profile.get('unique_source_files', 0)}")
    print(f"Unique source directories: {profile.get('unique_source_directories', 0)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
