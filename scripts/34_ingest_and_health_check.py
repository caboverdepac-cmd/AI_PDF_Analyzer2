import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

PIPELINE = [
    "30_multi_pdf_ingest.py",
    "31_process_registered_pdfs.py",
    "33_pipeline_health_check.py",
]


def run_script(script_name):
    script_path = PROJECT_ROOT / "scripts" / script_name

    print()
    print("=" * 70)
    print(f"RUNNING: {script_name}")
    print("=" * 70)

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT)
    )

    return result.returncode


def main():
    print()
    print("INGEST + HEALTH CHECK PIPELINE")
    print("=" * 70)

    failures = []

    for script in PIPELINE:
        rc = run_script(script)

        if rc != 0:
            failures.append(script)

    print()
    print("=" * 70)
    print("PIPELINE SUMMARY")
    print("=" * 70)

    if failures:
        print("FAILED SCRIPTS:")
        for f in failures:
            print("  ", f)

        print()
        print("OVERALL RESULT: FAILED")
    else:
        print("All stages completed successfully.")
        print()
        print("OVERALL RESULT: PASS")


if __name__ == "__main__":
    main()