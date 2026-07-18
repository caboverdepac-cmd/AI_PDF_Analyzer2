#!/usr/bin/env python
"""
79_encounter_justification_builder.py

Clean coder-facing encounter justification report.

Purpose:
- Build encounter-level coder-facing justification from the source note.
- Extract documented CPT/ICD codes.
- Extract problems addressed, procedures, data reviewed, and risk.
- Classify MDM from discrete extracted documentation elements.
- Preserve existing CPT extraction guardrails.
- Expand evidence extraction for complex ENT/allergy/infectious disease cases.
- Preserve documented E/M family when recommending E/M level:
    99202-99205 stay new-patient family.
    99212-99215 stay established-patient family.
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
DEFAULT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "encounter_justifications"


NEW_PATIENT_LEVELS = {
    "2": "99202",
    "3": "99203",
    "4": "99204",
    "5": "99205",
}

ESTABLISHED_PATIENT_LEVELS = {
    "2": "99212",
    "3": "99213",
    "4": "99214",
    "5": "99215",
}

EM_CODES = set(NEW_PATIENT_LEVELS.values()) | set(ESTABLISHED_PATIENT_LEVELS.values())


ICD_LABELS = {
    "R49.0": "Dysphonia",
    "J30.1": "Allergic rhinitis due to pollen",
    "R09.81": "Nasal congestion",
    "H69.82": "Other Specified Disorders of Eustachian Tube",
    "R09.82": "Postnasal drip",
    "R04.0": "Epistaxis",
    "J32.9": "Chronic sinusitis, unspecified",
    "J01.90": "Acute sinusitis, unspecified",
    "T78.3XXA": "Angioedema, initial encounter",
    "T78.3XXD": "Angioedema, subsequent encounter",
    "T78.40XA": "Allergy, unspecified, initial encounter",
    "T78.40XD": "Allergy, unspecified, subsequent encounter",
    "R06.00": "Dyspnea, unspecified",
    "R06.02": "Shortness of breath",
    "J34.89": "Other specified disorders of nose and nasal sinuses",
    "E04.1": "Nontoxic single thyroid nodule",
    "G47.8": "Other sleep disorders",
    "R23.2": "Flushing",
}


KNOWN_PROBLEM_PATTERNS = [
    ("Dysphonia", r"\bdysphonia\b|\bhoarseness\b|\bvoice change\b"),
    ("Allergic rhinitis due to pollen", r"\ballergic rhinitis\b|\bseasonal allergies\b|\bpollen\b"),
    ("Nasal congestion", r"\bnasal congestion\b|\bstuffy nose\b"),
    ("Other Specified Disorders of Eustachian Tube", r"\beustachian tube\b|\betd\b|\bear pressure\b"),
    ("Postnasal drip", r"\bpostnasal drip\b|\bpost[- ]nasal drainage\b|\bpnd\b"),
    ("Sinusitis", r"\bsinusitis\b|\bsinus infection\b|\brhinosinusitis\b"),
    ("Chronic sinusitis", r"\bchronic sinusitis\b|\bchronic rhinosinusitis\b|\bcrs\b"),
    ("Recurrent sinusitis", r"\brecurrent sinusitis\b|\brecurrent rhinosinusitis\b|\brecurrent sinus infections?\b"),
    ("Epistaxis", r"\bepistaxis\b|\bnosebleed\b|\bnasal bleeding\b"),
    ("Angioedema", r"\bangioedema\b|\bangioedematous\b"),
    ("Throat tightness", r"\bthroat tightness\b|\bthroat swelling\b|\bthroat closing\b|\bclosing of throat\b"),
    ("Dyspnea or shortness of breath", r"\bdyspnea\b|\bshortness of breath\b|\bsob\b|\bdifficulty breathing\b|\bbreathing difficulty\b"),
    ("Airway compromise concern", r"\bairway compromise\b|\bairway obstruction\b|\bcompromised airway\b|\bairway symptoms?\b"),
    ("Allergic reaction", r"\ballergic reaction\b|\banaphylaxis\b|\banaphylactic\b"),
    ("Food allergy concern", r"\bfood allergy\b|\balpha[- ]?gal\b|\bmeat allergy\b"),
    ("Recurrent infection", r"\brecurrent infection\b|\brecurrent infections\b|\bresistant infection\b|\bpersistent infection\b"),
    ("MRSA infection or colonization", r"\bmrsa\b|\bmethicillin[- ]resistant staph\b|\bmethicillin[- ]resistant staphylococcus\b"),
    ("Chronic bacterial sinus infection", r"\bbacterial sinusitis\b|\bbacterial sinus infection\b|\bchronic infection\b|\bmicrobial\b"),
    ("Nontoxic single thyroid nodule", r"\bthyroid nodule\b|\bthyroid nodules\b|\bnontoxic single thyroid nodule\b"),
    ("Suspected obstructive sleep apnea", r"\bobstructive sleep apnea\b|\bsuspected osa\b|\bsleep apnea\b|\bsnoring\b|\bunrefreshed\b|\bdaily fatigue\b"),
    ("Facial flushing", r"\bflushing\b|\bfacial flushing\b|\bmalar flushing\b"),
    ("Arthralgias or joint pain", r"\barthralgia\b|\barthralgias\b|\bjoint pain\b|\bdiffuse joint pain\b"),
]


NEGATION_WORDS = [
    "denies",
    "denied",
    "no",
    "not",
    "without",
    "negative for",
    "free of",
    "absence of",
]


PROCEDURE_PATTERNS = [
    ("Diagnostic nasal endoscopy performed", r"\bnasal endoscopy\b|\bdiagnostic endoscopy\b|\b31231\b"),
    ("Flexible fiberoptic laryngoscopy performed", r"\bflexible fiber[- ]?optic laryngoscopy\b|\bflexible laryngoscopy\b|\blaryngoscopy\b|\b31575\b"),
    ("Septum examined", r"\bseptum\b"),
    ("Turbinates examined", r"\bturbinate\b|\bturbinates\b"),
    ("Middle meatus examined", r"\bmiddle meatus\b"),
    ("Superior meatus examined", r"\bsuperior meatus\b"),
    ("Sphenoethmoid recess examined", r"\bspheno[- ]?ethmoid recess\b"),
    ("Nasopharynx examined", r"\bnasopharynx\b|\bnasopharyngeal\b"),
    ("Oropharynx examined", r"\boropharynx\b|\boropharyngeal\b"),
    ("Larynx examined", r"\blarynx\b|\blaryngeal\b|\bvocal fold\b|\bvocal cord\b"),
    ("Sinus culture obtained or planned", r"\bsinus culture\b|\bculture obtained\b|\bculture taken\b|\bnew culture\b|\brepeat culture\b|\bcultured\b"),
    ("Microbiology-directed management documented", r"\bmicrobial profile\b|\bmicrobiology\b|\bculture results?\b|\bculture-directed\b"),
    ("Balloon sinuplasty or BSD planning documented", r"\bballoon sinuplasty\b|\bbsd\b|\bballoon sinus dilation\b|\bsinus dilation\b"),
]


DATA_PATTERNS = [
    ("CT sinus imaging reviewed", r"\bct\b.*\bsinus|\bsinus\b.*\bct\b"),
    ("Ultrasound reviewed or referenced", r"\bultrasound\b|\bthyroid ultrasound\b|\bus\b"),
    ("Allergy testing reviewed", r"\ballergy testing\b|\ballergy test\b"),
    ("Outside records reviewed", r"\boutside records?\b|\brecords reviewed\b"),
    ("Prior notes reviewed", r"\bprior notes?\b|\bprevious notes?\b"),
    ("Labs reviewed", r"\blabs?\b.*\breviewed|\breviewed\b.*\blabs?\b"),
    ("ANA testing ordered or reviewed", r"\bana\b|\bantinuclear antibody\b"),
    ("Anti-dsDNA testing ordered or reviewed", r"\banti[- ]?double stranded dna\b|\banti[- ]?dsdna\b|\bdsdna\b"),
    ("Autoimmune laboratory workup ordered", r"\bautoimmune panel\b|\bautoimmune workup\b|\bena profile\b|\besr\b|\bcrp\b"),
    ("Thyroid FNA ordered", r"\bfna\b|\bfine needle aspiration\b|\bultrasound[- ]guided fna\b|\bthyroid biopsy\b|\bbiopsy\b"),
    ("Afirma testing ordered if needed", r"\bafirma\b"),
    ("Home sleep study ordered", r"\bsleep study\b|\bhome sleep\b|\bsnap sleep\b|\bunattended home sleep test\b|\bah[i]?\b|\b95806\b|\bg0399\b"),
    ("C1 esterase testing ordered or reviewed", r"\bc1\s*esterase\b|\bc1[- ]?inhibitor\b|\bc1\s*inh\b"),
    ("Tryptase testing ordered or reviewed", r"\btryptase\b"),
    ("Alpha-gal testing ordered or reviewed", r"\balpha[- ]?gal\b|\balphagal\b"),
    ("Angioedema laboratory workup documented", r"\bangioedema\b.*\b(workup|labs?|testing)\b|\b(workup|labs?|testing)\b.*\bangioedema\b"),
    ("Allergy/immunology evaluation ordered or reviewed", r"\ballergy referral\b|\ballergist\b|\bimmunology\b|\ballergy/immunology\b"),
    ("Sinus culture reviewed or ordered", r"\bsinus culture\b|\brepeat sinus culture\b|\bnew sinus culture\b|\bculture results?\b"),
    ("Microbiology profile reviewed", r"\bmicrobial profile\b|\bmicrobiology\b|\borganism\b|\borganisms\b|\bsusceptibility\b|\bsensitivities\b"),
    ("MRSA culture or organism data reviewed", r"\bmrsa\b|\bmethicillin[- ]resistant\b"),
    ("Infectious Disease input ordered or reviewed", r"\binfectious disease\b|\bid referral\b|\brefer to id\b|\bid consult\b"),
]


RISK_PATTERNS = [
    ("Prescription medication management", r"\bprescription\b|\brx\b|\bprescribed\b|\bstart\b.*\b(fluticasone|azelastine|levocetirizine|antibiotic|steroid|epipen|epinephrine|gentamicin|mupirocin)\b"),
    ("Intranasal steroid prescribed", r"\bfluticasone\b|\bflonase\b|\bintranasal steroid\b"),
    ("Intranasal antihistamine prescribed", r"\bazelastine\b|\bastepro\b|\bastelin\b|\bintranasal antihistamine\b"),
    ("Oral antihistamine prescribed", r"\blevocetirizine\b|\bxyzal\b|\bcetirizine\b|\bzyrtec\b|\bfexofenadine\b|\ballegra\b|\bloratadine\b|\bclaritin\b"),
    ("Topical antibiotic management", r"\bmupirocin\b|\bbactroban\b"),
    ("Antibiotic management", r"\bamoxicillin\b|\baugmentin\b|\bdoxycycline\b|\bcefdinir\b|\bazithromycin\b|\bantibiotic\b"),
    ("Systemic steroid management", r"\bprednisone\b|\bmedrol\b|\bmethylprednisolone\b|\bsystemic steroid\b"),
    ("Epinephrine auto-injector management", r"\bepipen\b|\bepi[- ]?pen\b|\bepinephrine auto[- ]?injector\b|\bepinephrine\b"),
    ("Airway compromise risk assessed", r"\bairway compromise\b|\bairway obstruction\b|\bthroat tightness\b|\bthroat swelling\b|\bthroat closing\b|\bdifficulty breathing\b|\bdyspnea\b|\bsupraglottic airway narrowing\b"),
    ("Angioedema management", r"\bangioedema\b|\bangioedema workup\b"),
    ("Allergy referral management", r"\ballergy referral\b|\brefer.*\ballergy\b|\ballergist\b|\ballergy/immunology\b"),
    ("Gentamicin management", r"\bgentamicin\b"),
    ("MRSA management", r"\bmrsa\b|\bmethicillin[- ]resistant\b"),
    ("Resistant or recurrent infection management", r"\bresistant infection\b|\brecurrent infection\b|\bpersistent infection\b|\bculture-directed\b|\bmicrobial profile\b"),
    ("Infectious Disease referral management", r"\binfectious disease\b|\bid referral\b|\brefer to id\b|\bid consult\b"),
    ("Surgical planning or procedural risk discussion", r"\bsurgical planning\b|\bsurgery discussed\b|\bballoon sinuplasty\b|\bbsd\b|\bballoon sinus dilation\b|\bsinus dilation\b"),
    ("Thyroid biopsy or FNA planning", r"\bfna\b|\bfine needle aspiration\b|\bthyroid biopsy\b|\bultrasound[- ]guided fna\b"),
    ("Sleep apnea risk counseling", r"\bcardiovascular\b.*\brisk\b|\bmetabolic risks?\b|\buntreated osa\b|\bsleep apnea\b.*\brisk\b"),
]


PLAN_NARRATIVE_REJECT_PATTERNS = [
    r"\bfollow up\b",
    r"\breturn\b",
    r"\bred flags?\b",
    r"\bviral vs bacterial\b",
    r"\bpresents with\b",
    r"\bdiscussed\b",
    r"\breviewed\b",
    r"\bbegin\b",
    r"\bstart\b",
    r"\btake\b",
    r"\bcontinue\b",
    r"\bincrease\b",
    r"\bdecrease\b",
    r"\brecommend\b",
    r"\badvised\b",
    r"\bcounseled\b",
    r"\bsent\b",
    r"\bordered\b",
    r"\bplan\b",
]


CPT_CONTEXT_WORDS = [
    "cpt",
    "procedure",
    "procedures",
    "billing",
    "charge",
    "charges",
    "cpt code",
    "cpt codes",
    "billing code",
    "billing codes",
    "procedure code",
    "procedure codes",
    "documented cpt",
    "performed",
    "nasal endoscopy",
    "diagnostic nasal endoscopy",
    "flexible laryngoscopy",
    "laryngoscopy",
    "96127",
    "99202",
    "99203",
    "99204",
    "99205",
    "99212",
    "99213",
    "99214",
    "99215",
    "31231",
    "31575",
    "95806",
    "g0399",
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def split_lines(text: str) -> list[str]:
    return [normalize_space(line) for line in text.splitlines() if normalize_space(line)]


def normalize_problem_key(problem: str) -> str:
    text = problem.lower().strip()
    text = re.sub(r"\bprimary\b", "", text)
    text = re.sub(r"\([a-tv-z][0-9][0-9a-z](?:\.[0-9a-z]{1,4})?\)", "", text)
    text = re.sub(r"\s*-\s*[a-tv-z][0-9][0-9a-z](?:\.[0-9a-z]{1,4})?", "", text)
    text = re.sub(r"\b[a-tv-z][0-9][0-9a-z](?:\.[0-9a-z]{1,4})?\b", "", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return normalize_space(text)


def dedupe_keep_order(items: list[str]) -> list[str]:
    seen = set()
    output = []

    for item in items:
        key = normalize_problem_key(item)
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())

    return output


def dedupe_simple(items: list[str]) -> list[str]:
    seen = set()
    output = []

    for item in items:
        key = item.strip().upper()
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())

    return output


def canonicalize_problem_line(line: str) -> str:
    clean = normalize_space(line)
    clean = re.sub(r"^[\-\*\d\.\)\s]+", "", clean).strip()
    clean = re.sub(r"\s*\(Primary\)\s*$", "", clean, flags=re.I)
    clean = re.sub(
        r"\s*-\s*([A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?)\s*(?:\(Primary\))?$",
        r" (\1)",
        clean,
        flags=re.I,
    )
    return clean


def line_has_negated_problem(line: str, problem_pattern: str) -> bool:
    lower = line.lower()

    if not re.search(problem_pattern, lower, flags=re.I):
        return False

    # Proximity-based negation only: a negation word must appear within 150
    # characters BEFORE the matched problem text. This replaces the previous
    # blanket checks (e.g. "if 'without' in lower: return True"), which fired
    # whenever a negation word appeared anywhere in the line -- even when it
    # modified an unrelated clause. Example that used to be mishandled:
    #   "Patient reports epistaxis without associated dizziness."
    #   -> old logic: "without" present anywhere -> whole line negated ->
    #      epistaxis (a real, documented problem) incorrectly dropped.
    #   -> new logic: "without" is not within 150 chars BEFORE "epistaxis" ->
    #      not negated -> epistaxis correctly retained.
    # NEGATION_WORDS already includes "no", "denies", "denied", "without",
    # "negative for", so this single loop covers all prior cases, just with
    # correct proximity instead of blanket line-wide matching.
    for neg in NEGATION_WORDS:
        neg_pattern = rf"\b{re.escape(neg)}\b.{{0,150}}{problem_pattern}"
        if re.search(neg_pattern, lower, flags=re.I):
            return True

    return False


def text_has_non_negated_problem(text: str, problem_pattern: str) -> bool:
    for line in split_lines(text):
        lower = line.lower()

        if re.search(problem_pattern, lower, flags=re.I):
            if not line_has_negated_problem(line, problem_pattern):
                return True

    return False


def find_icd_codes(text: str) -> list[str]:
    codes = re.findall(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", text)
    return dedupe_simple([c.upper() for c in codes])


def line_has_cpt_context(line: str) -> bool:
    lower = line.lower()

    # "code status" (e.g. "Full Code", "DNR") is a resuscitation designation,
    # not a billing reference -- never let it trigger CPT context on its own.
    if "code status" in lower:
        return False

    return any(word in lower for word in CPT_CONTEXT_WORDS)


def find_cpt_codes(text: str) -> list[str]:
    accepted = []
    lines = split_lines(text)

    in_cpt_section = False
    remaining_section_lines = 0

    section_headers = [
        "procedure codes",
        "cpt codes",
        "billing codes",
        "charge codes",
        "procedure code",
        "cpt code",
    ]

    description_patterns = [
        r"\bestab(?:lished)?\s+pt\b",
        r"\boffice\s+visit\b",
        r"\bnew\s+pt\b",
        r"\bnasal\s+endoscopy\b",
        r"\bdiagnostic\s+nasal\s+endoscopy\b",
        r"\bbehavioral\s+assessment\b",
        r"\bemotional\s+assessment\b",
        r"\bphq\b",
        r"\blaryngoscopy\b",
        r"\bsleep study\b",
        r"\bunattended home sleep test\b",
    ]

    for line in lines:
        lower = line.lower()

        if any(header in lower for header in section_headers):
            in_cpt_section = True
            remaining_section_lines = 12

        same_line_context = line_has_cpt_context(line)

        billing_description_line = (
            re.search(r"^\s*\d{5}\b", line) is not None
            and any(
                re.search(pattern, lower, flags=re.I)
                for pattern in description_patterns
            )
        )

        if same_line_context or in_cpt_section or billing_description_line:
            for code in re.findall(r"\b[0-9]{5}\b", line):
                accepted.append(code)

        if in_cpt_section:
            remaining_section_lines -= 1
            if remaining_section_lines <= 0:
                in_cpt_section = False

    return dedupe_simple(accepted)


def get_documented_em_code(cpt_codes: list[str]) -> str:
    ems = [code for code in cpt_codes if code in EM_CODES]
    if not ems:
        return ""

    # If more than one E/M is found, prefer the highest visit level in the same way
    # the downstream provider summary previously selected E/M codes.
    return sorted(ems)[-1]


def em_family(code: str) -> str:
    code = str(code or "").strip()

    if code in NEW_PATIENT_LEVELS.values():
        return "new"

    if code in ESTABLISHED_PATIENT_LEVELS.values():
        return "established"

    return ""


def mdm_to_level(mdm: dict[str, str]) -> str:
    overall = str(mdm.get("Overall") or "").strip().lower()

    if overall == "high":
        return "5"

    if overall == "moderate":
        return "4"

    if overall == "low":
        return "3"

    return "2"


def recommend_em_cpt(mdm: dict[str, str], documented_cpt_codes: list[str] | None = None) -> str:
    documented_cpt_codes = documented_cpt_codes or []
    documented_em = get_documented_em_code(documented_cpt_codes)
    family = em_family(documented_em)
    target_level = mdm_to_level(mdm)

    if family == "new":
        return NEW_PATIENT_LEVELS.get(target_level, "99202")

    if family == "established":
        return ESTABLISHED_PATIENT_LEVELS.get(target_level, "99212")

    # If no E/M was documented, preserve the original conservative alpha behavior:
    # assume established outpatient E/M unless a future patient-status detector is added.
    return ESTABLISHED_PATIENT_LEVELS.get(target_level, "99212")


def em_family_note(documented_cpt_codes: list[str], recommended_em: str) -> str:
    documented_em = get_documented_em_code(documented_cpt_codes)

    if not documented_em:
        return (
            "No documented E/M family was found. The recommendation defaults to the established-patient "
            "office/outpatient family until new-vs-established status can be confirmed."
        )

    family = em_family(documented_em)

    if family == "new":
        return (
            f"Documented E/M {documented_em} is in the new-patient family. "
            f"The recommendation preserves the new-patient family and adjusts only the MDM-equivalent level to {recommended_em}."
        )

    if family == "established":
        return (
            f"Documented E/M {documented_em} is in the established-patient family. "
            f"The recommendation preserves the established-patient family and adjusts only the MDM-equivalent level to {recommended_em}."
        )

    return "Unable to determine documented E/M family."


def is_plan_narrative(line: str) -> bool:
    lower = line.lower()
    return any(re.search(pattern, lower) for pattern in PLAN_NARRATIVE_REJECT_PATTERNS)


def extract_documented_problem_lines(text: str) -> list[str]:
    lines = split_lines(text)
    candidates = []

    diagnosis_headers = re.compile(
        r"\b(assessment|diagnosis|diagnoses|impression|problems addressed|problem list|icd)\b",
        re.I,
    )

    for line in lines:
        if len(line) > 150:
            continue

        if is_plan_narrative(line):
            continue

        if diagnosis_headers.fullmatch(line.strip()):
            continue

        if re.search(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", line):
            candidates.append(canonicalize_problem_line(line))
            continue

        for label, pattern in KNOWN_PROBLEM_PATTERNS:
            if re.search(pattern, line.lower(), flags=re.I):
                if not line_has_negated_problem(line, pattern):
                    candidates.append(label)
                break

    return dedupe_keep_order(candidates)


def extract_known_problems(text: str, icd_codes: list[str]) -> list[str]:
    problems = []

    for code in icd_codes:
        label = ICD_LABELS.get(code)
        if label:
            problems.append(f"{label} ({code})")

    existing_keys = {normalize_problem_key(p) for p in problems}

    for label, pattern in KNOWN_PROBLEM_PATTERNS:
        if normalize_problem_key(label) in existing_keys:
            continue

        if text_has_non_negated_problem(text, pattern):
            problems.append(label)
            existing_keys.add(normalize_problem_key(label))

    for line_problem in extract_documented_problem_lines(text):
        key = normalize_problem_key(line_problem)

        if not key:
            continue

        if key in existing_keys:
            continue

        if is_plan_narrative(line_problem):
            continue

        problems.append(line_problem)
        existing_keys.add(key)

    return dedupe_keep_order(problems)


def extract_pattern_items(text: str, patterns: list[tuple[str, str]]) -> list[str]:
    # Previously this matched patterns anywhere in the note with no negation
    # check, so "patient denies prescription medication use" or "no allergy
    # testing performed" would still register as documented Risk/Data items
    # and inflate the MDM level. Now reuses the same line-by-line, proximity-
    # based negation check that Problems extraction already relies on.
    found = []

    for label, pattern in patterns:
        if text_has_non_negated_problem(text, pattern):
            found.append(label)

    return dedupe_simple(found)


def classify_mdm(problems: list[str], data: list[str], risk: list[str]) -> dict[str, str]:
    problem_count = len(problems)
    data_count = len(data)

    if problem_count >= 3:
        problems_level = "Moderate"
    elif problem_count >= 1:
        problems_level = "Low"
    else:
        problems_level = "Minimal"

    if data_count >= 3:
        data_level = "Moderate"
    elif data_count >= 1:
        data_level = "Limited"
    else:
        data_level = "Minimal"

    moderate_risk_markers = [
        "Prescription medication management",
        "Epinephrine auto-injector management",
        "Airway compromise risk assessed",
        "Angioedema management",
        "Gentamicin management",
        "MRSA management",
        "Resistant or recurrent infection management",
        "Infectious Disease referral management",
        "Surgical planning or procedural risk discussion",
        "Thyroid biopsy or FNA planning",
        "Sleep apnea risk counseling",
    ]

    if any(any(marker in r for marker in moderate_risk_markers) for r in risk):
        risk_level = "Moderate"
    elif risk:
        risk_level = "Low"
    else:
        risk_level = "Minimal"

    levels = [problems_level, data_level, risk_level]
    moderate_count = sum(1 for x in levels if x == "Moderate")
    low_or_higher_count = sum(1 for x in levels if x in {"Low", "Limited", "Moderate"})

    if moderate_count >= 2:
        overall = "Moderate"
    elif low_or_higher_count >= 2:
        overall = "Low"
    else:
        overall = "Minimal"

    return {
        "Problems": problems_level,
        "Data": data_level,
        "Risk": risk_level,
        "Overall": overall,
    }


def connect_db(db_path: Path) -> sqlite3.Connection | None:
    if not db_path.exists():
        return None

    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    return con


def table_exists(con: sqlite3.Connection, table: str) -> bool:
    cur = con.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def get_guideline_evidence(con: sqlite3.Connection, code: str, limit: int = 3) -> list[dict[str, str]]:
    if not table_exists(con, "guideline_chunks"):
        return []

    cur = con.cursor()
    cur.execute("PRAGMA table_info(guideline_chunks)")
    cols = [row["name"] for row in cur.fetchall()]

    text_col = next((c for c in ["chunk_text", "text", "content", "clean_text"] if c in cols), None)
    pdf_col = next((c for c in ["pdf_base", "source_pdf", "document_name"] if c in cols), None)
    page_col = next((c for c in ["page_number", "page"] if c in cols), None)

    if not text_col:
        return []

    select_cols = [text_col]

    if pdf_col:
        select_cols.append(pdf_col)

    if page_col:
        select_cols.append(page_col)

    sql = f"""
        SELECT {", ".join(select_cols)}
        FROM guideline_chunks
        WHERE {text_col} LIKE ?
        LIMIT 25
    """

    rows = cur.execute(sql, (f"%{code}%",)).fetchall()

    scored = []

    for row in rows:
        text = normalize_space(row[text_col])

        if not text:
            continue

        score = 0

        if re.search(rf"\b{re.escape(code)}\b", text):
            score += 100

        if "office or other outpatient" in text.lower() and code.startswith("992"):
            score += 40

        if "nasal/sinus endoscope" in text.lower() and code == "31231":
            score += 80

        if "diagnostic evaluation" in text.lower() and code == "31231":
            score += 50

        cpt_count = len(set(re.findall(r"\b[0-9]{5}\b", text)))

        if cpt_count > 12:
            score -= 30

        scored.append((score, row, text))

    scored.sort(key=lambda x: x[0], reverse=True)

    evidence = []

    for score, row, text in scored[:limit]:
        evidence.append(
            {
                "text": text[:700],
                "source": str(row[pdf_col]) if pdf_col else "guideline_chunks",
                "page": str(row[page_col]) if page_col else "",
                "score": str(score),
            }
        )

    return evidence


def extract_relevant_cpt_evidence(
    con: sqlite3.Connection | None,
    cpt_codes: list[str],
) -> dict[str, list[dict[str, str]]]:
    if con is None:
        return {}

    evidence_by_code = {}

    for code in cpt_codes:
        evidence_by_code[code] = get_guideline_evidence(con, code, limit=3)

    return evidence_by_code


def format_section(title: str, items: list[str]) -> list[str]:
    lines = [title, "-" * 80]

    if items:
        for item in items:
            lines.append(f"- {item}")
    else:
        lines.append("- None identified")

    lines.append("")
    return lines


def build_report(note_path: Path, db_path: Path) -> str:
    note_text = read_text(note_path)

    icd_codes = find_icd_codes(note_text)
    documented_cpt_codes = find_cpt_codes(note_text)

    problems = extract_known_problems(note_text, icd_codes)
    procedures = extract_pattern_items(note_text, PROCEDURE_PATTERNS)
    data = extract_pattern_items(note_text, DATA_PATTERNS)
    risk = extract_pattern_items(note_text, RISK_PATTERNS)

    mdm = classify_mdm(problems, data, risk)
    recommended_em = recommend_em_cpt(mdm, documented_cpt_codes)
    family_note = em_family_note(documented_cpt_codes, recommended_em)

    con = connect_db(db_path)
    evidence_by_code = extract_relevant_cpt_evidence(con, documented_cpt_codes)

    if con:
        con.close()

    lines = []
    lines.append("ENCOUNTER JUSTIFICATION REPORT")
    lines.append("=" * 80)
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Input note: {note_path}")
    lines.append(f"Database:   {db_path}")
    lines.append("")

    lines.append("Recommended Coding Summary")
    lines.append("-" * 80)
    lines.append(f"Recommended E/M CPT: {recommended_em}")
    lines.append(
        "Documented CPT Codes: "
        + (", ".join(documented_cpt_codes) if documented_cpt_codes else "None identified")
    )
    lines.append(
        "Documented ICD Codes: "
        + (", ".join(icd_codes) if icd_codes else "None identified")
    )
    lines.append(f"E/M Family Rule: {family_note}")
    lines.append("")

    lines.extend(format_section("Problems Addressed", problems))
    lines.extend(format_section("Procedure Documentation", procedures))
    lines.extend(format_section("Data Reviewed", data))
    lines.extend(format_section("Risk", risk))

    lines.append("MDM Assessment")
    lines.append("-" * 80)
    lines.append(f"Problems: {mdm['Problems']}")
    lines.append(f"Data: {mdm['Data']}")
    lines.append(f"Risk: {mdm['Risk']}")
    lines.append(f"Overall: {mdm['Overall']}")
    lines.append("")

    if evidence_by_code:
        lines.append("CPT Guideline Evidence")
        lines.append("-" * 80)

        for code, evidence_items in evidence_by_code.items():
            lines.append(f"{code}:")

            if not evidence_items:
                lines.append("  - No direct KB evidence found")
            else:
                for ev in evidence_items:
                    source = ev.get("source", "")
                    page = ev.get("page", "")
                    src_text = source

                    if page:
                        src_text += f", page {page}"

                    lines.append(f"  - {ev['text']}")
                    lines.append(f"    Source: {src_text}")

            lines.append("")

    lines.append("Coder-Facing Justification")
    lines.append("-" * 80)
    lines.append(
        f"The encounter supports {recommended_em} based on {mdm['Overall'].lower()} medical decision making. "
        f"Problems addressed, data reviewed, and risk were extracted as discrete documentation elements. "
        f"Plan instructions and narrative follow-up language were intentionally excluded from the Problems Addressed section."
    )
    lines.append(family_note)

    if "Diagnostic nasal endoscopy performed" in procedures and "31231" in documented_cpt_codes:
        lines.append(
            "CPT 31231 is supported when diagnostic nasal endoscopy is documented with examination of relevant intranasal/nasopharyngeal structures."
        )

    if "Flexible fiberoptic laryngoscopy performed" in procedures and "31575" in documented_cpt_codes:
        lines.append(
            "CPT 31575 is supported when flexible fiberoptic laryngoscopy is documented with examination of relevant laryngeal/pharyngeal structures."
        )

    if risk:
        lines.append(
            "Risk is supported by documented medication management, prescription-level treatment decisions, referral management, infection management, airway-risk assessment, and/or procedural planning."
        )

    lines.append("")
    return "\n".join(lines)


def save_report(report: str, note_path: Path) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"{note_path.stem}_encounter_justification_{timestamp}.txt"

    out_path.write_text(report, encoding="utf-8")
    return out_path


def main() -> None:
    note_path = Path(sys.argv[1]) if len(sys.argv) >= 2 else DEFAULT_NOTE
    db_path = Path(sys.argv[2]) if len(sys.argv) >= 3 else DEFAULT_DB

    if not note_path.exists():
        print(f"ERROR: Note file not found: {note_path}")
        sys.exit(1)

    report = build_report(note_path, db_path)
    out_path = save_report(report, note_path)

    print(report)
    print("=" * 80)
    print(f"Saved report: {out_path}")


if __name__ == "__main__":
    main()
