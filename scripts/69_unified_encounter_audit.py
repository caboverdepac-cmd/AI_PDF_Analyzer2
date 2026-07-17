import subprocess
import sys
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "unified_encounter_audits"

ENGINES = [
    ("MDM Scoring Engine", "57_mdm_scoring_engine.py", True),
    ("CPT Recommendation Engine", "58_cpt_recommendation_engine.py", True),
    ("Enhanced ICD Coding Audit Engine", "66_enhanced_coding_audit_engine.py", False),
    ("Procedure Validation Engine", "67_procedure_validation_engine.py", False),
    ("Modifier Validation Engine", "68_modifier_validation_engine.py", False),
]


def read_input_note():
    return INPUT_NOTE.read_text(encoding="utf-8", errors="ignore")


def run_engine(label, script_name, needs_note_input, note_text):
    script_path = SCRIPTS_DIR / script_name

    result = {
        "label": label,
        "script": script_name,
        "script_path": str(script_path),
        "return_code": None,
        "status": "NOT_RUN",
        "stdout": "",
        "stderr": "",
    }

    if not script_path.exists():
        result["status"] = "SCRIPT_NOT_FOUND"
        result["stderr"] = f"Script not found: {script_path}"
        return result

    print()
    print("=" * 100)
    print(f"Running: {label}")
    print(f"Script:  {script_path}")
    print("=" * 100)

    try:
        if needs_note_input:
            input_payload = note_text.rstrip() + "\nEND\n"
        else:
            input_payload = None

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

        print(result["stdout"])

        if result["stderr"].strip():
            print()
            print("STDERR:")
            print(result["stderr"])

        if completed.returncode == 0:
            result["status"] = "COMPLETED"
        else:
            result["status"] = "ERROR"

    except KeyboardInterrupt:
        result["status"] = "INTERRUPTED"
        result["return_code"] = -1

    except Exception as exc:
        result["status"] = f"EXCEPTION: {exc}"
        result["return_code"] = -1
        result["stderr"] = str(exc)

    return result


def build_report(results):
    lines = []

    lines.append("Unified Encounter Audit Engine")
    lines.append("=" * 100)
    lines.append(f"Project root: {PROJECT_ROOT}")
    lines.append(f"Input note:   {INPUT_NOTE}")
    lines.append(f"Run time:     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("Engine Run Summary")
    lines.append("-" * 100)

    for result in results:
        lines.append(
            f"{result['label']:<45}"
            f"{result['status']:<25}"
            f"Return code: {result['return_code']}"
        )

    lines.append("")
    lines.append("=" * 100)
    lines.append("Detailed Engine Outputs")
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
        if result["stdout"].strip():
            lines.append(result["stdout"].rstrip())
        else:
            lines.append("(No stdout output)")

        lines.append("")
        lines.append("STDERR")
        lines.append("-" * 100)
        if result["stderr"].strip():
            lines.append(result["stderr"].rstrip())
        else:
            lines.append("(No stderr output)")

    lines.append("")
    lines.append("=" * 100)

    statuses = [r["status"] for r in results]

    if any(status != "COMPLETED" for status in statuses):
        final_status = "AUDIT_INCOMPLETE_REVIEW_ENGINE_ERRORS"
    else:
        final_status = "AUDIT_ENGINES_COMPLETED"

    lines.append(f"Final Unified Audit Status: {final_status}")

    return "\n".join(lines)


def main():
    print()
    print("Unified Encounter Audit Engine")
    print("=" * 100)

    if not INPUT_NOTE.exists():
        print()
        print("ERROR: Input note not found:")
        print(INPUT_NOTE)
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    note_text = read_input_note()
    results = []

    for label, script_name, needs_note_input in ENGINES:
        result = run_engine(
            label=label,
            script_name=script_name,
            needs_note_input=needs_note_input,
            note_text=note_text,
        )

        results.append(result)

        print()
        print(f"{label} finished with status: {result['status']}")
        print()

        if result["status"] != "COMPLETED":
            print("Stopping unified audit because one engine did not complete.")
            break

    report = build_report(results)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"unified_encounter_audit_{timestamp}.txt"

    output_path.write_text(report, encoding="utf-8")

    print()
    print("=" * 100)
    print("Unified audit complete.")
    print(f"Saved summary report: {output_path}")
    print("=" * 100)


if __name__ == "__main__":
    main()