import re
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "procedure_validation"

PROCEDURE_RULES = {
    "31231": {
        "name": "Diagnostic nasal endoscopy",
        "required_groups": {
            "procedure_performed": [
                "nasal endoscopy",
                "diagnostic nasal endoscopy",
                "rigid nasal endoscopy",
                "flexible nasal endoscopy",
                "endoscope was used",
                "scope was advanced into the nose",
            ],
            "findings_documented": [
                "septum",
                "turbinates",
                "middle meatus",
                "sphenoethmoid recess",
                "polyps",
                "purulence",
                "nasal cavity",
                "nasopharynx",
            ],
        },
    },
    "31575": {
        "name": "Flexible fiberoptic laryngoscopy",
        "required_groups": {
            "procedure_performed": [
                "flexible laryngoscopy",
                "fiberoptic laryngoscopy",
                "flexible fiberoptic laryngoscopy",
                "scope was advanced",
                "laryngoscope was passed",
                "nasopharyngoscope was passed",
            ],
            "findings_documented": [
                "true vocal folds",
                "vocal cords",
                "vocal fold mobility",
                "larynx",
                "supraglottis",
                "glottis",
                "hypopharynx",
                "no masses",
                "no lesions",
            ],
        },
    },
    "92557": {
        "name": "Comprehensive audiometry threshold evaluation and speech recognition",
        "required_groups": {
            "test_performed": [
                "audiogram",
                "audiometry",
                "audiometric evaluation",
                "hearing test",
                "pure tone",
                "speech recognition",
                "word recognition",
            ],
            "interpretation_documented": [
                "sensorineural hearing loss",
                "conductive hearing loss",
                "mixed hearing loss",
                "hearing within normal limits",
                "word recognition",
                "speech discrimination",
                "type a tympanogram",
                "type b tympanogram",
                "type c tympanogram",
            ],
        },
    },
    "96127": {
        "name": "Brief emotional/behavioral assessment",
        "required_groups": {
            "screening_tool": [
                "phq",
                "phq-9",
                "phq9",
                "gad",
                "gad-7",
                "gad7",
                "depression screen",
                "anxiety screen",
                "behavioral assessment",
                "screening tool",
            ],
            "score_or_result": [
                "score",
                "scored",
                "result",
                "results reviewed",
                "positive screen",
                "negative screen",
                "mild depression",
                "moderate depression",
                "severe depression",
                "mild anxiety",
                "moderate anxiety",
                "severe anxiety",
            ],
        },
    },
}


def read_note(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Input note not found: {path}")
    return path.read_text(encoding="utf-8", errors="ignore")


def normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_cpt_codes(text: str):
    codes = re.findall(r"\b\d{5}\b", text)
    return sorted(set(codes))


def find_phrase_evidence(normalized_text: str, phrases):
    found = []
    for phrase in phrases:
        phrase_norm = normalize_text(phrase)
        if phrase_norm in normalized_text:
            found.append(phrase)
    return found


def validate_procedure(cpt_code: str, note_text: str):
    normalized = normalize_text(note_text)
    rule = PROCEDURE_RULES.get(cpt_code)

    if not rule:
        return {
            "cpt": cpt_code,
            "name": "Unknown or unsupported procedure",
            "status": "NO_RULE_AVAILABLE",
            "evidence": [],
            "missing": ["No validation rule currently exists for this CPT code."],
        }

    evidence = []
    missing = []

    for group_name, phrases in rule["required_groups"].items():
        group_evidence = find_phrase_evidence(normalized, phrases)

        if group_evidence:
            evidence.append({
                "requirement": group_name,
                "matches": group_evidence,
            })
        else:
            missing.append(group_name)

    if not missing:
        status = "SUPPORTED"
    elif evidence:
        status = "PARTIALLY_SUPPORTED_REVIEW_NEEDED"
    else:
        status = "DOCUMENTATION_INSUFFICIENT"

    return {
        "cpt": cpt_code,
        "name": rule["name"],
        "status": status,
        "evidence": evidence,
        "missing": missing,
    }


def build_report(note_path: Path, note_text: str, results):
    lines = []

    lines.append("Procedure Validation Engine")
    lines.append("=" * 100)
    lines.append(f"Input note: {note_path}")
    lines.append(f"Run time:   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    if not results:
        lines.append("No CPT procedure codes found in the note.")
        return "\n".join(lines)

    lines.append("Procedure Validation Results")
    lines.append("-" * 100)

    for result in results:
        lines.append("")
        lines.append(f"CPT:    {result['cpt']}")
        lines.append(f"Name:   {result['name']}")
        lines.append(f"Status: {result['status']}")

        lines.append("")
        lines.append("Evidence:")
        if result["evidence"]:
            for item in result["evidence"]:
                lines.append(f"  {item['requirement']}:")
                for match in item["matches"]:
                    lines.append(f"    - {match}")
        else:
            lines.append("  None found.")

        lines.append("")
        lines.append("Missing:")
        if result["missing"]:
            for missing in result["missing"]:
                lines.append(f"  - {missing}")
        else:
            lines.append("  None.")

    lines.append("")
    lines.append("=" * 100)

    final_statuses = [r["status"] for r in results]

    if all(status == "SUPPORTED" for status in final_statuses):
        final_status = "PASS"
    elif any(status == "DOCUMENTATION_INSUFFICIENT" for status in final_statuses):
        final_status = "PROCEDURE_REVIEW_NEEDED"
    elif any(status == "PARTIALLY_SUPPORTED_REVIEW_NEEDED" for status in final_statuses):
        final_status = "PROCEDURE_REVIEW_NEEDED"
    else:
        final_status = "REVIEW_NEEDED"

    lines.append(f"Final Procedure Audit Status: {final_status}")

    return "\n".join(lines)


def main():
    print()
    print("Procedure Validation Engine")
    print("=" * 100)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    note_text = read_note(INPUT_NOTE)
    cpt_codes = extract_cpt_codes(note_text)

    procedure_codes = [code for code in cpt_codes if code in PROCEDURE_RULES]

    if not procedure_codes:
        print()
        print("No supported procedure CPT codes found in note.")
        print("Supported procedure CPTs:")
        for code, rule in PROCEDURE_RULES.items():
            print(f"  {code} - {rule['name']}")
        return

    results = []
    for code in procedure_codes:
        results.append(validate_procedure(code, note_text))

    report = build_report(INPUT_NOTE, note_text, results)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"procedure_validation_report_{timestamp}.txt"
    output_path.write_text(report, encoding="utf-8")

    print(report)
    print()
    print(f"Saved report: {output_path}")


if __name__ == "__main__":
    main()