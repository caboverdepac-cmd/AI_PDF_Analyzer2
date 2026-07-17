# scripts\77_note_evidence_extractor.py
"""
Structured Note Evidence Extractor
AI_PDF_Analyzer

Creates coder-friendly grouped note evidence:

- Problems Addressed
- Procedure Documentation
- Data Reviewed
- Risk
- ICD Evidence
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVIDENCE_GROUP_ORDER = [
    "Problems Addressed",
    "Procedure Documentation",
    "Data Reviewed",
    "Risk",
    "ICD Evidence",
]

ICD_PATTERN = re.compile(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", re.IGNORECASE)


STOP_HEADER_TERMS = {
    "assessments",
    "assessment",
    "plan",
    "procedure",
    "procedures",
    "structured data",
    "standard/select",
    "history",
    "exam",
    "physical exam",
    "review of systems",
    "social history",
    "past medical history",
    "medications",
    "allergies",
}


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def clean_item(text: str) -> str:
    text = normalize_space(text)
    text = re.sub(r"^\s*[-*•]+\s*", "", text)
    text = re.sub(r"^\s*\d+\.\s*", "", text)
    text = text.strip(" :-")
    return normalize_space(text)


def is_noise_line(text: str) -> bool:
    text = clean_item(text)
    lower = text.lower()

    if not text:
        return True

    if lower in STOP_HEADER_TERMS:
        return True

    if len(text) <= 2:
        return True

    if lower.startswith("structured data"):
        return True

    if lower.startswith("standard/select"):
        return True

    if lower.startswith("referral source"):
        return True

    return False


def unique_preserve_order(items: List[str]) -> List[str]:
    seen = set()
    output = []

    for item in items:
        item = clean_item(item)
        if is_noise_line(item):
            continue

        key = item.lower()
        if key in seen:
            continue

        seen.add(key)
        output.append(item)

    return output


def split_lines(note_text: str) -> List[str]:
    return [clean_item(line) for line in (note_text or "").splitlines() if clean_item(line)]


def split_sentences(note_text: str) -> List[str]:
    parts = []
    for line in split_lines(note_text):
        pieces = re.split(r"(?<=[.!?])\s+", line)
        for piece in pieces:
            piece = clean_item(piece)
            if piece:
                parts.append(piece)
    return parts


def extract_problems(note_text: str, lines: List[str], sentences: List[str]) -> List[str]:
    items = []

    diagnosis_line_pattern = re.compile(
        r"\b([A-Za-z][A-Za-z /'-]+?)\s*-\s*([A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?)\b",
        re.IGNORECASE,
    )

    for line in lines:
        match = diagnosis_line_pattern.search(line)
        if match:
            diagnosis = clean_item(match.group(1))
            code = match.group(2).upper()
            if diagnosis and diagnosis.lower() not in STOP_HEADER_TERMS:
                items.append(f"{diagnosis} - {code}")

    known_problem_terms = [
        "allergic rhinitis",
        "chronic rhinitis",
        "nasal congestion",
        "postnasal drip",
        "dysphonia",
        "hoarseness",
        "eustachian tube dysfunction",
        "sinusitis",
        "chronic sinusitis",
        "acute sinusitis",
        "nasal obstruction",
        "epistaxis",
        "hearing loss",
        "tinnitus",
        "cerumen impaction",
        "otitis media",
        "otitis externa",
        "deviated septum",
        "septal deviation",
        "turbinate hypertrophy",
        "reflux",
        "laryngopharyngeal reflux",
        "globus",
        "neck mass",
        "tonsillitis",
        "sleep apnea",
    ]

    status_terms = [
        "chronic",
        "worsening",
        "persistent",
        "recurrent",
        "progressive",
        "uncontrolled",
        "acute",
        "new onset",
        "exacerbation",
    ]

    for sentence in sentences:
        lower = sentence.lower()

        if any(term in lower for term in known_problem_terms):
            if len(sentence) <= 180:
                items.append(sentence)

        elif any(term in lower for term in status_terms):
            if len(sentence) <= 160 and not any(x in lower for x in ["reviewed viral", "red flags", "seek care"]):
                items.append(sentence)

    return unique_preserve_order(items)


def extract_procedure_documentation(note_text: str, lines: List[str], sentences: List[str]) -> List[str]:
    items = []
    lower_note = note_text.lower()

    if "nasal endoscopy" in lower_note or "f/u nasal endo" in lower_note or "31231" in lower_note:
        items.append("Diagnostic nasal endoscopy performed")

    if "flexible laryngoscopy" in lower_note or "laryngoscopy" in lower_note or "31575" in lower_note:
        items.append("Flexible laryngoscopy performed")

    anatomy_terms = [
        ("septum", "Septum examined"),
        ("turbinates", "Turbinates examined"),
        ("middle meatus", "Middle meatus examined"),
        ("superior meatus", "Superior meatus examined"),
        ("sphenoethmoid recess", "Sphenoethmoid recess examined"),
        ("spheno-ethmoid recess", "Spheno-ethmoid recess examined"),
        ("nasopharynx", "Nasopharynx examined"),
        ("oropharynx", "Oropharynx examined"),
        ("vocal cords", "Vocal cords examined"),
        ("true vocal folds", "True vocal folds examined"),
        ("larynx", "Larynx examined"),
        ("external auditory canal", "External auditory canal examined"),
        ("tympanic membrane", "Tympanic membrane examined"),
    ]

    for term, label in anatomy_terms:
        if term in lower_note:
            items.append(label)

    for line in lines:
        lower = line.lower()
        if lower.startswith("procedure:"):
            items.append(line)

    return unique_preserve_order(items)


def extract_data_reviewed(note_text: str, lines: List[str], sentences: List[str]) -> List[str]:
    items = []
    lower_note = note_text.lower()

    data_terms = [
        ("audiogram", "Audiogram reviewed"),
        ("audiometry", "Audiometry reviewed"),
        ("tympanogram", "Tympanogram reviewed"),
        ("tympanometry", "Tympanometry reviewed"),
        ("ct sinus", "CT sinus imaging reviewed"),
        ("ct sinuses", "CT sinus imaging reviewed"),
        ("ct scan", "CT imaging reviewed"),
        ("mri", "MRI imaging reviewed"),
        ("ultrasound", "Ultrasound reviewed"),
        ("pathology", "Pathology reviewed"),
        ("culture", "Culture reviewed"),
        ("allergy testing", "Allergy testing reviewed"),
        ("sleep study", "Sleep study reviewed"),
        ("outside records", "Outside records reviewed"),
    ]

    for term, label in data_terms:
        if term in lower_note:
            items.append(label)

    for sentence in sentences:
        lower = sentence.lower()

        if any(med_word in lower for med_word in ["start ", "started ", "continue ", "refill", "fluticasone", "levocetirizine"]):
            continue

        if "reviewed" in lower and any(term in lower for term in ["audiogram", "ct", "mri", "labs", "records", "pathology", "culture"]):
            if len(sentence) <= 180:
                items.append(sentence)

        if "ordered" in lower and any(term in lower for term in ["ct", "mri", "audiogram", "tympanogram", "labs", "culture"]):
            if len(sentence) <= 180:
                items.append(sentence)

    return unique_preserve_order(items)


def extract_risk(note_text: str, lines: List[str], sentences: List[str]) -> List[str]:
    items = []
    lower_note = note_text.lower()

    medication_terms = [
        "prescribed",
        "prescription",
        "start ",
        "started",
        "continue ",
        "refill",
        "fluticasone",
        "levocetirizine",
        "azelastine",
        "ipratropium",
        "prednisone",
        "medrol",
        "augmentin",
        "amoxicillin",
        "doxycycline",
        "cefdinir",
        "ciprodex",
        "ofloxacin",
        "omeprazole",
        "pantoprazole",
        "famotidine",
    ]

    if any(term in lower_note for term in medication_terms):
        items.append("Prescription medication management")

    surgery_terms = [
        "surgery discussed",
        "surgical management",
        "septoplasty",
        "turbinate reduction",
        "sinus surgery",
        "fess",
        "tonsillectomy",
        "adenoidectomy",
        "biopsy",
    ]

    if any(term in lower_note for term in surgery_terms):
        items.append("Surgical/procedural management discussed")

    for sentence in sentences:
        lower = sentence.lower()

        if any(term in lower for term in medication_terms):
            if len(sentence) <= 200:
                items.append(sentence)

        elif any(term in lower for term in ["risks", "benefits", "alternatives", "consent"]):
            if len(sentence) <= 200:
                items.append(sentence)

    return unique_preserve_order(items)


def extract_icd_evidence(note_text: str, lines: List[str], sentences: List[str]) -> List[str]:
    items = []

    codes = []
    for code in ICD_PATTERN.findall(note_text or ""):
        code = code.upper()
        if code not in codes:
            codes.append(code)

    for code in codes:
        items.append(f"Documented ICD code: {code}")

    diagnosis_line_pattern = re.compile(
        r"\b([A-Za-z][A-Za-z /'-]+?)\s*-\s*([A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?)\b",
        re.IGNORECASE,
    )

    for line in lines:
        if diagnosis_line_pattern.search(line):
            items.append(line)

    return unique_preserve_order(items)


def extract_structured_note_evidence(note_text: str) -> Dict[str, List[str]]:
    lines = split_lines(note_text)
    sentences = split_sentences(note_text)

    groups = {
        "Problems Addressed": extract_problems(note_text, lines, sentences),
        "Procedure Documentation": extract_procedure_documentation(note_text, lines, sentences),
        "Data Reviewed": extract_data_reviewed(note_text, lines, sentences),
        "Risk": extract_risk(note_text, lines, sentences),
        "ICD Evidence": extract_icd_evidence(note_text, lines, sentences),
    }

    for group in EVIDENCE_GROUP_ORDER:
        groups[group] = unique_preserve_order(groups.get(group, []))

    return groups


def format_structured_note_evidence(note_text: str, max_items_per_group: int = 8) -> str:
    groups = extract_structured_note_evidence(note_text)

    output = []
    output.append("Supporting Note Evidence")
    output.append("-" * 80)

    any_items = False

    for group_name in EVIDENCE_GROUP_ORDER:
        items = groups.get(group_name, [])
        if not items:
            continue

        any_items = True
        output.append("")
        output.append(group_name)

        for item in items[:max_items_per_group]:
            output.append(f"- {item}")

    if not any_items:
        output.append("")
        output.append("- No structured note evidence detected.")

    return "\n".join(output)


def main() -> None:
    if len(sys.argv) < 2:
        print("Structured Note Evidence Extractor")
        print("=" * 80)
        print(r"Usage: python scripts\77_note_evidence_extractor.py input\notes\test_note_001.txt")
        return

    note_path = Path(sys.argv[1])
    if not note_path.is_absolute():
        note_path = PROJECT_ROOT / note_path

    if not note_path.exists():
        print(f"Note file not found: {note_path}")
        return

    note_text = note_path.read_text(encoding="utf-8", errors="replace")
    print(format_structured_note_evidence(note_text))


if __name__ == "__main__":
    main()