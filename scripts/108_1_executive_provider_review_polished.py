import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write_text(path: Path, text: str):
    path.write_text(text, encoding="utf-8")


def extract_header_value(text: str, label: str):
    pattern = rf"^{re.escape(label)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def parse_action_items(summary_text: str):
    parts = re.split(r"\nAction Item\s+\d+:\s+", summary_text)
    items = []

    for part in parts[1:]:
        patient_name, _, body = part.partition("\n")
        manifest_match = re.search(r"Manifest:\s*(.+?\.json)", body)

        items.append({
            "patient_name": patient_name.strip(),
            "encounter_id": extract_header_value(body, "Encounter ID"),
            "note_id": extract_header_value(body, "Note ID"),
            "dob": extract_header_value(body, "DOB"),
            "dos": extract_header_value(body, "DOS"),
            "account": extract_header_value(body, "Account"),
            "documented_em": extract_header_value(body, "Documented E/M"),
            "recommended_em": extract_header_value(body, "Recommended E/M"),
            "documented_cpts": extract_header_value(body, "Documented CPTs"),
            "recommended_cpts": extract_header_value(body, "Recommended CPTs"),
            "mdm_overall": extract_header_value(body, "MDM Overall"),
            "modifier_25": extract_header_value(body, "Modifier 25"),
            "change_type": extract_header_value(body, "Change Type"),
            "manifest_path": manifest_match.group(1).strip() if manifest_match else "",
        })

    return items


def find_justification_file(note_id: str):
    folder = PROJECT_ROOT / "output" / "encounter_justifications"
    if not folder.exists():
        return None

    matches = list(folder.glob(f"{note_id}_encounter_justification_*.txt"))
    return max(matches, key=lambda p: p.stat().st_mtime) if matches else None


def extract_section(text: str, heading: str):
    pattern = (
        rf"{re.escape(heading)}\n"
        rf"-+\n"
        rf"(?P<body>.*?)(?=\n[A-Z][A-Za-z /-]+\n-+|\Z)"
    )
    match = re.search(pattern, text, flags=re.DOTALL)
    return match.group("body").strip() if match else ""


def bullet_items(section_text: str):
    items = []
    for line in section_text.splitlines():
        line = line.strip()
        if line.startswith("- "):
            value = line[2:].strip()
            if value and value.lower() != "none identified":
                items.append(clean_display_text(value))
    return items


NORMALIZATION_MAP = {
    "Allergy testing reviewed": "prior allergy testing results were reviewed",
    "Ultrasound reviewed or referenced": "ultrasound findings were reviewed or referenced",
    "Microbiology profile reviewed": "microbiology results were reviewed",
    "Prescription medication management": "prescription medication management contributed to MDM complexity",
    "Intranasal steroid prescribed": "intranasal steroid therapy was prescribed or continued",
    "Intranasal antihistamine prescribed": "intranasal antihistamine therapy was prescribed or continued",
    "Oral antihistamine prescribed": "oral antihistamine therapy was prescribed or continued",
    "Antibiotic management": "antibiotic therapy was managed",
    "Topical antibiotic management": "topical antibiotic therapy was managed",
    "Systemic steroid management": "systemic steroid therapy was managed",
    "Airway compromise risk assessed": "airway risk was assessed",
    "Surgical planning or procedural risk discussion": "procedural planning or surgical risk was addressed",
    "Oropharynx examined": "a focused examination of the oropharynx was documented",
    "Nasopharynx examined": "the nasopharynx was examined",
    "Larynx examined": "the larynx was examined",
    "Turbinates examined": "the nasal turbinates were examined",
    "Septum examined": "the nasal septum was examined",
    "Middle meatus examined": "the middle meatus was examined",
    "Flexible fiberoptic laryngoscopy performed": "flexible fiberoptic laryngoscopy was performed and documented",
    "Diagnostic nasal endoscopy performed": "diagnostic nasal endoscopy was performed and documented",
}


def clean_display_text(value: str):
    value = value.replace("Sj?gren", "Sjögren")
    value = value.replace("sj?gren", "Sjögren")
    value = re.sub(r"\s+", " ", value).strip()
    return NORMALIZATION_MAP.get(value, value)


def parse_mdm(section_text: str):
    mdm = {}
    for line in section_text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            mdm[key.strip().lower()] = value.strip()
    return mdm


def code_level(code: str):
    try:
        return int(str(code).strip()[-1])
    except Exception:
        return None


def sentence_list(items, max_items=5):
    items = [clean_display_text(x) for x in items if x][:max_items]

    if not items:
        return ""

    if len(items) == 1:
        return items[0]

    if len(items) == 2:
        return f"{items[0]} and {items[1]}"

    return ", ".join(items[:-1]) + f", and {items[-1]}"


def audit_finding(item):
    documented = item["documented_em"]
    recommended = item["recommended_em"]
    modifier = item["modifier_25"].upper()

    if documented != recommended:
        doc_level = code_level(documented)
        rec_level = code_level(recommended)

        if doc_level is not None and rec_level is not None:
            if rec_level > doc_level:
                return "Potential undercoding of E/M level"
            if rec_level < doc_level:
                return "Potential overcoding / compliance review"

        return "E/M discrepancy review"

    if modifier == "REVIEW":
        return "Modifier -25 review"

    if modifier == "NOT_SUPPORTED":
        return "Modifier -25 not supported"

    return "No E/M level change recommended"


def clinical_summary_polished(problems, data, risk, procedures):
    lines = []

    if problems:
        lines.append(
            "The patient was evaluated for "
            + sentence_list(problems)
            + "."
        )

    if data:
        lines.append(
            "The provider reviewed or considered "
            + sentence_list(data)
            + "."
        )

    if risk:
        lines.append(
            "Management included "
            + sentence_list(risk)
            + "."
        )

    if procedures:
        lines.append(
            "Same-day procedural documentation included "
            + sentence_list(procedures)
            + "."
        )

    if not lines:
        lines.append(
            "The available justification report did not expose enough discrete clinical evidence for a detailed clinical summary."
        )

    return "\n".join(lines)


def coding_interpretation_polished(item, mdm):
    documented = item["documented_em"]
    recommended = item["recommended_em"]

    overall = mdm.get("overall") or item["mdm_overall"]
    problems_level = mdm.get("problems", "not specified")
    data_level = mdm.get("data", "not specified")
    risk_level = mdm.get("risk", "not specified")

    lines = []

    lines.append(
        f"The extracted MDM profile was Problems: {problems_level}, Data: {data_level}, Risk: {risk_level}, Overall: {overall}."
    )

    if overall.upper() == "MODERATE":
        lines.append(
            "This is consistent with moderate medical decision making when at least two MDM elements support moderate complexity."
        )
    elif overall.upper() == "LOW":
        lines.append(
            "This is most consistent with low medical decision making based on the currently extracted evidence."
        )
    elif overall.upper() == "HIGH":
        lines.append(
            "This may support high medical decision making only if the high-complexity elements are clearly documented and attributable to the encounter."
        )

    if documented == recommended:
        lines.append(
            f"The documented E/M code {documented} matches the evidence-supported recommendation."
        )
    else:
        doc_level = code_level(documented)
        rec_level = code_level(recommended)

        if doc_level is not None and rec_level is not None and rec_level > doc_level:
            lines.append(
                f"Because the documented E/M code was {documented} and the extracted MDM supports {recommended}, this encounter should be reviewed for possible undercoding."
            )
        elif doc_level is not None and rec_level is not None and rec_level < doc_level:
            lines.append(
                f"Because the documented E/M code was {documented} and the extracted MDM supports {recommended}, this encounter should be reviewed for possible overcoding or insufficient support."
            )
        else:
            lines.append(
                f"The documented E/M code {documented} differs from the recommended E/M code {recommended}, so manual review is appropriate."
            )

    return "\n".join(lines)


def defensibility_polished(item, procedures):
    documented = item["documented_em"]
    recommended = item["recommended_em"]
    modifier = item["modifier_25"].upper()

    lines = []

    if documented != recommended:
        doc_level = code_level(documented)
        rec_level = code_level(recommended)

        if doc_level is not None and rec_level is not None and rec_level > doc_level:
            lines.append(
                f"{recommended} appears more defensible than {documented} if the documented problems, data, and management risk are accurate and clearly supported in the note."
            )
        elif doc_level is not None and rec_level is not None and rec_level < doc_level:
            lines.append(
                f"{documented} may be difficult to defend unless additional MDM support exists in the note but was not captured by the current extraction."
            )

    if procedures:
        if modifier == "SUPPORTED":
            lines.append(
                "Modifier -25 appears supportable because the audit output identified separately identifiable E/M work in addition to the same-day procedure."
            )
        elif modifier == "REVIEW":
            lines.append(
                "Modifier -25 should be manually reviewed because a same-day procedure or procedure-like service was identified, but separately identifiable E/M support requires confirmation."
            )
        elif modifier == "NOT_SUPPORTED":
            lines.append(
                "Modifier -25 is not currently supported. The note should clearly distinguish the cognitive E/M work from the procedure before modifier -25 is used."
            )

    if not lines:
        lines.append(
            "The encounter appears aligned with the current coding recommendation based on the extracted evidence."
        )

    return "\n".join(lines)


def provider_recommendation(item):
    finding = audit_finding(item)
    documented = item["documented_em"]
    recommended = item["recommended_em"]

    if "undercoding" in finding.lower():
        return f"Review whether the documentation supports increasing the E/M code from {documented} to {recommended}."
    if "overcoding" in finding.lower():
        return f"Review whether the E/M code should remain {documented} or be reduced to {recommended} for compliance."
    if "modifier" in finding.lower():
        return "Review modifier -25 support and confirm that the E/M service is significant and separately identifiable from the same-day procedure."
    return "No E/M level change is recommended based on the current extracted evidence."


def build_patient_review(item):
    justification_path = find_justification_file(item["note_id"])

    if not justification_path:
        return (
            f"Patient: {item['patient_name']}\n"
            + "-" * 100
            + "\nNo encounter justification report found.\n"
        )

    text = read_text(justification_path)

    problems = bullet_items(extract_section(text, "Problems Addressed"))
    procedures = bullet_items(extract_section(text, "Procedure Documentation"))
    data = bullet_items(extract_section(text, "Data Reviewed"))
    risk = bullet_items(extract_section(text, "Risk"))
    mdm = parse_mdm(extract_section(text, "MDM Assessment"))

    lines = []

    lines.append(f"Patient: {item['patient_name']}")
    lines.append("-" * 100)
    lines.append(f"DOB:               {item['dob']}")
    lines.append(f"DOS:               {item['dos']}")
    lines.append(f"Encounter ID:      {item['encounter_id']}")
    lines.append(f"Note ID:           {item['note_id']}")
    lines.append("")
    lines.append("AUDIT FINDING")
    lines.append(audit_finding(item))
    lines.append("")
    lines.append("CURRENT CODING")
    lines.append(f"E/M:               {item['documented_em']}")
    lines.append(f"CPTs:              {item['documented_cpts']}")
    lines.append("")
    lines.append("RECOMMENDED CODING")
    lines.append(f"E/M:               {item['recommended_em']}")
    lines.append(f"CPTs:              {item['recommended_cpts']}")
    lines.append("")
    lines.append("CLINICAL SUMMARY")
    lines.append(clinical_summary_polished(problems, data, risk, procedures))
    lines.append("")
    lines.append("CODING INTERPRETATION")
    lines.append(coding_interpretation_polished(item, mdm))
    lines.append("")
    lines.append("DEFENSIBILITY DISCUSSION")
    lines.append(defensibility_polished(item, procedures))
    lines.append("")
    lines.append("PROVIDER RECOMMENDATION")
    lines.append(provider_recommendation(item))
    lines.append("")
    lines.append("EVIDENCE SOURCES")
    lines.append(f"- Encounter Justification: {justification_path}")
    if item.get("manifest_path"):
        lines.append(f"- Manifest: {item['manifest_path']}")

    return "\n".join(lines)


def build_report(provider_summary_path: Path):
    summary_text = read_text(provider_summary_path)
    items = parse_action_items(summary_text)

    run_id = extract_header_value(summary_text, "Run ID")
    batch_id = extract_header_value(summary_text, "Batch ID")
    source_file = extract_header_value(summary_text, "Source File")

    lines = []
    lines.append("Executive Provider Coding Review - Polished Narrative")
    lines.append("=" * 100)
    lines.append(f"Created:                   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Run ID:                    {run_id}")
    lines.append(f"Batch ID:                  {batch_id}")
    lines.append(f"Source File:               {source_file}")
    lines.append(f"Source Provider Summary:   {provider_summary_path}")
    lines.append(f"Reviewed Action Items:     {len(items)}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append(
        "This report presents provider-facing coding findings in a polished narrative format. "
        "It preserves the audit conclusions from the provider action summary while using encounter justification reports for clinical evidence."
    )
    lines.append("")

    for idx, item in enumerate(items, start=1):
        lines.append(f"Review Item {idx}")
        lines.append(build_patient_review(item))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main():
    ensure_dirs()

    if len(sys.argv) < 2:
        print("Usage:")
        print("python scripts\\108_1_executive_provider_review_polished.py <provider_action_summary.txt>")
        sys.exit(1)

    provider_summary_path = Path(sys.argv[1])

    if not provider_summary_path.exists():
        print(f"ERROR: Provider action summary not found: {provider_summary_path}")
        sys.exit(1)

    report = build_report(provider_summary_path)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"executive_provider_review_polished_{timestamp}.txt"
    write_text(output_path, report)

    print("Executive Provider Review Polished Narrative")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {provider_summary_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open report with:")
    print(f'notepad "{output_path}"')


if __name__ == "__main__":
    main()
