from pathlib import Path
import subprocess
import sys
import webbrowser
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROVIDER_UI_NOTES_DIR = PROJECT_ROOT / "input" / "provider_ui_notes"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

BATCH_PIPELINE_SCRIPT = SCRIPTS_DIR / "105_batch_pipeline_with_provider_summary.py"
DASHBOARD_SCRIPT = SCRIPTS_DIR / "119_provider_review_dashboard_v3.py"

DASHBOARD_HTML = PROJECT_ROOT / "output" / "provider_review_dashboard" / "provider_review_dashboard_v3.html"
RUN_LOG_DIR = PROJECT_ROOT / "output" / "modern_dashboard_launcher_runs"
RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)


def print_header(title):
    print()
    print(title)
    print("=" * 100)


def find_latest_provider_pdf():
    if not PROVIDER_UI_NOTES_DIR.exists():
        return None

    pdfs = sorted(
        PROVIDER_UI_NOTES_DIR.glob("*.pdf"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )

    if not pdfs:
        return None

    return pdfs[0]


def run_command(label, command):
    print()
    print(label)
    print("-" * 100)
    print("Command:")
    print(" ".join(str(part) for part in command))
    print()

    completed = subprocess.run(
        command,
        cwd=str(PROJECT_ROOT),
        text=True,
        capture_output=True,
    )

    if completed.stdout:
        print(completed.stdout)

    if completed.stderr:
        print("STDERR:")
        print(completed.stderr)

    status = "PASS" if completed.returncode == 0 else "FAIL"

    return {
        "label": label,
        "command": " ".join(str(part) for part in command),
        "returncode": completed.returncode,
        "status": status,
        "stdout": completed.stdout or "",
        "stderr": completed.stderr or "",
    }


def write_run_log(results, input_pdf):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = RUN_LOG_DIR / f"modern_dashboard_launcher_{timestamp}.txt"

    lines = []
    lines.append("Modern Provider Dashboard Launcher")
    lines.append("=" * 100)
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Project Root: {PROJECT_ROOT}")
    lines.append(f"Input PDF: {input_pdf}")
    lines.append(f"Dashboard HTML: {DASHBOARD_HTML}")
    lines.append("")

    for result in results:
        lines.append(result["label"])
        lines.append("-" * 100)
        lines.append(f"Status: {result['status']}")
        lines.append(f"Return Code: {result['returncode']}")
        lines.append(f"Command: {result['command']}")
        lines.append("")
        if result["stdout"]:
            lines.append("STDOUT:")
            lines.append(result["stdout"])
            lines.append("")
        if result["stderr"]:
            lines.append("STDERR:")
            lines.append(result["stderr"])
            lines.append("")

    log_path.write_text("\n".join(lines), encoding="utf-8")
    return log_path


def open_dashboard():
    if not DASHBOARD_HTML.exists():
        print()
        print(f"FAIL: Dashboard HTML not found: {DASHBOARD_HTML}")
        return False

    dashboard_uri = DASHBOARD_HTML.resolve().as_uri()

    print()
    print("Opening Dashboard v3")
    print("-" * 100)
    print(dashboard_uri)

    webbrowser.open(dashboard_uri)
    return True


def main():
    print_header("Modern Provider Dashboard Launcher")

    if len(sys.argv) > 1:
        input_pdf = Path(sys.argv[1])
        if not input_pdf.is_absolute():
            input_pdf = PROJECT_ROOT / input_pdf
    else:
        input_pdf = find_latest_provider_pdf()

    if not input_pdf or not input_pdf.exists():
        print("FAIL: No provider PDF found.")
        print()
        print("Usage:")
        print('  python scripts\\125_modern_provider_dashboard_launcher.py "input\\provider_ui_notes\\5_5_2026 A.pdf"')
        print()
        print(f"Default search folder: {PROVIDER_UI_NOTES_DIR}")
        sys.exit(1)

    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Input PDF:    {input_pdf}")

    if not BATCH_PIPELINE_SCRIPT.exists():
        print(f"FAIL: Missing script: {BATCH_PIPELINE_SCRIPT}")
        sys.exit(1)

    if not DASHBOARD_SCRIPT.exists():
        print(f"FAIL: Missing script: {DASHBOARD_SCRIPT}")
        sys.exit(1)

    results = []

    results.append(
        run_command(
            "Run batch pipeline with provider summary",
            [
                sys.executable,
                str(BATCH_PIPELINE_SCRIPT),
                str(input_pdf),
            ],
        )
    )

    if results[-1]["returncode"] != 0:
        log_path = write_run_log(results, input_pdf)
        print()
        print("Launcher stopped because the batch pipeline failed.")
        print(f"Run log: {log_path}")
        sys.exit(1)

    results.append(
        run_command(
            "Build Provider Review Dashboard v3",
            [
                sys.executable,
                str(DASHBOARD_SCRIPT),
            ],
        )
    )

    log_path = write_run_log(results, input_pdf)

    if results[-1]["returncode"] != 0:
        print()
        print("Launcher stopped because Dashboard v3 failed to build.")
        print(f"Run log: {log_path}")
        sys.exit(1)

    opened = open_dashboard()

    print()
    print_header("Launcher Complete")
    print(f"Batch pipeline: {results[0]['status']}")
    print(f"Dashboard v3:   {results[1]['status']}")
    print(f"Run log:        {log_path}")

    if opened:
        print("Status: PASS")
    else:
        print("Status: REVIEW_NEEDED")


if __name__ == "__main__":
    main()
