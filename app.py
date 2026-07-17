#!/usr/bin/env python3
"""
AI PDF Analyzer - Streamlit Provider UI

Primary user experience:
  Batch PDF upload
  Clean provider-facing action summary table

Backend still generates:
  Batch manifest
  Executive dashboard
  Provider action summary JSON/TXT/CSV
"""

from pathlib import Path
import json
import shutil
import subprocess
import sys

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parent
INPUT_PROVIDER_DIR = PROJECT_ROOT / "input" / "provider_ui_notes"
OUTPUT_DIR = PROJECT_ROOT / "output"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"


st.set_page_config(
    page_title="AI PDF Analyzer",
    page_icon="📄",
    layout="wide",
)


def run_command(command):
    return subprocess.run(
        command,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
    )


def save_upload(uploaded_file, target_dir):
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / uploaded_file.name

    with open(target_path, "wb") as f:
        shutil.copyfileobj(uploaded_file, f)

    return target_path


def latest_manifest():
    manifests = sorted(
        (OUTPUT_DIR / "batch_audit_runs").glob("*/batch_audit_manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return manifests[0] if manifests else None


def extract_run_id(stdout):
    for line in stdout.splitlines():
        if line.strip().startswith("Run ID:"):
            return line.split("Run ID:", 1)[1].strip()

    manifest = latest_manifest()
    if manifest:
        return manifest.parent.name

    return None


def download_button(path, label):
    if path.exists():
        st.download_button(
            label=label,
            data=path.read_bytes(),
            file_name=path.name,
            mime="application/octet-stream",
        )


def load_provider_summary(run_id):
    path = OUTPUT_DIR / "provider_action_summaries" / run_id / "provider_action_summary.json"

    if not path.exists():
        return None, path

    return json.loads(path.read_text(encoding="utf-8", errors="ignore")), path


def show_provider_summary(run_id):
    summary, summary_path = load_provider_summary(run_id)

    if not summary:
        st.warning(f"Provider action summary not found: {summary_path}")
        return

    st.subheader("Provider Action Summary")

    c1, c2 = st.columns(2)
    c1.metric("Encounters Reviewed", summary.get("total_encounters_reviewed", 0))
    c2.metric("Recommended Changes", summary.get("actionable_encounters", 0))

    st.caption("Only encounters with recommended changes are shown.")

    action_items = summary.get("action_items", [])

    if not action_items:
        st.success("No recommended coding changes found.")
        return

    table_rows = []

    for item in action_items:
        table_rows.append({
            "Patient": item.get("patient", ""),
            "Encounter ID": item.get("encounter_id", ""),
            "Billed CPT": item.get("billed_cpt", ""),
            "Recommended CPT": item.get("recommended_cpt", ""),
            "Change Type": item.get("change_type", ""),
            "Reason": item.get("reason", ""),
            "Supporting Evidence": " | ".join(item.get("supporting_evidence", [])),
        })

    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    st.divider()

    st.subheader("Patient-Level Details")

    for item in action_items:
        with st.expander(f"{item.get('patient', 'Unknown patient')} — {item.get('change_type', 'Recommended change')}"):
            st.write(f"**Encounter ID:** {item.get('encounter_id', '')}")
            st.write(f"**Billed CPT:** {item.get('billed_cpt', '')}")
            st.write(f"**Recommended CPT:** {item.get('recommended_cpt', '')}")
            st.write(f"**Reason:** {item.get('reason', '')}")

            st.write("**Supporting Evidence:**")
            for evidence in item.get("supporting_evidence", []):
                st.write(f"- {evidence}")


def show_downloads(run_id):
    st.subheader("Downloads")

    provider_dir = OUTPUT_DIR / "provider_action_summaries" / run_id
    dashboard_dir = OUTPUT_DIR / "batch_dashboards" / run_id
    manifest_path = OUTPUT_DIR / "batch_audit_runs" / run_id / "batch_audit_manifest.json"

    c1, c2, c3 = st.columns(3)

    with c1:
        download_button(provider_dir / "provider_action_summary.csv", "Download Provider Summary CSV")
        download_button(provider_dir / "provider_action_summary.txt", "Download Provider Summary TXT")
        download_button(provider_dir / "provider_action_summary.json", "Download Provider Summary JSON")

    with c2:
        download_button(dashboard_dir / "batch_executive_dashboard.txt", "Download Executive Dashboard TXT")
        download_button(dashboard_dir / "batch_executive_dashboard.json", "Download Executive Dashboard JSON")

    with c3:
        download_button(manifest_path, "Download Batch Manifest JSON")


def show_backend_log(stdout, stderr):
    with st.expander("Backend Run Log"):
        st.code(stdout or "")

        if stderr:
            st.warning("Warnings / Errors")
            st.code(stderr)


def batch_pdf_mode():
    st.header("Batch PDF Mode")
    st.write("Upload an office-visit batch PDF. The app will process each patient and show only recommended coding changes.")

    uploaded_pdf = st.file_uploader(
        "Upload batch PDF",
        type=["pdf"],
        key="batch_pdf_upload",
    )

    if uploaded_pdf:
        saved_pdf = save_upload(uploaded_pdf, INPUT_PROVIDER_DIR)
        st.success(f"Uploaded: {saved_pdf}")

        if st.button("Run Audit"):
            with st.spinner("Running audit and building provider summary..."):
                command = [
                    sys.executable,
                    str(SCRIPTS_DIR / "105_batch_pipeline_with_provider_summary.py"),
                    str(saved_pdf),
                ]

                result = run_command(command)

            show_backend_log(result.stdout, result.stderr)

            if result.returncode != 0:
                st.error("Audit failed. Open Backend Run Log for details.")
                return

            run_id = extract_run_id(result.stdout)

            if not run_id:
                st.error("Audit completed, but Run ID could not be detected.")
                return

            st.session_state["latest_run_id"] = run_id
            st.success("Audit complete.")

    run_id = st.session_state.get("latest_run_id")

    if run_id:
        st.divider()
        show_provider_summary(run_id)
        st.divider()
        show_downloads(run_id)


def single_encounter_mode():
    st.header("Single Encounter Mode")
    st.info("Single encounter mode remains available for backend testing. Batch PDF Mode is the preferred provider workflow.")

    uploaded_txt = st.file_uploader(
        "Upload single encounter TXT",
        type=["txt"],
        key="single_txt_upload",
    )

    if uploaded_txt:
        saved_txt = save_upload(uploaded_txt, INPUT_PROVIDER_DIR)

        compatible_path = PROJECT_ROOT / "input" / "notes" / uploaded_txt.name
        compatible_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(saved_txt, compatible_path)

        note_id = compatible_path.stem

        st.success(f"Uploaded: {saved_txt}")

        if st.button("Run Single Encounter Pipeline"):
            with st.spinner("Running single encounter pipeline..."):
                command = [
                    sys.executable,
                    str(SCRIPTS_DIR / "96_unified_audit_defense_pipeline.py"),
                    note_id,
                ]

                result = run_command(command)

            show_backend_log(result.stdout, result.stderr)

            if result.returncode == 0:
                st.success("Single encounter pipeline complete.")
            else:
                st.error("Single encounter pipeline failed.")


def main():
    st.title("AI PDF Analyzer")
    st.caption("Provider-facing local coding audit interface")

    mode = st.sidebar.radio(
        "Mode",
        [
            "Batch PDF Mode",
            "Single Encounter Mode",
        ],
    )

    st.sidebar.divider()
    st.sidebar.write("Project Root")
    st.sidebar.code(str(PROJECT_ROOT))

    if mode == "Batch PDF Mode":
        batch_pdf_mode()
    else:
        single_encounter_mode()


if __name__ == "__main__":
    main()