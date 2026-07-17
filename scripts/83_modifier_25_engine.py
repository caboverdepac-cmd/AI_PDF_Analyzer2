#!/usr/bin/env python
"""
83_modifier_25_engine.py

Dedicated Modifier 25 analysis engine.

Purpose:
- Detect same-day E/M + procedure combinations.
- Evaluate whether documentation supports a separately identifiable E/M service.
- Produce a coder-facing Modifier 25 recommendation.

Usage:
    python scripts\83_modifier_25_engine.py input\notes\test_note_001.txt
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "modifier_25"


EM_CODES = {
    "99202", "99203", "99204", "99205",
    "99211", "99212", "99213", "99214", "99215",
}


PROCEDURE_CODES_REQUIRING_REVIEW = {
    "31231": "Diagnostic nasal endoscopy",
}


PROBLEM_PATTERNS = [
    ("Dysphonia", r"\bdysphonia\b|\bhoarseness\b|\bvoice change\b"),
    ("Allergic rhinitis", r"\ballergic rhinitis\b|\bseasonal allergies\b|\bpollen\b"),
    ("Nasal congestion", r"\bnasal congestion\b|\bstuffy nose\b"),
    ("Eustachian tube dysfunction", r"\beustachian tube\b|\betd\b|\bear pressure\b"),
    ("Postnasal drip", r"\bpostnasal drip\b|\bpost[- ]nasal drainage\b|\bpnd\b"),
    ("Sinusitis", r"\bsinusitis\b|\bsinus infection\b|\brhinosinusitis\b"),
]


EVALUATION_PATTERNS = [
    ("History documented", r"\bhistory of present illness\b|\bhpi\b|\bpresents\b|\bcomplains\b|\breports\b"),
    ("Assessment documented", r"\bassessment\b|\bimpression\b|\bdiagnosis\b|\bdiagnoses\b"),
    ("Plan documented", r"\bplan\b|\brecommend\b|\bstart\b|\bbegin\b|\bcontinue\b|\bfollow up\b"),
    ("Data reviewed", r"\bct\b|\bimaging\b|\ballergy testing\b|\brecords reviewed\b|\blabs reviewed\b"),
    ("Medication management", r"\bprescribed\b|\bprescription\b|\brx\b|\bfluticasone\b|\bazelastine\b|\blevocetirizine\b|\bantibiotic\b"),
]


PROCEDURE_PATTERNS = [
    ("Diagnostic nasal endoscopy documented", r"\bnasal endoscopy\b|\bdiagnostic endoscopy\b|\b31231\b"),
    ("Intranasal structures examined", r"\bseptum\b|\bturbinate\b|\bmiddle meatus\b|\bsuperior meatus\b|\bnasopharynx\b|\boropharynx\b"),
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def split_lines(text: str) -> list[str]:
    return [normalize_space(line) for line in text.splitlines() if normalize_space(line)]


def dedupe_keep_order(items: list[str]) -> list[str]:
    seen = set()
    output = []

    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())

    return output


def extract_cpt_codes(text: str) -> list[str]:
    accepted = []

    context_words = [
        "cpt",
        "procedure",
        "procedures",
        "billing",
        "charge",
        "charges",
        "code",
        "codes",
        "coded",
        "performed",
        "nasal endoscopy",
        "diagnostic nasal endoscopy",
        "992",
        "31231",
        "96127",
    ]

    for line in split_lines(text):
        lower = line.lower()
        if not any(word in lower for word in context_words):
            continue

        for code in re.findall(r"\b\d{5}\b", line):
            accepted.append(code)

    return dedupe_keep_order(accepted)


def extract_items(text: str, patterns: list[tuple[str, str]]) -> list[str]:
    found = []
    lower = text.lower()

    for label, pattern in patterns:
        if re.search(pattern, lower, flags=re.I):
            found.append(label)

    return dedupe_keep_order(found)


def detect_em_codes(cpt_codes: list[str]) -> list[str]:
    return [code for code in cpt_codes if code in EM_CODES]


def detect_procedure_codes(cpt_codes: list[str]) -> list[str]:
    return [code for code in cpt_codes if code in PROCEDURE_CODES_REQUIRING_REVIEW]


def score_modifier_25(
    em_codes: list[str],
    procedure_codes: list[str],
    problems: list[str],
    evaluation_items: list[str],
    procedure_items: list[str],
) -> dict[str, object]:
    score = 0
    findings = []

    if em_codes:
        score += 20
        findings.append(("PASS", "E/M code documented", ", ".join(em_codes)))
    else:
        findings.append(("FAIL", "No E/M code documented", "Modifier 25 requires an E/M service."))

    if procedure_codes:
        score += 20
        proc_desc = ", ".join(
            f"{code} ({PROCEDURE_CODES_REQUIRING_REVIEW.get(code, 'Procedure')})"
            for code in procedure_codes
        )
        findings.append(("PASS", "Same-day procedure documented", proc_desc))
    else:
        findings.append(("FAIL", "No separately reportable procedure identified", "No Modifier 25 trigger found."))

    if len(problems) >= 2:
        score += 20
        findings.append(("PASS", "Separate problems addressed", ", ".join(problems[:6])))
    elif len(problems) == 1:
        score += 10
        findings.append(("REVIEW", "Only one problem clearly extracted", problems[0]))
    else:
        findings.append(("FAIL", "No separate problems extracted", "Problem documentation not identified."))

    if len(evaluation_items) >= 3:
        score += 20
        findings.append(("PASS", "E/M work documented", ", ".join(evaluation_items)))
    elif evaluation_items:
        score += 10
        findings.append(("REVIEW", "Some E/M work documented", ", ".join(evaluation_items)))
    else:
        findings.append(("FAIL", "No E/M work extracted", "History, assessment, plan, data, or medication management not identified."))

    if procedure_items:
        score += 10
        findings.append(("PASS", "Procedure documentation present", ", ".join(procedure_items)))
    else:
        findings.append(("REVIEW", "Procedure details limited", "Procedure code present but procedure details not strongly extracted."))

    if em_codes and procedure_codes and len(problems) >= 2 and len(evaluation_items) >= 3:
        score += 10
        findings.append(("PASS", "Separately identifiable E/M likely", "Documentation supports E/M work beyond the procedure note."))

    score = max(0, min(100, score))

    if score >= 85:
        recommendation = "SUPPORTED"
    elif score >= 60:
        recommendation = "REVIEW"
    else:
        recommendation = "NOT SUPPORTED"

    return {
        "score": score,
        "recommendation": recommendation,
        "findings": findings,
    }


def build_report(note_path: Path) -> str:
    text = read_text(note_path)

    cpt_codes = extract_cpt_codes(text)
    em_codes = detect_em_codes(cpt_codes)
    procedure_codes = detect_procedure_codes(cpt_codes)

    problems = extract_items(text, PROBLEM_PATTERNS)
    evaluation_items = extract_items(text, EVALUATION_PATTERNS)
    procedure_items = extract_items(text, PROCEDURE_PATTERNS)

    result = score_modifier_25(
        em_codes=em_codes,
        procedure_codes=procedure_codes,
        problems=problems,
        evaluation_items=evaluation_items,
        procedure_items=procedure_items,
    )

    lines = []
    lines.append("MODIFIER 25 ANALYSIS REPORT")
    lines.append("=" * 80)
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Input note: {note_path}")
    lines.append("")

    lines.append("Coding Combination")
    lines.append("-" * 80)
    lines.append("E/M Codes: " + (", ".join(em_codes) if em_codes else "None identified"))
    lines.append("Procedure Codes Requiring Review: " + (", ".join(procedure_codes) if procedure_codes else "None identified"))
    lines.append("All CPT Codes Detected: " + (", ".join(cpt_codes) if cpt_codes else "None identified"))
    lines.append("")

    lines.append("Separate E/M Documentation")
    lines.append("-" * 80)
    lines.append("Problems Addressed: " + (", ".join(problems) if problems else "None identified"))
    lines.append("E/M Work: " + (", ".join(evaluation_items) if evaluation_items else "None identified"))
    lines.append("Procedure Documentation: " + (", ".join(procedure_items) if procedure_items else "None identified"))
    lines.append("")

    lines.append("Modifier 25 Recommendation")
    lines.append("-" * 80)
    lines.append(f"Recommendation: {result['recommendation']}")
    lines.append(f"Confidence Score: {result['score']}%")
    lines.append("")

    lines.append("Findings")
    lines.append("-" * 80)

    for status, title, detail in result["findings"]:
        lines.append(f"[{status}] {title}")
        lines.append(f"  {detail}")
        lines.append("")

    lines.append("Coder Note")
    lines.append("-" * 80)

    if result["recommendation"] == "SUPPORTED":
        lines.append(
            "Modifier 25 appears supported because a separately identifiable E/M service "
            "is documented on the same date as a separately reportable procedure. Final use "
            "should still be confirmed against payer policy and local coding guidance."
        )
    elif result["recommendation"] == "REVIEW":
        lines.append(
            "Modifier 25 may be appropriate, but documentation should be manually reviewed "
            "to confirm the E/M service is significant and separately identifiable from the procedure."
        )
    else:
        lines.append(
            "Modifier 25 is not clearly supported based on the extracted documentation. "
            "Additional E/M documentation may be needed."
        )

    lines.append("")
    return "\n".join(lines)


def save_report(report: str, note_path: Path) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = OUTPUT_DIR / f"{note_path.stem}_modifier_25_{timestamp}.txt"

    out_path.write_text(report, encoding="utf-8")
    return out_path


def main() -> None:
    note_path = Path(sys.argv[1]) if len(sys.argv) >= 2 else DEFAULT_NOTE

    if not note_path.exists():
        print(f"ERROR: Note file not found: {note_path}")
        sys.exit(1)

    report = build_report(note_path)
    out_path = save_report(report, note_path)

    print(report)
    print("=" * 80)
    print(f"Saved report: {out_path}")


if __name__ == "__main__":
    main()