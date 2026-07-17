import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

MENU = {
    "1": ("KB Document Dashboard", "32_kb_document_dashboard.py"),
    "2": ("Embedding Coverage Report", "37_embedding_coverage_report.py"),
    "3": ("Embed Missing Rows", "38_embed_missing_rows.py"),
    "4": ("Semantic KB Search", "40_semantic_kb_search.py"),
    "5": ("Semantic Answer", "41_semantic_answer.py"),
    "6": ("Chunk Quality Audit", "53_chunk_quality_audit.py"),
    "7": ("Context Builder", "55_context_builder.py"),
    "8": ("RAG Answer v2", "56_rag_answer_v2.py"),
    "9": ("MDM Scoring Engine", "57_mdm_scoring_engine.py"),
    "10": ("CPT Recommendation Engine", "58_cpt_recommendation_engine.py"),
    "11": ("Batch Audit Folder", "61_batch_audit_folder.py"),
    "12": ("ICD Recommendation Engine", "65_icd_recommendation_engine.py"),
    "13": ("Enhanced Coding Audit Engine", "66_enhanced_coding_audit_engine.py"),
    "14": ("Procedure Validation Engine", "67_procedure_validation_engine.py"),
    "15": ("Modifier Validation Engine", "68_modifier_validation_engine.py"),
    "16": ("Unified Encounter Audit Engine", "69_unified_encounter_audit.py"),
    "17": ("Batch Unified Audit Engine", "70_batch_unified_audit.py"),
    "18": ("Provider Analytics Engine", "71_provider_analytics_engine.py"),
    "19": ("Audit API Test Runner", "72_test_audit_api.py"),
    "20": ("Analytics API Test Runner", "73_test_analytics_api.py"),
    "21": ("CPT Explanation Engine", "74_cpt_explanation_engine.py"),
}

def clear_screen():
    try:
        subprocess.run("cls", shell=True)
    except Exception:
        pass

def run_script(script_name):
    script_path = SCRIPTS_DIR / script_name

    if not script_path.exists():
        print()
        print("ERROR: Script not found:")
        print(script_path)
        print()
        input("Press Enter to return to the launcher...")
        return

    print()
    print("=" * 100)
    print(f"Running: {script_name}")
    print("=" * 100)
    print()

    try:
        subprocess.run([sys.executable, str(script_path)], cwd=str(PROJECT_ROOT))
    except KeyboardInterrupt:
        print()
        print("Script interrupted by user.")
    except Exception as exc:
        print()
        print(f"ERROR running script: {exc}")

    print()
    input("Press Enter to return to the launcher...")

def show_menu():
    clear_screen()
    print()
    print("AI_PDF_Analyzer Project Launcher")
    print("=" * 100)
    print(f"Project root: {PROJECT_ROOT}")
    print()

    for key, value in MENU.items():
        label, script_name = value
        print(f"{key:>2} - {label}")

    print()
    print("Q  - Quit")
    print()

def main():
    while True:
        show_menu()
        choice = input("Select an option: ").strip().lower()

        if choice == "q":
            print()
            print("Exiting launcher.")
            break

        if choice not in MENU:
            print()
            print("Invalid option.")
            input("Press Enter to try again...")
            continue

        _, script_name = MENU[choice]
        run_script(script_name)

if __name__ == "__main__":
    main()