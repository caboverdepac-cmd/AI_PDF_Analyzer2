import re
from pathlib import Path
from datetime import datetime

REPORT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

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


def print_match_details(title, matches):
    print(title)
    print("-" * 80)

    if not matches:
        print("None found")
        return

    for category, items in matches.items():
        print(f"{category}:")
        for item in items:
            print(f"  match='{item['match']}' | pattern={item['pattern']}")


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


def write_report(note, problem_matches, data_matches, risk_matches, problem_level, data_level, risk_level, final_level):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"mdm_scoring_report_{timestamp}.txt"

    with report_path.open("w", encoding="utf-8") as f:
        f.write("MDM Scoring Report\n")
        f.write("=" * 100 + "\n\n")

        f.write("Final Estimated MDM Level\n")
        f.write("-" * 100 + "\n")
        f.write(f"{final_level}\n\n")

        f.write("Element Scores\n")
        f.write("-" * 100 + "\n")
        f.write(f"Problems: {problem_level}\n")
        f.write(f"Data:     {data_level}\n")
        f.write(f"Risk:     {risk_level}\n\n")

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

    return report_path


def main():
    print()
    print("MDM Scoring Engine")
    print("=" * 80)
    print("This is a rule-assisted local estimate, not a final billing decision.")
    print("Use it to flag likely MDM level and documentation gaps.")
    print()

    note = read_multiline_note()

    if not note:
        print("No note entered.")
        return

    problem_matches = find_matches(note, PROBLEM_PATTERNS)
    data_matches = find_matches(note, DATA_PATTERNS)
    risk_matches = find_matches(note, RISK_PATTERNS)

    problem_level = score_problems(problem_matches)
    data_level = score_data(data_matches)
    risk_level = score_risk(risk_matches)

    final_level = final_mdm_level(problem_level, data_level, risk_level)

    report_path = write_report(
        note,
        problem_matches,
        data_matches,
        risk_matches,
        problem_level,
        data_level,
        risk_level,
        final_level,
    )

    print()
    print("MDM Scoring Result")
    print("=" * 80)
    print(f"Problems: {problem_level}")
    print(f"Data:     {data_level}")
    print(f"Risk:     {risk_level}")
    print("-" * 80)
    print(f"Estimated Final MDM Level: {final_level}")
    print()
    print(f"Saved report: {report_path}")
    print()

    print_match_details("Problem Match Details", problem_matches)
    print()
    print_match_details("Data Match Details", data_matches)
    print()
    print_match_details("Risk Match Details", risk_matches)

    print()
    print("Documentation Gap Check")
    print("-" * 80)

    if problem_level == "Insufficient":
        print("- Problems addressed were not clearly detected.")
    if data_level == "Insufficient":
        print("- Data reviewed/ordered/analyzed was not clearly detected.")
    if risk_level == "Insufficient":
        print("- Risk of management was not clearly detected.")

    if final_level == "Insufficient":
        print("- At least two MDM elements need clearer support.")
    else:
        print("- At least two MDM elements appear to support the estimated level.")


if __name__ == "__main__":
    main()