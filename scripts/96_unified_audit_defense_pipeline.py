from pathlib import Path
import subprocess
import sys
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]


PIPELINE_STEPS = [
    ("87 Unified Audit Engine", "87_unified_audit_engine.py", "input_note_path", False),
    ("88 Audit Result Manifest", "88_audit_result_manifest.py", "note_id", True),
    ("89 PubMed Connector Foundation", "89_pubmed_connector_foundation.py", "note_id", True),
    ("90 Clinical Evidence Retriever", "90_clinical_evidence_retriever.py", "note_id", True),
    ("91 Documentation Improvement Engine", "91_documentation_improvement_engine.py", "note_id", True),
    ("92 Defense Packet Builder TXT", "92_defense_packet_builder.py", "note_id", True),
    ("93 Defense Packet PDF Export", "93_defense_packet_pdf_export.py", "note_id", True),
    ("94 Audit Binder Builder TXT", "94_audit_binder_builder.py", "note_id", True),
    ("95 Audit Binder PDF Export", "95_audit_binder_pdf_export.py", "note_id", True),
]


def print_header(title):
    print()
    print(title)
    print("=" * 100)


def build_argument(argument_type, note_id):
    if argument_type == "input_note_path":
        return str(Path("input") / "notes" / f"{note_id}.txt")

    return note_id


def run_step(label, script_name, argument_type, note_id, required):
    script_path = PROJECT_ROOT / "scripts" / script_name

    print()
    print(f"Running: {label}")
    print("-" * 100)
    print(f"Script: {script_path}")

    if not script_path.exists():
        print(f"FAIL: Missing script: {script_path}")
        return False if required else True

    cmd = [
        sys.executable,
        str(script_path),
        build_argument(argument_type, note_id),
    ]

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        text=True,
        capture_output=True,
    )

    if result.stdout:
        print(result.stdout)

    if result.stderr:
        print("STDERR:")
        print(result.stderr)

    if result.returncode != 0:
        if required:
            print(f"FAIL: {label} exited with code {result.returncode}")
            return False

        print(f"WARNING: {label} exited with code {result.returncode}, but pipeline will continue.")
        print(
            "Reason: This step is optional or may contain legacy dashboard/report behavior "
            "while still producing usable core audit outputs."
        )
        return True

    print(f"PASS: {label}")
    return True


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python scripts\\96_unified_audit_defense_pipeline.py test_note_001")
        sys.exit(1)

    note_id = sys.argv[1].strip()

    print_header("Unified Audit Defense Pipeline")
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Note ID:       {note_id}")
    print(f"Started:       {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    print()
    print("Guardrail")
    print("-" * 100)
    print("PubMed literature may support clinical evidence, medical necessity, and documentation coaching.")
    print("PubMed literature must NOT determine CPT coding, ICD coding, E/M level selection, Modifier 25 decisions, or billing decisions.")

    passed = []
    failed = []

    for label, script_name, argument_type, required in PIPELINE_STEPS:
        ok = run_step(
            label=label,
            script_name=script_name,
            argument_type=argument_type,
            note_id=note_id,
            required=required,
        )

        if ok:
            passed.append(label)
        else:
            failed.append(label)
            break

    print_header("Unified Audit Defense Pipeline Complete")

    print("Completed Steps:")
    for item in passed:
        print(f"- {item}")

    if failed:
        print()
        print("Failed Steps:")
        for item in failed:
            print(f"- {item}")
        print()
        print("Pipeline stopped at first required failure.")
        sys.exit(1)

    print()
    print("Status: PASS")
    print()
    print("Expected final package outputs:")
    print(f"- output\\defense_packets\\{note_id}_defense_packet_*.txt")
    print(f"- output\\defense_packets_pdf\\{note_id}_defense_packet_*.pdf")
    print(f"- output\\audit_binders\\{note_id}_audit_binder_*.txt")
    print(f"- output\\audit_binders_pdf\\{note_id}_audit_binder_*.pdf")
    print(f"- output\\manifests\\{note_id}_manifest.json")
    print(f"- output\\pubmed_profiles\\{note_id}_pubmed_profile.json")
    print(f"- output\\evidence_packets\\{note_id}_evidence_packet.json")


if __name__ == "__main__":
    main()