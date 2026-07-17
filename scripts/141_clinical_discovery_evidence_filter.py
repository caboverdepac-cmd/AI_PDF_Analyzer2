#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
141_clinical_discovery_evidence_filter.py

Purpose:
    Final clinical quality gate for Script 140 benchmark gap source discoveries.

    This script reads discovery output from Script 140 and filters out non-clinical
    artifacts such as HTML table headers, JSON metadata, audit framework text,
    report boilerplate, timestamps, database references, modifier analysis output,
    and generated analytics text.

    It retains only snippets that appear to represent actual patient-specific
    clinical evidence suitable for later benchmark expansion.

Inputs:
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\benchmark_gap_source_discovery_140.json

Outputs:
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\clinical_discovery_candidates_141.json
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\clinical_discovery_candidates_141.jsonl
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\141_clinical_discovery_evidence_filter_report.txt

Important:
    This script does NOT create benchmark cases.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_PATH = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_gap_source_discovery_140.json"

OUTPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "clinical_discovery_candidates_141.json"
OUTPUT_JSONL = PROJECT_ROOT / "analytics" / "benchmark_execution" / "clinical_discovery_candidates_141.jsonl"
OUTPUT_REPORT = PROJECT_ROOT / "analytics" / "benchmark_execution" / "141_clinical_discovery_evidence_filter_report.txt"


TARGET_CATEGORIES = {
    "CHRONIC_ILLNESS",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
    "TEST_ORDERING",
    "MEDICATION_MANAGEMENT",
    "FOLLOWUP_DECISION",
    "DIAGNOSIS",
}


NON_CLINICAL_PATTERNS = [
    r"<[^>]+>",
    r"&lt;[^&]+&gt;",
    r"\baudit_risk_level\b",
    r"\bdocumentation_score\b",
    r"\bmodifier\b.*\banalysis\b",
    r"\brecommended\s+e/m\b",
    r"\bdoc\s+risk\b",
    r"\bencounter\s+justification\b",
    r"\bgenerated\b.*\b\d{4}-\d{2}-\d{2}",
    r"\btimestamp\b",
    r"\bdatabase\b",
    r"\bjson\b",
    r"\bmetadata\b",
    r"\bframework\b",
    r"\breport\b",
    r"\btable\b",
    r"\bheader\b",
    r"\bscore\b",
    r"\bconfidence\b",
    r"\bvalidation\b",
    r"\bbenchmark\b",
    r"\banalytics\b",
    r"\bfile_path\b",
    r"\bsource_file\b",
    r"\binput_path\b",
    r"\boutput_path\b",
    r"^\s*[\{\}\[\],]+\s*$",
    r"^\s*\"[a-zA-Z0-9_]+\"\s*:",
    r"^\s*[a-zA-Z0-9_]+\s*[:=]\s*",
]


CLINICAL_POSITIVE_PATTERNS = [
    r"\bpatient\b",
    r"\bdenies\b",
    r"\breports\b",
    r"\bcomplains\b",
    r"\bpresents\b",
    r"\bfollow[- ]?up\b",
    r"\breturn\b",
    r"\brecheck\b",
    r"\bordered\b",
    r"\breferred\b",
    r"\brecommend\b",
    r"\bdiscussed\b",
    r"\brisk\b",
    r"\bbenefit\b",
    r"\boption\b",
    r"\bconsent\b",
    r"\bsurgery\b",
    r"\bprocedure\b",
    r"\bbiopsy\b",
    r"\bct\b",
    r"\bmri\b",
    r"\bultrasound\b",
    r"\blab\b",
    r"\bculture\b",
    r"\bcbc\b",
    r"\bmedication\b",
    r"\bantibiotic\b",
    r"\bsteroid\b",
    r"\bspray\b",
    r"\btreatment\b",
    r"\bdiagnosis\b",
    r"\bassessment\b",
    r"\bplan\b",
    r"\bchronic\b",
    r"\ballergic rhinitis\b",
    r"\bsinusitis\b",
    r"\botitis\b",
    r"\btinnitus\b",
    r"\bhearing loss\b",
    r"\bdysphagia\b",
    r"\bhoarseness\b",
    r"\bepistaxis\b",
    r"\btonsil\b",
    r"\badenoid\b",
    r"\bnasal\b",
    r"\bthroat\b",
    r"\bear\b",
    r"\bsinus\b",
    r"\blarynx\b",
    r"\bneck\b",
]


CATEGORY_KEYWORDS = {
    "CHRONIC_ILLNESS": [
        "chronic", "longstanding", "persistent", "recurrent", "allergic rhinitis",
        "chronic sinusitis", "asthma", "copd", "diabetes", "hypertension",
        "gerd", "reflux", "sleep apnea"
    ],
    "PROCEDURE_PLANNING": [
        "procedure", "surgery", "surgical", "operative", "biopsy", "excision",
        "septoplasty", "turbinate", "tonsillectomy", "adenoidectomy", "scope",
        "endoscopy", "balloon", "planning", "scheduled"
    ],
    "RISK_DISCUSSION": [
        "risk", "risks", "benefit", "benefits", "alternatives", "complication",
        "bleeding", "infection", "consent", "discussed", "counseled",
        "warning", "precaution"
    ],
    "TEST_ORDERING": [
        "ordered", "order", "ct", "mri", "ultrasound", "x-ray", "xray",
        "lab", "labs", "cbc", "culture", "audiogram", "tympanogram",
        "allergy testing", "blood work"
    ],
    "MEDICATION_MANAGEMENT": [
        "medication", "prescribed", "started", "continue", "stop", "refill",
        "dose", "antibiotic", "steroid", "prednisone", "augmentin",
        "flonase", "azelastine", "nasal spray"
    ],
    "FOLLOWUP_DECISION": [
        "follow-up", "follow up", "return", "rtc", "recheck", "weeks",
        "months", "as needed", "prn", "monitor", "surveillance"
    ],
    "DIAGNOSIS": [
        "diagnosis", "diagnosed", "assessment", "impression", "consistent with",
        "sinusitis", "rhinitis", "otitis", "hearing loss", "tinnitus",
        "dysphagia", "hoarseness", "epistaxis"
    ],
}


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
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def flatten_discoveries(data: Any) -> List[Dict[str, Any]]:
    discoveries: List[Dict[str, Any]] = []

    def walk(obj: Any, path: str = "") -> None:
        if isinstance(obj, dict):
            evidence = extract_evidence_text(obj)
            if evidence:
                record = dict(obj)
                record["_source_path"] = path
                record["_extracted_evidence"] = evidence
                discoveries.append(record)

            for key, value in obj.items():
                walk(value, f"{path}.{key}" if path else str(key))

        elif isinstance(obj, list):
            for index, item in enumerate(obj):
                walk(item, f"{path}[{index}]")

    walk(data)
    return deduplicate_discoveries(discoveries)


def extract_evidence_text(record: Dict[str, Any]) -> str:
    preferred_keys = [
        "clinical_evidence",
        "evidence",
        "snippet",
        "text",
        "candidate_text",
        "discovered_text",
        "source_text",
        "matched_text",
        "content",
    ]

    for key in preferred_keys:
        if key in record:
            value = normalize_text(record.get(key))
            if value:
                return value

    return ""


def deduplicate_discoveries(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    unique = []

    for record in records:
        evidence = normalize_text(record.get("_extracted_evidence"))
        key = evidence.lower()

        if not key or key in seen:
            continue

        seen.add(key)
        unique.append(record)

    return unique


def has_non_clinical_pattern(text: str) -> Tuple[bool, List[str]]:
    hits = []

    for pattern in NON_CLINICAL_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            hits.append(pattern)

    return bool(hits), hits


def clinical_signal_score(text: str) -> Tuple[int, List[str]]:
    hits = []

    for pattern in CLINICAL_POSITIVE_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            hits.append(pattern)

    return len(hits), hits


def categorize_text(text: str, original_record: Dict[str, Any]) -> str:
    existing_category = normalize_text(
        original_record.get("gap_category")
        or original_record.get("category")
        or original_record.get("benchmark_category")
    ).upper()

    if existing_category in TARGET_CATEGORIES:
        return existing_category

    scores = {}

    lowered = text.lower()

    for category, keywords in CATEGORY_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            if keyword.lower() in lowered:
                score += 1
        scores[category] = score

    best_category, best_score = max(scores.items(), key=lambda item: item[1])

    if best_score <= 0:
        return "UNCATEGORIZED"

    return best_category


def quality_score(text: str, clinical_hits: int, category: str) -> Tuple[str, int, List[str]]:
    reasons = []
    score = 0

    word_count = len(text.split())
    char_count = len(text)

    if 8 <= word_count <= 80:
        score += 30
        reasons.append("appropriate clinical evidence length")
    elif 5 <= word_count < 8 or 80 < word_count <= 130:
        score += 15
        reasons.append("borderline evidence length")
    else:
        reasons.append("poor evidence length")

    if clinical_hits >= 4:
        score += 30
        reasons.append("strong clinical signal")
    elif clinical_hits >= 2:
        score += 20
        reasons.append("moderate clinical signal")
    elif clinical_hits >= 1:
        score += 10
        reasons.append("weak clinical signal")

    if category in TARGET_CATEGORIES:
        score += 20
        reasons.append("mapped to benchmark category")

    if re.search(r"\b(patient|he|she|they|pt)\b", text, flags=re.IGNORECASE):
        score += 10
        reasons.append("patient-specific wording")

    if re.search(r"\b(ordered|discussed|recommended|prescribed|return|follow|diagnosed|plan)\b", text, flags=re.IGNORECASE):
        score += 10
        reasons.append("actionable clinical documentation")

    if char_count < 25:
        score -= 20
        reasons.append("too short")

    if score >= 80:
        return "HIGH_QUALITY", score, reasons

    if score >= 55:
        return "MODERATE_QUALITY", score, reasons

    return "LOW_QUALITY", score, reasons


def rejection_reason(text: str, nonclinical_hits: List[str], clinical_hits: int) -> str:
    if not text:
        return "EMPTY_TEXT"

    if nonclinical_hits:
        return "NON_CLINICAL_ARTIFACT"

    if len(text.split()) < 5:
        return "TOO_SHORT"

    if clinical_hits == 0:
        return "NO_CLINICAL_SIGNAL"

    return "LOW_QUALITY_CLINICAL_SIGNAL"


def evaluate_discovery(record: Dict[str, Any], sequence: int) -> Dict[str, Any]:
    evidence = normalize_text(record.get("_extracted_evidence"))
    nonclinical, nonclinical_hits = has_non_clinical_pattern(evidence)
    clinical_hits_count, clinical_hit_patterns = clinical_signal_score(evidence)
    category = categorize_text(evidence, record)
    quality_label, quality_numeric, quality_reasons = quality_score(
        evidence,
        clinical_hits_count,
        category,
    )

    reject = False

    if nonclinical:
        reject = True

    if len(evidence.split()) < 5:
        reject = True

    if clinical_hits_count == 0:
        reject = True

    if quality_label == "LOW_QUALITY":
        reject = True

    result = {
        "candidate_id": f"DISCOVERY_141_{sequence:04d}",
        "source_script": "140_benchmark_gap_source_discovery",
        "filter_script": "141_clinical_discovery_evidence_filter",
        "source_path": record.get("_source_path"),
        "source_file": record.get("source_file") or record.get("file") or record.get("path"),
        "category": category,
        "clinical_evidence": evidence,
        "quality": {
            "label": quality_label,
            "score": quality_numeric,
            "reasons": quality_reasons,
            "clinical_signal_count": clinical_hits_count,
            "clinical_signal_patterns": clinical_hit_patterns,
        },
        "filter_decision": "RETAINED" if not reject else "REJECTED",
        "rejection_reason": None if not reject else rejection_reason(
            evidence,
            nonclinical_hits,
            clinical_hits_count,
        ),
        "nonclinical_artifact_patterns": nonclinical_hits,
        "original_metadata": {
            key: value
            for key, value in record.items()
            if not key.startswith("_")
            and key not in {
                "clinical_evidence",
                "evidence",
                "snippet",
                "text",
                "candidate_text",
                "discovered_text",
                "source_text",
                "matched_text",
                "content",
            }
        },
    }

    return result


def readiness_assessment(retained: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
    reasons = []
    by_category = Counter(item["category"] for item in retained)

    high_or_moderate = [
        item for item in retained
        if item["quality"]["label"] in {"HIGH_QUALITY", "MODERATE_QUALITY"}
        and item["category"] in TARGET_CATEGORIES
    ]

    if not retained:
        return "NOT_READY", ["no retained clinical discoveries"]

    if len(high_or_moderate) < 5:
        reasons.append("fewer than 5 retained benchmark-ready clinical discoveries")

    needed_categories = ["CHRONIC_ILLNESS", "PROCEDURE_PLANNING", "RISK_DISCUSSION"]
    for category in needed_categories:
        if by_category.get(category, 0) == 0:
            reasons.append(f"{category} still has no retained clinical discoveries")

    if reasons:
        return "REVIEW_REQUIRED", reasons

    return "READY_FOR_BENCHMARK_GENERATION_REVIEW", [
        "retained clinical discoveries are available for underserved categories",
        "manual review is still required before benchmark case creation",
    ]


def build_report(
    evaluated: List[Dict[str, Any]],
    retained: List[Dict[str, Any]],
    rejected: List[Dict[str, Any]],
) -> str:
    generated = datetime.now().isoformat(timespec="seconds")

    retained_by_category = Counter(item["category"] for item in retained)
    rejected_by_reason = Counter(item["rejection_reason"] for item in rejected)
    quality_distribution = Counter(item["quality"]["label"] for item in evaluated)
    retained_quality_distribution = Counter(item["quality"]["label"] for item in retained)

    nonclinical_rejected = sum(
        1 for item in rejected
        if item["rejection_reason"] == "NON_CLINICAL_ARTIFACT"
    )

    readiness, readiness_reasons = readiness_assessment(retained)

    lines = []
    lines.append("Clinical Discovery Evidence Filter 141")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {generated}")
    lines.append(f"Input:     {INPUT_PATH}")
    lines.append(f"Status:    {'PASSED' if retained else 'PASSED_WITH_WARNINGS'}")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Validation Summary")
    lines.append("-" * 100)
    lines.append(f"Total discoveries reviewed:              {len(evaluated)}")
    lines.append(f"Total discoveries rejected:              {len(rejected)}")
    lines.append(f"Total discoveries retained:              {len(retained)}")
    lines.append(f"Rejected non-clinical evidence count:    {nonclinical_rejected}")
    lines.append("")
    lines.append("Retained Clinical Evidence By Category")
    lines.append("-" * 100)

    if retained_by_category:
        for category, count in sorted(retained_by_category.items()):
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No retained clinical evidence.")

    lines.append("")
    lines.append("Overall Quality Distribution")
    lines.append("-" * 100)

    for quality, count in sorted(quality_distribution.items()):
        lines.append(f"{quality:<25} {count}")

    lines.append("")
    lines.append("Retained Quality Distribution")
    lines.append("-" * 100)

    if retained_quality_distribution:
        for quality, count in sorted(retained_quality_distribution.items()):
            lines.append(f"{quality:<25} {count}")
    else:
        lines.append("No retained quality distribution available.")

    lines.append("")
    lines.append("Rejected Discovery Reasons")
    lines.append("-" * 100)

    if rejected_by_reason:
        for reason, count in sorted(rejected_by_reason.items()):
            lines.append(f"{reason:<35} {count}")
    else:
        lines.append("No rejected discoveries.")

    lines.append("")
    lines.append("Benchmark Expansion Readiness Assessment")
    lines.append("-" * 100)
    lines.append(f"Readiness: {readiness}")

    for reason in readiness_reasons:
        lines.append(f"- {reason}")

    lines.append("")
    lines.append("Top Retained Candidates Preview")
    lines.append("-" * 100)

    preview = retained[:20]
    if preview:
        for item in preview:
            evidence = item["clinical_evidence"]
            if len(evidence) > 180:
                evidence = evidence[:177] + "..."

            lines.append(
                f"{item['candidate_id']} | {item['category']} | "
                f"{item['quality']['label']} ({item['quality']['score']})"
            )
            lines.append(f"  {evidence}")
    else:
        lines.append("No retained candidates available for preview.")

    lines.append("")
    lines.append("Important Note")
    lines.append("-" * 100)
    lines.append("Script 141 does not create benchmark cases.")
    lines.append("It only creates a filtered candidate pool for later manual review and benchmark generation.")

    return "\n".join(lines)


def main() -> None:
    data = load_json(INPUT_PATH)
    discoveries = flatten_discoveries(data)

    evaluated = [
        evaluate_discovery(record, index + 1)
        for index, record in enumerate(discoveries)
    ]

    retained = [
        item for item in evaluated
        if item["filter_decision"] == "RETAINED"
    ]

    rejected = [
        item for item in evaluated
        if item["filter_decision"] == "REJECTED"
    ]

    output_payload = {
        "script": "141_clinical_discovery_evidence_filter.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input": str(INPUT_PATH),
        "summary": {
            "discoveries_reviewed": len(evaluated),
            "discoveries_rejected": len(rejected),
            "discoveries_retained": len(retained),
            "rejected_nonclinical_evidence_count": sum(
                1 for item in rejected
                if item["rejection_reason"] == "NON_CLINICAL_ARTIFACT"
            ),
            "retained_by_category": dict(Counter(item["category"] for item in retained)),
            "quality_distribution": dict(Counter(item["quality"]["label"] for item in evaluated)),
            "retained_quality_distribution": dict(Counter(item["quality"]["label"] for item in retained)),
            "readiness": readiness_assessment(retained)[0],
            "readiness_reasons": readiness_assessment(retained)[1],
        },
        "retained_candidates": retained,
        "rejected_discoveries": rejected,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, retained)

    report = build_report(evaluated, retained, rejected)
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Clinical Discovery Evidence Filter 141")
    print("=" * 80)
    print(f"Status: PASSED")
    print(f"Discoveries reviewed: {len(evaluated)}")
    print(f"Discoveries rejected: {len(rejected)}")
    print(f"Discoveries retained: {len(retained)}")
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
