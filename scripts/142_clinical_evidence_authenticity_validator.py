#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
142_clinical_evidence_authenticity_validator.py

Purpose:
    Second-pass validation of Script 141 retained clinical discovery candidates.

    Script 141 determines whether discovered text appears clinically relevant.
    Script 142 determines whether that text is authentic source-clinical evidence
    or merely an audit-generated abstraction of clinical evidence.

    This script does NOT create benchmark cases.

Input:
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\clinical_discovery_candidates_141.json

Outputs:
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\authentic_clinical_evidence_142.json
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\authentic_clinical_evidence_142.jsonl
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\142_clinical_evidence_authenticity_report.txt
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_PATH = PROJECT_ROOT / "analytics" / "benchmark_execution" / "clinical_discovery_candidates_141.json"

OUTPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "authentic_clinical_evidence_142.json"
OUTPUT_JSONL = PROJECT_ROOT / "analytics" / "benchmark_execution" / "authentic_clinical_evidence_142.jsonl"
OUTPUT_REPORT = PROJECT_ROOT / "analytics" / "benchmark_execution" / "142_clinical_evidence_authenticity_report.txt"


AUTHENTIC_CLINICAL_EVIDENCE = "AUTHENTIC_CLINICAL_EVIDENCE"
ABSTRACTED_CLINICAL_SUMMARY = "ABSTRACTED_CLINICAL_SUMMARY"
NON_CLINICAL = "NON_CLINICAL"


TARGET_CATEGORIES = {
    "CHRONIC_ILLNESS",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
    "TEST_ORDERING",
    "MEDICATION_MANAGEMENT",
    "FOLLOWUP_DECISION",
    "DIAGNOSIS",
}


ABSTRACTED_SUMMARY_PATTERNS = [
    r"\bproblems addressed\b",
    r"\be/m work\b",
    r"\bem work\b",
    r"\bprocedure documentation\b",
    r"\bseparate e/m documentation\b",
    r"\bseparate em documentation\b",
    r"\bhistory documented\b",
    r"\bassessment documented\b",
    r"\bplan documented\b",
    r"\bdata reviewed\b",
    r"\bmedication management\b",
    r"\bdiagnostic nasal endoscopy documented\b",
    r"\bintranasal structures examined\b",
    r"\bdocumentation present\b",
    r"\bdocumented, plan documented\b",
    r"\bmdm assessment\b",
    r"\be/m documentation\b",
    r"\bworkup documented\b",
    r"\bdiagnostic documentation\b",
    r"\bpass\b",
    r"\bfail\b",
    r"\breview required\b",
]


NON_CLINICAL_PATTERNS = [
    r"<[^>]+>",
    r"&lt;[^&]+&gt;",
    r"\baudit_risk_level\b",
    r"\bdocumentation_score\b",
    r"\bmodifier analysis\b",
    r"\brecommended e/m\b",
    r"\bdoc risk\b",
    r"\bbenchmark\b",
    r"\banalytics\b",
    r"\bjson\b",
    r"\bmetadata\b",
    r"\bsource_file\b",
    r"\bfile_path\b",
    r"\binput_path\b",
    r"\boutput_path\b",
    r"\btimestamp\b",
    r"\bgenerated\b",
    r"^\s*[\{\}\[\],]+\s*$",
    r"^\s*\"[a-zA-Z0-9_]+\"\s*:",
]


AUTHENTIC_CLINICAL_PATTERNS = [
    r"\bpatient\b",
    r"\bpt\b",
    r"\bhe\b",
    r"\bshe\b",
    r"\bthey\b",
    r"\bdenies\b",
    r"\breports\b",
    r"\bcomplains\b",
    r"\bpresents\b",
    r"\bcontinues\b",
    r"\bhas\b",
    r"\bwith\b",
    r"\bwithout\b",
    r"\bsymptoms\b",
    r"\bpain\b",
    r"\bpressure\b",
    r"\bcongestion\b",
    r"\bdrainage\b",
    r"\bpostnasal\b",
    r"\bhearing loss\b",
    r"\btinnitus\b",
    r"\bdizziness\b",
    r"\bdysphagia\b",
    r"\bhoarseness\b",
    r"\bepistaxis\b",
    r"\bsinusitis\b",
    r"\brhinitis\b",
    r"\botitis\b",
    r"\bassessment\b",
    r"\bimpression\b",
    r"\bplan\b",
    r"\bordered\b",
    r"\border\b",
    r"\bct\b",
    r"\bmri\b",
    r"\bultrasound\b",
    r"\baudiogram\b",
    r"\bculture\b",
    r"\blabs\b",
    r"\bcbc\b",
    r"\bprescribed\b",
    r"\bstart\b",
    r"\bstarted\b",
    r"\bcontinue\b",
    r"\bdiscontinue\b",
    r"\bstop\b",
    r"\brefill\b",
    r"\bflonase\b",
    r"\bazelastine\b",
    r"\baugmentin\b",
    r"\bprednisone\b",
    r"\bantibiotic\b",
    r"\bsteroid\b",
    r"\brecommend\b",
    r"\brecommended\b",
    r"\bdiscussed\b",
    r"\brisks\b",
    r"\bbenefits\b",
    r"\balternatives\b",
    r"\bconsent\b",
    r"\bprocedure\b",
    r"\bsurgery\b",
    r"\bseptoplasty\b",
    r"\bturbinate\b",
    r"\btonsillectomy\b",
    r"\bfollow up\b",
    r"\bfollow-up\b",
    r"\breturn\b",
    r"\brecheck\b",
    r"\bprn\b",
]


AUTHENTIC_ACTION_PATTERNS = [
    r"\border(ed)?\b",
    r"\bprescrib(ed|e)?\b",
    r"\bstart(ed)?\b",
    r"\bcontinue\b",
    r"\bstop\b",
    r"\bdiscuss(ed)?\b",
    r"\brecommend(ed)?\b",
    r"\brefer(red)?\b",
    r"\bfollow[- ]?up\b",
    r"\breturn\b",
    r"\bmonitor\b",
    r"\bschedule(d)?\b",
    r"\bplan\b",
]


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    text = str(value)
    text = text.replace("\\n", "\n")
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip().strip('"').strip(",")


def extract_candidates(data: Any) -> List[Dict[str, Any]]:
    if isinstance(data, dict):
        if isinstance(data.get("retained_candidates"), list):
            return data["retained_candidates"]

        if isinstance(data.get("candidates"), list):
            return data["candidates"]

        if isinstance(data.get("records"), list):
            return data["records"]

    if isinstance(data, list):
        return data

    raise ValueError("Unable to locate retained candidates in Script 141 output.")


def pattern_hits(text: str, patterns: List[str]) -> List[str]:
    hits = []

    for pattern in patterns:
        if re.search(pattern, text, flags=re.IGNORECASE):
            hits.append(pattern)

    return hits


def count_sentence_like_units(text: str) -> int:
    pieces = re.split(r"[.;\n]+", text)
    pieces = [piece.strip() for piece in pieces if len(piece.strip()) >= 8]
    return len(pieces)


def authenticity_score(
    text: str,
    authentic_hits: List[str],
    action_hits: List[str],
    abstracted_hits: List[str],
    nonclinical_hits: List[str],
) -> Tuple[int, List[str]]:
    score = 0
    reasons = []

    word_count = len(text.split())
    sentence_units = count_sentence_like_units(text)

    if 6 <= word_count <= 90:
        score += 20
        reasons.append("appropriate evidence length")
    elif 91 <= word_count <= 150:
        score += 10
        reasons.append("long but possibly usable evidence")
    else:
        score -= 10
        reasons.append("poor evidence length")

    if authentic_hits:
        score += min(len(authentic_hits) * 4, 28)
        reasons.append("contains clinical language")

    if action_hits:
        score += min(len(action_hits) * 6, 24)
        reasons.append("contains clinical action or plan language")

    if sentence_units >= 1:
        score += 10
        reasons.append("contains sentence-like clinical text")

    if re.search(r"\b(patient|pt|he|she|they)\b", text, flags=re.IGNORECASE):
        score += 10
        reasons.append("appears patient-specific")

    if abstracted_hits:
        score -= min(len(abstracted_hits) * 10, 50)
        reasons.append("contains audit abstraction language")

    if nonclinical_hits:
        score -= 50
        reasons.append("contains non-clinical artifact language")

    if re.search(r"\bproblems addressed\s*:", text, flags=re.IGNORECASE):
        score -= 25
        reasons.append("problem-list abstraction detected")

    if re.search(r"\be/m work\s*:", text, flags=re.IGNORECASE):
        score -= 25
        reasons.append("E/M work abstraction detected")

    if re.search(r"\bprocedure documentation\s*:", text, flags=re.IGNORECASE):
        score -= 25
        reasons.append("procedure documentation abstraction detected")

    return score, reasons


def classify_candidate(candidate: Dict[str, Any], sequence: int) -> Dict[str, Any]:
    text = normalize_text(candidate.get("clinical_evidence") or candidate.get("evidence") or "")

    category = normalize_text(candidate.get("category") or "UNCATEGORIZED").upper()
    if not category:
        category = "UNCATEGORIZED"

    authentic_hits = pattern_hits(text, AUTHENTIC_CLINICAL_PATTERNS)
    action_hits = pattern_hits(text, AUTHENTIC_ACTION_PATTERNS)
    abstracted_hits = pattern_hits(text, ABSTRACTED_SUMMARY_PATTERNS)
    nonclinical_hits = pattern_hits(text, NON_CLINICAL_PATTERNS)

    score, reasons = authenticity_score(
        text=text,
        authentic_hits=authentic_hits,
        action_hits=action_hits,
        abstracted_hits=abstracted_hits,
        nonclinical_hits=nonclinical_hits,
    )

    word_count = len(text.split())

    if nonclinical_hits:
        classification = NON_CLINICAL
    elif abstracted_hits and score < 45:
        classification = ABSTRACTED_CLINICAL_SUMMARY
    elif abstracted_hits and len(abstracted_hits) >= 2:
        classification = ABSTRACTED_CLINICAL_SUMMARY
    elif word_count < 5:
        classification = NON_CLINICAL
    elif score >= 45 and action_hits:
        classification = AUTHENTIC_CLINICAL_EVIDENCE
    elif score >= 55 and authentic_hits:
        classification = AUTHENTIC_CLINICAL_EVIDENCE
    elif abstracted_hits:
        classification = ABSTRACTED_CLINICAL_SUMMARY
    else:
        classification = NON_CLINICAL

    readiness = (
        classification == AUTHENTIC_CLINICAL_EVIDENCE
        and category in TARGET_CATEGORIES
        and score >= 45
    )

    return {
        "authenticity_id": f"AUTH_142_{sequence:04d}",
        "source_candidate_id": candidate.get("candidate_id"),
        "source_script": "141_clinical_discovery_evidence_filter",
        "validator_script": "142_clinical_evidence_authenticity_validator",
        "category": category,
        "clinical_evidence": text,
        "authenticity_classification": classification,
        "benchmark_ready": readiness,
        "authenticity_score": score,
        "authenticity_reasons": reasons,
        "pattern_analysis": {
            "authentic_clinical_hits": authentic_hits,
            "authentic_action_hits": action_hits,
            "abstracted_summary_hits": abstracted_hits,
            "nonclinical_hits": nonclinical_hits,
        },
        "script_141_quality": candidate.get("quality"),
        "script_141_source_file": candidate.get("source_file"),
        "script_141_source_path": candidate.get("source_path"),
        "original_candidate": candidate,
    }


def readiness_assessment(records: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
    benchmark_ready = [
        item for item in records
        if item["benchmark_ready"]
    ]

    ready_by_category = Counter(item["category"] for item in benchmark_ready)
    reasons = []

    if not benchmark_ready:
        return "NOT_READY", ["no authentic benchmark-ready evidence remains"]

    shortage_categories = []

    for category in ["CHRONIC_ILLNESS", "PROCEDURE_PLANNING", "RISK_DISCUSSION"]:
        if ready_by_category.get(category, 0) == 0:
            shortage_categories.append(category)

    if shortage_categories:
        reasons.append(
            "remaining shortage categories without authentic evidence: "
            + ", ".join(shortage_categories)
        )

    if len(benchmark_ready) < 5:
        reasons.append("fewer than 5 authentic benchmark-ready evidence candidates remain")

    if reasons:
        return "REVIEW_REQUIRED", reasons

    return "READY_FOR_MANUAL_BENCHMARK_REVIEW", [
        "authentic clinical evidence remains after abstraction filtering",
        "manual review is still required before benchmark case creation",
    ]


def preview_records(records: List[Dict[str, Any]], classification: str, limit: int = 10) -> List[str]:
    selected = [
        item for item in records
        if item["authenticity_classification"] == classification
    ][:limit]

    lines = []

    if not selected:
        lines.append(f"No examples for {classification}.")
        return lines

    for item in selected:
        evidence = item["clinical_evidence"]
        evidence = re.sub(r"\s+", " ", evidence).strip()

        if len(evidence) > 200:
            evidence = evidence[:197] + "..."

        lines.append(
            f"{item['authenticity_id']} | {item['category']} | "
            f"score={item['authenticity_score']} | "
            f"source={item.get('source_candidate_id')}"
        )
        lines.append(f"  {evidence}")

    return lines


def build_report(records: List[Dict[str, Any]]) -> str:
    generated = datetime.now().isoformat(timespec="seconds")

    classification_counts = Counter(
        item["authenticity_classification"]
        for item in records
    )

    ready_records = [
        item for item in records
        if item["benchmark_ready"]
    ]

    ready_by_category = Counter(
        item["category"]
        for item in ready_records
    )

    all_by_category = Counter(
        item["category"]
        for item in records
    )

    abstracted_count = classification_counts.get(ABSTRACTED_CLINICAL_SUMMARY, 0)
    nonclinical_count = classification_counts.get(NON_CLINICAL, 0)
    authentic_count = classification_counts.get(AUTHENTIC_CLINICAL_EVIDENCE, 0)

    readiness, readiness_reasons = readiness_assessment(records)

    lines = []
    lines.append("Clinical Evidence Authenticity Validator 142")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {generated}")
    lines.append(f"Input:     {INPUT_PATH}")
    lines.append(f"Status:    {'PASSED' if records else 'FAILED_NO_INPUT_RECORDS'}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Validation Summary")
    lines.append("-" * 100)
    lines.append(f"Retained Script 141 candidates reviewed:       {len(records)}")
    lines.append(f"Authentic clinical evidence count:             {authentic_count}")
    lines.append(f"Abstracted clinical summary count:             {abstracted_count}")
    lines.append(f"Remaining non-clinical count:                  {nonclinical_count}")
    lines.append(f"Benchmark-ready authentic evidence count:      {len(ready_records)}")
    lines.append("")
    lines.append("Authenticity Classification Counts")
    lines.append("-" * 100)

    for label, count in sorted(classification_counts.items()):
        lines.append(f"{label:<40} {count}")

    lines.append("")
    lines.append("All Reviewed Candidates By Category")
    lines.append("-" * 100)

    for category, count in sorted(all_by_category.items()):
        lines.append(f"{category:<35} {count}")

    lines.append("")
    lines.append("Benchmark-Ready Authentic Evidence By Category")
    lines.append("-" * 100)

    if ready_by_category:
        for category, count in sorted(ready_by_category.items()):
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No benchmark-ready authentic evidence retained.")

    lines.append("")
    lines.append("Benchmark Expansion Readiness Assessment")
    lines.append("-" * 100)
    lines.append(f"Readiness: {readiness}")

    for reason in readiness_reasons:
        lines.append(f"- {reason}")

    lines.append("")
    lines.append("Preview: Authentic Clinical Evidence")
    lines.append("-" * 100)
    lines.extend(preview_records(records, AUTHENTIC_CLINICAL_EVIDENCE))

    lines.append("")
    lines.append("Preview: Abstracted Clinical Summary")
    lines.append("-" * 100)
    lines.extend(preview_records(records, ABSTRACTED_CLINICAL_SUMMARY))

    lines.append("")
    lines.append("Preview: Non-Clinical")
    lines.append("-" * 100)
    lines.extend(preview_records(records, NON_CLINICAL))

    lines.append("")
    lines.append("Important Note")
    lines.append("-" * 100)
    lines.append("Script 142 does not create benchmark cases.")
    lines.append("It only separates authentic source-clinical evidence from generated audit abstractions.")

    return "\n".join(lines)


def main() -> None:
    data = load_json(INPUT_PATH)
    candidates = extract_candidates(data)

    evaluated = [
        classify_candidate(candidate, index + 1)
        for index, candidate in enumerate(candidates)
    ]

    benchmark_ready = [
        item for item in evaluated
        if item["benchmark_ready"]
    ]

    output_payload = {
        "script": "142_clinical_evidence_authenticity_validator.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input": str(INPUT_PATH),
        "summary": {
            "retained_script_141_candidates_reviewed": len(evaluated),
            "authenticity_classification_counts": dict(
                Counter(item["authenticity_classification"] for item in evaluated)
            ),
            "benchmark_ready_authentic_evidence_count": len(benchmark_ready),
            "benchmark_ready_by_category": dict(
                Counter(item["category"] for item in benchmark_ready)
            ),
            "readiness": readiness_assessment(evaluated)[0],
            "readiness_reasons": readiness_assessment(evaluated)[1],
        },
        "benchmark_ready_authentic_evidence": benchmark_ready,
        "all_evaluated_candidates": evaluated,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, benchmark_ready)

    report = build_report(evaluated)
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Clinical Evidence Authenticity Validator 142")
    print("=" * 80)
    print("Status: PASSED")
    print(f"Retained Script 141 candidates reviewed: {len(evaluated)}")
    print(
        "Authenticity classifications: "
        + str(dict(Counter(item["authenticity_classification"] for item in evaluated)))
    )
    print(f"Benchmark-ready authentic evidence: {len(benchmark_ready)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
