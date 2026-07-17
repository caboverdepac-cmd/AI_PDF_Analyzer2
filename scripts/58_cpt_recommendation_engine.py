import re
from pathlib import Path
from datetime import datetime

REPORT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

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

TIME_MAP = {
    "new": [
        ("99202", 15, 29),
        ("99203", 30, 44),
        ("99204", 45, 59),
        ("99205", 60, 74),
    ],
    "established": [
        ("99212", 10, 19),
        ("99213", 20, 29),
        ("99214", 30, 39),
        ("99215", 40, 54),
    ],
    "established": [
        ("99212", 10, 19),
        ("99213", 20, 29),
        ("99214", 30, 39),
        ("99215", 40, 54),
    ],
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
    return text.replace("\u00a0", " ")


def find_matches(text, pattern_dict):
    text = normalize_text(text)
    results = {}

    for category, patterns in pattern_dict.items():
        found = []

        for pattern in patterns:
            matches = re.finditer(pattern, text, flags=re.IGNORECASE)
            for match in matches:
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

    has_independent_interpretation = "independent_interpretation" in matches
    has_discussion = "discussion_external" in matches

    if has_independent_interpretation or has_discussion:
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
    mapping = {
        "Insufficient": 0,
        "Minimal/Straightforward": 1,
        "Straightforward": 1,
        "Low": 2,
        "Moderate": 3,
        "High": 4,
    }
    return mapping.get(level, 0)


def rank_level(rank):
    mapping = {
        0: "Insufficient",
        1: "Straightforward",
        2: "Low",
        3: "Moderate",
        4: "High",
    }
    return mapping.get(rank, "Insufficient")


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


def detect_patient_type(note):
    lower = normalize_text(note).lower()

    established_markers = [
        "estab pt",
        "established patient",
        "follow up",
        "follow-up",
        "f/u",
        "return after",
    ]

    new_markers = [
        "new patient",
        "initial consultation",
        "initial consult",
        "presents for initial consultation",
    ]

    found_established = [x for x in established_markers if x in lower]
    found_new = [x for x in new_markers if x in lower]

    if "99214" in lower or "99213" in lower or "99212" in lower or "99215" in lower:
        return "established", ["existing CPT code indicates established patient"]

    if "99204" in lower or "99203" in lower or "99202" in lower or "99205" in lower:
        return "new", ["existing CPT code indicates new patient"]

    if found_established and not found_new:
        return "established", found_established

    if found_new and not found_established:
        return "new", found_new

    if found_established and found_new:
        return "ambiguous", found_new + found_established

    return "unknown", []


def detect_total_time(note):
    text = normalize_text(note)

    patterns = [
        r"\btotal time[: ]+(\d{1,3})\s*(minutes|min)\b",
        r"\bspent (\d{1,3})\s*(minutes|min)\b",
        r"\b(\d{1,3})\s*(minutes|min) spent\b",
        r"\btime spent[: ]+(\d{1,3})\s*(minutes|min)\b",
    ]

    found = []

    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            try:
                minutes = int(match.group(1))
                found.append({
                    "minutes": minutes,
                    "match": match.group(0),
                })
            except Exception:
                pass

    if not found:
        return None, []

    found.sort(key=lambda x: x["minutes"], reverse=True)
    return found[0]["minutes"], found


def cpt_from_mdm(patient_type, mdm_level):
    if patient_type not in OFFICE_OUTPATIENT_MDM_MAP:
        return None

    return OFFICE_OUTPATIENT_MDM_MAP[patient_type].get(mdm_level)


def cpt_from_time(patient_type, minutes):
    if patient_type not in TIME_MAP or minutes is None:
        return None

    for code, low, high in TIME_MAP[patient_type]:
        if low <= minutes <= high:
            return code

    if patient_type == "new" and minutes >= 75:
        return "99205 plus prolonged services consideration"

    if patient_type == "established" and minutes >= 55:
        return "99215 plus prolonged services consideration"

    return None


def read_multiline_note():
    print()
    print("Paste the clinical note below.")
    print("When finished, type END on its own line and press Enter.")
    print("-" * 80)

    lines = []

    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        lines.append(line)

    return "\n".join(lines).strip()


def summarize_matches(matches, max_items=5):
    lines = []

    if not matches:
        return ["None found."]

    for category, items in matches.items():
        clean_category = category.replace("_", " ")
        lines.append(f"{clean_category}:")
        for item in items[:max_items]:
            lines.append(f"  - '{item['match']}'")
        if len(items) > max_items:
            lines.append(f"  - ... {len(items) - max_items} additional matches")

    return lines


def build_cpt_justification(
    patient_type,
    patient_type_evidence,
    minutes,
    time_evidence,
    problem_level,
    data_level,
    risk_level,
    mdm_level,
    mdm_cpt,
    time_cpt,
    final_cpt,
    problem_matches,
    data_matches,
    risk_matches,
):
    lines = []

    lines.append("CPT Recommendation Justification")
    lines.append("-" * 100)

    if not final_cpt:
        lines.append("Unable to recommend a CPT code because the patient type, MDM level, or time support was incomplete.")
        return lines

    lines.append(f"Recommended CPT: {final_cpt}")
    lines.append("")

    if time_cpt:
        lines.append("Primary basis: documented total time.")
        lines.append(f"Detected total time: {minutes} minutes.")
        lines.append(f"Time-based CPT supported: {time_cpt}.")
        if time_evidence:
            lines.append("Time evidence:")
            for item in time_evidence:
                lines.append(f"  - '{item['match']}'")
        lines.append("")
        lines.append("Note: Time was used because a qualifying total time statement was detected.")
    else:
        lines.append("Primary basis: medical decision making.")
        lines.append(f"Patient type: {patient_type}")
        lines.append(f"Final MDM level: {mdm_level}")
        lines.append(f"CPT mapped from MDM: {mdm_cpt}")
        lines.append("")

        lines.append("Why this MDM level was selected:")
        lines.append(f"  - Problems addressed level: {problem_level}")
        lines.append(f"  - Data reviewed/ordered level: {data_level}")
        lines.append(f"  - Risk of management level: {risk_level}")
        lines.append("  - Final MDM level is based on the middle/highest-supported two of the three MDM elements.")
        lines.append("")

        lines.append("Problem evidence:")
        lines.extend(summarize_matches(problem_matches))

        lines.append("")
        lines.append("Data evidence:")
        lines.extend(summarize_matches(data_matches))

        lines.append("")
        lines.append("Risk evidence:")
        lines.extend(summarize_matches(risk_matches))

    lines.append("")
    lines.append("Patient type evidence:")
    if patient_type_evidence:
        for item in patient_type_evidence:
            lines.append(f"  - {item}")
    else:
        lines.append("  - None found.")

    lines.append("")
    lines.append("Audit note:")
    lines.append("  - This is a rule-assisted local recommendation and should be reviewed by a qualified coder or clinician.")

    return lines


def print_match_summary(title, matches):
    print(title)
    print("-" * 80)

    if not matches:
        print("None found")
        return

    for category, items in matches.items():
        print(f"{category}:")
        for item in items[:10]:
            print(f"  match='{item['match']}' | pattern={item['pattern']}")
        if len(items) > 10:
            print(f"  ... {len(items) - 10} additional matches")


def write_report(
    note,
    patient_type,
    patient_type_evidence,
    minutes,
    time_evidence,
    problem_level,
    data_level,
    risk_level,
    mdm_level,
    mdm_cpt,
    time_cpt,
    final_cpt,
    problem_matches,
    data_matches,
    risk_matches,
):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"cpt_recommendation_report_{timestamp}.txt"

    justification_lines = build_cpt_justification(
        patient_type,
        patient_type_evidence,
        minutes,
        time_evidence,
        problem_level,
        data_level,
        risk_level,
        mdm_level,
        mdm_cpt,
        time_cpt,
        final_cpt,
        problem_matches,
        data_matches,
        risk_matches,
    )

    with report_path.open("w", encoding="utf-8") as f:
        f.write("CPT Recommendation Report\n")
        f.write("=" * 100 + "\n\n")

        f.write("Final Recommendation\n")
        f.write("-" * 100 + "\n")
        f.write(f"Recommended CPT: {final_cpt or 'Unable to recommend'}\n\n")

        f.write("\n".join(justification_lines))
        f.write("\n\n")

        f.write("Patient Type\n")
        f.write("-" * 100 + "\n")
        f.write(f"{patient_type}\n")
        f.write(f"Evidence: {', '.join(patient_type_evidence) if patient_type_evidence else 'None'}\n\n")

        f.write("MDM Scoring\n")
        f.write("-" * 100 + "\n")
        f.write(f"Problems: {problem_level}\n")
        f.write(f"Data:     {data_level}\n")
        f.write(f"Risk:     {risk_level}\n")
        f.write(f"Final MDM Level: {mdm_level}\n")
        f.write(f"CPT by MDM: {mdm_cpt or 'None'}\n\n")

        f.write("Time Scoring\n")
        f.write("-" * 100 + "\n")
        f.write(f"Total time detected: {minutes if minutes is not None else 'None'}\n")
        f.write(f"CPT by time: {time_cpt or 'None'}\n")
        if time_evidence:
            for item in time_evidence:
                f.write(f"  match='{item['match']}' minutes={item['minutes']}\n")
        f.write("\n")

        f.write("Matched Problem Indicators\n")
        f.write("-" * 100 + "\n")
        for key, items in problem_matches.items():
            f.write(f"{key}\n")
            for item in items:
                f.write(f"  match='{item['match']}' | pattern={item['pattern']}\n")

        f.write("\nMatched Data Indicators\n")
        f.write("-" * 100 + "\n")
        for key, items in data_matches.items():
            f.write(f"{key}\n")
            for item in items:
                f.write(f"  match='{item['match']}' | pattern={item['pattern']}\n")

        f.write("\nMatched Risk Indicators\n")
        f.write("-" * 100 + "\n")
        for key, items in risk_matches.items():
            f.write(f"{key}\n")
            for item in items:
                f.write(f"  match='{item['match']}' | pattern={item['pattern']}\n")

        f.write("\nClinical Note\n")
        f.write("-" * 100 + "\n")
        f.write(note)

    return report_path, justification_lines


def main():
    print()
    print("CPT Recommendation Engine")
    print("=" * 80)
    print("Office/outpatient E/M only. Rule-assisted estimate, not a final billing decision.")
    print()

    note = read_multiline_note()

    if not note:
        print("No note entered.")
        return

    patient_type, patient_type_evidence = detect_patient_type(note)
    minutes, time_evidence = detect_total_time(note)

    problem_matches = find_matches(note, PROBLEM_PATTERNS)
    data_matches = find_matches(note, DATA_PATTERNS)
    risk_matches = find_matches(note, RISK_PATTERNS)

    problem_level = score_problems(problem_matches)
    data_level = score_data(data_matches)
    risk_level = score_risk(risk_matches)

    mdm_level = final_mdm_level(problem_level, data_level, risk_level)

    mdm_cpt = cpt_from_mdm(patient_type, mdm_level)
    time_cpt = cpt_from_time(patient_type, minutes)

    final_cpt = time_cpt or mdm_cpt

    report_path, justification_lines = write_report(
        note,
        patient_type,
        patient_type_evidence,
        minutes,
        time_evidence,
        problem_level,
        data_level,
        risk_level,
        mdm_level,
        mdm_cpt,
        time_cpt,
        final_cpt,
        problem_matches,
        data_matches,
        risk_matches,
    )

    print()
    print("CPT Recommendation Result")
    print("=" * 80)
    print(f"Patient Type: {patient_type}")
    print(f"Patient Type Evidence: {', '.join(patient_type_evidence) if patient_type_evidence else 'None'}")
    print()
    print("MDM")
    print("-" * 80)
    print(f"Problems: {problem_level}")
    print(f"Data:     {data_level}")
    print(f"Risk:     {risk_level}")
    print(f"Final MDM Level: {mdm_level}")
    print(f"CPT by MDM: {mdm_cpt or 'Unable to map'}")
    print()
    print("Time")
    print("-" * 80)
    print(f"Total Time Detected: {minutes if minutes is not None else 'None'}")
    print(f"CPT by Time: {time_cpt or 'None'}")
    print()
    print("Final")
    print("-" * 80)
    print(f"Recommended CPT: {final_cpt or 'Unable to recommend'}")
    print()
    print("Justification")
    print("-" * 80)
    for line in justification_lines:
        print(line)
    print()
    print(f"Saved report: {report_path}")
    print()

    if patient_type == "ambiguous":
        print("Warning: Patient type is ambiguous. New and established markers were both detected.")
    elif patient_type == "unknown":
        print("Warning: Patient type could not be confidently determined.")

    if final_cpt is None:
        print("Recommendation incomplete. Check patient type, MDM support, or documented time.")

    print()
    print_match_summary("Problem Match Summary", problem_matches)
    print()
    print_match_summary("Data Match Summary", data_matches)
    print()
    print_match_summary("Risk Match Summary", risk_matches)


if __name__ == "__main__":
    main()