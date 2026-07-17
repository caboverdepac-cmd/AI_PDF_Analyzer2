import re
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "modifier_validation"

E_M_CODES = {
    "99202", "99203", "99204", "99205",
    "99211", "99212", "99213", "99214", "99215",
}

PROCEDURE_CODES = {
    "31231": "Diagnostic nasal endoscopy",
    "31575": "Flexible fiberoptic laryngoscopy",
    "92557": "Comprehensive audiometry",
    "96127": "Brief emotional/behavioral assessment",
}

MODIFIER_PATTERNS = {
    "25": [r"\bmodifier\s*25\b", r"\bmod\s*25\b", r"\b-25\b", r"\b25 modifier\b"],
    "59": [r"\bmodifier\s*59\b", r"\bmod\s*59\b", r"\b-59\b", r"\b59 modifier\b"],
    "XU": [r"\bmodifier\s*xu\b", r"\bmod\s*xu\b", r"\b-xu\b", r"\bxu modifier\b"],
}

SUPPORT_TERMS = {
    "25": {
        "separate_em_service": [
            "separately identifiable",
            "significant separate",
            "separate evaluation",
            "separate e/m",
            "separate assessment",
            "separate management",
        ],
        "history_or_hpi": [
            "history of present illness",
            "hpi",
            "chief complaint",
            "patient presents",
            "symptoms",
        ],
        "exam": [
            "physical exam",
            "exam",
            "constitutional",
            "ears",
            "nose",
            "mouth",
            "throat",
            "neck",
        ],
        "assessment_plan": [
            "assessment",
            "plan",
            "impression",
            "diagnosis",
            "recommend",
            "follow up",
        ],
        "procedure_documented": [
            "procedure",
            "nasal endoscopy",
            "flexible laryngoscopy",
            "laryngoscopy",
            "audiogram",
            "screening",
        ],
    },
    "59": {
        "distinct_service": [
            "distinct procedural service",
            "separate procedure",
            "different site",
            "different lesion",
            "different structure",
            "separate encounter",
            "separate session",
            "independent procedure",
        ],
    },
    "XU": {
        "unusual_non_overlapping": [
            "unusual non-overlapping service",
            "non overlapping service",
            "non-overlapping service",
            "separate practitioner",
            "separate anatomic site",
            "separate organ system",
            "does not overlap",
            "independent service",
        ],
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
    return sorted(set(re.findall(r"\b\d{5}\b", text)))


def detect_modifiers(text: str):
    normalized = normalize_text(text)
    found = []

    for modifier, patterns in MODIFIER_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, normalized, flags=re.IGNORECASE):
                found.append(modifier)
                break

    return sorted(set(found))


def find_terms(normalized_text: str, terms):
    matches = []
    for term in terms:
        if normalize_text(term) in normalized_text:
            matches.append(term)
    return matches


def has_em_code(cpt_codes):
    return any(code in E_M_CODES for code in cpt_codes)


def has_procedure_code(cpt_codes):
    return any(code in PROCEDURE_CODES for code in cpt_codes)


def validate_modifier_25(note_text: str, cpt_codes):
    normalized = normalize_text(note_text)
    evidence = []
    missing = []

    if not has_em_code(cpt_codes):
        missing.append("No E/M code found.")
    else:
        evidence.append("E/M code found.")

    procedure_codes = [code for code in cpt_codes if code in PROCEDURE_CODES]
    if not procedure_codes:
        missing.append("No supported procedure code found.")
    else:
        evidence.append("Procedure code found: " + ", ".join(procedure_codes))

    for requirement, terms in SUPPORT_TERMS["25"].items():
        matches = find_terms(normalized, terms)
        if matches:
            evidence.append(f"{requirement}: " + "; ".join(matches))
        else:
            missing.append(requirement)

    if has_em_code(cpt_codes) and procedure_codes and len(evidence) >= 5:
        status = "SUPPORTED_REVIEW"
    elif has_em_code(cpt_codes) and procedure_codes:
        status = "PARTIALLY_SUPPORTED_REVIEW_NEEDED"
    else:
        status = "DOCUMENTATION_INSUFFICIENT"

    return {
        "modifier": "25",
        "status": status,
        "evidence": evidence,
        "missing": missing,
    }


def validate_modifier_59(note_text: str):
    normalized = normalize_text(note_text)
    evidence = []
    missing = []

    for requirement, terms in SUPPORT_TERMS["59"].items():
        matches = find_terms(normalized, terms)
        if matches:
            evidence.append(f"{requirement}: " + "; ".join(matches))
        else:
            missing.append(requirement)

    if evidence:
        status = "SUPPORTED_REVIEW"
    else:
        status = "REVIEW_NEEDED"

    return {
        "modifier": "59",
        "status": status,
        "evidence": evidence,
        "missing": missing,
    }


def validate_modifier_xu(note_text: str):
    normalized = normalize_text(note_text)
    evidence = []
    missing = []

    for requirement, terms in SUPPORT_TERMS["XU"].items():
        matches = find_terms(normalized, terms)
        if matches:
            evidence.append(f"{requirement}: " + "; ".join(matches))
        else:
            missing.append(requirement)

    if evidence:
        status = "SUPPORTED_REVIEW"
    else:
        status = "REVIEW_NEEDED"

    return {
        "modifier": "XU",
        "status": status,
        "evidence": evidence,
        "missing": missing,
    }


def infer_modifier_25_needed(cpt_codes):
    return has_em_code(cpt_codes) and has_procedure_code(cpt_codes)


def build_report(note_path: Path, cpt_codes, detected_modifiers, inferred_reviews, results):
    lines = []

    lines.append("Modifier Validation Engine")
    lines.append("=" * 100)
    lines.append(f"Input note: {note_path}")
    lines.append(f"Run time:   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("Detected CPT Codes")
    lines.append("-" * 100)
    if cpt_codes:
        for code in cpt_codes:
            label = PROCEDURE_CODES.get(code, "E/M code" if code in E_M_CODES else "Other CPT")
            lines.append(f"{code:<8} {label}")
    else:
        lines.append("No CPT codes found.")

    lines.append("")
    lines.append("Detected Modifiers")
    lines.append("-" * 100)
    if detected_modifiers:
        for modifier in detected_modifiers:
            lines.append(f"-{modifier}")
    else:
        lines.append("No explicit modifiers detected.")

    lines.append("")
    lines.append("Inferred Modifier Review Triggers")
    lines.append("-" * 100)
    if inferred_reviews:
        for item in inferred_reviews:
            lines.append(item)
    else:
        lines.append("No inferred modifier review triggers found.")

    lines.append("")
    lines.append("Modifier Validation Results")
    lines.append("-" * 100)

    if not results:
        lines.append("No modifier validation results generated.")
    else:
        for result in results:
            lines.append("")
            lines.append(f"Modifier: -{result['modifier']}")
            lines.append(f"Status:   {result['status']}")

            lines.append("")
            lines.append("Evidence:")
            if result["evidence"]:
                for item in result["evidence"]:
                    lines.append(f"  - {item}")
            else:
                lines.append("  None found.")

            lines.append("")
            lines.append("Missing / Review Items:")
            if result["missing"]:
                for item in result["missing"]:
                    lines.append(f"  - {item}")
            else:
                lines.append("  None.")

    lines.append("")
    lines.append("=" * 100)

    statuses = [r["status"] for r in results]

    if not results:
        final_status = "NO_MODIFIER_REVIEW_NEEDED"
    elif any(status in {"DOCUMENTATION_INSUFFICIENT", "REVIEW_NEEDED"} for status in statuses):
        final_status = "MODIFIER_REVIEW_NEEDED"
    elif any(status == "PARTIALLY_SUPPORTED_REVIEW_NEEDED" for status in statuses):
        final_status = "MODIFIER_REVIEW_NEEDED"
    else:
        final_status = "PASS_WITH_MODIFIER_REVIEW_SUPPORTED"

    lines.append(f"Final Modifier Audit Status: {final_status}")

    return "\n".join(lines)


def main():
    print()
    print("Modifier Validation Engine")
    print("=" * 100)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    note_text = read_note(INPUT_NOTE)
    cpt_codes = extract_cpt_codes(note_text)
    detected_modifiers = detect_modifiers(note_text)

    inferred_reviews = []
    results = []

    if infer_modifier_25_needed(cpt_codes):
        inferred_reviews.append("E/M code plus procedure code found: modifier -25 review should be considered.")

    modifiers_to_review = set(detected_modifiers)

    if infer_modifier_25_needed(cpt_codes):
        modifiers_to_review.add("25")

    for modifier in sorted(modifiers_to_review):
        if modifier == "25":
            results.append(validate_modifier_25(note_text, cpt_codes))
        elif modifier == "59":
            results.append(validate_modifier_59(note_text))
        elif modifier == "XU":
            results.append(validate_modifier_xu(note_text))

    report = build_report(
        note_path=INPUT_NOTE,
        cpt_codes=cpt_codes,
        detected_modifiers=detected_modifiers,
        inferred_reviews=inferred_reviews,
        results=results,
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"modifier_validation_report_{timestamp}.txt"
    output_path.write_text(report, encoding="utf-8")

    print(report)
    print()
    print(f"Saved report: {output_path}")


if __name__ == "__main__":
    main()