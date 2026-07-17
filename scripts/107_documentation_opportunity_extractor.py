import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "output" / "audit_binders"

OUTPUT_DIR = PROJECT_ROOT / "analytics"
OUTPUT_DIR.mkdir(exist_ok=True)

OUTPUT_JSON = OUTPUT_DIR / "documentation_opportunities.json"
OUTPUT_CSV = OUTPUT_DIR / "documentation_opportunities.csv"
OUTPUT_SUMMARY = OUTPUT_DIR / "documentation_opportunity_summary.txt"


ALLOWED_SECTION_HEADERS = [
    "Documentation Improvement Summary",
    "Topic-Based Documentation Opportunities",
    "Documentation Opportunities",
    "Provider Action Items",
    "Recommended Improvements",
]


STOP_SECTION_PATTERNS = [
    r"^coding summary\b",
    r"^icd\b",
    r"^cpt\b",
    r"^modifier 25 status\b",
    r"^pubmed\b",
    r"^abstract\b",
    r"^literature support\b",
    r"^evidence packet\b",
    r"^references\b",
    r"^mdm support summary\b",
]


NOISE_PATTERNS = [
    r"^suggested note improvements?$",
    r"^documentation improvement summary$",
    r"^topic-based documentation opportunities?$",
    r"^documentation opportunities?$",
    r"^provider action items?$",
    r"^recommended improvements?$",
    r"^modifier 25 status\b",
    r"^modifier 25:\s*(supported|not_supported|not supported|unclear)\b",
    r"^mdm support summary$",
    r"^ensure the note explicitly supports the reported mdm level\b",
    r"^coding summary\b",
    r"^icd-?10\b",
    r"^cpt\b",
    r"^pubmed\b",
    r"^abstract\b",
    r"^literature support\b",
    r"^evidence packet\b",
    r"^title:",
    r"^report:",
    r"^file:",
    r"^patient:",
    r"^provider:",
    r"^encounter:",
    r"^generated:",
]


NORMALIZATION_RULES = [
    (
        r".*procedure.*separate.*office visit.*assessment.*plan.*",
        "Maintain clear separation between E/M work and procedure work to preserve Modifier 25 support",
    ),
    (
        r".*keep.*procedure note.*separate.*office visit.*",
        "Maintain clear separation between E/M work and procedure work to preserve Modifier 25 support",
    ),
    (
        r".*separate.*e/m.*procedure.*",
        "Maintain clear separation between E/M work and procedure work to preserve Modifier 25 support",
    ),
    (
        r".*clinical reasoning.*connects symptoms.*exam findings.*treatment plan.*",
        "Make clinical reasoning visible in the note",
    ),
    (
        r".*clinical reasoning.*visible.*",
        "Make clinical reasoning visible in the note",
    ),
    (
        r".*concise assessment sentence.*active diagnosis.*treated or monitored today.*",
        "Document why each active diagnosis is being addressed today",
    ),
    (
        r".*strengthen.*mdm.*",
        "Strengthen MDM support",
    ),
    (
        r".*medical decision making.*support.*",
        "Strengthen MDM support",
    ),
    (
        r".*why.*management plan.*selected.*",
        "Document why the management plan was selected",
    ),
    (
        r".*risk discussion.*",
        "Document risk discussion",
    ),
    (
        r".*screening interpretation.*",
        "Include screening interpretation",
    ),
    (
        r".*procedure findings.*",
        "Document procedure findings",
    ),
    (
        r".*medical necessity.*",
        "Clarify medical necessity",
    ),
]


CATEGORY_RULES = {
    "Modifier 25": [
        "modifier 25",
        "separation between e/m",
        "procedure work",
        "separate procedure",
        "same-day procedure",
    ],
    "E/M Documentation": [
        "mdm",
        "medical decision making",
        "clinical reasoning",
        "management plan",
        "risk discussion",
        "assessment",
        "active diagnosis",
    ],
    "Medical Necessity": [
        "medical necessity",
        "indication",
        "necessity",
        "why treatment",
        "why procedure",
    ],
    "Procedure Documentation": [
        "procedure findings",
        "procedure note",
        "findings",
        "technique",
        "consent",
        "complications",
    ],
    "Screening Documentation": [
        "screening",
        "interpretation",
        "score",
        "questionnaire",
        "phq",
        "gad",
    ],
}


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def get_encounter_key(path: Path) -> str | None:
    """
    Example:
    5_5_2026_A_004_audit_binder_20260603_021010.txt
    becomes:
    5_5_2026_A_004
    """
    match = re.match(
        r"^(?P<encounter>.+?)_audit_binder_(?P<timestamp>\d{8}_\d{6})\.txt$",
        path.name,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    return match.group("encounter")


def get_binder_timestamp(path: Path) -> str:
    match = re.search(r"_audit_binder_(\d{8}_\d{6})\.txt$", path.name, flags=re.IGNORECASE)

    if not match:
        return ""

    return match.group(1)


def discover_latest_binders() -> list[Path]:
    if not INPUT_DIR.exists():
        return []

    latest_by_encounter = {}

    for path in INPUT_DIR.glob("*_audit_binder_*.txt"):
        encounter_key = get_encounter_key(path)

        if not encounter_key:
            continue

        timestamp = get_binder_timestamp(path)

        if encounter_key not in latest_by_encounter:
            latest_by_encounter[encounter_key] = path
            continue

        existing_timestamp = get_binder_timestamp(latest_by_encounter[encounter_key])

        if timestamp > existing_timestamp:
            latest_by_encounter[encounter_key] = path

    return sorted(latest_by_encounter.values())


def is_documentation_report(text: str) -> bool:
    lower = text.lower()

    required_hits = [
        "documentation improvement summary",
        "topic-based documentation opportunities",
        "documentation opportunities",
        "provider action items",
        "recommended improvements",
    ]

    return any(hit in lower for hit in required_hits)


def is_allowed_header(line: str) -> bool:
    clean = line.strip().rstrip(":").lower()
    return any(clean == header.lower() for header in ALLOWED_SECTION_HEADERS)


def is_stop_section(line: str) -> bool:
    clean = line.strip().rstrip(":").lower()

    for pattern in STOP_SECTION_PATTERNS:
        if re.match(pattern, clean):
            return True

    return False


def extract_allowed_section_lines(text: str) -> list[str]:
    lines = text.splitlines()
    captured = []
    active = False

    for raw_line in lines:
        line = raw_line.strip()

        if is_allowed_header(line):
            active = True
            continue

        if active and is_stop_section(line):
            active = False
            continue

        if active:
            captured.append(line)

    return captured


def normalize_opportunity(line: str) -> str:
    line = line.strip()
    line = re.sub(r"^[\-\*\•\d\.\)\s]+", "", line)
    line = re.sub(r"\s+", " ", line)
    line = line.strip(" -:;")

    lower = line.lower()

    for pattern, replacement in NORMALIZATION_RULES:
        if re.match(pattern, lower):
            return replacement

    return line


def is_noise(line: str) -> bool:
    if not line:
        return True

    lower = line.lower().strip()

    if len(lower) < 8:
        return True

    if len(lower.split()) > 34:
        return True

    if lower.endswith(":") and len(lower.split()) <= 6:
        return True

    for pattern in NOISE_PATTERNS:
        if re.match(pattern, lower):
            return True

    if re.search(r"\b(icd|cpt|hcpcs|pubmed|pmid|doi|abstract|journal)\b", lower):
        return True

    if "not_supported" in lower:
        return True

    if "mdm support summary" in lower:
        return True

    return False


def looks_like_provider_coaching(line: str) -> bool:
    lower = line.lower()

    action_words = [
        "document",
        "clarify",
        "strengthen",
        "include",
        "describe",
        "support",
        "explain",
        "capture",
        "maintain",
        "separate",
        "make",
        "ensure",
        "add",
        "state",
        "link",
    ]

    if any(lower.startswith(word) for word in action_words):
        return True

    coaching_phrases = [
        "clinical reasoning",
        "medical necessity",
        "mdm support",
        "risk discussion",
        "procedure findings",
        "screening interpretation",
        "modifier 25",
        "management plan",
        "active diagnosis",
    ]

    return any(phrase in lower for phrase in coaching_phrases)


def categorize_opportunity(opportunity: str) -> str:
    lower = opportunity.lower()

    for category, keywords in CATEGORY_RULES.items():
        for keyword in keywords:
            if keyword in lower:
                return category

    return "E/M Documentation"


def extract_from_file(path: Path) -> list[dict]:
    text = read_text(path)

    if not is_documentation_report(text):
        return []

    section_lines = extract_allowed_section_lines(text)
    records = []

    for line in section_lines:
        opportunity = normalize_opportunity(line)

        if is_noise(opportunity):
            continue

        if not looks_like_provider_coaching(opportunity):
            continue

        records.append(
            {
                "source_file": str(path.relative_to(PROJECT_ROOT)),
                "encounter_id": get_encounter_key(path) or "",
                "category": categorize_opportunity(opportunity),
                "opportunity": opportunity,
            }
        )

    return records


def deduplicate(records: list[dict]) -> list[dict]:
    seen = set()
    clean_records = []

    for record in records:
        key = (
            record["encounter_id"].lower(),
            record["category"].lower(),
            record["opportunity"].lower(),
        )

        if key in seen:
            continue

        seen.add(key)
        clean_records.append(record)

    return clean_records


def build_summary(records: list[dict], candidate_count: int, used_files: set[str]) -> dict:
    category_counter = Counter(record["category"] for record in records)
    opportunity_counter = Counter(record["opportunity"] for record in records)

    ordered_categories = [
        "E/M Documentation",
        "Modifier 25",
        "Medical Necessity",
        "Procedure Documentation",
        "Screening Documentation",
    ]

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_directory": str(INPUT_DIR),
        "candidate_latest_binders_scanned": candidate_count,
        "documentation_reports_used": len(used_files),
        "total_opportunities": len(records),
        "category_counts": {
            category: category_counter.get(category, 0)
            for category in ordered_categories
        },
        "top_opportunities": [
            {
                "opportunity": opportunity,
                "count": count,
            }
            for opportunity, count in opportunity_counter.most_common(25)
        ],
    }


def write_outputs(records: list[dict], summary: dict) -> None:
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["source_file", "encounter_id", "category", "opportunity"],
        )
        writer.writeheader()
        writer.writerows(records)

    payload = {
        "generated_at": summary["generated_at"],
        "project_root": str(PROJECT_ROOT),
        "summary": summary,
        "records": records,
    }

    OUTPUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = []
    lines.append("Documentation Opportunity Analytics")
    lines.append("=" * 45)
    lines.append("")
    lines.append(f"Generated: {summary['generated_at']}")
    lines.append(f"Input directory: {summary['input_directory']}")
    lines.append(f"Latest audit binders scanned: {summary['candidate_latest_binders_scanned']}")
    lines.append(f"Documentation reports used: {summary['documentation_reports_used']}")
    lines.append(f"Total extracted opportunities: {summary['total_opportunities']}")
    lines.append("")
    lines.append("Documentation Quality Trends")
    lines.append("-" * 45)

    for category, count in summary["category_counts"].items():
        lines.append(f"{category}: {count}")

    lines.append("")
    lines.append("Top Documentation Opportunities")
    lines.append("-" * 45)

    for idx, item in enumerate(summary["top_opportunities"], start=1):
        lines.append(f"{idx}. {item['opportunity']} ({item['count']})")

    OUTPUT_SUMMARY.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    latest_binders = discover_latest_binders()

    all_records = []
    used_files = set()

    for path in latest_binders:
        records = extract_from_file(path)

        if records:
            used_files.add(str(path.relative_to(PROJECT_ROOT)))
            all_records.extend(records)

    all_records = deduplicate(all_records)

    summary = build_summary(
        records=all_records,
        candidate_count=len(latest_binders),
        used_files=used_files,
    )

    write_outputs(all_records, summary)

    print("")
    print("Documentation Opportunity Extractor complete.")
    print(f"Input directory: {INPUT_DIR}")
    print(f"Latest audit binders scanned: {summary['candidate_latest_binders_scanned']}")
    print(f"Documentation reports used: {summary['documentation_reports_used']}")
    print(f"Total opportunities extracted: {summary['total_opportunities']}")
    print("")
    print(f"JSON output: {OUTPUT_JSON}")
    print(f"CSV output: {OUTPUT_CSV}")
    print(f"Summary output: {OUTPUT_SUMMARY}")
    print("")


if __name__ == "__main__":
    main()