import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent

VALIDATION_SCRIPT = PROJECT_ROOT / "106_provider_accuracy_validation.py"
SCORECARD_SCRIPT = PROJECT_ROOT / "107_provider_accuracy_scorecard.py"
DASHBOARD_SCRIPT = PROJECT_ROOT / "108_provider_accuracy_dashboard.py"


def run_script(script_path):
    print()
    print("=" * 70)
    print(f"RUNNING: {script_path.name}")
    print("=" * 70)

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=str(PROJECT_ROOT)
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"{script_path.name} failed with exit code "
            f"{result.returncode}"
        )


def main():
    print()
    print("PROVIDER ACCURACY WORKFLOW")
    print("-" * 70)

    scripts = [
        VALIDATION_SCRIPT,
        SCORECARD_SCRIPT,
        DASHBOARD_SCRIPT,
    ]

    for script in scripts:

        if not script.exists():
            raise FileNotFoundError(
                f"Missing script:\n{script}"
            )

        run_script(script)

    print()
    print("=" * 70)
    print("WORKFLOW COMPLETED SUCCESSFULLY")
    print("=" * 70)

    print()
    print("Generated:")
    print("  • Validation CSV")
    print("  • Accuracy Scorecard")
    print("  • Accuracy Dashboard")


if __name__ == "__main__":
    main()