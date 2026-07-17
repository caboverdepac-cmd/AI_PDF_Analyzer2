import json
import re
import hashlib
from pathlib import Path
from datetime import datetime
from collections import Counter, defaultdict


SCRIPT_NAME = "144_source_candidate_quality_gate.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_FILE = PROJECT_ROOT / "analytics" / "benchmark_execution" / "source_clinical_evidence_candidates_143.json"

OUTPUT_JSON = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_ready_source_candidates_144.json"
OUTPUT_JSONL = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_ready_source_candidates_144.jsonl"
OUTPUT_REPORT = PROJECT_ROOT / "analytics" / "benchmark_execution" / "144_source_candidate_quality_gate_report.txt"

MIN_TEXT_LENGTH = 35
MIN_WORD_COUNT = 6


WRAPPER_PREFIX_PATTERNS = [
    r"^\s*Clinical Evidence\s*:\s*",
    r"^\s*Clinical Context\s*:\s*",
    r"^\s*Evidence\s*:\s*",
    r"^\s*Context\s*:\s*",
    r"^\s*Others Notes\s*:\s*",
    r"^\s*Other Notes\s*:\s*",
    r"^\s*Plan Summary\s*-\s*",
    r"^\s*Plan Summary\s*:\s*",
]


HARD_REJECT_PATTERNS = {
    "DUPLICATE_WARNING_REPORT_LANGUAGE": [
        r"\bduplicate evidence warnings\b",
        r"\bduplicate_evidence_review_only\b",
        r"\brecords\s*:\s*\[\d+,\s*\d+\]",
        r"\bwarning\s*:\s*duplicate",
    ],
    "REASON_SECTION": [
        r"\breason\s*-{5,}",
        r"^\s*reason\s*[:\-]",
    ],
    "EVIDENCE_PREVIEW_OR_RELIED_ON": [
        r"\bevidence preview\s*:",
        r"\bevidence relied on\b",
    ],
    "CAPTURED_OR_VALIDATION_SECTION": [
        r"\bcaptured categories\b",
        r"\bcategory quality breakdown\b",
        r"\boverall classification\b",
        r"\boverall capture status\b",
        r"\bvalidation summary\b",
        r"\bvalidation report\b",
        r"\bbenchmark readiness\b",
        r"\bquality gate summary\b",
        r"\brejection reasons\b",
        r"\bpreview of retained evidence\b",
        r"\bpreview of rejected examples\b",
    ],
    "CODING_OR_AUDIT_LANGUAGE": [
        r"\bprovider coding review\b",
        r"\bcoding review\b",
        r"\bcoding summary\b",
        r"\bcoding analysis\b",
        r"\bcoding validation\b",
        r"\bindependent coding review\b",
        r"\bprovider accuracy\b",
        r"\baudit abstraction\b",
        r"\baudit engine\b",
        r"\bmanual adjudication\b",
        r"\badjudication packet\b",
        r"\badjudication summary\b",
        r"\bindependent source review\b",
        r"\bsource-document review\b",
        r"\bsource document review\b",
        r"\breviewer decision\b",
        r"\breview document\b",
        r"\bapplication of the 2021 e/m guidelines\b",
        r"\bmodifier 25\b",
        r"\bprovider-selected e/m level\b",
        r"\bengine recommendation\b",
        r"\bautomated extraction\b",
        r"\bextracted adjudication packet\b",
    ],
    "ABSTRACTED_SUMMARY_LANGUAGE": [
        r"\badditional evidence demonstrates\b",
        r"\bsource document demonstrates\b",
        r"\bsource-document demonstrates\b",
        r"\bsource document confirms\b",
        r"\bsource-document review confirms\b",
        r"\bthe encounter demonstrates\b",
        r"\bthe available documentation\b",
        r"\bavailable evidence\b",
        r"\bthese factors support\b",
        r"\bthese elements support\b",
        r"\bsupports substantially greater mdm\b",
        r"\bsupport a higher level\b",
        r"\bmore strongly supports\b",
        r"\bunderrepresented encounter complexity\b",
        r"\bconfirms the engine recommendation\b",
        r"\btrue e/m overcoding\b",
    ],
    "REPORT_INDEX_OR_META_ROW": [
        r"^\s*\d+\.\s*patient\s*:",
        r"\bcategory\s*:\s*[A-Z_]+",
        r"\bgap term\s*:",
        r"\blength\s*:\s*\d+",
        r"\breasons\s*:",
        r"\bindex\s+\d+\s*\|",
        r"\bquality\s*:\s*",
        r"\bunknown_category\b",
        r"\bremoval reasons\b",
    ],
    "DEMOGRAPHIC_OR_HEADER_DUMP": [
        r"\bcontains demographic/header pattern\b",
        r"\bpossible demographic/header dump\b",
        r"\bsurgical history verified\b",
        r"^\s*surgical history\b",
        r"\bmedical history verified\b",
        r"\bsocial history verified\b",
        r"\bfamily history verified\b",
    ],
}


CLINICAL_RETAIN_PATTERNS = {
    "ASSESSMENT_OR_DIAGNOSIS": [
        r"\bassessment\b",
        r"\bimpression\b",
        r"\bdiagnosis\b",
        r"\bdiagnosed with\b",
        r"\bconsistent with\b",
        r"\bconcern for\b",
        r"\bfindings suggest\b",
        r"\bhypertrophy\b",
        r"\blesion\b",
        r"\bchronic bronchitis\b",
        r"\bcopd\b",
        r"\breactive airway disease\b",
    ],
    "PLAN_OR_FOLLOWUP": [
        r"\bplan\b",
        r"\brecommend\b",
        r"\brecommended\b",
        r"\bwill proceed\b",
        r"\bwill start\b",
        r"\bwill continue\b",
        r"\bfollow up\b",
        r"\breturn\b",
        r"\brecheck\b",
        r"\bschedule\b",
    ],
    "MEDICATION_MANAGEMENT": [
        r"\bprescribed\b",
        r"\brefilled\b",
        r"\bstart\b",
        r"\bstop\b",
        r"\bdiscontinue\b",
        r"\bcontinue\b",
        r"\bmg\b",
        r"\bmcg\b",
        r"\btablet\b",
        r"\bcapsule\b",
        r"\bspray\b",
        r"\bdrops\b",
        r"\baugmentin\b",
        r"\bamoxicillin\b",
        r"\bdoxycycline\b",
        r"\bprednisone\b",
        r"\bflonase\b",
        r"\bazelastine\b",
        r"\bsingulair\b",
        r"\bnicorette\b",
    ],
    "TEST_ORDERING": [
        r"\bordered\b",
        r"\border\b",
        r"\bct\b",
        r"\bmri\b",
        r"\bultrasound\b",
        r"\bx-ray\b",
        r"\baudiogram\b",
        r"\btympanogram\b",
        r"\bculture\b",
        r"\blab\b",
        r"\blabs\b",
        r"\bcbc\b",
        r"\btsh\b",
        r"\bbiopsy\b",
        r"\bflow cytometry\b",
        r"\bperipheral blood smear\b",
    ],
    "PROCEDURE_PLANNING": [
        r"\bsurgery\b",
        r"\bsurgical\b",
        r"\bprocedure\b",
        r"\bseptoplasty\b",
        r"\bturbinate\b",
        r"\bsinus surgery\b",
        r"\bfess\b",
        r"\btonsillectomy\b",
        r"\badenoidectomy\b",
        r"\btympanostomy\b",
        r"\bmyringotomy\b",
        r"\blaryngoscopy\b",
        r"\bendoscopy\b",
        r"\bbiopsy\b",
    ],
    "RISK_DISCUSSION": [
        r"\brisk\b",
        r"\brisks\b",
        r"\bbenefits\b",
        r"\balternatives\b",
        r"\binformed consent\b",
        r"\bdiscussed\b",
        r"\bbleeding\b",
        r"\binfection\b",
        r"\banesthesia\b",
        r"\brecurrence\b",
        r"\bairway\b",
        r"\bnight sweats\b",
        r"\bfever\b",
        r"\bweight loss\b",
    ],
    "PATIENT_SPECIFIC": [
        r"\bpatient\b",
        r"\bhe\b",
        r"\bshe\b",
        r"\bhis\b",
        r"\bher\b",
        r"\bdenies\b",
        r"\breports\b",
        r"\bcomplains\b",
        r"\bsymptoms\b",
        r"\bexam\b",
        r"\btreated\b",
        r"\btherapy\b",
        r"\bpresents\b",
    ],
}


def normalize_text(value):
    if value is None:
        return ""
    text = str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def strip_wrapper_prefixes(text):
    cleaned = normalize_text(text)

    changed = True
    while changed:
        changed = False
        for pattern in WRAPPER_PREFIX_PATTERNS:
            new_cleaned = re.sub(pattern, "", cleaned, flags=re.IGNORECASE).strip()
            if new_cleaned != cleaned:
                cleaned = new_cleaned
                changed = True

    return cleaned


def canonicalize_for_dedupe(text):
    canonical = strip_wrapper_prefixes(text).lower()
    canonical = re.sub(r"\bclinical evidence\s*:\s*", "", canonical)
    canonical = re.sub(r"\bclinical context\s*:\s*", "", canonical)
    canonical = re.sub(r"\bothers notes\s*:\s*", "", canonical)
    canonical = re.sub(r"\bother notes\s*:\s*", "", canonical)
    canonical = re.sub(r"\bplan summary\s*[-:]\s*", "", canonical)
    canonical = re.sub(r"[^a-z0-9]+", " ", canonical)
    canonical = re.sub(r"\s+", " ", canonical).strip()
    return canonical


def evidence_hash(text):
    canonical = canonicalize_for_dedupe(text)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_candidates(path):
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in [
            "records",
            "candidates",
            "retained_candidates",
            "source_clinical_evidence_candidates",
            "items",
        ]:
            if isinstance(data.get(key), list):
                return data[key]

    raise ValueError("Could not identify candidate list in input JSON.")


def get_candidate_text(candidate):
    if isinstance(candidate, str):
        return strip_wrapper_prefixes(candidate), "raw_string"

    if not isinstance(candidate, dict):
        return "", "unknown"

    preferred_fields = [
        "evidence",
        "clinical_evidence",
        "source_evidence",
        "candidate_text",
        "source_text",
        "snippet",
        "text",
        "content",
    ]

    for field in preferred_fields:
        text = strip_wrapper_prefixes(candidate.get(field))
        if text:
            return text, field

    return "", "unknown"


def get_category(candidate):
    if not isinstance(candidate, dict):
        return "UNKNOWN"

    for field in ["category", "gap_category", "candidate_category", "evidence_category"]:
        value = normalize_text(candidate.get(field))
        if value:
            return value.upper()

    return "UNKNOWN"


def pattern_hits(text, pattern_dict):
    hits = defaultdict(list)
    lower = text.lower()

    for group, patterns in pattern_dict.items():
        for pattern in patterns:
            if re.search(pattern, lower, flags=re.IGNORECASE):
                hits[group].append(pattern)

    return hits


def has_hard_reject_signal(text):
    hits = pattern_hits(text, HARD_REJECT_PATTERNS)
    if not hits:
        return None, {}

    reason_priority = [
        "DUPLICATE_WARNING_REPORT_LANGUAGE",
        "REASON_SECTION",
        "EVIDENCE_PREVIEW_OR_RELIED_ON",
        "CAPTURED_OR_VALIDATION_SECTION",
        "CODING_OR_AUDIT_LANGUAGE",
        "ABSTRACTED_SUMMARY_LANGUAGE",
        "REPORT_INDEX_OR_META_ROW",
        "DEMOGRAPHIC_OR_HEADER_DUMP",
    ]

    for reason in reason_priority:
        if reason in hits:
            return reason, dict(hits)

    return sorted(hits.keys())[0], dict(hits)


def is_probable_header_or_fragment(text):
    if len(text) < MIN_TEXT_LENGTH:
        return True

    words = text.split()
    if len(words) < MIN_WORD_COUNT:
        return True

    if re.fullmatch(r"[A-Z0-9_\-:;,. /]+", text):
        return True

    return False


def clinical_signal_score(text):
    hits = pattern_hits(text, CLINICAL_RETAIN_PATTERNS)
    groups_hit = len(hits)
    total_hits = sum(len(values) for values in hits.values())
    return groups_hit, total_hits, dict(hits)


def classify_candidate(candidate, index):
    text, text_field = get_candidate_text(candidate)
    category = get_category(candidate)

    record = {
        "quality_gate_script": SCRIPT_NAME,
        "quality_gate_index": index,
        "category": category,
        "text_field_used": text_field,
        "evidence": text,
        "dedupe_hash": evidence_hash(text) if text else "",
    }

    if isinstance(candidate, dict):
        record["source_candidate"] = candidate

    if not text:
        return False, "EMPTY_TEXT", record

    if is_probable_header_or_fragment(text):
        return False, "HEADER_OR_FRAGMENT", record

    hard_reason, hard_hits = has_hard_reject_signal(text)
    if hard_reason:
        record["hard_reject_hits"] = hard_hits
        return False, hard_reason, record

    groups_hit, total_hits, retain_hits = clinical_signal_score(text)

    record["clinical_signal_groups_hit"] = groups_hit
    record["clinical_signal_total_hits"] = total_hits
    record["clinical_signal_hits"] = retain_hits

    if groups_hit < 2:
        return False, "INSUFFICIENT_CLINICAL_SIGNAL_GROUPS", record

    if total_hits < 2:
        return False, "INSUFFICIENT_CLINICAL_SIGNAL_COUNT", record

    if "PATIENT_SPECIFIC" not in retain_hits:
        return False, "NOT_PATIENT_SPECIFIC_ENOUGH", record

    record["benchmark_ready"] = True
    record["quality_gate_decision"] = "RETAINED"

    return True, "RETAINED", record


def deduplicate_retained(records):
    retained = []
    duplicates = []

    seen_hashes = {}

    for record in records:
        dedupe_key = record.get("dedupe_hash", "")

        if dedupe_key and dedupe_key in seen_hashes:
            duplicate_record = dict(record)
            duplicate_record["quality_gate_decision"] = "REJECTED"
            duplicate_record["benchmark_ready"] = False
            duplicate_record["rejection_reason"] = "DUPLICATE_RETAINED_EVIDENCE"
            duplicate_record["duplicate_of_quality_gate_index"] = seen_hashes[dedupe_key]
            duplicates.append(duplicate_record)
            continue

        if dedupe_key:
            seen_hashes[dedupe_key] = record.get("quality_gate_index")

        retained.append(record)

    return retained, duplicates


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(candidates, retained, rejected, duplicate_rejections, retained_by_category, rejected_by_reason):
    lines = []

    lines.append("Source Candidate Quality Gate 144")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Input:     {INPUT_FILE}")
    lines.append("Status:    PASSED")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Quality Gate Summary")
    lines.append("-" * 100)
    lines.append(f"Candidates reviewed: {len(candidates)}")
    lines.append(f"Candidates retained after filtering and dedupe: {len(retained)}")
    lines.append(f"Candidates rejected before dedupe: {len(rejected)}")
    lines.append(f"Duplicate retained candidates removed: {len(duplicate_rejections)}")
    lines.append(f"Total rejected: {len(rejected) + len(duplicate_rejections)}")
    lines.append("")
    lines.append("Benchmark Readiness Assessment")
    lines.append("-" * 100)

    readiness = "READY_FOR_HUMAN_REVIEW" if retained else "NOT_READY"
    lines.append(f"Readiness: {readiness}")

    if retained:
        lines.append("Reason: Strict contamination filtering and retained-evidence deduplication produced candidate source evidence for human review.")
    else:
        lines.append("Reason: No candidates survived strict contamination filtering and deduplication.")
    lines.append("")
    lines.append("Retained By Category")
    lines.append("-" * 100)

    if retained_by_category:
        for category, count in retained_by_category.most_common():
            lines.append(f"{category:<40} {count}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Rejection Reasons")
    lines.append("-" * 100)

    if rejected_by_reason:
        for reason, count in rejected_by_reason.most_common():
            lines.append(f"{reason:<40} {count}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Preview Of Retained Evidence")
    lines.append("-" * 100)

    if retained:
        for i, record in enumerate(retained[:40], start=1):
            category = record.get("category", "UNKNOWN")
            evidence = record.get("evidence", "")
            lines.append(f"{i}. [{category}] {evidence[:900]}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Preview Of Duplicate Retained Evidence Removed")
    lines.append("-" * 100)

    if duplicate_rejections:
        for i, record in enumerate(duplicate_rejections[:40], start=1):
            category = record.get("category", "UNKNOWN")
            evidence = record.get("evidence", "")
            duplicate_of = record.get("duplicate_of_quality_gate_index", "")
            lines.append(f"{i}. [DUPLICATE_OF_INDEX_{duplicate_of}] [{category}] {evidence[:700]}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Preview Of Rejected Examples")
    lines.append("-" * 100)

    combined_rejected = rejected + duplicate_rejections

    if combined_rejected:
        for i, record in enumerate(combined_rejected[:40], start=1):
            reason = record.get("rejection_reason", "UNKNOWN")
            category = record.get("category", "UNKNOWN")
            evidence = record.get("evidence", "")
            lines.append(f"{i}. [{reason}] [{category}] {evidence[:700]}")
    else:
        lines.append("None")

    lines.append("")
    lines.append("Acceptance Criteria Before Next Stage")
    lines.append("-" * 100)
    lines.append("Proceed only if retained evidence preview contains actual patient-specific clinical documentation.")
    lines.append("Do not proceed if retained evidence includes coding review, adjudication, validation, reason sections, evidence preview rows, demographic/header dumps, duplicate warning sections, or surgical-history-only statements.")
    lines.append("Do not create benchmark expansion cases yet.")
    lines.append("")

    return "\n".join(lines)


def main():
    candidates = load_candidates(INPUT_FILE)

    initially_retained = []
    rejected = []

    rejected_by_reason = Counter()

    for index, candidate in enumerate(candidates, start=1):
        keep, reason, record = classify_candidate(candidate, index)

        if keep:
            initially_retained.append(record)
        else:
            record["benchmark_ready"] = False
            record["quality_gate_decision"] = "REJECTED"
            record["rejection_reason"] = reason
            rejected.append(record)
            rejected_by_reason[reason] += 1

    retained, duplicate_rejections = deduplicate_retained(initially_retained)

    for duplicate_record in duplicate_rejections:
        rejected_by_reason["DUPLICATE_RETAINED_EVIDENCE"] += 1

    retained_by_category = Counter(record["category"] for record in retained)

    all_rejected = rejected + duplicate_rejections

    payload = {
        "script": SCRIPT_NAME,
        "generated": datetime.now().isoformat(timespec="seconds"),
        "input_file": str(INPUT_FILE),
        "candidate_count": len(candidates),
        "initially_retained_count": len(initially_retained),
        "retained_count": len(retained),
        "rejected_count": len(all_rejected),
        "duplicate_retained_removed_count": len(duplicate_rejections),
        "retained_by_category": dict(retained_by_category),
        "rejected_by_reason": dict(rejected_by_reason),
        "benchmark_readiness": "READY_FOR_HUMAN_REVIEW" if retained else "NOT_READY",
        "records": retained,
        "rejected_records": all_rejected,
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    write_jsonl(OUTPUT_JSONL, retained)

    report = build_report(
        candidates=candidates,
        retained=retained,
        rejected=rejected,
        duplicate_rejections=duplicate_rejections,
        retained_by_category=retained_by_category,
        rejected_by_reason=rejected_by_reason,
    )

    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Source Candidate Quality Gate 144")
    print("=" * 80)
    print("Status: PASSED")
    print(f"Candidates reviewed: {len(candidates)}")
    print(f"Initial retained before dedupe: {len(initially_retained)}")
    print(f"Duplicate retained removed: {len(duplicate_rejections)}")
    print(f"Final retained: {len(retained)}")
    print(f"Total rejected: {len(all_rejected)}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")


if __name__ == "__main__":
    main()
