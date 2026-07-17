import subprocess
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


COMMANDS = [
    {
        "name": "KB Summary",
        "script": "15_query_kb_summary.py",
    },
    {
        "name": "KB Integrity Check",
        "script": "19_validate_kb_integrity.py",
    },
    {
        "name": "Run Status",
        "script": "20_kb_run_status.py",
    },
    {
        "name": "Scale Readiness",
        "script": "21_scale_readiness_check.py",
    },
]


TEST_QUERIES = [
    "What are the medical decision making requirements?",
    "What documentation is required for E/M services?",
    "99211 face-to-face clinical staff",
    "What are the time rules for E/M services?",
]


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def run_script(script_name):
    script_path = SCRIPTS_DIR / script_name

    if not script_path.exists():
        return {
            "status": "MISSING",
            "return_code": None,
            "stdout": "",
            "stderr": f"Missing script: {script_path}",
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
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "return_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def run_interactive_script_with_input(script_name, user_input):
    script_path = SCRIPTS_DIR / script_name

    if not script_path.exists():
        return {
            "status": "MISSING",
            "return_code": None,
            "stdout": "",
            "stderr": f"Missing script: {script_path}",
        }

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT),
        input=user_input + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    return {
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "return_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def append_result(lines, title, result):
    lines.append("-" * 70)
    lines.append(title)
    lines.append("-" * 70)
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


def main():
    lines = []

    lines.append("BATCH SCALE TEST REPORT")
    lines.append("=" * 70)
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Project root: {PROJECT_ROOT}")
    lines.append("")

    overall_pass = True

    for command in COMMANDS:
        print(f"Running {command['name']}...")
        result = run_script(command["script"])
        append_result(lines, command["name"], result)

        if result["status"] != "PASS":
            overall_pass = False

    lines.append("=" * 70)
    lines.append("HYBRID SEARCH TESTS")
    lines.append("=" * 70)

    for query in TEST_QUERIES:
        print(f"Running hybrid search test: {query}")
        result = run_interactive_script_with_input("28_hybrid_kb_search.py", query)
        append_result(lines, f"Hybrid search query: {query}", result)

        if result["status"] != "PASS":
            overall_pass = False

    lines.append("=" * 70)

    if overall_pass:
        lines.append("OVERALL RESULT: PASS")
    else:
        lines.append("OVERALL RESULT: WARN OR FAIL")

    report_text = "\n".join(lines)
    report_path = REPORTS_DIR / f"batch_scale_test_report_{timestamp()}.txt"
    report_path.write_text(report_text, encoding="utf-8")

    print()
    print(report_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()