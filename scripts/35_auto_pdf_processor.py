import subprocess
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"


PIPELINE_STEPS = [
    ("Register PDFs", "30_multi_pdf_ingest.py"),
    ("Check registered PDFs", "31_process_registered_pdfs.py"),
    ("Validate KB integrity", "19_validate_kb_integrity.py"),
    ("Check embeddings", "25_check_embeddings.py"),
    ("Build document dashboard", "32_kb_document_dashboard.py"),
    ("Run full health check", "33_pipeline_health_check.py"),
]


def run_script(label, script_name):
    script_path = SCRIPTS_DIR / script_name

    print()
    print("=" * 70)
    print(f"{label}")
    print(f"Script: {script_name}")
    print("=" * 70)

    if not script_path.exists():
        message = f"Missing script: {script_path}"
        print(message)
        return {
            "label": label,
            "script": script_name,
            "status": "MISSING",
            "returncode": None,
            "output": message,
        }

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )

    output = ""

    if result.stdout:
        output += result.stdout

    if result.stderr:
        output += "\nSTDERR:\n" + result.stderr

    print(output)

    status = "PASS" if result.returncode == 0 else "FAIL"

    return {
        "label": label,
        "script": script_name,
        "status": status,
        "returncode": result.returncode,
        "output": output.strip(),
    }


def write_report(results):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"auto_pdf_processor_{timestamp}.txt"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("AUTO PDF PROCESSOR REPORT\n")
        f.write("=" * 70 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"Project root: {PROJECT_ROOT}\n\n")

        f.write("SUMMARY\n")
        f.write("-" * 70 + "\n")

        for result in results:
            f.write(
                f"{result['label']} | {result['script']} | "
                f"{result['status']} | returncode={result['returncode']}\n"
            )

        f.write("\nFULL OUTPUT\n")
        f.write("=" * 70 + "\n")

        for result in results:
            f.write("\n")
            f.write(result["label"] + "\n")
            f.write(result["script"] + "\n")
            f.write("-" * 70 + "\n")
            f.write(result["output"] + "\n")

    return report_path


def main():
    print()
    print("AUTO PDF PROCESSOR")
    print("=" * 70)
    print("Mode: conservative orchestration")
    print()
    print("This script currently runs the proven safe pipeline:")
    print("  1. Register PDFs")
    print("  2. Check document processing status")
    print("  3. Validate KB")
    print("  4. Check embeddings")
    print("  5. Build dashboard")
    print("  6. Run health check")
    print()

    results = []

    for label, script_name in PIPELINE_STEPS:
        result = run_script(label, script_name)
        results.append(result)

        if result["status"] in {"FAIL", "MISSING"}:
            print()
            print("Stopping because this step did not pass.")
            break

    report_path = write_report(results)

    pass_count = sum(1 for r in results if r["status"] == "PASS")
    fail_count = sum(1 for r in results if r["status"] == "FAIL")
    missing_count = sum(1 for r in results if r["status"] == "MISSING")

    print()
    print("=" * 70)
    print("AUTO PDF PROCESSOR SUMMARY")
    print("=" * 70)
    print(f"PASS:    {pass_count}")
    print(f"FAIL:    {fail_count}")
    print(f"MISSING: {missing_count}")

    if fail_count == 0 and missing_count == 0:
        print()
        print("OVERALL RESULT: PASS")
    else:
        print()
        print("OVERALL RESULT: REVIEW NEEDED")

    print()
    print(f"Saved report: {report_path}")
    print()


if __name__ == "__main__":
    main()