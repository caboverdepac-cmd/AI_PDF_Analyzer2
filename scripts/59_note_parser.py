import re
import csv
from pathlib import Path
from datetime import datetime

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


ICD_PATTERN = re.compile(r"\b[A-Z][0-9]{2}(?:\.[A-Z0-9]{1,4})?\b")
CPT_PATTERN = re.compile(r"\b[0-9]{5}\b")


COMMON_NON_CLINICAL_CPTS = {
    "23434",
    "23556",
}


ENT_PROCEDURE_KEYWORDS = {
    "31231": [
        "nasal endoscopy",
        "diagnostic nasal endoscopy",
        "flexible endoscope",
        "nasopharynx",
        "middle turbinates",
        "inferior turbinate",
    ],
    "31575": [
        "flexible laryngoscopy",
        "laryngoscopy",
        "vocal cords",
        "larynx",
        "hypopharynx",
    ],
    "92557": [
        "comprehensive audiogram",
        "audiogram",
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
        "microscope",
        "curette",
        "suction",
    ],
}


PROBLEM_KEYWORDS = [
    "allergic rhinitis",
    "nasal congestion",
    "postnasal drip",
    "dysphonia",
    "eustachian tube",
    "sinusitis",
    "chronic sinusitis",
    "nasal obstruction",
    "hoarseness",
    "epistaxis",
    "otitis media",
    "otitis externa",
    "hearing loss",
    "tinnitus",
    "cerumen",
    "tonsillitis",
    "pharyngitis",
    "neck mass",
    "thyroid nodule",
]


DATA_KEYWORDS = [
    "reviewed",
    "ordered",
    "allergy testing",
    "skin testing",
    "ct",
    "mri",
    "audiogram",
    "tympanogram",
    "pathology",
    "culture",
    "nasal endoscopy",
    "laryngoscopy",
    "findings included",
    "flexible endoscope",
]


RISK_KEYWORDS = [
    "start",
    "started",
    "continue",
    "prescribed",
    "fluticasone",
    "flonase",
    "azelastine",
    "levocetirizine",
    "xyzal",
    "augmentin",
    "amoxicillin",
    "doxycycline",
    "prednisone",
    "medrol",
    "steroid",
    "referral",
    "immunotherapy",
    "surgery",
    "ct",
    "follow up",
    "return",
]


SECTION_HEADERS = [
    "reason for appointment",
    "assessments",
    "assessment",
    "treatment",
    "plan summary",
    "history of present illness",
    "hpi",
    "current medications",
    "allergies",
    "past medical history",
    "surgical history",
    "review of systems",
    "examination",
    "procedures",
    "procedure codes",
    "follow up",
]


def normalize_text(text):
    text = text.replace("\u00a0", " ")
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")
    return text


def clean_line(line):
    line = line.strip()
    line = re.sub(r"\s+", " ", line)
    return line


def is_likely_header(line):
    stripped = clean_line(line).lower().strip(":")
    return stripped in SECTION_HEADERS


def split_sections(note):
    sections = {}
    current = "unsectioned"
    sections[current] = []

    for raw_line in normalize_text(note).splitlines():
        line = clean_line(raw_line)

        if not line:
            continue

        lower = line.lower().strip(":")
        if is_likely_header(line):
            current = lower
            sections.setdefault(current, [])
            continue

        sections.setdefault(current, []).append(line)

    return sections


def extract_icd_codes(note):
    codes = sorted(set(ICD_PATTERN.findall(note)))
    filtered = []

    for code in codes:
        if code.upper().startswith("DOB"):
            continue
        filtered.append(code)

    return filtered


def extract_cpt_codes(note):
    codes = sorted(set(CPT_PATTERN.findall(note)))
    filtered = []

    for code in codes:
        if code in COMMON_NON_CLINICAL_CPTS:
            continue

        if code.startswith("757"):
            continue

        filtered.append(code)

    return filtered


def find_keyword_lines(note, keywords):
    results = []

    for line in normalize_text(note).splitlines():
        clean = clean_line(line)
        lower = clean.lower()

        if not clean:
            continue

        for keyword in keywords:
            if keyword.lower() in lower:
                results.append({
                    "keyword": keyword,
                    "line": clean,
                })
                break

    return results


def extract_assessment_lines(sections):
    assessment_lines = []

    for section_name in ["assessments", "assessment"]:
        for line in sections.get(section_name, []):
            if re.match(r"^\d+\.", line):
                assessment_lines.append(line)
            elif " - " in line:
                assessment_lines.append(line)

    return assessment_lines


def extract_plan_lines(sections):
    plan_lines = []

    for section_name in ["plan summary", "treatment"]:
        plan_lines.extend(sections.get(section_name, []))

    return plan_lines


def detect_procedures(note, cpt_codes):
    detected = []

    lower = normalize_text(note).lower()

    for cpt, keywords in ENT_PROCEDURE_KEYWORDS.items():
        keyword_hits = [kw for kw in keywords if kw in lower]
        code_present = cpt in cpt_codes

        if keyword_hits or code_present:
            detected.append({
                "cpt": cpt,
                "code_present": code_present,
                "keyword_hits": keyword_hits,
            })

    return detected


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


def write_reports(parsed):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    txt_path = OUTPUT_DIR / f"note_parser_report_{timestamp}.txt"
    csv_path = OUTPUT_DIR / f"note_parser_items_{timestamp}.csv"

    with txt_path.open("w", encoding="utf-8") as f:
        f.write("Structured Note Parser Report\n")
        f.write("=" * 100 + "\n\n")

        f.write("Patient Type\n")
        f.write("-" * 100 + "\n")
        f.write(f"{parsed['patient_type']} - {parsed['patient_type_reason']}\n\n")

        f.write("CPT Codes Found\n")
        f.write("-" * 100 + "\n")
        f.write(", ".join(parsed["cpt_codes"]) if parsed["cpt_codes"] else "None found")
        f.write("\n\n")

        f.write("ICD Codes Found\n")
        f.write("-" * 100 + "\n")
        f.write(", ".join(parsed["icd_codes"]) if parsed["icd_codes"] else "None found")
        f.write("\n\n")

        f.write("Assessment Problems\n")
        f.write("-" * 100 + "\n")
        for line in parsed["assessment_lines"]:
            f.write(f"- {line}\n")
        if not parsed["assessment_lines"]:
            f.write("None found\n")

        f.write("\nPlan Lines\n")
        f.write("-" * 100 + "\n")
        for line in parsed["plan_lines"]:
            f.write(f"- {line}\n")
        if not parsed["plan_lines"]:
            f.write("None found\n")

        f.write("\nProblem Evidence Lines\n")
        f.write("-" * 100 + "\n")
        for item in parsed["problem_lines"]:
            f.write(f"- keyword={item['keyword']} | {item['line']}\n")
        if not parsed["problem_lines"]:
            f.write("None found\n")

        f.write("\nData Evidence Lines\n")
        f.write("-" * 100 + "\n")
        for item in parsed["data_lines"]:
            f.write(f"- keyword={item['keyword']} | {item['line']}\n")
        if not parsed["data_lines"]:
            f.write("None found\n")

        f.write("\nRisk / Management Evidence Lines\n")
        f.write("-" * 100 + "\n")
        for item in parsed["risk_lines"]:
            f.write(f"- keyword={item['keyword']} | {item['line']}\n")
        if not parsed["risk_lines"]:
            f.write("None found\n")

        f.write("\nProcedures Detected\n")
        f.write("-" * 100 + "\n")
        for proc in parsed["procedures"]:
            f.write(
                f"- CPT {proc['cpt']} | code_present={proc['code_present']} | "
                f"keywords={', '.join(proc['keyword_hits']) if proc['keyword_hits'] else 'None'}\n"
            )
        if not parsed["procedures"]:
            f.write("None found\n")

        f.write("\nSections Found\n")
        f.write("-" * 100 + "\n")
        for section_name, lines in parsed["sections"].items():
            f.write(f"- {section_name}: {len(lines)} lines\n")

    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["category", "keyword_or_code", "line_or_detail"],
        )
        writer.writeheader()

        for code in parsed["cpt_codes"]:
            writer.writerow({
                "category": "cpt_code",
                "keyword_or_code": code,
                "line_or_detail": "",
            })

        for code in parsed["icd_codes"]:
            writer.writerow({
                "category": "icd_code",
                "keyword_or_code": code,
                "line_or_detail": "",
            })

        for line in parsed["assessment_lines"]:
            writer.writerow({
                "category": "assessment_problem",
                "keyword_or_code": "",
                "line_or_detail": line,
            })

        for item in parsed["problem_lines"]:
            writer.writerow({
                "category": "problem_evidence",
                "keyword_or_code": item["keyword"],
                "line_or_detail": item["line"],
            })

        for item in parsed["data_lines"]:
            writer.writerow({
                "category": "data_evidence",
                "keyword_or_code": item["keyword"],
                "line_or_detail": item["line"],
            })

        for item in parsed["risk_lines"]:
            writer.writerow({
                "category": "risk_management_evidence",
                "keyword_or_code": item["keyword"],
                "line_or_detail": item["line"],
            })

        for proc in parsed["procedures"]:
            writer.writerow({
                "category": "procedure",
                "keyword_or_code": proc["cpt"],
                "line_or_detail": ", ".join(proc["keyword_hits"]),
            })

    return txt_path, csv_path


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


def main():
    print()
    print("Structured ENT Note Parser")
    print("=" * 80)

    note = read_multiline_note()

    if not note:
        print("No note entered.")
        return

    sections = split_sections(note)
    cpt_codes = extract_cpt_codes(note)
    icd_codes = extract_icd_codes(note)

    patient_type, patient_type_reason = detect_patient_type(note, cpt_codes)

    parsed = {
        "sections": sections,
        "cpt_codes": cpt_codes,
        "icd_codes": icd_codes,
        "patient_type": patient_type,
        "patient_type_reason": patient_type_reason,
        "assessment_lines": extract_assessment_lines(sections),
        "plan_lines": extract_plan_lines(sections),
        "problem_lines": find_keyword_lines(note, PROBLEM_KEYWORDS),
        "data_lines": find_keyword_lines(note, DATA_KEYWORDS),
        "risk_lines": find_keyword_lines(note, RISK_KEYWORDS),
        "procedures": detect_procedures(note, cpt_codes),
    }

    txt_path, csv_path = write_reports(parsed)

    print()
    print("Structured Note Parse Complete")
    print("=" * 80)
    print(f"Patient Type: {parsed['patient_type']} - {parsed['patient_type_reason']}")
    print(f"CPT Codes Found: {', '.join(parsed['cpt_codes']) if parsed['cpt_codes'] else 'None'}")
    print(f"ICD Codes Found: {', '.join(parsed['icd_codes']) if parsed['icd_codes'] else 'None'}")
    print(f"Assessment Problems Found: {len(parsed['assessment_lines'])}")
    print(f"Problem Evidence Lines: {len(parsed['problem_lines'])}")
    print(f"Data Evidence Lines: {len(parsed['data_lines'])}")
    print(f"Risk/Management Evidence Lines: {len(parsed['risk_lines'])}")
    print(f"Procedures Detected: {len(parsed['procedures'])}")
    print()
    print(f"TXT report: {txt_path}")
    print(f"CSV report: {csv_path}")


if __name__ == "__main__":
    main()