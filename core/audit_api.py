import re
import subprocess
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
TEMP_NOTE_PATH = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"

ENGINES = [
    ("mdm", "MDM Scoring Engine", "57_mdm_scoring_engine.py", True),
    ("cpt", "CPT Recommendation Engine", "58_cpt_recommendation_engine.py", True),
    ("icd", "Enhanced ICD Coding Audit Engine", "66_enhanced_coding_audit_engine.py", False),
    ("procedure", "Procedure Validation Engine", "67_procedure_validation_engine.py", False),
    ("modifier", "Modifier Validation Engine", "68_modifier_validation_engine.py", False),
]


def _extract(pattern, text, default=""):
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return default


def _write_temp_note(note_text):
    TEMP_NOTE_PATH.parent.mkdir(parents=True, exist_ok=True)
    TEMP_NOTE_PATH.write_text(note_text, encoding="utf-8")


def _run_engine(script_name, needs_note_input, note_text):
    script_path = SCRIPTS_DIR / script_name

    if not script_path.exists():
        return {
            "status": "SCRIPT_NOT_FOUND",
            "return_code": None,
            "stdout": "",
            "stderr": f"Script not found: {script_path}",
        }

    input_payload = note_text.rstrip() + "\nEND\n" if needs_note_input else None

    completed = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT),
        input=input_payload,
        capture_output=True,
        text=True,
        errors="replace",
    )

    return {
        "status": "COMPLETED" if completed.returncode == 0 else "ERROR",
        "return_code": completed.returncode,
        "stdout": completed.stdout or "",
        "stderr": completed.stderr or "",
    }


def _parse_outputs(engine_outputs):
    combined = "\n".join(
        value.get("stdout", "") + "\n" + value.get("stderr", "")
        for value in engine_outputs.values()
    )

    return {
        "mdm_level": _extract(r"Estimated Final MDM Level:\s*([A-Za-z]+)", combined),
        "recommended_cpt": _extract(r"Recommended CPT:\s*([0-9]{5})", combined),
        "icd_status": _extract(r"Final status:\s*([A-Z0-9_]+)", combined),
        "procedure_status": _extract(r"Final Procedure Audit Status:\s*([A-Z0-9_]+)", combined),
        "modifier_status": _extract(r"Final Modifier Audit Status:\s*([A-Z0-9_]+)", combined),
    }


def run_unified_audit(note_text):
    """
    Callable API function for the future desktop GUI.

    Input:
        note_text: full clinical note as a string

    Output:
        dictionary containing structured audit results and raw engine outputs
    """

    if not note_text or not note_text.strip():
        return {
            "status": "ERROR",
            "error": "No note text provided.",
            "summary": {},
            "engines": {},
        }

    original_note = None
    if TEMP_NOTE_PATH.exists():
        original_note = TEMP_NOTE_PATH.read_text(encoding="utf-8", errors="ignore")

    try:
        _write_temp_note(note_text)

        engine_outputs = {}

        for key, label, script_name, needs_note_input in ENGINES:
            result = _run_engine(
                script_name=script_name,
                needs_note_input=needs_note_input,
                note_text=note_text,
            )

            result["label"] = label
            result["script"] = script_name
            engine_outputs[key] = result

            if result["status"] != "COMPLETED":
                break

        summary = _parse_outputs(engine_outputs)

        if any(result["status"] != "COMPLETED" for result in engine_outputs.values()):
            final_status = "AUDIT_INCOMPLETE_ENGINE_ERROR"
        elif "REVIEW" in summary.get("icd_status", ""):
            final_status = "AUDIT_REVIEW_NEEDED"
        elif summary.get("procedure_status") and summary.get("procedure_status") != "PASS":
            final_status = "AUDIT_REVIEW_NEEDED"
        elif "REVIEW_NEEDED" in summary.get("modifier_status", ""):
            final_status = "AUDIT_REVIEW_NEEDED"
        else:
            final_status = "AUDIT_COMPLETED"

        return {
            "status": final_status,
            "run_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "summary": summary,
            "engines": engine_outputs,
        }

    finally:
        if original_note is not None:
            TEMP_NOTE_PATH.write_text(original_note, encoding="utf-8")


if __name__ == "__main__":
    sample_note = TEMP_NOTE_PATH.read_text(encoding="utf-8", errors="ignore")
    result = run_unified_audit(sample_note)

    print()
    print("Audit API Test")
    print("=" * 100)
    print(f"Status: {result['status']}")
    print()
    print("Summary")
    print("-" * 100)

    for key, value in result.get("summary", {}).items():
        print(f"{key}: {value}")

    print()
    print("Engine Status")
    print("-" * 100)

    for key, value in result.get("engines", {}).items():
        print(f"{key}: {value['status']}")