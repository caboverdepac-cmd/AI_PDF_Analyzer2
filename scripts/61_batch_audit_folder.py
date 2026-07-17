import re
import csv
from pathlib import Path
from datetime import datetime

INPUT_DIR = Path(__file__).resolve().parent.parent / "input" / "notes"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output" / "batch_audits"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OFFICE_OUTPATIENT_MDM_MAP = {
    "new": {
        "Straightforward": "99202",
        "Low": "99203",
        "Moderate": "99204",
        "High": "99205",
    },
    "established": {
        "Straightforward": "99212",
        "Low": "99213",
        "Moderate": "99214",
        "High": "99215",
    },
}

E_M_CODES = {
    "99202", "99203", "99204", "99205",
    "99212", "99213", "99214", "99215",
}

PROCEDURE_CODES = {
    "31231": "Diagnostic nasal endoscopy",
    "31575": "Flexible laryngoscopy",
    "92557": "Comprehensive audiometry",
    "92567": "Tympanometry",
    "69210": "Cerumen removal",
    "96127": "Brief emotional/behavioral assessment",
}

PROCEDURE_SUPPORT_KEYWORDS = {
    "31231": [
        "diagnostic nasal endoscopy",
        "nasal endoscopy",
        "flexible endoscope",
        "nasopharynx",
        "middle turbinate",
        "inferior turbinate",
        "nasal cavities",
    ],
    "31575": [
        "flexible laryngoscopy",
        "laryngoscopy",
        "vocal cords",
        "larynx",
        "hypopharynx",
    ],
    "92557": [
        "audiogram",
        "comprehensive audiogram",
        "pure tone",
        "speech discrimination",
    ],
    "92567": [
        "tympanogram",
        "tympanometry",
    ],
    "69210": [
        "cerumen removal",
        "impacted cerumen",
        "curette",
        "microscope",
        "suction",
    ],
    "96127": [
        "phq",
        "gad",
        "brief emotional",
        "behavioral assessment",
        "depression screening",
    ],
}

ICD_PATTERN = re.compile(r"\b[A-Z][0-9]{2}(?:\.[A-Z0-9]{1,4})?\b")
CPT_PATTERN = re.compile(r"\b[0-9]{5}\b")

NON_CLINICAL_NUMBER_CODES = {
    "23434",
    "23556",
}

PROBLEM_PATTERNS = {
    "self_limited_or_minor": [
        r"\bself[- ]limited\b",
        r"\bminor problem\b",
        r"\bcerumen\b",
    ],
    "stable_chronic": [
        r"\bstable chronic\b",
        r"\bchronic .* stable\b",
        r"\bwell controlled\b",
    ],
    "acute_uncomplicated": [
        r"\bacute uncomplicated\b",
        r"\buncomplicated\b",
        r"\botitis externa\b",
        r"\botitis media\b",
        r"\bpharyngitis\b",
        r"\btonsillitis\b",
        r"\bepistaxis\b",
    ],
    "chronic_exacerbation_or_progression": [
        r"\bchronic\b",
        r"\blongstanding\b",
        r"\bworsened\b",
        r"\bworsening\b",
        r"\bfluctuates seasonally\b",
        r"\bpersistent\b",
        r"\bnot controlled\b",
        r"\buncontrolled\b",
        r"\bprogression\b",
        r"\bfailed\b",
        r"\binadequate response\b",
    ],
    "undiagnosed_new_problem": [
        r"\bnew problem\b",
        r"\bundiagnosed\b",
        r"\buncertain prognosis\b",
        r"\bworkup\b",
        r"\bfurther evaluation\b",
    ],
    "acute_complicated": [
        r"\bacute complicated\b",
        r"\bcomplicated\b",
        r"\babscess\b",
        r"\bdeep neck infection\b",
        r"\bairway compromise\b",
        r"\bsevere infection\b",
    ],
    "threat_to_life_or_function": [
        r"\bthreat to life\b",
        r"\bthreat to bodily function\b",
        r"\bairway obstruction\b",
        r"\bstridor\b",
        r"\brespiratory distress\b",
        r"\bmalignancy\b",
        r"\bcancer\b",
    ],
}

DATA_PATTERNS = {
    "review_external_note": [
        r"\breviewed .* note\b",
        r"\breviewed external\b",
        r"\boutside records\b",
        r"\bpcp note\b",
        r"\ber note\b",
        r"\bed note\b",
        r"\breferring\b",
    ],
    "review_test": [
        r"\breviewed .* ct\b",
        r"\breviewed .* mri\b",
        r"\breviewed .* x[- ]ray\b",
        r"\breviewed .* ultrasound\b",
        r"\breviewed .* audiogram\b",
        r"\breviewed .* labs\b",
        r"\breviewed .* pathology\b",
        r"\breviewed .* culture\b",
        r"\bprior .* testing\b",
        r"\bchildhood skin testing\b",
    ],
    "order_test": [
        r"\bordered .* ct\b",
        r"\bordered .* mri\b",
        r"\bordered .* x[- ]ray\b",
        r"\bordered .* ultrasound\b",
        r"\bordered .* audiogram\b",
        r"\bordered .* labs\b",
        r"\bordered .* pathology\b",
        r"\bordered .* culture\b",
        r"\ballergy testing\b",
        r"\bskin testing\b",
        r"\bwill obtain .* ct\b",
        r"\bconsider ct\b",
    ],
    "independent_interpretation": [
        r"\bindependent interpretation\b",
        r"\bindependently interpreted\b",
        r"\bmy interpretation\b",
        r"\bpersonally reviewed .* images\b",
        r"\bdiagnostic nasal endoscopy\b",
        r"\bnasal endoscopy\b",
        r"\bflexible endoscope\b",
        r"\blaryngoscopy\b",
        r"\bnasopharyngoscopy\b",
        r"\bfindings included\b",
    ],
    "discussion_external": [
        r"\bdiscussed with\b",
        r"\bspoke with\b",
        r"\bcase discussed\b",
        r"\bcommunicated with\b",
    ],
    "independent_historian": [
        r"\bindependent historian\b",
        r"\bhistory obtained from\b",
        r"\bcaregiver reports\b",
        r"\bfamily reports\b",
        r"\bparent reports\b",
    ],
}

RISK_PATTERNS = {
    "minimal": [
        r"\breassurance\b",
        r"\bobservation only\b",
        r"\bwatchful waiting\b",
    ],
    "low": [
        r"\botc\b",
        r"\bover[- ]the[- ]counter\b",
        r"\btylenol\b",
        r"\bibuprofen\b",
        r"\bsaline\b",
    ],
    "moderate": [
        r"\bprescription drug management\b",
        r"\bstart .* fluticasone\b",
        r"\bstarted .* fluticasone\b",
        r"\bfluticasone\b",
        r"\bflonase\b",
        r"\bstart .* azelastine\b",
        r"\bstarted .* azelastine\b",
        r"\bazelastine\b",
        r"\bstart .* levocetirizine\b",
        r"\bstarted .* levocetirizine\b",
        r"\blevocetirizine\b",
        r"\bxyzal\b",
        r"\baugmentin\b",
        r"\bamoxicillin\b",
        r"\bdoxycycline\b",
        r"\bprednisone\b",
        r"\bmedrol\b",
        r"\bsteroid\b",
        r"\brefills?\b",
        r"\breferral\b",
        r"\ballergen immunotherapy\b",
        r"\bimmunotherapy\b",
        r"\bshared decision making\b",
        r"\bsdm\b",
        r"\bminor surgery with risk factors\b",
    ],
    "high": [
        r"\bdecision for emergency surgery\b",
        r"\bemergency surgery\b",
        r"\bdecision for hospitalization\b",
        r"\bhospitalization recommended\b",
        r"\badmit to hospital\b",
        r"\bescalation of care\b",
        r"\bdrug therapy requiring intensive monitoring\b",
        r"\bthreat to life\b",
        r"\bthreat to bodily function\b",
    ],
}


def normalize_text(text):
    text = text.replace("\u00a0", " ")
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    return text


def find_matches(text, pattern_dict):
    text = normalize_text(text)
    results = {}

    for category, patterns in pattern_dict.items():
        found = []

        for pattern in patterns:
            for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                found.append({
                    "pattern": pattern,
                    "match": match.group(0),
                })

        if found:
            results[category] = found

    return results


def score_problems(matches):
    if "threat_to_life_or_function" in matches:
        return "High"
    if (
        "acute_complicated" in matches
        or "chronic_exacerbation_or_progression" in matches
        or "undiagnosed_new_problem" in matches
    ):
        return "Moderate"
    if "stable_chronic" in matches or "acute_uncomplicated" in matches:
        return "Low"
    if "self_limited_or_minor" in matches:
        return "Straightforward"
    return "Insufficient"


def score_data(matches):
    category_1_count = 0

    for key in ["review_external_note", "review_test", "order_test", "independent_historian"]:
        if key in matches:
            category_1_count += 1

    if "independent_interpretation" in matches or "discussion_external" in matches:
        return "Moderate"

    if category_1_count >= 3:
        return "Moderate"
    if category_1_count >= 2:
        return "Low"
    if category_1_count >= 1:
        return "Minimal/Straightforward"

    return "Insufficient"


def score_risk(matches):
    if "high" in matches:
        return "High"
    if "moderate" in matches:
        return "Moderate"
    if "low" in matches:
        return "Low"
    if "minimal" in matches:
        return "Minimal/Straightforward"
    return "Insufficient"


def level_rank(level):
    return {
        "Insufficient": 0,
        "Minimal/Straightforward": 1,
        "Straightforward": 1,
        "Low": 2,
        "Moderate": 3,
        "High": 4,
    }.get(level, 0)


def rank_level(rank):
    return {
        0: "Insufficient",
        1: "Straightforward",
        2: "Low",
        3: "Moderate",
        4: "High",
    }.get(rank, "Insufficient")


def final_mdm_level(problem_level, data_level, risk_level):
    ranks = sorted(
        [
            level_rank(problem_level),
            level_rank(data_level),
            level_rank(risk_level),
        ],
        reverse=True,
    )

    if ranks[1] == 0:
        return "Insufficient"

    return rank_level(ranks[1])


def extract_cpt_codes(note):
    codes = sorted(set(CPT_PATTERN.findall(note)))
    filtered = []

    for code in codes:
        if code in NON_CLINICAL_NUMBER_CODES:
            continue
        if code.startswith("757"):
            continue
        filtered.append(code)

    return filtered


def extract_icd_codes(note):
    return sorted(set(ICD_PATTERN.findall(note)))


def detect_patient_type(note, cpt_codes):
    lower = normalize_text(note).lower()

    if any(code in cpt_codes for code in ["99212", "99213", "99214", "99215"]):
        return "established", "Existing established-patient E/M CPT detected."

    if any(code in cpt_codes for code in ["99202", "99203", "99204", "99205"]):
        return "new", "Existing new-patient E/M CPT detected."

    if "estab pt" in lower or "established patient" in lower or "follow up" in lower or "follow-up" in lower:
        return "established", "Established/follow-up wording detected."

    if "initial consultation" in lower or "new patient" in lower:
        return "new", "New-patient wording detected."

    return "unknown", "Could not determine patient type."


def cpt_from_mdm(patient_type, mdm_level):
    if patient_type not in OFFICE_OUTPATIENT_MDM_MAP:
        return None
    return OFFICE_OUTPATIENT_MDM_MAP[patient_type].get(mdm_level)


def em_rank(code):
    rank_map = {
        "99202": 1,
        "99212": 1,
        "99203": 2,
        "99213": 2,
        "99204": 3,
        "99214": 3,
        "99205": 4,
        "99215": 4,
    }
    return rank_map.get(code, 0)


def e_m_codes_from_billed(cpt_codes):
    return [code for code in cpt_codes if code in E_M_CODES]


def procedure_codes_from_billed(cpt_codes):
    return [code for code in cpt_codes if code in PROCEDURE_CODES and code not in E_M_CODES]


def support_for_procedure(note, code):
    lower = normalize_text(note).lower()
    keywords = PROCEDURE_SUPPORT_KEYWORDS.get(code, [])
    return [kw for kw in keywords if kw in lower]


def compare_em_code(billed_em_codes, recommended_em_code):
    if not billed_em_codes and not recommended_em_code:
        return "NO_E_M_CODE_FOUND", "No billed or recommended E/M code found."

    if not billed_em_codes and recommended_em_code:
        return "MISSING_E_M_BILLING", f"Recommended E/M {recommended_em_code}, but no billed E/M was detected."

    if billed_em_codes and not recommended_em_code:
        return "UNABLE_TO_RECOMMEND_E_M", f"Billed E/M {', '.join(billed_em_codes)}, but engine could not recommend an E/M."

    billed = billed_em_codes[0]

    if billed == recommended_em_code:
        return "PASS", f"Billed E/M {billed} matches recommended E/M {recommended_em_code}."

    billed_rank = em_rank(billed)
    recommended_rank = em_rank(recommended_em_code)

    if billed_rank < recommended_rank:
        return "POTENTIAL_UNDERCODING", f"Billed {billed}; engine recommended {recommended_em_code}."

    if billed_rank > recommended_rank:
        return "POTENTIAL_OVERCODING", f"Billed {billed}; engine recommended {recommended_em_code}."

    return "REVIEW", f"Billed {billed}; engine recommended {recommended_em_code}."


def audit_procedures(note, billed_procedure_codes):
    results = []

    for code in billed_procedure_codes:
        hits = support_for_procedure(note, code)

        if hits:
            results.append({
                "code": code,
                "description": PROCEDURE_CODES.get(code, ""),
                "status": "SUPPORTED",
                "details": f"Documentation keywords found: {', '.join(hits)}",
            })
        else:
            results.append({
                "code": code,
                "description": PROCEDURE_CODES.get(code, ""),
                "status": "REVIEW_NEEDED",
                "details": "Billed procedure found, but supporting procedure language was not detected.",
            })

    return results


def detect_modifier_25_need(cpt_codes):
    has_em = any(code in E_M_CODES for code in cpt_codes)
    has_procedure = any(code in PROCEDURE_CODES and code not in E_M_CODES for code in cpt_codes)

    if has_em and has_procedure:
        return "REVIEW_MODIFIER_25", "E/M and procedure were both detected. Confirm modifier 25 support if billed together."

    return "NOT_APPLICABLE", "No same-day E/M plus procedure combination detected."


def determine_overall_status(em_status, procedure_audits, modifier_25_status):
    statuses = [em_status]

    for item in procedure_audits:
        statuses.append(item["status"])

    if em_status in ["POTENTIAL_UNDERCODING", "POTENTIAL_OVERCODING", "MISSING_E_M_BILLING"]:
        return em_status

    if any(status == "REVIEW_NEEDED" for status in statuses):
        return "REVIEW_NEEDED"

    if modifier_25_status == "REVIEW_MODIFIER_25":
        return "PASS_WITH_MODIFIER_25_REVIEW"

    if em_status == "PASS":
        return "PASS"

    return "REVIEW"


def audit_note(note):
    cpt_codes = extract_cpt_codes(note)
    icd_codes = extract_icd_codes(note)

    patient_type, patient_type_reason = detect_patient_type(note, cpt_codes)

    problem_matches = find_matches(note, PROBLEM_PATTERNS)
    data_matches = find_matches(note, DATA_PATTERNS)
    risk_matches = find_matches(note, RISK_PATTERNS)

    problem_level = score_problems(problem_matches)
    data_level = score_data(data_matches)
    risk_level = score_risk(risk_matches)
    mdm_level = final_mdm_level(problem_level, data_level, risk_level)

    recommended_em_code = cpt_from_mdm(patient_type, mdm_level)

    billed_em_codes = e_m_codes_from_billed(cpt_codes)
    billed_procedure_codes = procedure_codes_from_billed(cpt_codes)

    em_status, em_details = compare_em_code(billed_em_codes, recommended_em_code)
    procedure_audits = audit_procedures(note, billed_procedure_codes)
    modifier_25_status, modifier_25_details = detect_modifier_25_need(cpt_codes)

    overall_status = determine_overall_status(em_status, procedure_audits, modifier_25_status)

    return {
        "overall_status": overall_status,
        "em_status": em_status,
        "em_details": em_details,
        "modifier_25_status": modifier_25_status,
        "modifier_25_details": modifier_25_details,
        "cpt_codes": cpt_codes,
        "icd_codes": icd_codes,
        "patient_type": patient_type,
        "patient_type_reason": patient_type_reason,
        "problem_level": problem_level,
        "data_level": data_level,
        "risk_level": risk_level,
        "mdm_level": mdm_level,
        "recommended_em_code": recommended_em_code,
        "billed_em_codes": billed_em_codes,
        "billed_procedure_codes": billed_procedure_codes,
        "procedure_audits": procedure_audits,
        "problem_matches": problem_matches,
        "data_matches": data_matches,
        "risk_matches": risk_matches,
    }


def write_detail_report(note_path, note, audit, run_dir):
    safe_name = note_path.stem
    report_path = run_dir / f"{safe_name}_audit_detail.txt"

    with report_path.open("w", encoding="utf-8") as f:
        f.write("Batch Coding Audit Detail Report\n")
        f.write("=" * 100 + "\n\n")

        f.write(f"File: {note_path}\n\n")

        f.write("Audit Summary\n")
        f.write("-" * 100 + "\n")
        f.write(f"Overall Status: {audit['overall_status']}\n")
        f.write(f"E/M Status: {audit['em_status']}\n")
        f.write(f"E/M Details: {audit['em_details']}\n")
        f.write(f"Modifier 25 Status: {audit['modifier_25_status']}\n")
        f.write(f"Modifier 25 Details: {audit['modifier_25_details']}\n\n")

        f.write("Detected Codes\n")
        f.write("-" * 100 + "\n")
        f.write(f"All CPT Codes: {', '.join(audit['cpt_codes']) if audit['cpt_codes'] else 'None'}\n")
        f.write(f"Billed E/M Codes: {', '.join(audit['billed_em_codes']) if audit['billed_em_codes'] else 'None'}\n")
        f.write(f"Billed Procedure Codes: {', '.join(audit['billed_procedure_codes']) if audit['billed_procedure_codes'] else 'None'}\n")
        f.write(f"ICD Codes: {', '.join(audit['icd_codes']) if audit['icd_codes'] else 'None'}\n\n")

        f.write("MDM and Recommendation\n")
        f.write("-" * 100 + "\n")
        f.write(f"Patient Type: {audit['patient_type']} - {audit['patient_type_reason']}\n")
        f.write(f"Problems: {audit['problem_level']}\n")
        f.write(f"Data:     {audit['data_level']}\n")
        f.write(f"Risk:     {audit['risk_level']}\n")
        f.write(f"Final MDM Level: {audit['mdm_level']}\n")
        f.write(f"Recommended E/M CPT: {audit['recommended_em_code'] or 'Unable to recommend'}\n\n")

        f.write("Procedure Audit\n")
        f.write("-" * 100 + "\n")
        if audit["procedure_audits"]:
            for item in audit["procedure_audits"]:
                f.write(f"{item['code']} {item['description']} - {item['status']}\n")
                f.write(f"  {item['details']}\n")
        else:
            f.write("No billed procedure codes detected.\n")

        f.write("\nMatched Indicators\n")
        f.write("-" * 100 + "\n")
        f.write(f"Problem Categories: {', '.join(audit['problem_matches'].keys()) if audit['problem_matches'] else 'None'}\n")
        f.write(f"Data Categories: {', '.join(audit['data_matches'].keys()) if audit['data_matches'] else 'None'}\n")
        f.write(f"Risk Categories: {', '.join(audit['risk_matches'].keys()) if audit['risk_matches'] else 'None'}\n")

        f.write("\nClinical Note\n")
        f.write("-" * 100 + "\n")
        f.write(note)

    return report_path


def main():
    print()
    print("Batch Coding Audit Folder")
    print("=" * 80)
    print(f"Input folder:  {INPUT_DIR}")
    print(f"Output folder: {OUTPUT_DIR}")
    print()

    INPUT_DIR.mkdir(parents=True, exist_ok=True)

    note_files = sorted(INPUT_DIR.glob("*.txt"))

    if not note_files:
        print("No .txt notes found.")
        print()
        print("Put exported note text files here:")
        print(f"  {INPUT_DIR}")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = OUTPUT_DIR / f"batch_audit_{timestamp}"
    run_dir.mkdir(parents=True, exist_ok=True)

    summary_path = run_dir / f"batch_audit_summary_{timestamp}.csv"

    summary_rows = []

    for note_path in note_files:
        print(f"Auditing: {note_path.name}")

        try:
            note = note_path.read_text(encoding="utf-8", errors="replace")
            audit = audit_note(note)
            detail_report = write_detail_report(note_path, note, audit, run_dir)

            summary_rows.append({
                "file": note_path.name,
                "overall_status": audit["overall_status"],
                "em_status": audit["em_status"],
                "billed_em": ", ".join(audit["billed_em_codes"]),
                "recommended_em": audit["recommended_em_code"] or "",
                "patient_type": audit["patient_type"],
                "mdm_level": audit["mdm_level"],
                "problems": audit["problem_level"],
                "data": audit["data_level"],
                "risk": audit["risk_level"],
                "cpt_codes": ", ".join(audit["cpt_codes"]),
                "icd_codes": ", ".join(audit["icd_codes"]),
                "procedure_codes": ", ".join(audit["billed_procedure_codes"]),
                "modifier_25_status": audit["modifier_25_status"],
                "detail_report": str(detail_report),
                "em_details": audit["em_details"],
            })

        except Exception as e:
            summary_rows.append({
                "file": note_path.name,
                "overall_status": "ERROR",
                "em_status": "ERROR",
                "billed_em": "",
                "recommended_em": "",
                "patient_type": "",
                "mdm_level": "",
                "problems": "",
                "data": "",
                "risk": "",
                "cpt_codes": "",
                "icd_codes": "",
                "procedure_codes": "",
                "modifier_25_status": "",
                "detail_report": "",
                "em_details": str(e),
            })

    fieldnames = [
        "file",
        "overall_status",
        "em_status",
        "billed_em",
        "recommended_em",
        "patient_type",
        "mdm_level",
        "problems",
        "data",
        "risk",
        "cpt_codes",
        "icd_codes",
        "procedure_codes",
        "modifier_25_status",
        "detail_report",
        "em_details",
    ]

    with summary_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in summary_rows:
            writer.writerow(row)

    print()
    print("Batch Audit Complete")
    print("=" * 80)
    print(f"Notes audited: {len(summary_rows)}")
    print(f"Run folder: {run_dir}")
    print(f"Summary CSV: {summary_path}")
    print()

    status_counts = {}
    for row in summary_rows:
        status = row["overall_status"]
        status_counts[status] = status_counts.get(status, 0) + 1

    print("Status Counts")
    print("-" * 80)
    for status, count in sorted(status_counts.items()):
        print(f"{status}: {count}")


if __name__ == "__main__":
    main()