from __future__ import annotations

import json
import re
import traceback
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


SCRIPT_NAME = "140_benchmark_gap_source_discovery.py"
PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_139 = PROJECT_ROOT / "analytics" / "benchmark_execution" / "benchmark_expansion_candidates_139.json"

SEARCH_ROOTS = [
    PROJECT_ROOT / "analytics",
    PROJECT_ROOT / "output",
]

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"
OUTPUT_JSON = OUTPUT_DIR / "benchmark_gap_source_discovery_140.json"
OUTPUT_JSONL = OUTPUT_DIR / "benchmark_gap_source_discovery_140.jsonl"
OUTPUT_REPORT = OUTPUT_DIR / "140_benchmark_gap_source_discovery_report.txt"

TARGET_CATEGORIES = [
    "CHRONIC_ILLNESS",
    "PROCEDURE_PLANNING",
    "RISK_DISCUSSION",
]

MAX_FILE_SIZE_BYTES = 8_000_000
MAX_DISCOVERIES_PER_CATEGORY = 50
MIN_SNIPPET_LENGTH = 40

CATEGORY_TERMS = {
    "CHRONIC_ILLNESS": [
        "chronic",
        "recurrent",
        "persistent",
        "ongoing",
        "longstanding",
        "history of",
        "known history",
        "chronic sinusitis",
        "recurrent sinusitis",
        "angioedema",
        "sleep apnea",
        "allergic rhinitis",
    ],
    "PROCEDURE_PLANNING": [
        "procedure",
        "surgery",
        "surgical",
        "biopsy",
        "endoscopic",
        "schedule",
        "planned",
        "planning",
        "consultation",
        "coordinate",
        "tube",
        "tympanostomy",
        "adenoid",
        "sinus surgery",
        "ct sinus",
    ],
    "RISK_DISCUSSION": [
        "risk",
        "risks",
        "benefit",
        "benefits",
        "alternatives",
        "consent",
        "informed consent",
        "discussed",
        "counseled",
        "warning",
        "advised",
        "return precautions",
        "deterioration",
        "complication",
        "bleeding",
        "infection",
        "pain",
    ],
}


INVALID_SNIPPET_VALUES = {
    "LIKELY_TRUE_FAILURE",
    "REVIEW_REQUIRED",
    "TRUE_EXTRACTION_FAILURE",
    "NEGATIVE_FINDING",
    "WARNING_INSTRUCTION",
    "UNKNOWN",
    "N/A",
    "NA",
    "NONE",
    "",
}


def safe_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_error_report(error_message: str, details: str = "") -> None:
    lines = [
        "Benchmark Gap Source Discovery 140",
        "=" * 100,
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Script:    {SCRIPT_NAME}",
        "Status:    FAILED",
        "",
        "Error",
        "-" * 100,
        error_message,
        "",
    ]

    if details:
        lines.extend(["Details", "-" * 100, details, ""])

    lines.extend([
        "Validation Result",
        "-" * 100,
        "Script 140 did not pass validation. Do not advance to Script 141 yet.",
    ])

    safe_write_text(OUTPUT_REPORT, "\n".join(lines))


def clean_text(value: Any) -> str:
    if value is None:
        return ""

    text = str(value)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")

    if path.stat().st_size == 0:
        raise ValueError(f"File exists but is empty: {path}")

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def load_139_gap_summary() -> Dict[str, Any]:
    data = load_json(INPUT_139)

    summary = {
        "source": str(INPUT_139),
        "partial_categories": [],
        "missing_categories": [],
        "category_needs": {},
    }

    script_summary = data.get("summary", {})
    if isinstance(script_summary, dict):
        summary["partial_categories"] = script_summary.get("partial_candidate_categories", []) or []
        summary["missing_categories"] = script_summary.get("missing_candidate_categories", []) or []

    needed = data.get("needed_categories", {})
    if isinstance(needed, dict):
        summary["category_needs"] = needed

    return summary


def iter_candidate_files() -> List[Path]:
    files: List[Path] = []

    for root in SEARCH_ROOTS:
        if not root.exists():
            continue

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            if path.suffix.lower() not in {".txt", ".json", ".jsonl", ".md", ".csv"}:
                continue

            if path.name.startswith("benchmark_gap_source_discovery_140"):
                continue

            if path.name.startswith("140_benchmark_gap_source_discovery_report"):
                continue

            try:
                if path.stat().st_size > MAX_FILE_SIZE_BYTES:
                    continue
            except OSError:
                continue

            files.append(path)

    files.sort(key=lambda item: str(item).lower())
    return files


def read_text_file(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def is_valid_snippet(snippet: str) -> bool:
    normalized = clean_text(snippet).upper()

    if normalized in INVALID_SNIPPET_VALUES:
        return False

    if len(clean_text(snippet)) < MIN_SNIPPET_LENGTH:
        return False

    if re.fullmatch(r"[A-Z_]+", normalized):
        return False

    return True


def split_into_candidate_snippets(text: str) -> List[str]:
    raw_parts = re.split(r"(?<=[.!?])\s+|\n+|(?:\s+-\s+)", text)

    snippets = []
    for part in raw_parts:
        cleaned = clean_text(part)
        if is_valid_snippet(cleaned):
            snippets.append(cleaned)

    return snippets


def score_snippet_for_category(snippet: str, category: str) -> Dict[str, Any]:
    terms = CATEGORY_TERMS.get(category, [])
    lower = snippet.lower()

    matched_terms = []
    for term in terms:
        if term.lower() in lower:
            matched_terms.append(term)

    score = 0

    if matched_terms:
        score += len(set(matched_terms)) * 15

    word_count = len(snippet.split())
    if 8 <= word_count <= 90:
        score += 20
    elif word_count > 90:
        score += 10

    if any(action in lower for action in ["plan", "recommend", "discuss", "schedule", "order", "return", "continue"]):
        score += 15

    if category == "RISK_DISCUSSION":
        if any(term in lower for term in ["risk", "benefit", "alternative", "consent", "counsel", "advised"]):
            score += 25

    if category == "PROCEDURE_PLANNING":
        if any(term in lower for term in ["biopsy", "surgery", "procedure", "schedule", "consultation", "endoscopic"]):
            score += 25

    if category == "CHRONIC_ILLNESS":
        if any(term in lower for term in ["chronic", "recurrent", "persistent", "ongoing", "history"]):
            score += 25

    return {
        "score": score,
        "matched_terms": sorted(set(matched_terms)),
        "word_count": word_count,
    }


def discover_sources() -> Dict[str, Any]:
    files = iter_candidate_files()

    discoveries: List[Dict[str, Any]] = []
    file_scan_summary = {
        "files_scanned": 0,
        "files_with_hits": 0,
        "total_candidate_files": len(files),
    }

    per_category_count = defaultdict(int)
    seen_keys = set()

    for path in files:
        text = read_text_file(path)
        if not text:
            continue

        file_scan_summary["files_scanned"] += 1
        snippets = split_into_candidate_snippets(text)

        file_had_hit = False

        for snippet in snippets:
            for category in TARGET_CATEGORIES:
                if per_category_count[category] >= MAX_DISCOVERIES_PER_CATEGORY:
                    continue

                score_data = score_snippet_for_category(snippet, category)

                if score_data["score"] < 45:
                    continue

                key = f"{category}|{snippet.lower()[:220]}"
                if key in seen_keys:
                    continue

                seen_keys.add(key)
                file_had_hit = True
                per_category_count[category] += 1

                discoveries.append(
                    {
                        "discovery_id": f"BG140_DISCOVERY_{len(discoveries) + 1:04d}",
                        "category": category,
                        "source_file": str(path),
                        "source_file_name": path.name,
                        "score": score_data["score"],
                        "matched_terms": score_data["matched_terms"],
                        "word_count": score_data["word_count"],
                        "snippet": snippet,
                        "selection_status": "SOURCE_DISCOVERY_FOR_REVIEW",
                    }
                )

        if file_had_hit:
            file_scan_summary["files_with_hits"] += 1

    discoveries.sort(
        key=lambda item: (
            item["category"],
            -item["score"],
            item["source_file_name"],
            item["snippet"],
        )
    )

    return {
        "file_scan_summary": file_scan_summary,
        "discoveries": discoveries,
    }


def summarize_discoveries(discoveries: List[Dict[str, Any]], gap_summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    grouped = defaultdict(list)

    for item in discoveries:
        grouped[item["category"]].append(item)

    rows = []

    for category in TARGET_CATEGORIES:
        found = len(grouped.get(category, []))
        needed = gap_summary.get("category_needs", {}).get(category, 0)

        try:
            needed_int = int(needed)
        except Exception:
            needed_int = 0

        if found == 0:
            readiness = "NO_SOURCE_DISCOVERIES_FOUND"
        elif found < needed_int:
            readiness = "PARTIAL_SOURCE_DISCOVERIES_FOUND"
        else:
            readiness = "SOURCE_DISCOVERIES_AVAILABLE_FOR_REVIEW"

        rows.append(
            {
                "category": category,
                "needed_from_expansion_plan": needed_int,
                "discoveries_found": found,
                "top_score": max([item["score"] for item in grouped.get(category, [])], default=0),
                "readiness": readiness,
            }
        )

    return rows


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_report(result: Dict[str, Any]) -> None:
    lines = []

    lines.append("Benchmark Gap Source Discovery 140")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {result['generated_at']}")
    lines.append(f"Script:    {SCRIPT_NAME}")
    lines.append(f"Status:    {result['status']}")
    lines.append("")

    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("Discover additional evidence-rich source material for benchmark expansion categories that remained underfilled after Script 139.")
    lines.append("This script does not create benchmark cases and does not modify the active regression suite.")
    lines.append("")

    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Script 139 candidate file: {result['inputs']['script_139_candidates']}")
    lines.append("Search roots:")
    for root in result["inputs"]["search_roots"]:
        lines.append(f"- {root}")
    lines.append("")

    lines.append("Script 139 Gap Summary")
    lines.append("-" * 100)
    lines.append(f"Partial categories: {', '.join(result['script_139_gap_summary']['partial_categories'])}")
    lines.append(f"Missing categories: {', '.join(result['script_139_gap_summary']['missing_categories'])}")
    lines.append("")

    lines.append("File Scan Summary")
    lines.append("-" * 100)
    scan = result["file_scan_summary"]
    lines.append(f"Candidate files found: {scan['total_candidate_files']}")
    lines.append(f"Files scanned:         {scan['files_scanned']}")
    lines.append(f"Files with hits:       {scan['files_with_hits']}")
    lines.append("")

    lines.append("Discovery Readiness By Category")
    lines.append("-" * 100)
    lines.append(f"{'Category':<35} {'Needed':>8} {'Found':>8} {'Top Score':>10} {'Readiness':>40}")

    for row in result["discovery_summary_by_category"]:
        lines.append(
            f"{row['category']:<35} "
            f"{row['needed_from_expansion_plan']:>8} "
            f"{row['discoveries_found']:>8} "
            f"{row['top_score']:>10} "
            f"{row['readiness']:>40}"
        )

    lines.append("")
    lines.append("Top Source Discoveries By Category")
    lines.append("-" * 100)

    grouped = defaultdict(list)
    for item in result["discoveries"]:
        grouped[item["category"]].append(item)

    for category in TARGET_CATEGORIES:
        lines.append("")
        lines.append(category)
        lines.append("-" * len(category))

        category_items = grouped.get(category, [])
        if not category_items:
            lines.append("No source discoveries found.")
            continue

        for item in category_items[:10]:
            lines.append(
                f"{item['discovery_id']} | "
                f"Score {item['score']} | "
                f"Terms: {', '.join(item['matched_terms'])}"
            )
            lines.append(f"Source: {item['source_file']}")
            lines.append(f"Snippet: {item['snippet'][:400]}")
            lines.append("")

    lines.append("Validation Result")
    lines.append("-" * 100)

    if result["status"] == "PASSED":
        lines.append("PASSED")
        lines.append("Script 140 discovered additional source material for every targeted blocked category.")
    else:
        lines.append("REVIEW_REQUIRED")
        lines.append("Script 140 completed, but one or more targeted categories still lack enough source discoveries.")

    lines.append("Do not advance to Script 141 until these discoveries are reviewed.")
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))

    safe_write_text(OUTPUT_REPORT, "\n".join(lines))


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        gap_summary = load_139_gap_summary()
        discovery_result = discover_sources()
        discoveries = discovery_result["discoveries"]
        discovery_summary = summarize_discoveries(discoveries, gap_summary)

        incomplete_categories = [
            row["category"]
            for row in discovery_summary
            if row["readiness"] != "SOURCE_DISCOVERIES_AVAILABLE_FOR_REVIEW"
        ]

        status = "PASSED"
        if incomplete_categories:
            status = "REVIEW_REQUIRED"

        result = {
            "script": SCRIPT_NAME,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "status": status,
            "inputs": {
                "script_139_candidates": str(INPUT_139),
                "search_roots": [str(root) for root in SEARCH_ROOTS],
            },
            "target_categories": TARGET_CATEGORIES,
            "script_139_gap_summary": gap_summary,
            "file_scan_summary": discovery_result["file_scan_summary"],
            "discovery_summary_by_category": discovery_summary,
            "incomplete_categories": incomplete_categories,
            "discoveries": discoveries,
        }

        safe_write_text(OUTPUT_JSON, json.dumps(result, indent=2, ensure_ascii=False))
        write_jsonl(OUTPUT_JSONL, discoveries)
        write_report(result)

        print("")
        print("Benchmark Gap Source Discovery 140")
        print("=" * 100)
        print(f"Status: {status}")
        print(f"Files scanned:       {discovery_result['file_scan_summary']['files_scanned']}")
        print(f"Files with hits:     {discovery_result['file_scan_summary']['files_with_hits']}")
        print(f"Discoveries found:   {len(discoveries)}")
        print("")
        print("Saved:")
        print(f"  {OUTPUT_JSON}")
        print(f"  {OUTPUT_JSONL}")
        print(f"  {OUTPUT_REPORT}")
        print("")
        print("Open report with:")
        print(f'notepad "{OUTPUT_REPORT}"')

    except Exception as error:
        error_message = f"{type(error).__name__}: {error}"
        details = traceback.format_exc()
        write_error_report(error_message, details)

        print("")
        print("Benchmark Gap Source Discovery 140")
        print("=" * 100)
        print("Status: FAILED")
        print(error_message)
        print("")
        print("Diagnostic report written to:")
        print(f"  {OUTPUT_REPORT}")
        print("")
        print("Open report with:")
        print(f'notepad "{OUTPUT_REPORT}"')


if __name__ == "__main__":
    main()
