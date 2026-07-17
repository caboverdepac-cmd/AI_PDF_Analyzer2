import sqlite3
import subprocess
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"


CHECK_SCRIPTS = [
    "20_kb_run_status.py",
    "19_validate_kb_integrity.py",
    "25_check_embeddings.py",
    "32_kb_document_dashboard.py",
    "21_scale_readiness_check.py",
]


def run_script(script_name):
    script_path = SCRIPTS_DIR / script_name

    if not script_path.exists():
        return {
            "script": script_name,
            "status": "MISSING",
            "returncode": None,
            "output": f"Script not found: {script_path}",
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

    status = "PASS" if result.returncode == 0 else "FAIL"

    return {
        "script": script_name,
        "status": status,
        "returncode": result.returncode,
        "output": output.strip(),
    }


def get_basic_database_counts():
    if not DB_PATH.exists():
        return {
            "database_exists": False,
            "counts": {},
        }

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    counts = {}

    cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    tables = [row[0] for row in cur.fetchall()]

    for table in tables:
        try:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            counts[table] = cur.fetchone()[0]
        except sqlite3.Error:
            counts[table] = "ERROR"

    conn.close()

    return {
        "database_exists": True,
        "counts": counts,
    }


def write_report(results, db_summary):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"pipeline_health_check_{timestamp}.txt"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("LOCAL AI CODING KB PIPELINE HEALTH CHECK\n")
        f.write("=" * 70 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"Project root: {PROJECT_ROOT}\n")
        f.write(f"Database: {DB_PATH}\n\n")

        f.write("DATABASE SUMMARY\n")
        f.write("-" * 70 + "\n")

        if not db_summary["database_exists"]:
            f.write("Database exists: NO\n\n")
        else:
            f.write("Database exists: YES\n")
            for table, count in db_summary["counts"].items():
                f.write(f"{table}: {count}\n")
            f.write("\n")

        f.write("SCRIPT CHECK SUMMARY\n")
        f.write("-" * 70 + "\n")
        for result in results:
            f.write(
                f"{result['script']}: {result['status']} "
                f"(return code: {result['returncode']})\n"
            )

        f.write("\n\nFULL SCRIPT OUTPUTS\n")
        f.write("=" * 70 + "\n")

        for result in results:
            f.write("\n")
            f.write(result["script"] + "\n")
            f.write("-" * 70 + "\n")
            f.write(result["output"] + "\n")

    return report_path


def main():
    print()
    print("Local AI Coding KB Pipeline Health Check")
    print("=" * 70)

    db_summary = get_basic_database_counts()

    if not db_summary["database_exists"]:
        print(f"FAIL: Database not found: {DB_PATH}")
        return

    print(f"Database found: {DB_PATH}")
    print()

    results = []

    for script_name in CHECK_SCRIPTS:
        print(f"Running: {script_name}")
        result = run_script(script_name)
        results.append(result)
        print(f"  Status: {result['status']}")
        print()

    report_path = write_report(results, db_summary)

    pass_count = sum(1 for r in results if r["status"] == "PASS")
    fail_count = sum(1 for r in results if r["status"] == "FAIL")
    missing_count = sum(1 for r in results if r["status"] == "MISSING")

    print("Pipeline Health Summary")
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