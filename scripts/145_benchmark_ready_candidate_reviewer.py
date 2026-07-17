import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

INPUT_JSON = BENCHMARK_DIR / "benchmark_ready_source_candidates_144.json"

OUTPUT_JSON = BENCHMARK_DIR / "benchmark_ready_review_packet_145.json"
OUTPUT_JSONL = BENCHMARK_DIR / "benchmark_ready_review_packet_145.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "145_benchmark_ready_candidate_reviewer_report.txt"


CONTAMINATION_PATTERNS = [
    r"\bprovider coding review\b",
    r"\bmanual adjudication\b",
    r"\bvalidation summary\b",
    r"\bevidence preview\b",
    r"\bevidence relied on\b",
    r"\breason:\b",
    r"\bcaptured categories\b",
    r"\bduplicate evidence warning\b",
    r"\baudit abstraction\b",
    r"\bbenchmark case\b",
    r"\bscore\b",
    r"\bcpt\b",
    r"\bicd\b",
    r"\bmodifier\b",
    r"\bbilling\b",
    r"\bcoding\b",
    r"\bnot supported\b",
    r"\bsupported by evidence\b",
]

CLINICAL_SIGNAL_PATTERNS = [
    r"\bchronic\b",
    r"\bdiagnosed\b",
    r"\bhistory of\b",
    r"\bassessment\b",
    r"\bplan\b",
    r"\bprocedure\b",
    r"\bsurgery\b",
    r"\brisk\b",
    r"\bbenefit\b",
    r"\bdiscussed\b",
    r"\brecommend\b",
    r"\bordered\b",
    r"\bcontinue\b",
    r"\bfollow up\b",
    r"\bmedication\b",
    r"\btreatment\b",
    r"\bsymptom\b",
    r"\bexam\b",
]


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required input file: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize_text(value):
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def fingerprint_text(text):
    normalized = normalize_text(text).lower()
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def get_first_existing(record, keys):
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return ""


def detect_patterns(text, patterns):
    hits = []
    lowered = text.lower()
    for pattern in patterns:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            hits.append(pattern)
    return hits


def classify_suitability(evidence_text, duplicate_count, contamination_hits, clinical_hits):
    word_count = len(evidence_text.split())

    if not evidence_text:
        return "REJECT", ["missing evidence text"]

    if duplicate_count > 1:
        return "REVIEW", ["possible duplicate retained candidate"]

    if contamination_hits:
        return "REVIEW", ["possible contamination language detected"]

    if word_count < 6:
        return "REVIEW", ["evidence is very short"]

    if not clinical_hits:
        return "REVIEW", ["limited clinical signal detected"]

    if word_count > 120:
        return "REVIEW", ["evidence may be too broad for benchmark use"]

    return "RECOMMENDED", ["clinically focused source evidence candidate"]


def make_preview(text, limit=240):
    text = normalize_text(text)
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "..."


def build_review_packet(records):
    fingerprints = Counter()

    extracted = []
    for index, record in enumerate(records, start=1):
        evidence_text = normalize_text(
            get_first_existing(
                record,
                [
                    "evidence",
                    "clinical_evidence",
                    "source_evidence",
                    "candidate_text",
                    "text",
                    "snippet",
                    "content",
                ],
            )
        )

        category = normalize_text(
            get_first_existing(
                record,
                [
                    "category",
                    "gap_category",
                    "benchmark_category",
                    "candidate_category",
                ],
            )
        )

        source_file = normalize_text(
            get_first_existing(
                record,
                [
                    "source_file",
                    "file",
                    "file_path",
                    "source_path",
                    "origin_file",
                ],
            )
        )

        patient = normalize_text(
            get_first_existing(
                record,
                [
                    "patient",
                    "patient_name",
                    "encounter_patient",
                ],
            )
        )

        fingerprint = fingerprint_text(evidence_text)
        fingerprints[fingerprint] += 1

        extracted.append(
            {
                "review_id": f"145-CANDIDATE-{index:03d}",
                "source_index": index,
                "category": category or "UNKNOWN",
                "patient": patient or "UNKNOWN",
                "source_file": source_file or "UNKNOWN",
                "evidence_text": evidence_text,
                "evidence_preview": make_preview(evidence_text),
                "fingerprint": fingerprint,
                "original_record": record,
            }
        )

    packet = []
    for item in extracted:
        evidence_text = item["evidence_text"]
        contamination_hits = detect_patterns(evidence_text, CONTAMINATION_PATTERNS)
        clinical_hits = detect_patterns(evidence_text, CLINICAL_SIGNAL_PATTERNS)
        duplicate_count = fingerprints[item["fingerprint"]]

        suitability, suitability_reasons = classify_suitability(
            evidence_text=evidence_text,
            duplicate_count=duplicate_count,
            contamination_hits=contamination_hits,
            clinical_hits=clinical_hits,
        )

        packet.append(
            {
                "review_id": item["review_id"],
                "source_index": item["source_index"],
                "category": item["category"],
                "patient": item["patient"],
                "source_file": item["source_file"],
                "evidence_text": evidence_text,
                "evidence_preview": item["evidence_preview"],
                "word_count": len(evidence_text.split()),
                "character_count": len(evidence_text),
                "duplication_check": {
                    "duplicate_count": duplicate_count,
                    "is_duplicate": duplicate_count > 1,
                },
                "contamination_check": {
                    "contamination_detected": bool(contamination_hits),
                    "contamination_hits": contamination_hits,
                },
                "clinical_signal_check": {
                    "clinical_signal_detected": bool(clinical_hits),
                    "clinical_signal_hits": clinical_hits,
                },
                "benchmark_suitability_assessment": {
                    "recommendation": suitability,
                    "reasons": suitability_reasons,
                },
                "human_review_fields": {
                    "human_decision": "PENDING",
                    "human_notes": "",
                    "approved_for_benchmark_expansion": False,
                },
                "original_record": item["original_record"],
            }
        )

    return packet


def write_json(path, data):
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)


def write_jsonl(path, records):
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_report(packet):
    category_counts = Counter(item["category"] for item in packet)
    recommendation_counts = Counter(
        item["benchmark_suitability_assessment"]["recommendation"] for item in packet
    )

    duplicate_items = [
        item for item in packet if item["duplication_check"]["is_duplicate"]
    ]

    contaminated_items = [
        item
        for item in packet
        if item["contamination_check"]["contamination_detected"]
    ]

    recommended_items = [
        item
        for item in packet
        if item["benchmark_suitability_assessment"]["recommendation"] == "RECOMMENDED"
    ]

    lines = []
    lines.append("Benchmark Ready Candidate Reviewer 145")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Input:     {INPUT_JSON}")
    lines.append(f"Script:    145_benchmark_ready_candidate_reviewer.py")
    lines.append("Status:    PASSED")
    lines.append("")
    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")
    lines.append("Review Summary")
    lines.append("-" * 100)
    lines.append(f"Candidates reviewed:                         {len(packet)}")
    lines.append(f"Recommended for benchmark expansion:         {len(recommended_items)}")
    lines.append(f"Review required:                             {recommendation_counts.get('REVIEW', 0)}")
    lines.append(f"Rejected by reviewer logic:                  {recommendation_counts.get('REJECT', 0)}")
    lines.append(f"Possible duplicates detected:                {len(duplicate_items)}")
    lines.append(f"Possible contamination detected:             {len(contaminated_items)}")
    lines.append("")
    lines.append("Category Distribution")
    lines.append("-" * 100)
    for category, count in sorted(category_counts.items()):
        lines.append(f"{category:<40} {count}")
    lines.append("")
    lines.append("Suitability Distribution")
    lines.append("-" * 100)
    for recommendation, count in sorted(recommendation_counts.items()):
        lines.append(f"{recommendation:<40} {count}")
    lines.append("")
    lines.append("Candidate Review Detail")
    lines.append("-" * 100)

    for item in packet:
        assessment = item["benchmark_suitability_assessment"]
        lines.append("")
        lines.append(item["review_id"])
        lines.append(f"Category:        {item['category']}")
        lines.append(f"Patient:         {item['patient']}")
        lines.append(f"Source file:     {item['source_file']}")
        lines.append(f"Word count:      {item['word_count']}")
        lines.append(f"Recommendation:  {assessment['recommendation']}")
        lines.append(f"Reasons:         {'; '.join(assessment['reasons'])}")
        lines.append(
            f"Duplicate check: duplicate_count={item['duplication_check']['duplicate_count']}, "
            f"is_duplicate={item['duplication_check']['is_duplicate']}"
        )
        lines.append(
            f"Contamination:   {item['contamination_check']['contamination_detected']}"
        )
        if item["contamination_check"]["contamination_hits"]:
            lines.append(
                "Contamination hits: "
                + "; ".join(item["contamination_check"]["contamination_hits"])
            )
        lines.append(
            f"Clinical signal: {item['clinical_signal_check']['clinical_signal_detected']}"
        )
        lines.append("Evidence preview:")
        lines.append(f"  {item['evidence_preview']}")

    lines.append("")
    lines.append("Final Human-Review Summary")
    lines.append("-" * 100)

    if recommended_items:
        lines.append(
            "The reviewer packet contains candidates that appear suitable for human review "
            "before benchmark expansion."
        )
    else:
        lines.append(
            "No candidates were automatically recommended. Human review should determine "
            "whether any retained evidence is still usable."
        )

    lines.append("")
    lines.append("Important:")
    lines.append("This script does not generate benchmark cases.")
    lines.append("Human approval is required before benchmark expansion begins.")
    lines.append("")
    lines.append("Open review report with:")
    lines.append(f'notepad "{OUTPUT_REPORT}"')

    return "\n".join(lines)


def main():
    raw_data = load_json(INPUT_JSON)

    if isinstance(raw_data, dict):
        if "records" in raw_data and isinstance(raw_data["records"], list):
            records = raw_data["records"]
        elif "candidates" in raw_data and isinstance(raw_data["candidates"], list):
            records = raw_data["candidates"]
        elif "retained_candidates" in raw_data and isinstance(raw_data["retained_candidates"], list):
            records = raw_data["retained_candidates"]
        else:
            records = [raw_data]
    elif isinstance(raw_data, list):
        records = raw_data
    else:
        raise ValueError("Input JSON must contain a list or dictionary of candidate records.")

    packet = build_review_packet(records)

    write_json(OUTPUT_JSON, packet)
    write_jsonl(OUTPUT_JSONL, packet)

    report = build_report(packet)
    OUTPUT_REPORT.write_text(report, encoding="utf-8")

    print("")
    print("Benchmark Ready Candidate Reviewer 145")
    print("=" * 80)
    print("Status: PASSED")
    print(f"Candidates reviewed: {len(packet)}")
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
