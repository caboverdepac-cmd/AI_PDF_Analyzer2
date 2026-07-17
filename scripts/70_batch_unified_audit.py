import csv
import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

INPUT_FOLDER = PROJECT_ROOT / "input" / "notes"
ACTIVE_NOTE = INPUT_FOLDER / "test_note_001.txt"

OUTPUT_ROOT = PROJECT_ROOT / "output" / "batch_unified_audits"

ENGINES = [
    ("MDM Scoring Engine", "57_mdm_scoring_engine.py", True),
    ("CPT Recommendation Engine", "58_cpt_recommendation_engine.py", True),
    ("Enhanced ICD Coding Audit Engine", "66_enhanced_coding_audit_engine.py", False),
    ("Procedure Validation Engine", "67_procedure_validation_engine.py", False),
    ("Modifier Validation Engine", "68_modifier_validation_engine.py", False),
]


def read_text(path):
    return path.read_text(encoding="utf-8", errors="ignore")


def write_text(path, text):
    path.write_text(text, encoding="utf-8")


def run_engine(label, script_name, needs_note_input, note_text):
    script_path = SCRIPTS_DIR / script_name

    result = {
        "label": label,
        "script": script_name,
        "status": "NOT_RUN",
        "return_code": None,
        "stdout": "",
        "stderr": "",
    }

    if not script_path.exists():
        result["status"] = "SCRIPT_NOT_FOUND"
        result["stderr"] = f"Script not found: {script_path}"
        return result

    try:
        input_payload = note_text.rstrip() + "\nEND\n" if needs_note_input else None

        completed = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(PROJECT_ROOT),
            input=input_payload,
            capture_output=True,
            text=True,
            errors="replace",
        )

        result["return_code"] = completed.returncode
        result["stdout"] = completed.stdout or ""
        result["stderr"] = completed.stderr or ""

        if completed.returncode == 0:
            result["status"] = "COMPLETED"
        else:
            result["status"] = "ERROR"

    except Exception as exc:
        result["status"] = "EXCEPTION"
        result["return_code"] = -1
        result["stderr"] = str(exc)

    return result


def extract_value(pattern, text, default=""):
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return default


def parse_results(results):
    combined = "\n".join(
        (item.get("stdout", "") + "\n" + item.get("stderr", ""))
        for item in results
    )

    mdm_level = extract_value(
        r"Estimated Final MDM Level:\s*([A-Za-z]+)",
        combined,
    )

    recommended_cpt = extract_value(
        r"Recommended CPT:\s*([0-9]{5})",
        combined,
    )

    icd_status = extract_value(
        r"Final status:\s*([A-Z0-9_]+)",
        combined,
    )

    procedure_status = extract_value(
        r"Final Procedure Audit Status:\s*([A-Z0-9_]+)",
        combined,
    )

    modifier_status = extract_value(
        r"Final Modifier Audit Status:\s*([A-Z0-9_]+)",
        combined,
    )

    documented_icds = sorted(set(re.findall(r"\b[A-Z][0-9]{2}\.?\w*\b", combined)))
    cpt_codes = sorted(set(re.findall(r"\b[0-9]{5}\b", combined)))

    engine_errors = [
        item["label"]
        for item in results
        if item["status"] != "COMPLETED"
    ]

    if engine_errors:
        final_status = "AUDIT_INCOMPLETE_ENGINE_ERROR"
    elif icd_status and "REVIEW" in icd_status:
        final_status = "AUDIT_REVIEW_NEEDED"
    elif procedure_status and procedure_status != "PASS":
        final_status = "AUDIT_REVIEW_NEEDED"
    elif modifier_status and "REVIEW_NEEDED" in modifier_status:
        final_status = "AUDIT_REVIEW_NEEDED"
    else:
        final_status = "AUDIT_COMPLETED"

    return {
        "mdm_level": mdm_level,
        "recommended_cpt": recommended_cpt,
        "icd_status": icd_status,
        "procedure_status": procedure_status,
        "modifier_status": modifier_status,
        "final_status": final_status,
        "cpt_codes_found": ", ".join(cpt_codes),
        "icd_codes_seen": ", ".join(documented_icds),
        "engine_errors": ", ".join(engine_errors),
    }


def build_detail_report(note_file, results, parsed):
    lines = []

    lines.append("Batch Unified Audit Detail Report")
    lines.append("=" * 100)
    lines.append(f"Note file: {note_file}")
    lines.append(f"Run time:  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("Parsed Summary")
    lines.append("-" * 100)
    for key, value in parsed.items():
        lines.append(f"{key}: {value}")

    lines.append("")
    lines.append("=" * 100)
    lines.append("Engine Outputs")
    lines.append("=" * 100)

    for result in results:
        lines.append("")
        lines.append(result["label"])
        lines.append("-" * 100)
        lines.append(f"Script: {result['script']}")
        lines.append(f"Status: {result['status']}")
        lines.append(f"Return code: {result['return_code']}")
        lines.append("")

        lines.append("STDOUT")
        lines.append("-" * 100)
        lines.append(result["stdout"].rstrip() if result["stdout"].strip() else "(No stdout)")

        lines.append("")
        lines.append("STDERR")
        lines.append("-" * 100)
        lines.append(result["stderr"].rstrip() if result["stderr"].strip() else "(No stderr)")

    return "\n".join(lines)


def safe_report_name(note_file):
    stem = note_file.stem
    stem = re.sub(r"[^A-Za-z0-9_\-]+", "_", stem)
    return stem


def main():
    print()
    print("Batch Unified Encounter Audit")
    print("=" * 100)
    print(f"Input folder: {INPUT_FOLDER}")

    if not INPUT_FOLDER.exists():
        print()
        print("ERROR: Input folder does not exist.")
        return

    note_files = sorted(INPUT_FOLDER.glob("*.txt"))

    if not note_files:
        print()
        print("No .txt notes found.")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = OUTPUT_ROOT / f"batch_unified_audit_{timestamp}"
    detail_dir = run_dir / "detail_reports"
    detail_dir.mkdir(parents=True, exist_ok=True)

    backup_text = None
    if ACTIVE_NOTE.exists():
        backup_text = read_text(ACTIVE_NOTE)

    summary_rows = []

    try:
        for index, note_file in enumerate(note_files, start=1):
            print()
            print("=" * 100)
            print(f"Auditing {index} of {len(note_files)}: {note_file.name}")
            print("=" * 100)

            note_text = read_text(note_file)

            write_text(ACTIVE_NOTE, note_text)

            results = []

            for label, script_name, needs_note_input in ENGINES:
                print(f"Running: {label}")

                result = run_engine(
                    label=label,
                    script_name=script_name,
                    needs_note_input=needs_note_input,
                    note_text=note_text,
                )

                results.append(result)
                print(f"  Status: {result['status']}")

                if result["status"] != "COMPLETED":
                    print("  Engine did not complete. Moving to next note.")
                    break

            parsed = parse_results(results)

            detail_report = build_detail_report(note_file, results, parsed)
            detail_path = detail_dir / f"{safe_report_name(note_file)}_audit_detail.txt"
            write_text(detail_path, detail_report)

            row = {
                "filename": note_file.name,
                "mdm_level": parsed["mdm_level"],
                "recommended_cpt": parsed["recommended_cpt"],
                "icd_status": parsed["icd_status"],
                "procedure_status": parsed["procedure_status"],
                "modifier_status": parsed["modifier_status"],
                "final_status": parsed["final_status"],
                "cpt_codes_found": parsed["cpt_codes_found"],
                "icd_codes_seen": parsed["icd_codes_seen"],
                "engine_errors": parsed["engine_errors"],
                "detail_report": str(detail_path),
            }

            summary_rows.append(row)

    finally:
        if backup_text is not None:
            write_text(ACTIVE_NOTE, backup_text)

    summary_csv = run_dir / f"batch_unified_audit_summary_{timestamp}.csv"

    fieldnames = [
        "filename",
        "mdm_level",
        "recommended_cpt",
        "icd_status",
        "procedure_status",
        "modifier_status",
        "final_status",
        "cpt_codes_found",
        "icd_codes_seen",
        "engine_errors",
        "detail_report",
    ]

    with summary_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    print()
    print("=" * 100)
    print("Batch unified audit complete.")
    print(f"Notes audited: {len(summary_rows)}")
    print(f"Run folder:    {run_dir}")
    print(f"Summary CSV:   {summary_csv}")
    print("=" * 100)


if __name__ == "__main__":
    main()