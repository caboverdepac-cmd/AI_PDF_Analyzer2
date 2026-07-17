from __future__ import annotations

import json
import random
import hashlib
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_NAME = "170_production_corpus_sampler.py"
SCRIPT_NUMBER = 170

MODE = "READ_ONLY_RC2_PRODUCTION_CORPUS_SAMPLING"
STATUS_PASSED = "PASSED"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"

DEFAULT_SAMPLE_SIZE = 100
RANDOM_SEED = 170

PRODUCTION_CANDIDATE_DIRECTORIES = [
    PROJECT_ROOT / "analytics" / "candidate_output",
    PROJECT_ROOT / "analytics" / "production_runs",
    PROJECT_ROOT / "analytics" / "final_reports",
    PROJECT_ROOT / "analytics" / "benchmark_execution",
]

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "rc2_production_evaluation"

OUTPUT_JSON = OUTPUT_DIR / "production_sample_170.json"
OUTPUT_JSONL = OUTPUT_DIR / "production_sample_170.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "170_production_corpus_sampler_report.txt"

ALLOWED_EXTENSIONS = {".json", ".jsonl"}


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_load_json(path: Path) -> Optional[Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def safe_load_jsonl(path: Path) -> List[Any]:
    records: List[Any] = []
    try:
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    records.append(json.loads(stripped))
                except Exception:
                    continue
    except Exception:
        return []
    return records


def discover_candidate_files() -> List[Path]:
    discovered: List[Path] = []

    for directory in PRODUCTION_CANDIDATE_DIRECTORIES:
        if not directory.exists():
            continue

        for path in directory.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            discovered.append(path)

    return sorted(set(discovered))


def extract_records_from_file(path: Path) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []

    if path.suffix.lower() == ".json":
        payload = safe_load_json(path)

        if isinstance(payload, list):
            iterable = payload
        elif isinstance(payload, dict):
            if isinstance(payload.get("records"), list):
                iterable = payload["records"]
            elif isinstance(payload.get("cases"), list):
                iterable = payload["cases"]
            elif isinstance(payload.get("all_cases"), list):
                iterable = payload["all_cases"]
            elif isinstance(payload.get("results"), list):
                iterable = payload["results"]
            else:
                iterable = [payload]
        else:
            iterable = []

    elif path.suffix.lower() == ".jsonl":
        iterable = safe_load_jsonl(path)

    else:
        iterable = []

    source_hash = file_hash(path)

    for index, item in enumerate(iterable):
        if not isinstance(item, dict):
            continue

        record = {
            "sample_record_id": hashlib.sha256(
                f"{path}|{index}|{json.dumps(item, sort_keys=True, default=str)}".encode("utf-8")
            ).hexdigest()[:16],
            "source_file": str(path),
            "source_file_name": path.name,
            "source_file_hash_sha256": source_hash,
            "source_record_index": index,
            "record": item,
        }

        records.append(record)

    return records


def looks_like_production_record(record: Dict[str, Any]) -> bool:
    payload = record.get("record", {})
    if not isinstance(payload, dict):
        return False

    production_like_keys = {
        "encounter_id",
        "patient_id",
        "document_id",
        "note_id",
        "source_text",
        "candidates",
        "candidate",
        "evidence",
        "clinical_context",
        "diagnosis",
        "assessment",
        "plan",
        "medications",
        "orders",
        "follow_up",
    }

    return bool(production_like_keys.intersection(set(payload.keys())))


def build_sample(records: List[Dict[str, Any]], sample_size: int) -> List[Dict[str, Any]]:
    random.seed(RANDOM_SEED)

    if len(records) <= sample_size:
        selected = list(records)
    else:
        selected = random.sample(records, sample_size)

    for position, record in enumerate(selected, start=1):
        record["sample_position"] = position
        record["included_by_script"] = SCRIPT_NAME
        record["included_at"] = now_iso()
        record["rc_phase"] = "RC2"
        record["read_only_sampling"] = True

    return selected


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def write_jsonl(path: Path, records: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def build_report(
    candidate_files: List[Path],
    extracted_records: List[Dict[str, Any]],
    production_like_records: List[Dict[str, Any]],
    sample_records: List[Dict[str, Any]],
    status: str,
) -> str:
    lines: List[str] = []

    lines.append("RC2 Production Corpus Sampler 170")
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
    lines.append("Input Directories Checked")
    lines.append("-" * 100)

    for directory in PRODUCTION_CANDIDATE_DIRECTORIES:
        lines.append(f"{str(directory):70} {'PRESENT' if directory.exists() else 'MISSING'}")

    lines.append("")
    lines.append("Sampling Summary")
    lines.append("-" * 100)
    lines.append(f"Candidate files discovered                    {len(candidate_files)}")
    lines.append(f"Extracted structured records                  {len(extracted_records)}")
    lines.append(f"Production-like records retained              {len(production_like_records)}")
    lines.append(f"Requested sample size                         {DEFAULT_SAMPLE_SIZE}")
    lines.append(f"Final sample size                             {len(sample_records)}")
    lines.append(f"Random seed                                   {RANDOM_SEED}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    if status == STATUS_PASSED:
        lines.append("Interpretation")
        lines.append("-" * 100)
        lines.append("A read-only RC2 production evaluation corpus was created successfully.")
        lines.append("This output may be used by Script 171 for profiling.")
    else:
        lines.append("Interpretation")
        lines.append("-" * 100)
        lines.append("No production-like records were sampled.")
        lines.append("This may be expected if the real production output directory has not yet been configured.")
        lines.append("Update PRODUCTION_CANDIDATE_DIRECTORIES in Script 170 once the true production output location is known.")

    lines.append("")
    lines.append("Recommendation")
    lines.append("-" * 100)
    if status == STATUS_PASSED:
        lines.append("Proceed to Script 171: Production Output Profiler.")
    else:
        lines.append("Do not proceed to Script 171 until Script 170 identifies production-like records.")

    return "\n".join(lines)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    candidate_files = discover_candidate_files()

    extracted_records: List[Dict[str, Any]] = []
    for path in candidate_files:
        extracted_records.extend(extract_records_from_file(path))

    production_like_records = [
        record for record in extracted_records if looks_like_production_record(record)
    ]

    sample_records = build_sample(production_like_records, DEFAULT_SAMPLE_SIZE)

    status = STATUS_PASSED if sample_records else STATUS_REVIEW_REQUIRED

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
        "requested_sample_size": DEFAULT_SAMPLE_SIZE,
        "final_sample_size": len(sample_records),
        "random_seed": RANDOM_SEED,
        "input_directories_checked": [str(p) for p in PRODUCTION_CANDIDATE_DIRECTORIES],
        "candidate_files_discovered": len(candidate_files),
        "structured_records_extracted": len(extracted_records),
        "production_like_records_retained": len(production_like_records),
        "sample_records": sample_records,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, sample_records)

    report = build_report(
        candidate_files=candidate_files,
        extracted_records=extracted_records,
        production_like_records=production_like_records,
        sample_records=sample_records,
        status=status,
    )

    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("RC2 Production Corpus Sampler 170")
    print("=" * 80)
    print(f"Status: {status}")
    print(f"Candidate files discovered:       {len(candidate_files)}")
    print(f"Structured records extracted:     {len(extracted_records)}")
    print(f"Production-like records retained: {len(production_like_records)}")
    print(f"Final sample size:                {len(sample_records)}")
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
