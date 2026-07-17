import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews"


DATA_SENTENCE_MAP = {
    "Allergy testing reviewed": "The provider reviewed prior allergy testing results.",
    "Ultrasound reviewed or referenced": "The provider reviewed or referenced ultrasound findings.",
    "Microbiology profile reviewed": "The provider reviewed microbiology results.",
}


RISK_SENTENCE_MAP = {
    "Prescription medication management": "Prescription medication management contributed to the overall complexity of medical decision making.",
    "Intranasal steroid prescribed": "Management included intranasal steroid therapy.",
    "Intranasal antihistamine prescribed": "Management included intranasal antihistamine therapy.",
    "Oral antihistamine prescribed": "Management included oral antihistamine therapy.",
    "Antibiotic management": "Antibiotic therapy was managed during the encounter.",
    "Topical antibiotic management": "Topical antibiotic therapy was managed during the encounter.",
    "Systemic steroid management": "Systemic steroid therapy was managed during the encounter.",
    "Airway compromise risk assessed": "Airway risk was assessed.",
    "Surgical planning or procedural risk discussion": "Procedural planning or surgical risk was addressed.",
}


PROCEDURE_SENTENCE_MAP = {
    "Oropharynx examined": "A focused examination of the oropharynx was documented.",
    "Nasopharynx examined": "The nasopharynx was examined.",
    "Larynx examined": "The larynx was examined.",
    "Turbinates examined": "The nasal turbinates were examined.",
    "Septum examined": "The nasal septum was examined.",
    "Middle meatus examined": "The middle meatus was examined.",
    "Flexible fiberoptic laryngoscopy performed": "Flexible fiberoptic laryngoscopy was performed and documented.",
    "Diagnostic nasal endoscopy performed": "Diagnostic nasal endoscopy was performed and documented.",
    "Balloon sinuplasty or BSD planning documented": "Balloon sinuplasty or related procedural planning was documented.",
}


TERMINOLOGY_MAP = {
    "Allergic rhinitis due to pollen": "allergic rhinitis",
    "Allergic rhinitis": "allergic rhinitis",
    "Gastro-esophageal reflux disease without esophagitis": "gastroesophageal reflux disease",
    "Gastro-esophageal reflux disease": "gastroesophageal reflux disease",
    "Sensorineural hearing loss, bilateral": "bilateral sensorineural hearing loss",
    "Sensorineural hearing loss, unilateral right ear, with unrestricted hearing on the contralateral side": "right unilateral sensorineural hearing loss",
    "Eustachian tube dysfunction, right ear": "right eustachian tube dysfunction",
    "Other Specified Disorders of Eustachian Tube": "eustachian tube dysfunction",
    "Dry mouth, unspecified": "dry mouth",
    "Dry mouth": "dry mouth",
    "Sj?gren syndrome, unspecified": "Sjögren syndrome",
    "Sjögren syndrome, unspecified": "Sjögren syndrome",
    "Nontoxic single thyroid nodule": "thyroid nodule",
    "Localized swelling, mass and lump, neck": "neck mass",
    "Central perforation of tympanic membrane, right ear": "right tympanic membrane perforation",
    "Obstructive sleep apnea (adult) (pediatric)": "obstructive sleep apnea",
    "Tinnitus, bilateral": "bilateral tinnitus",
    "Dyspnea or shortness of breath": "dyspnea",
    "Nasal congestion": "nasal congestion",
    "Epistaxis": "epistaxis",
    "Dysphagia": "dysphagia",
    "Sinusitis": "sinusitis",
    "Chronic sinusitis": "chronic sinusitis",
    "Chronic laryngitis": "chronic laryngitis",
}


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write_text(path: Path, text: str):
    path.write_text(text, encoding="utf-8")


def clean_text(value: str):
    value = value.replace("Sj?gren", "Sjögren")
    value = value.replace("sj?gren", "Sjögren")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def clean_clinical_term(term: str):
    term = clean_text(term)

    term_no_code = re.sub(r"\s*\([A-Z][A-Z0-9.]*\)$", "", term).strip()

    term_no_low_value = re.sub(r",?\s*unspecified$", "", term_no_code, flags=re.IGNORECASE)
    term_no_low_value = re.sub(r"\s+without esophagitis$", "", term_no_low_value, flags=re.IGNORECASE)
    term_no_low_value = re.sub(r"\s+NOS$", "", term_no_low_value, flags=re.IGNORECASE)
    term_no_low_value = re.sub(r"\s+", " ", term_no_low_value).strip()

    if term_no_low_value in TERMINOLOGY_MAP:
        return TERMINOLOGY_MAP[term_no_low_value]

    return term_no_low_value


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
            value = clean_text(line[2:].strip())

            if value and value.lower() != "none identified":
                items.append(value)

    return items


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
    items = [clean_text(x) for x in items if x][:max_items]

    if not items:
        return ""

    if len(items) == 1:
        return items[0]

    if len(items) == 2:
        return f"{items[0]} and {items[1]}"

    return ", ".join(items[:-1]) + f", and {items[-1]}"


def mapped_sentences(items, mapping):
    sentences = []

    for item in items:
        item = clean_text(item)
        sentence = mapping.get(item)

        if not sentence:
            sentence = item
            if not sentence.endswith("."):
                sentence += "."

        if sentence not in sentences:
            sentences.append(sentence)

    return sentences

def supporting_evidence_section(data, risk, procedures):
    evidence = []

    for item in data:
        evidence.append(clean_text(item))

    for item in risk:
        evidence.append(clean_text(item))

    for item in procedures:
        evidence.append(clean_text(item))

    # remove duplicates while preserving order
    seen = set()
    output = []

    for item in evidence:
        key = item.lower()

        if key not in seen:
            seen.add(key)
            output.append(item)

    return output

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

def refine_problem_list(problems):
    refined = []
    seen = set()

    normalized = [clean_text(problem).strip() for problem in problems if problem]

    # If chronic sinusitis is present, suppress generic sinusitis.
    has_chronic_sinusitis = any(
        problem.lower() == "chronic sinusitis" for problem in normalized
    )

    for problem in normalized:
        key = problem.lower()

        if has_chronic_sinusitis and key == "sinusitis":
            continue

        if key not in seen:
            seen.add(key)
            refined.append(problem)

    return refined

def clinical_summary_sentence_engine(problems, data, risk, procedures):
    lines = []

    if problems:
        cleaned_problems = refine_problem_list(
            [clean_clinical_term(problem) for problem in problems]
        )
        lines.append(
            "The patient was evaluated for "
            + sentence_list(cleaned_problems)
            + "."
        )

    lines.extend(mapped_sentences(data, DATA_SENTENCE_MAP))
    lines.extend(mapped_sentences(risk, RISK_SENTENCE_MAP))
    lines.extend(mapped_sentences(procedures, PROCEDURE_SENTENCE_MAP))

    if not lines:
        lines.append(
            "The available justification report did not expose enough discrete clinical evidence for a detailed clinical summary."
        )

    return "\n".join(lines)


def coding_interpretation(item, mdm):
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


def defensibility_discussion(item, procedures):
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
    lines.append(clinical_summary_sentence_engine(problems, data, risk, procedures))
    lines.append("")

    evidence_items = supporting_evidence_section(
        data,
        risk,
        procedures
    )

    lines.append("SUPPORTING EVIDENCE")

    if evidence_items:
        for evidence_item in evidence_items:
            lines.append(f"• {evidence_item}")
    else:
        lines.append("No discrete supporting evidence extracted.")

    lines.append("")
    
    lines.append("CODING INTERPRETATION")
    lines.append(coding_interpretation(item, mdm))
    lines.append("")
    lines.append("DEFENSIBILITY DISCUSSION")
    lines.append(defensibility_discussion(item, procedures))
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

    lines.append("Executive Provider Coding Review - Sentence Engine")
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
        "This report presents provider-facing coding findings using sentence-level clinical phrasing. "
        "It preserves audit conclusions while improving the readability of extracted evidence."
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
        print("python scripts\\108_2_executive_provider_review_sentence_engine.py <provider_action_summary.txt>")
        sys.exit(1)

    provider_summary_path = Path(sys.argv[1])

    if not provider_summary_path.exists():
        print(f"ERROR: Provider action summary not found: {provider_summary_path}")
        sys.exit(1)

    report = build_report(provider_summary_path)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"executive_provider_review_sentence_engine_{timestamp}.txt"
    write_text(output_path, report)

    print("Executive Provider Review Sentence Engine")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {provider_summary_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open report with:")
    print(f'notepad "{output_path}"')


if __name__ == "__main__":
    main()