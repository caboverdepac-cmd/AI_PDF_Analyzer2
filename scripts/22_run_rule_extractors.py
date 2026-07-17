import subprocess
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


SCRIPTS_TO_RUN = [
    "10_extract_time_rules.py",
    "11_extract_mdm_rules.py",
    "12_extract_documentation_rules.py",
    "13_extract_cpt_ranges.py",
    "14_extract_icd_references.py",
    "17_extract_em_categories.py",
    "18_extract_table_references.py",
    "19_validate_kb_integrity.py",
    "20_kb_run_status.py",
]


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def run_script(script_name):
    script_path = SCRIPTS_DIR / script_name

    if not script_path.exists():
        return {
            "script": script_name,
            "status": "MISSING",
            "return_code": None,
            "stdout": "",
            "stderr": f"Script not found: {script_path}",
        }

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    return {
        "script": script_name,
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "return_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def main():
    lines = []

    lines.append("RULE EXTRACTOR RUN REPORT")
    lines.append("=" * 60)
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Project root: {PROJECT_ROOT}")
    lines.append("")

    overall_pass = True

    for script_name in SCRIPTS_TO_RUN:
        print(f"Running {script_name}...")
        result = run_script(script_name)

        lines.append("-" * 60)
        lines.append(f"Script: {result['script']}")
        lines.append(f"Status: {result['status']}")
        lines.append(f"Return code: {result['return_code']}")
        lines.append("")

        if result["stdout"]:
            lines.append("STDOUT:")
            lines.append(result["stdout"].strip())
            lines.append("")

        if result["stderr"]:
            lines.append("STDERR:")
            lines.append(result["stderr"].strip())
            lines.append("")

        if result["status"] != "PASS":
            overall_pass = False
            print(f"Stopped because {script_name} failed or is missing.")
            break

    lines.append("=" * 60)
    if overall_pass:
        lines.append("OVERALL RESULT: PASS")
    else:
        lines.append("OVERALL RESULT: FAIL")

    report_text = "\n".join(lines)
    report_path = REPORTS_DIR / f"rule_extractor_run_report_{timestamp()}.txt"
    report_path.write_text(report_text, encoding="utf-8")

    print()
    print(report_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()