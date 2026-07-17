import json
import re
import sys
import subprocess
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SCRIPTS_DIR = PROJECT_ROOT / "scripts"
INPUT_NOTES_DIR = PROJECT_ROOT / "input" / "notes"
BATCH_OUTPUT_DIR = PROJECT_ROOT / "output" / "batch_audit_runs"

SPLITTER_SCRIPT = SCRIPTS_DIR / "99_encounter_splitter.py"
PIPELINE_SCRIPT = SCRIPTS_DIR / "96_unified_audit_defense_pipeline.py"
SUMMARY_SCRIPT = SCRIPTS_DIR / "98_executive_summary_generator.py"


def ensure_dirs():
    INPUT_NOTES_DIR.mkdir(parents=True, exist_ok=True)
    BATCH_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def safe_id(value: str):
    value = value.strip()
    value = re.sub(r"[^a-zA-Z0-9_-]+", "_", value)
    value = re.sub(r"_+", "_", value)
    return value.strip("_") or "unknown"


def run_command(command):
    completed = subprocess.run(
        command,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        shell=False,
    )

    return {
        "command": " ".join(str(part) for part in command),
        "returncode": completed.returncode,
        "success": completed.returncode == 0,
        "stdout": completed.stdout or "",
        "stderr": completed.stderr or "",
    }


def find_latest_split_manifest(batch_id: str):
    folder = PROJECT_ROOT / "output" / "encounter_splitter"

    if not folder.exists():
        return None

    matches = list(folder.glob(f"{batch_id}_split_manifest_*.json"))

    if not matches:
        return None

    return max(matches, key=lambda path: path.stat().st_mtime)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8", errors="replace"))


def copy_encounter_to_notes(encounter_file: Path, note_id: str):
    destination = INPUT_NOTES_DIR / f"{note_id}.txt"

    text = encounter_file.read_text(encoding="utf-8", errors="replace")
    destination.write_text(text, encoding="utf-8")

    return destination


def find_latest_file(folder: Path, note_id: str, extensions):
    if not folder.exists():
        return None

    matches = []

    for extension in extensions:
        matches.extend(folder.glob(f"{note_id}*{extension}"))

    if not matches:
        return None

    return max(matches, key=lambda path: path.stat().st_mtime)


def collect_encounter_outputs(note_id: str):
    return {
        "defense_packet_txt": str(find_latest_file(PROJECT_ROOT / "output" / "defense_packets", note_id, [".txt"]) or ""),
        "defense_packet_pdf": str(find_latest_file(PROJECT_ROOT / "output" / "defense_packets_pdf", note_id, [".pdf"]) or ""),
        "audit_binder_txt": str(find_latest_file(PROJECT_ROOT / "output" / "audit_binders", note_id, [".txt"]) or ""),
        "audit_binder_pdf": str(find_latest_file(PROJECT_ROOT / "output" / "audit_binders_pdf", note_id, [".pdf"]) or ""),
        "manifest_json": str(find_latest_file(PROJECT_ROOT / "output" / "manifests", note_id, [".json"]) or ""),
        "executive_summary_json": str(find_latest_file(PROJECT_ROOT / "output" / "executive_summaries", note_id, [".json"]) or ""),
    }


def build_note_id(batch_id: str, encounter_item: dict):
    encounter_id = encounter_item.get("encounter_id", "encounter_000")
    encounter_number_match = re.search(r"(\d+)", encounter_id)

    if encounter_number_match:
        encounter_number = encounter_number_match.group(1).zfill(3)
    else:
        encounter_number = "000"

    return safe_id(f"{batch_id}_{encounter_number}")


def should_exclude_encounter(encounter_item: dict):
    if encounter_item.get("exclude_from_provider_summary") is True:
        return True

    if encounter_item.get("excluded_from_audit") is True:
        return True

    quality = str(encounter_item.get("encounter_quality", "")).strip().lower()
    if quality in {"demographic_only", "empty", "non_billable", "excluded"}:
        return True

    return False


def get_exclusion_reason(encounter_item: dict):
    for key in [
        "exclusion_reason",
        "encounter_quality",
        "quality_reason",
        "classification_reason",
    ]:
        value = encounter_item.get(key)
        if value:
            return str(value)

    if encounter_item.get("exclude_from_provider_summary") is True:
        return "exclude_from_provider_summary"

    return ""


def run_splitter(input_path: Path):
    command = [
        sys.executable,
        str(SPLITTER_SCRIPT),
        str(input_path),
    ]

    return run_command(command)


def run_single_encounter(note_id: str):
    pipeline_command = [
        sys.executable,
        str(PIPELINE_SCRIPT),
        note_id,
    ]

    pipeline_result = run_command(pipeline_command)

    summary_command = [
        sys.executable,
        str(SUMMARY_SCRIPT),
        note_id,
    ]

    summary_result = run_command(summary_command)

    return pipeline_result, summary_result


def run_batch(input_path: Path):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_id = safe_id(input_path.stem)

    run_id = f"{batch_id}_{timestamp}"
    batch_run_folder = BATCH_OUTPUT_DIR / run_id
    batch_run_folder.mkdir(parents=True, exist_ok=True)

    batch_manifest = {
        "run_id": run_id,
        "batch_id": batch_id,
        "source_file": str(input_path),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "splitter_result": None,
        "split_manifest": None,
        "encounter_count": 0,
        "audited_count": 0,
        "excluded_count": 0,
        "passed": 0,
        "failed": 0,
        "encounters": [],
    }

    splitter_result = run_splitter(input_path)
    batch_manifest["splitter_result"] = splitter_result

    if not splitter_result["success"]:
        batch_manifest["failed"] = 1
        return batch_manifest, batch_run_folder

    split_manifest_path = find_latest_split_manifest(batch_id)

    if not split_manifest_path or not split_manifest_path.exists():
        batch_manifest["failed"] = 1
        batch_manifest["split_manifest_error"] = "Could not find split manifest after running Script 99."
        return batch_manifest, batch_run_folder

    split_manifest = load_json(split_manifest_path)

    batch_manifest["split_manifest"] = str(split_manifest_path)
    batch_manifest["encounter_count"] = split_manifest.get("encounter_count", 0)

    used_note_ids = set()

    for encounter_item in split_manifest.get("encounters", []):
        encounter_file = Path(encounter_item.get("output_file", ""))

        if not encounter_file.is_absolute():
            encounter_file = PROJECT_ROOT / encounter_file

        base_note_id = build_note_id(batch_id, encounter_item)
        note_id = base_note_id

        suffix_counter = 2
        while note_id in used_note_ids:
            note_id = f"{base_note_id}_{suffix_counter}"
            suffix_counter += 1

        used_note_ids.add(note_id)

        excluded = should_exclude_encounter(encounter_item)
        exclusion_reason = get_exclusion_reason(encounter_item) if excluded else ""

        encounter_result = {
            "encounter_id": encounter_item.get("encounter_id"),
            "note_id": note_id,
            "patient_name": encounter_item.get("patient_name"),
            "dob": encounter_item.get("dob"),
            "dos": encounter_item.get("dos"),
            "account_number": encounter_item.get("account_number"),
            "page_start": encounter_item.get("page_start"),
            "page_end": encounter_item.get("page_end"),
            "page_count": encounter_item.get("page_count"),
            "text_length": encounter_item.get("text_length"),
            "has_clinical_content": encounter_item.get("has_clinical_content"),
            "has_billing_content": encounter_item.get("has_billing_content"),
            "encounter_quality": encounter_item.get("encounter_quality"),
            "exclude_from_provider_summary": bool(encounter_item.get("exclude_from_provider_summary", False)),
            "excluded_from_audit": excluded,
            "exclusion_reason": exclusion_reason,
            "source_encounter_file": str(encounter_file),
            "copied_note_file": "",
            "pipeline_result": None,
            "summary_result": None,
            "outputs": {},
            "success": False,
        }

        if excluded:
            encounter_result["success"] = True
            encounter_result["pipeline_result"] = {
                "success": True,
                "skipped": True,
                "reason": exclusion_reason,
            }
            encounter_result["summary_result"] = {
                "success": True,
                "skipped": True,
                "reason": exclusion_reason,
            }
            batch_manifest["excluded_count"] += 1
            batch_manifest["encounters"].append(encounter_result)
            continue

        try:
            copied_note = copy_encounter_to_notes(encounter_file, note_id)
            encounter_result["copied_note_file"] = str(copied_note)

            pipeline_result, summary_result = run_single_encounter(note_id)

            encounter_result["pipeline_result"] = pipeline_result
            encounter_result["summary_result"] = summary_result
            encounter_result["outputs"] = collect_encounter_outputs(note_id)
            encounter_result["success"] = pipeline_result["success"] and summary_result["success"]

            batch_manifest["audited_count"] += 1

            if encounter_result["success"]:
                batch_manifest["passed"] += 1
            else:
                batch_manifest["failed"] += 1

        except Exception as exc:
            encounter_result["success"] = False
            encounter_result["error"] = str(exc)
            batch_manifest["failed"] += 1

        batch_manifest["encounters"].append(encounter_result)

    return batch_manifest, batch_run_folder


def save_batch_manifest(batch_manifest: dict, batch_run_folder: Path):
    output_path = batch_run_folder / "batch_audit_manifest.json"
    output_path.write_text(json.dumps(batch_manifest, indent=2), encoding="utf-8")
    return output_path


def print_summary(batch_manifest: dict, manifest_path: Path):
    print("BATCH AUDIT PIPELINE COMPLETE")
    print(f"Run ID: {batch_manifest['run_id']}")
    print(f"Source File: {batch_manifest['source_file']}")
    print(f"Encounter Count: {batch_manifest['encounter_count']}")
    print(f"Audited: {batch_manifest.get('audited_count', 0)}")
    print(f"Excluded: {batch_manifest.get('excluded_count', 0)}")
    print(f"Passed: {batch_manifest['passed']}")
    print(f"Failed: {batch_manifest['failed']}")
    print(f"Manifest: {manifest_path}")
    print("")

    for item in batch_manifest["encounters"]:
        if item.get("excluded_from_audit"):
            status = "EXCLUDED"
        else:
            status = "PASS" if item["success"] else "FAIL"

        extra = ""
        if item.get("excluded_from_audit"):
            extra = f" | Reason {item.get('exclusion_reason', '')}"

        print(
            f"{status} | "
            f"{item['encounter_id']} | "
            f"{item['patient_name']} | "
            f"DOS {item['dos']} | "
            f"Note ID {item['note_id']}"
            f"{extra}"
        )

    if batch_manifest["failed"] > 0:
        print("")
        print("Some encounters failed. Open the batch manifest and inspect each failed encounter's pipeline_result stderr/stdout.")


def main():
    ensure_dirs()

    if len(sys.argv) < 2:
        print("Usage:")
        print("python scripts\\100_batch_audit_pipeline.py <path_to_batch_pdf_or_txt>")
        sys.exit(1)

    input_path = Path(sys.argv[1])

    if not input_path.is_absolute():
        input_path = PROJECT_ROOT / input_path

    if not input_path.exists():
        print(f"ERROR: Input file not found: {input_path}")
        sys.exit(1)

    batch_manifest, batch_run_folder = run_batch(input_path)
    manifest_path = save_batch_manifest(batch_manifest, batch_run_folder)

    print_summary(batch_manifest, manifest_path)

    if batch_manifest["failed"] > 0:
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()