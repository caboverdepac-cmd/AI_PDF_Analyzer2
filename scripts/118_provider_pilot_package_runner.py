import re
import sys
import subprocess
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PYTHON_EXE = PROJECT_ROOT / "pythonProject" / ".venv" / "Scripts" / "python.exe"

PROVIDER_SUMMARY_DIR = PROJECT_ROOT / "output" / "provider_action_summaries"
EXECUTIVE_REVIEW_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews"
HTML_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews_html"
PDF_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews_pdf"
FEEDBACK_DIR = PROJECT_ROOT / "output" / "provider_feedback"
ANALYTICS_DIR = PROJECT_ROOT / "analytics" / "provider_feedback"
ACCURACY_DASHBOARD_DIR = PROJECT_ROOT / "analytics" / "provider_feedback_dashboards"


SCRIPTS = {
    "executive_review": PROJECT_ROOT / "scripts" / "108_2_executive_provider_review_sentence_engine.py",
    "dashboard": PROJECT_ROOT / "scripts" / "112_executive_provider_dashboard_v2.py",
    "pdf": PROJECT_ROOT / "scripts" / "113_1_executive_provider_pdf_polished.py",
    "feedback_export": PROJECT_ROOT / "scripts" / "114_provider_feedback_export.py",
    "feedback_import": PROJECT_ROOT / "scripts" / "115_provider_feedback_import.py",
    "agreement_analytics": PROJECT_ROOT / "scripts" / "116_provider_agreement_analytics.py",
    "accuracy_dashboard": PROJECT_ROOT / "scripts" / "117_provider_accuracy_dashboard.py",
}


def ensure_dirs():
    for folder in [
        EXECUTIVE_REVIEW_DIR,
        HTML_DIR,
        PDF_DIR,
        FEEDBACK_DIR,
        ANALYTICS_DIR,
        ACCURACY_DASHBOARD_DIR,
    ]:
        folder.mkdir(parents=True, exist_ok=True)


def find_latest_provider_action_summary():
    candidates = list(PROVIDER_SUMMARY_DIR.rglob("provider_action_summary.txt"))
    if not candidates:
        raise FileNotFoundError("No provider_action_summary.txt found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def latest_file(folder: Path, pattern: str):
    candidates = list(folder.glob(pattern))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def extract_output_path(stdout: str):
    match = re.search(r"Output:\s*(.+)", stdout)
    if match:
        return Path(match.group(1).strip())

    match = re.search(r"Report:\s*(.+)", stdout)
    if match:
        return Path(match.group(1).strip())

    match = re.search(r"Analytics:\s*(.+)", stdout)
    if match:
        return Path(match.group(1).strip())

    return None


def run_step(name, args):
    print("")
    print("=" * 100)
    print(f"RUNNING: {name}")
    print("=" * 100)

    cmd = [str(PYTHON_EXE)] + [str(arg) for arg in args]

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    if result.stdout:
        print(result.stdout)

    if result.stderr:
        print(result.stderr)

    if result.returncode != 0:
        raise RuntimeError(f"Step failed: {name}")

    return result.stdout


def validate_environment():
    if not PYTHON_EXE.exists():
        raise FileNotFoundError(f"Python executable not found: {PYTHON_EXE}")

    missing = [name for name, path in SCRIPTS.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"Missing required scripts: {missing}")


def build_package(provider_summary_path: Path):
    ensure_dirs()
    validate_environment()

    if not provider_summary_path.exists():
        raise FileNotFoundError(f"Provider action summary not found: {provider_summary_path}")

    print("Provider Pilot Package Runner")
    print("=" * 100)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Provider Action Summary: {provider_summary_path}")

    outputs = {
        "provider_action_summary": provider_summary_path,
    }

    run_step(
        "108.2 Executive Provider Review Sentence Engine",
        [SCRIPTS["executive_review"], provider_summary_path],
    )

    executive_review = latest_file(EXECUTIVE_REVIEW_DIR, "executive_provider_review_sentence_engine_*.txt")
    if not executive_review:
        raise FileNotFoundError("Executive review output not found after running 108.2.")

    outputs["executive_review_txt"] = executive_review

    run_step(
        "112 Executive Provider Dashboard V2",
        [SCRIPTS["dashboard"], executive_review],
    )

    dashboard_html = latest_file(HTML_DIR, "executive_provider_review_dashboard_v2_*.html")
    if dashboard_html:
        outputs["dashboard_html"] = dashboard_html

    run_step(
        "113.1 Executive Provider PDF Polished",
        [SCRIPTS["pdf"], executive_review],
    )

    pdf_packet = latest_file(PDF_DIR, "executive_provider_review_polished_*.pdf")
    if pdf_packet:
        outputs["pdf_packet"] = pdf_packet

    run_step(
        "114 Provider Feedback Export",
        [SCRIPTS["feedback_export"], executive_review],
    )

    feedback_xlsx = latest_file(FEEDBACK_DIR, "provider_feedback_export_*.xlsx")
    if not feedback_xlsx:
        raise FileNotFoundError("Provider feedback workbook not found after running Script 114.")

    outputs["provider_feedback_xlsx"] = feedback_xlsx

    run_step(
        "115 Provider Feedback Import",
        [SCRIPTS["feedback_import"], feedback_xlsx],
    )

    feedback_import_json = latest_file(ANALYTICS_DIR, "provider_feedback_import_*.json")
    if not feedback_import_json:
        raise FileNotFoundError("Provider feedback import JSON not found after running Script 115.")

    outputs["feedback_import_json"] = feedback_import_json

    run_step(
        "116 Provider Agreement Analytics",
        [SCRIPTS["agreement_analytics"], feedback_import_json],
    )

    agreement_json = latest_file(ANALYTICS_DIR, "provider_agreement_analytics_*.json")
    if not agreement_json:
        raise FileNotFoundError("Provider agreement analytics JSON not found after running Script 116.")

    outputs["agreement_analytics_json"] = agreement_json

    run_step(
        "117 Provider Accuracy Dashboard",
        [SCRIPTS["accuracy_dashboard"], agreement_json],
    )

    accuracy_dashboard = latest_file(ACCURACY_DASHBOARD_DIR, "provider_accuracy_dashboard_*.html")
    if accuracy_dashboard:
        outputs["accuracy_dashboard_html"] = accuracy_dashboard

    print("")
    print("=" * 100)
    print("PROVIDER PILOT PACKAGE COMPLETE")
    print("=" * 100)

    for label, path in outputs.items():
        print(f"{label}: {path}")

    print("")
    print("Open deliverable folders:")
    print(f'explorer "{EXECUTIVE_REVIEW_DIR}"')
    print(f'explorer "{HTML_DIR}"')
    print(f'explorer "{PDF_DIR}"')
    print(f'explorer "{FEEDBACK_DIR}"')
    print(f'explorer "{ACCURACY_DASHBOARD_DIR}"')

    return outputs


def main():
    try:
        if len(sys.argv) >= 2:
            provider_summary_path = Path(sys.argv[1])
        else:
            provider_summary_path = find_latest_provider_action_summary()

        build_package(provider_summary_path)

    except Exception as exc:
        print("")
        print("ERROR")
        print("=" * 100)
        print(str(exc))
        sys.exit(1)


if __name__ == "__main__":
    main()