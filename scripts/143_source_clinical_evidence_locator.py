#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
143_source_clinical_evidence_locator.py

Purpose:
    Locate authentic clinical evidence candidates directly from cleaner source
    material after Script 142 confirmed that Script 141 retained candidates were
    audit abstractions rather than benchmark-ready evidence.

    This script does NOT create benchmark cases.

Inputs:
    C:\\AI_PDF_Analyzer\\analytics\\training_dataset
    C:\\AI_PDF_Analyzer\\analytics\\evidence_validation
    C:\\AI_PDF_Analyzer\\analytics\\manual_adjudication
    C:\\AI_PDF_Analyzer\\analytics\\gap_analysis

Outputs:
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\source_clinical_evidence_candidates_143.json
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\source_clinical_evidence_candidates_143.jsonl
    C:\\AI_PDF_Analyzer\\analytics\\benchmark_execution\\143_source_clinical_evidence_locator_report.txt
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parent.parent

SOURCE_DIRS = [
    PROJECT_ROOT / "analytics" / "training_dataset",
    PROJECT_ROOT / "analytics" / "evidence_validation",
    PROJECT_ROOT / "analytics" / "manual_adjudication",
    PROJECT_ROOT / "analytics" / "gap_analysis",
]

EXCLUDED_FILE_PATTERNS = [
    "benchmark_gap_source_discovery_140",
    "clinical_discovery_candidates_141",
    "authentic_clinical_evidence_142",
    "adjudication_evidence_packets",
    "modifier",
    "dashboard",
    "provider_summary",
    "report_index",
]

OUTPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "source_clinical_evidence_candidates_143.json"
OUTPUT_JSONL = PROJECT_ROOT / "analytics" / "benchmark_execution" / "source_clinical_evidence_candidates_143.jsonl"
OUTPUT_REPORT = PROJECT_ROOT / "analytics" / "benchmark_execution" / "143_source_clinical_evidence_locator_report.txt"

TARGET_CATEGORIES = [
    "CHRONIC_ILLNESS",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
]

CATEGORY_KEYWORDS = {
    "CHRONIC_ILLNESS": [
        "chronic", "recurrent", "persistent", "longstanding", "allergic rhinitis",
        "chronic sinusitis", "recurrent sinusitis", "postnasal drip",
        "nasal congestion", "eustachian tube dysfunction", "hearing loss",
        "tinnitus", "reflux", "gerd", "sleep apnea"
    ],
    "PROCEDURE_PLANNING": [
        "procedure", "surgery", "surgical", "septoplasty", "turbinate",
        "tonsillectomy", "adenoidectomy", "biopsy", "excision",
        "endoscopy", "scope", "balloon sinuplasty", "scheduled",
        "planning", "operative", "candidate for"
    ],
    "RISK_DISCUSSION": [
        "risk", "risks", "benefit", "benefits", "alternatives",
        "complication", "complications", "bleeding", "infection",
        "pain", "scar", "perforation", "consent", "discussed",
        "counseled", "warning", "precaution"
    ],
}

AUTHENTIC_ACTION_TERMS = [
    "ordered", "order", "prescribed", "start", "started", "continue",
    "stop", "discontinue", "recommend", "recommended", "discussed",
    "counseled", "return", "follow up", "follow-up", "recheck",
    "refer", "referred", "schedule", "scheduled", "plan",
]

ABSTRACT_OR_AUDIT_TERMS = [
    "problems addressed",
    "e/m work",
    "em work",
    "procedure documentation",
    "separate e/m documentation",
    "history documented",
    "assessment documented",
    "plan documented",
    "data reviewed",
    "documentation present",
    "diagnostic nasal endoscopy documented",
    "intranasal structures examined",
    "audit_risk_level",
    "documentation_score",
    "recommended e/m",
    "doc risk",
    "modifier analysis",
    "benchmark",
    "validation summary",
    "readiness assessment",
]

VALID_EXTENSIONS = {".json", ".jsonl", ".txt", ".md"}


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    text = str(value)
    text = text.replace("\\n", "\n")
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip().strip('"').strip(",")


def safe_read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def should_skip_file(path: Path) -> bool:
    lower_name = path.name.lower()
    lower_path = str(path).lower()

    if path.suffix.lower() not in VALID_EXTENSIONS:
        return True

    for pattern in EXCLUDED_FILE_PATTERNS:
        if pattern.lower() in lower_name or pattern.lower() in lower_path:
            return True

    return False


def discover_files() -> List[Path]:
    files: List[Path] = []

    for source_dir in SOURCE_DIRS:
        if not source_dir.exists():
            continue

        for path in source_dir.rglob("*"):
            if path.is_file() and not should_skip_file(path):
                files.append(path)

    return sorted(files)


def extract_json_strings(obj: Any, source_path: Path, json_path: str = "") -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []

    evidence_keys = {
        "clinical_evidence",
        "evidence",
        "source_evidence",
        "gap_text",
        "gap_evidence",
        "context",
        "clinical_context",
        "assessment",
        "plan",
        "text",
        "snippet",
        "answer",
    }

    if isinstance(obj, dict):
        for key, value in obj.items():
            current_path = f"{json_path}.{key}" if json_path else str(key)

            if isinstance(value, str):
                text = normalize_text(value)
                if key.lower() in evidence_keys or looks_like_clinical_text(text):
                    records.append(
                        {
                            "source_file": str(source_path),
                            "source_location": current_path,
                            "text": text,
                        }
                    )
            else:
                records.extend(extract_json_strings(value, source_path, current_path))

    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            current_path = f"{json_path}[{index}]"
            records.extend(extract_json_strings(item, source_path, current_path))

    return records


def extract_text_candidates(text: str, source_path: Path) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []

    lines = [normalize_text(line) for line in text.splitlines()]
    lines = [line for line in lines if line]

    for index, line in enumerate(lines):
        if looks_like_clinical_text(line):
            candidates.append(
                {
                    "source_file": str(source_path),
                    "source_location": f"line_{index + 1}",
                    "text": line,
                }
            )

    paragraphs = re.split(r"\n\s*\n", text)

    for index, paragraph in enumerate(paragraphs):
        paragraph_text = normalize_text(paragraph)
        if looks_like_clinical_text(paragraph_text):
            candidates.append(
                {
                    "source_file": str(source_path),
                    "source_location": f"paragraph_{index + 1}",
                    "text": paragraph_text,
                }
            )

    return candidates


def extract_candidates_from_file(path: Path) -> List[Dict[str, Any]]:
    text = safe_read_text(path)
    if not text:
        return []

    if path.suffix.lower() in {".json", ".jsonl"}:
        records: List[Dict[str, Any]] = []

        if path.suffix.lower() == ".json":
            try:
                data = json.loads(text)
                records.extend(extract_json_strings(data, path))
            except Exception:
                records.extend(extract_text_candidates(text, path))

        else:
            for line_number, line in enumerate(text.splitlines(), start=1):
                line = line.strip()
                if not line:
                    continue

                try:
                    data = json.loads(line)
                    extracted = extract_json_strings(data, path, f"jsonl_line_{line_number}")
                    records.extend(extracted)
                except Exception:
                    if looks_like_clinical_text(line):
                        records.append(
                            {
                                "source_file": str(path),
                                "source_location": f"jsonl_line_{line_number}",
                                "text": normalize_text(line),
                            }
                        )

        return records

    return extract_text_candidates(text, path)


def contains_any(text: str, terms: Iterable[str]) -> bool:
    lowered = text.lower()
    return any(term.lower() in lowered for term in terms)


def looks_like_clinical_text(text: str) -> bool:
    if not text:
        return False

    word_count = len(text.split())

    if word_count < 5 or word_count > 160:
        return False

    if contains_any(text, ABSTRACT_OR_AUDIT_TERMS):
        return False

    if re.search(r"<[^>]+>", text):
        return False

    if re.search(r"^\s*[\{\}\[\],]+\s*$", text):
        return False

    clinical_term_hit = False

    for terms in CATEGORY_KEYWORDS.values():
        if contains_any(text, terms):
            clinical_term_hit = True
            break

    action_hit = contains_any(text, AUTHENTIC_ACTION_TERMS)

    patient_language = bool(
        re.search(
            r"\b(patient|pt|he|she|they|denies|reports|complains|presents|continues|symptoms)\b",
            text,
            flags=re.IGNORECASE,
        )
    )

    return clinical_term_hit or action_hit or patient_language


def categorize_text(text: str) -> str:
    lowered = text.lower()
    scores = {}

    for category, terms in CATEGORY_KEYWORDS.items():
        score = 0
        for term in terms:
            if term.lower() in lowered:
                score += 1
        scores[category] = score

    best_category, best_score = max(scores.items(), key=lambda item: item[1])

    if best_score <= 0:
        return "UNCATEGORIZED"

    return best_category


def quality_score(text: str, category: str) -> Tuple[str, int, List[str]]:
    score = 0
    reasons: List[str] = []
    word_count = len(text.split())

    if 8 <= word_count <= 80:
        score += 30
        reasons.append("appropriate evidence length")
    elif 5 <= word_count < 8 or 81 <= word_count <= 120:
        score += 15
        reasons.append("borderline evidence length")
    else:
        reasons.append("poor evidence length")

    if category in TARGET_CATEGORIES:
        score += 25
        reasons.append("matches target shortage category")

    if contains_any(text, AUTHENTIC_ACTION_TERMS):
        score += 25
        reasons.append("contains clinical action language")

    if re.search(r"\b(patient|pt|he|she|they)\b", text, flags=re.IGNORECASE):
        score += 10
        reasons.append("patient-specific language")

    if re.search(r"\b(denies|reports|complains|presents|continues|symptoms|persistent|recurrent)\b", text, flags=re.IGNORECASE):
        score += 10
        reasons.append("source-note style clinical phrasing")

    if contains_any(text, ABSTRACT_OR_AUDIT_TERMS):
        score -= 50
        reasons.append("contains audit abstraction language")

    if score >= 75:
        return "HIGH_QUALITY", score, reasons

    if score >= 50:
        return "MODERATE_QUALITY", score, reasons

    return "LOW_QUALITY", score, reasons


def make_candidate(raw: Dict[str, Any], sequence: int) -> Optional[Dict[str, Any]]:
    text = normalize_text(raw.get("text"))

    if not looks_like_clinical_text(text):
        return None

    category = categorize_text(text)
    quality_label, quality_numeric, quality_reasons = quality_score(text, category)

    if category not in TARGET_CATEGORIES:
        return None

    if quality_label == "LOW_QUALITY":
        return None

    return {
        "candidate_id": f"SOURCE_143_{sequence:04d}",
        "source_script": "143_source_clinical_evidence_locator",
        "category": category,
        "clinical_evidence": text,
        "quality": {
            "label": quality_label,
            "score": quality_numeric,
            "reasons": quality_reasons,
        },
        "source_file": raw.get("source_file"),
        "source_location": raw.get("source_location"),
        "benchmark_ready_review_required": True,
    }


def deduplicate_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    unique: List[Dict[str, Any]] = []

    for candidate in candidates:
        key = re.sub(r"\s+", " ", candidate["clinical_evidence"].lower()).strip()

        if key in seen:
            continue

        seen.add(key)
        unique.append(candidate)

    return unique


def readiness_assessment(candidates: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
    by_category = Counter(candidate["category"] for candidate in candidates)
    reasons = []

    if not candidates:
        return "NOT_READY", ["no source clinical evidence candidates were retained"]

    for category in TARGET_CATEGORIES:
        if by_category.get(category, 0) == 0:
            reasons.append(f"{category} has no retained candidates")

    if len(candidates) < 5:
        reasons.append("fewer than 5 retained candidates found")

    if reasons:
        return "REVIEW_REQUIRED", reasons

    return "READY_FOR_MANUAL_REVIEW", [
        "source clinical evidence candidates were located",
        "manual review is required before benchmark case generation",
    ]


def build_report(
    files_scanned: List[Path],
    raw_candidate_count: int,
    candidates: List[Dict[str, Any]],
) -> str:
    generated = datetime.now().isoformat(timespec="seconds")
    by_category = Counter(candidate["category"] for candidate in candidates)
    by_quality = Counter(candidate["quality"]["label"] for candidate in candidates)
    by_source = Counter(candidate["source_file"] for candidate in candidates)
    readiness, readiness_reasons = readiness_assessment(candidates)

    lines = []
    lines.append("Source Clinical Evidence Locator 143")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {generated}")
    lines.append("Status:    PASSED")
    lines.append("")
    lines.append("Input Directories")
    lines.append("-" * 100)

    for source_dir in SOURCE_DIRS:
        exists = "FOUND" if source_dir.exists() else "MISSING"
        lines.append(f"{exists:<10} {source_dir}")

    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Validation Summary")
    lines.append("-" * 100)
    lines.append(f"Files scanned:                          {len(files_scanned)}")
    lines.append(f"Raw clinical-looking snippets found:    {raw_candidate_count}")
    lines.append(f"Retained source evidence candidates:    {len(candidates)}")
    lines.append("")
    lines.append("Retained Candidates By Category")
    lines.append("-" * 100)

    if by_category:
        for category, count in sorted(by_category.items()):
            lines.append(f"{category:<35} {count}")
    else:
        lines.append("No retained candidates.")

    lines.append("")
    lines.append("Quality Distribution")
    lines.append("-" * 100)

    if by_quality:
        for quality, count in sorted(by_quality.items()):
            lines.append(f"{quality:<25} {count}")
    else:
        lines.append("No quality distribution available.")

    lines.append("")
    lines.append("Top Source Files")
    lines.append("-" * 100)

    if by_source:
        for source_file, count in by_source.most_common(15):
            lines.append(f"{count:<5} {source_file}")
    else:
        lines.append("No source files produced retained candidates.")

    lines.append("")
    lines.append("Benchmark Expansion Readiness Assessment")
    lines.append("-" * 100)
    lines.append(f"Readiness: {readiness}")

    for reason in readiness_reasons:
        lines.append(f"- {reason}")

    lines.append("")
    lines.append("Candidate Preview")
    lines.append("-" * 100)

    if candidates:
        for candidate in candidates[:30]:
            evidence = re.sub(r"\s+", " ", candidate["clinical_evidence"]).strip()
            if len(evidence) > 200:
                evidence = evidence[:197] + "..."

            lines.append(
                f"{candidate['candidate_id']} | {candidate['category']} | "
                f"{candidate['quality']['label']} ({candidate['quality']['score']})"
            )
            lines.append(f"  Source: {candidate['source_file']} :: {candidate['source_location']}")
            lines.append(f"  {evidence}")
    else:
        lines.append("No candidates available for preview.")

    lines.append("")
    lines.append("Important Note")
    lines.append("-" * 100)
    lines.append("Script 143 does not create benchmark cases.")
    lines.append("It only locates source-clinical evidence candidates for manual review.")

    return "\n".join(lines)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def write_jsonl(path: Path, records: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    files = discover_files()

    raw_records: List[Dict[str, Any]] = []

    for path in files:
        raw_records.extend(extract_candidates_from_file(path))

    candidates: List[Dict[str, Any]] = []

    for index, raw in enumerate(raw_records, start=1):
        candidate = make_candidate(raw, index)
        if candidate is not None:
            candidates.append(candidate)

    candidates = deduplicate_candidates(candidates)

    for index, candidate in enumerate(candidates, start=1):
        candidate["candidate_id"] = f"SOURCE_143_{index:04d}"

    output_payload = {
        "script": "143_source_clinical_evidence_locator.py",
        "generated": datetime.now().isoformat(timespec="seconds"),
        "source_directories": [str(path) for path in SOURCE_DIRS],
        "summary": {
            "files_scanned": len(files),
            "raw_clinical_looking_snippets_found": len(raw_records),
            "retained_source_evidence_candidates": len(candidates),
            "retained_by_category": dict(Counter(candidate["category"] for candidate in candidates)),
            "quality_distribution": dict(Counter(candidate["quality"]["label"] for candidate in candidates)),
            "readiness": readiness_assessment(candidates)[0],
            "readiness_reasons": readiness_assessment(candidates)[1],
        },
        "source_clinical_evidence_candidates": candidates,
    }

    write_json(OUTPUT_JSON, output_payload)
    write_jsonl(OUTPUT_JSONL, candidates)

    report = build_report(files, len(raw_records), candidates)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Source Clinical Evidence Locator 143")
    print("=" * 80)
    print("Status: PASSED")
    print(f"Files scanned: {len(files)}")
    print(f"Raw clinical-looking snippets found: {len(raw_records)}")
    print(f"Retained source evidence candidates: {len(candidates)}")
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
