# scripts\78_evidence_ranker.py
"""
KB Evidence Ranker
AI_PDF_Analyzer

Purpose:
Rank guideline KB chunks by true coding usefulness.

Main improvement:
A CPT code merely appearing in a list is NOT enough to classify the chunk
as primary support.

Evidence categories:
- PRIMARY_DESCRIPTOR
- MDM_SUPPORT
- TIME_SUPPORT
- MODIFIER_SUPPORT
- EXCLUSION_RULE
- CROSS_REFERENCE
- INCIDENTAL_REFERENCE
"""

from __future__ import annotations

import re
from typing import Dict, List


PRIMARY_DESCRIPTOR = "Primary descriptor/support"
PRIMARY_EM_DESCRIPTOR = "Primary E/M descriptor/support"
MDM_SUPPORT = "E/M MDM support"
TIME_SUPPORT = "E/M time support"
MODIFIER_SUPPORT = "Modifier support"
EXCLUSION_RULE = "Exclusion/do-not-report rule"
CROSS_REFERENCE = "Cross-reference"
INCIDENTAL_REFERENCE = "Incidental/code-list reference"
GENERAL_SUPPORT = "General guideline support"


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def count_cpt_codes(text: str) -> int:
    return len(re.findall(r"\b\d{5}\b", text or ""))


def contains_any(text: str, phrases: List[str]) -> bool:
    lower = text.lower()
    return any(phrase.lower() in lower for phrase in phrases)


def get_text_after_cpt(cpt_code: str, text: str, window: int = 260) -> str:
    text = normalize_space(text)
    match = re.search(rf"\b{re.escape(cpt_code)}\b", text)
    if not match:
        return ""

    start = match.start()
    return text[start:start + window]


def is_true_em_descriptor(cpt_code: str, text: str) -> bool:
    """
    True E/M descriptor usually looks like:

    99214 Office or other outpatient visit for the evaluation and management
    of an established patient, which requires ... moderate level of MDM.
    """

    if not cpt_code.startswith("992"):
        return False

    nearby = get_text_after_cpt(cpt_code, text, window=360).lower()

    if not nearby:
        return False

    required_descriptor_terms = [
        "office or other outpatient visit",
        "evaluation and management",
    ]

    if not all(term in nearby for term in required_descriptor_terms):
        return False

    level_terms_by_code = {
        "99202": ["straightforward medical decision making"],
        "99203": ["low level of medical decision making"],
        "99204": ["moderate level of medical decision making"],
        "99205": ["high level of medical decision making"],
        "99212": ["straightforward medical decision making"],
        "99213": ["low level of medical decision making"],
        "99214": ["moderate level of medical decision making"],
        "99215": ["high level of medical decision making"],
    }

    expected_terms = level_terms_by_code.get(cpt_code, [])

    if expected_terms and not contains_any(nearby, expected_terms):
        return False

    return True


def is_true_31231_descriptor(cpt_code: str, text: str) -> bool:
    if cpt_code != "31231":
        return False

    nearby = get_text_after_cpt(cpt_code, text, window=420).lower()
    full = normalize_space(text).lower()

    if "31231 nasal endoscopy, diagnostic" in nearby:
        return True

    if (
        "codes 31231-31235" in full
        and "nasal/sinus endoscope" in full
        and "middle and superior meatus" in full
        and "spheno-ethmoid recess" in full
    ):
        return True

    return False


def is_true_31575_descriptor(cpt_code: str, text: str) -> bool:
    if cpt_code != "31575":
        return False

    nearby = get_text_after_cpt(cpt_code, text, window=260).lower()

    return (
        "laryngoscopy" in nearby
        and "flexible" in nearby
        and "diagnostic" in nearby
    )


def is_true_69210_descriptor(cpt_code: str, text: str) -> bool:
    if cpt_code != "69210":
        return False

    nearby = get_text_after_cpt(cpt_code, text, window=260).lower()

    return (
        "cerumen" in nearby
        and ("removal" in nearby or "impacted" in nearby)
    )


def is_primary_descriptor(cpt_code: str, text: str) -> bool:
    return (
        is_true_em_descriptor(cpt_code, text)
        or is_true_31231_descriptor(cpt_code, text)
        or is_true_31575_descriptor(cpt_code, text)
        or is_true_69210_descriptor(cpt_code, text)
    )


def is_exclusion_rule(cpt_code: str, text: str) -> bool:
    lower = normalize_space(text).lower()

    if cpt_code not in lower:
        return False

    exclusion_terms = [
        "do not report",
        "not report",
        "should not be reported",
        "may not be reported",
    ]

    return contains_any(lower, exclusion_terms)


def is_cross_reference(cpt_code: str, text: str) -> bool:
    lower = normalize_space(text).lower()

    if cpt_code not in lower:
        return False

    cross_reference_terms = [
        "use",
        "in conjunction with",
        "see",
        "list separately",
        "reported separately",
        "code for primary procedure",
        "for services of",
    ]

    if contains_any(lower, cross_reference_terms) and not is_primary_descriptor(cpt_code, text):
        return True

    return False


def is_code_list_noise(cpt_code: str, text: str) -> bool:
    lower = normalize_space(text).lower()

    if cpt_code not in lower:
        return False

    if is_primary_descriptor(cpt_code, text):
        return False

    if count_cpt_codes(lower) >= 8:
        return True

    noisy_context_terms = [
        "code is out of numerical sequence",
        "preventive medicine",
        "prolonged service",
        "prolonged total time",
        "clinical staff time",
        "pelvic examination",
        "unlisted evaluation and management",
        "care management services",
        "psychiatric",
        "psychological or neuropsychological",
        "health risk assessment",
    ]

    return contains_any(lower, noisy_context_terms)


def classify_kb_evidence(cpt_code: str, text: str) -> str:
    lower = normalize_space(text).lower()

    if is_primary_descriptor(cpt_code, text):
        if cpt_code.startswith("992"):
            return PRIMARY_EM_DESCRIPTOR
        return PRIMARY_DESCRIPTOR

    if is_exclusion_rule(cpt_code, text):
        return EXCLUSION_RULE

    if is_cross_reference(cpt_code, text):
        return CROSS_REFERENCE

    if is_code_list_noise(cpt_code, text):
        return INCIDENTAL_REFERENCE

    if cpt_code.startswith("992") and "medical decision making" in lower:
        return MDM_SUPPORT

    if cpt_code.startswith("992") and "time" in lower and ("minutes" in lower or "total time" in lower):
        return TIME_SUPPORT

    if "modifier 25" in lower or "modifier 52" in lower or "modifier 53" in lower:
        return MODIFIER_SUPPORT

    if cpt_code in lower:
        return GENERAL_SUPPORT

    return INCIDENTAL_REFERENCE


def score_kb_evidence(cpt_code: str, text: str, source: str = "", page: str = "") -> int:
    lower = normalize_space(text).lower()
    evidence_type = classify_kb_evidence(cpt_code, text)

    score = 0

    if cpt_code in lower:
        score += 50

    if evidence_type == PRIMARY_EM_DESCRIPTOR:
        score += 350

    elif evidence_type == PRIMARY_DESCRIPTOR:
        score += 350

    elif evidence_type == MDM_SUPPORT:
        score += 120

    elif evidence_type == TIME_SUPPORT:
        score += 90

    elif evidence_type == MODIFIER_SUPPORT:
        score += 80

    elif evidence_type == EXCLUSION_RULE:
        score += 45

    elif evidence_type == CROSS_REFERENCE:
        score -= 50

    elif evidence_type == INCIDENTAL_REFERENCE:
        score -= 100

    elif evidence_type == GENERAL_SUPPORT:
        score += 25

    if cpt_code == "99214" and evidence_type == PRIMARY_EM_DESCRIPTOR:
        if "moderate level of medical decision making" in lower:
            score += 75
        if "30 minutes must be met or exceeded" in lower:
            score += 50
        if "established patient" in lower:
            score += 40

    if cpt_code == "31231" and evidence_type == PRIMARY_DESCRIPTOR:
        if "nasal/sinus endoscope" in lower:
            score += 75
        if "middle and superior meatus" in lower:
            score += 60
        if "spheno-ethmoid recess" in lower:
            score += 60
        if "nasal endoscopy, diagnostic" in lower:
            score += 75

    if "6lqx" in lower or "vroh" in lower:
        score -= 500

    if len(lower) < 50:
        score -= 25

    return score


def rank_kb_candidates(cpt_code: str, candidates: List[Dict[str, str]], limit: int = 5) -> List[Dict[str, str]]:
    ranked = []

    for candidate in candidates:
        item = dict(candidate)
        text = item.get("text", "")
        source = item.get("pdf_base", "")
        page = item.get("page_number", "")

        item["evidence_type"] = classify_kb_evidence(cpt_code, text)
        item["score"] = str(score_kb_evidence(cpt_code, text, source, page))

        ranked.append(item)

    ranked.sort(key=lambda item: int(item.get("score", "0")), reverse=True)

    useful = []

    for item in ranked:
        evidence_type = item.get("evidence_type", "")
        score = int(item.get("score", "0"))

        if evidence_type in {
            PRIMARY_DESCRIPTOR,
            PRIMARY_EM_DESCRIPTOR,
            MDM_SUPPORT,
            TIME_SUPPORT,
            MODIFIER_SUPPORT,
            EXCLUSION_RULE,
            GENERAL_SUPPORT,
        } and score > 0:
            useful.append(item)

    return useful[:limit]