#!/usr/bin/env python3
"""
105_batch_pipeline_with_provider_summary.py

Runs the complete batch workflow:

  100 Batch Audit Pipeline
  101 Batch Executive Dashboard Builder
  104 Provider Action Summary Builder

Input:
  Batch PDF path

Output:
  Batch manifest
  Batch executive dashboard
  Provider-facing action summary

Local-only execution.
"""

from pathlib import Path
import subprocess
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
BATCH_RUNS_DIR = PROJECT_ROOT / "output" / "batch_audit_runs"


def latest_manifest_after(start_time: float) -> Path:
    manifests = sorted(
        BATCH_RUNS_DIR.glob("*/batch_audit_manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    for manifest in manifests:
        if manifest.stat().st_mtime >= start_time:
            return manifest

    if manifests:
        return manifests[0]

    raise FileNotFoundError("No batch_audit_manifest.json found.")


def run_command(command):
    print()
    print("Running:")
    print(" ".join(str(x) for x in command))
    print("-" * 100)

    result = subprocess.run(command, cwd=str(PROJECT_ROOT))

    if result.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {result.returncode}")


def main():
    print()
    print("Batch Pipeline With Provider Action Summary")
    print("=" * 100)

    if len(sys.argv) < 2:
        print("Usage:")
        print('  python scripts\\105_batch_pipeline_with_provider_summary.py "input\\provider_ui_notes\\5_5_2026 A.pdf"')
        sys.exit(1)

    input_pdf = sys.argv[1]
    start_time = time.time()

    run_command([
        sys.executable,
        str(SCRIPTS_DIR / "100_batch_audit_pipeline.py"),
        input_pdf,
    ])

    manifest = latest_manifest_after(start_time)
    run_id = manifest.parent.name

    run_command([
        sys.executable,
        str(SCRIPTS_DIR / "101_batch_executive_dashboard_builder.py"),
        str(manifest),
    ])

    run_command([
        sys.executable,
        str(SCRIPTS_DIR / "104_provider_action_summary_builder.py"),
        str(manifest),
    ])

    print()
    print("Complete Batch Provider Workflow Finished")
    print("=" * 100)
    print(f"Run ID:                  {run_id}")
    print(f"Manifest:                {manifest}")
    print(f"Executive Dashboard TXT: {PROJECT_ROOT / 'output' / 'batch_dashboards' / run_id / 'batch_executive_dashboard.txt'}")
    print(f"Executive Dashboard JSON:{PROJECT_ROOT / 'output' / 'batch_dashboards' / run_id / 'batch_executive_dashboard.json'}")
    print(f"Provider Summary TXT:    {PROJECT_ROOT / 'output' / 'provider_action_summaries' / run_id / 'provider_action_summary.txt'}")
    print(f"Provider Summary JSON:   {PROJECT_ROOT / 'output' / 'provider_action_summaries' / run_id / 'provider_action_summary.json'}")
    print(f"Provider Summary CSV:    {PROJECT_ROOT / 'output' / 'provider_action_summaries' / run_id / 'provider_action_summary.csv'}")
    print()


if __name__ == "__main__":
    main()