# scripts\75_explanation_builder.py
"""
CPT Explanation Builder
AI_PDF_Analyzer

Combines:
- CPT code detection
- Structured note evidence
- Improved KB guideline ranking from scripts\78_evidence_ranker.py
"""

from __future__ import annotations

import importlib.util
import re
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
DEFAULT_NOTE_PATH = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"

NOTE_EVIDENCE_EXTRACTOR_PATH = PROJECT_ROOT / "scripts" / "77_note_evidence_extractor.py"
EVIDENCE_RANKER_PATH = PROJECT_ROOT / "scripts" / "78_evidence_ranker.py"

ICD_PATTERN = re.compile(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", re.IGNORECASE)

KNOWN_CPT_CODES = {
    "31231",
    "31575",
    "69210",
    "92511",
    "96127",
    "99202",
    "99203",
    "99204",
    "99205",
    "99211",
    "99212",
    "99213",
    "99214",
    "99215",
}


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def clean_text(text: str) -> str:
    text = text or ""
    text = text.replace("\x00", " ")
    text = text.replace("\ufeff", " ")
    return normalize_space(text)


def read_text_file(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def load_module_from_path(module_name: str, module_path: Path):
    if not module_path.exists():
        return None

    spec = importlib.util.spec_from_file_location(module_name, module_path)

    if spec is None or spec.loader is None:
        return None

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_note_evidence_module():
    return load_module_from_path("note_evidence_extractor_77", NOTE_EVIDENCE_EXTRACTOR_PATH)


def load_evidence_ranker_module():
    return load_module_from_path("evidence_ranker_78", EVIDENCE_RANKER_PATH)


def connect_db() -> sqlite3.Connection:
    con = sqlite3.connect(str(DATABASE_PATH))
    con.row_factory = sqlite3.Row
    return con


def get_table_names(con: sqlite3.Connection) -> List[str]:
    cur = con.cursor()
    rows = cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    return [row["name"] for row in rows]


def get_table_columns(con: sqlite3.Connection, table_name: str) -> List[str]:
    cur = con.cursor()
    rows = cur.execute(f"PRAGMA table_info({table_name})").fetchall()
    return [row["name"] for row in rows]


def pick_column(columns: List[str], candidates: List[str]) -> Optional[str]:
    lower_map = {col.lower(): col for col in columns}

    for candidate in candidates:
        if candidate.lower() in lower_map:
            return lower_map[candidate.lower()]

    return None


def safe_get(row: sqlite3.Row, key: Optional[str], default: str = "") -> str:
    if not key:
        return default

    try:
        value = row[key]
    except Exception:
        return default

    if value is None:
        return default

    return str(value)


def extract_cpt_codes(note_text: str) -> List[str]:
    candidates = re.findall(r"\b\d{5}\b", note_text or "")
    lines = (note_text or "").splitlines()

    accepted = []
    seen = set()

    for code in candidates:
        if code in seen:
            continue

        keep = False

        if code in KNOWN_CPT_CODES:
            keep = True
        else:
            for line in lines:
                if code not in line:
                    continue

                lower = line.lower()
                if any(term in lower for term in ["cpt", "procedure code", "billing code", "charge", "billed"]):
                    keep = True
                    break

        if keep:
            seen.add(code)
            accepted.append(code)

    return accepted


def extract_icd_codes(note_text: str) -> List[str]:
    seen = set()
    codes = []

    for code in ICD_PATTERN.findall(note_text or ""):
        code = code.upper()
        if code not in seen:
            seen.add(code)
            codes.append(code)

    return codes


def build_fallback_terms_for_cpt(cpt_code: str) -> List[str]:
    fallback = {
        "31231": [
            "31231",
            "nasal endoscopy, diagnostic",
            "nasal/sinus endoscope",
            "middle and superior meatus",
            "spheno-ethmoid recess",
        ],
        "31575": [
            "31575",
            "laryngoscopy, flexible",
            "flexible laryngoscopy",
        ],
        "69210": [
            "69210",
            "impacted cerumen",
            "cerumen removal",
        ],
        "96127": [
            "96127",
            "brief emotional/behavioral assessment",
        ],
        "99202": [
            "99202",
            "office or other outpatient visit",
            "straightforward medical decision making",
        ],
        "99203": [
            "99203",
            "office or other outpatient visit",
            "low level of medical decision making",
        ],
        "99204": [
            "99204",
            "office or other outpatient visit",
            "moderate level of medical decision making",
        ],
        "99205": [
            "99205",
            "office or other outpatient visit",
            "high level of medical decision making",
        ],
        "99212": [
            "99212",
            "office or other outpatient visit",
            "straightforward medical decision making",
        ],
        "99213": [
            "99213",
            "office or other outpatient visit",
            "low level of medical decision making",
        ],
        "99214": [
            "99214",
            "office or other outpatient visit",
            "moderate level of medical decision making",
            "30 minutes must be met or exceeded",
        ],
        "99215": [
            "99215",
            "office or other outpatient visit",
            "high level of medical decision making",
        ],
    }

    return fallback.get(cpt_code, [cpt_code])


def dedupe_kb_candidates(candidates: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen = set()
    output = []

    for item in candidates:
        text = clean_text(item.get("text", ""))
        if not text:
            continue

        key = (
            item.get("pdf_base", "").lower(),
            item.get("page_number", ""),
            text[:250].lower(),
        )

        if key in seen:
            continue

        seen.add(key)
        output.append(item)

    return output


def fallback_classify_evidence_type(cpt_code: str, text: str) -> str:
    lower = clean_text(text).lower()

    if cpt_code.startswith("992") and "office or other outpatient visit" in lower:
        return "Primary E/M descriptor/support"

    if cpt_code == "31231" and (
        "nasal endoscopy, diagnostic" in lower
        or "nasal/sinus endoscope" in lower
    ):
        return "Primary CPT descriptor/support"

    if cpt_code in lower:
        return "General CPT support"

    if "medical decision making" in lower:
        return "E/M MDM support"

    if "modifier 25" in lower:
        return "Modifier support"

    return "General guideline support"


def fallback_score_evidence(cpt_code: str, text: str) -> int:
    lower = clean_text(text).lower()
    score = 0

    if cpt_code in lower:
        score += 80

    if cpt_code.startswith("992") and "office or other outpatient visit" in lower:
        score += 80

    if cpt_code == "99214" and "moderate level of medical decision making" in lower:
        score += 80

    if cpt_code == "31231" and "nasal/sinus endoscope" in lower:
        score += 80

    if cpt_code == "31231" and "middle and superior meatus" in lower:
        score += 50

    if cpt_code == "31231" and "spheno-ethmoid recess" in lower:
        score += 50

    if "do not report" in lower and cpt_code in lower:
        score -= 40

    if "6lqx" in lower or "vroh" in lower:
        score -= 300

    return score


def fallback_rank_kb_candidates(cpt_code: str, candidates: List[Dict[str, str]], limit: int = 5) -> List[Dict[str, str]]:
    ranked = []

    for candidate in candidates:
        item = dict(candidate)
        text = item.get("text", "")

        item["evidence_type"] = fallback_classify_evidence_type(cpt_code, text)
        item["score"] = str(fallback_score_evidence(cpt_code, text))

        ranked.append(item)

    ranked.sort(key=lambda item: int(item.get("score", "0")), reverse=True)
    return ranked[:limit]


def rank_kb_candidates(cpt_code: str, candidates: List[Dict[str, str]], limit: int = 5) -> List[Dict[str, str]]:
    ranker = load_evidence_ranker_module()

    if ranker and hasattr(ranker, "rank_kb_candidates"):
        return ranker.rank_kb_candidates(cpt_code, candidates, limit=limit)

    return fallback_rank_kb_candidates(cpt_code, candidates, limit=limit)


def get_raw_kb_candidates_for_cpt(con: sqlite3.Connection, cpt_code: str) -> List[Dict[str, str]]:
    tables = get_table_names(con)
    candidates: List[Dict[str, str]] = []

    preferred_tables = [
        "guideline_chunks",
        "cpt_mentions",
        "cpt_ranges",
        "mdm_rules",
        "time_rules",
        "documentation_rules",
        "em_categories",
    ]

    searchable_tables = [table for table in preferred_tables if table in tables]

    for table in searchable_tables:
        columns = get_table_columns(con, table)

        text_col = pick_column(
            columns,
            [
                "chunk_text",
                "text",
                "rule_text",
                "description",
                "descriptor",
                "content",
                "clean_text",
                "text_for_embedding",
            ],
        )

        pdf_col = pick_column(columns, ["pdf_base", "source_pdf", "source_document", "document_name", "file_name"])
        page_col = pick_column(columns, ["page_number", "page", "source_page"])
        id_col = pick_column(columns, ["id", "chunk_id"])

        if not text_col:
            continue

        cur = con.cursor()

        for term in build_fallback_terms_for_cpt(cpt_code):
            try:
                rows = cur.execute(
                    f"""
                    SELECT *
                    FROM {table}
                    WHERE {text_col} LIKE ?
                    LIMIT 75
                    """,
                    (f"%{term}%",),
                ).fetchall()
            except Exception:
                rows = []

            for row in rows:
                text = clean_text(safe_get(row, text_col))
                if not text:
                    continue

                candidates.append(
                    {
                        "table": table,
                        "row_id": clean_text(safe_get(row, id_col)),
                        "pdf_base": clean_text(safe_get(row, pdf_col)),
                        "page_number": clean_text(safe_get(row, page_col)),
                        "text": text,
                        "score": "0",
                        "evidence_type": "Unranked",
                    }
                )

    return dedupe_kb_candidates(candidates)


def get_kb_candidates_for_cpt(con: sqlite3.Connection, cpt_code: str, limit: int = 5) -> List[Dict[str, str]]:
    raw_candidates = get_raw_kb_candidates_for_cpt(con, cpt_code)
    return rank_kb_candidates(cpt_code, raw_candidates, limit=limit)


def format_source(pdf_base: str, page_number: str) -> str:
    pdf_base = clean_text(pdf_base)
    page_number = clean_text(page_number)

    if pdf_base and not pdf_base.lower().endswith(".pdf"):
        pdf_base = f"{pdf_base}.pdf"

    if pdf_base and page_number:
        return f"{pdf_base} | Page {page_number}"

    if pdf_base:
        return pdf_base

    if page_number:
        return f"Page {page_number}"

    return "Knowledge base"


def format_kb_support(candidates: List[Dict[str, str]]) -> str:
    lines = []
    lines.append("Knowledge Base Support")
    lines.append("-" * 80)

    if not candidates:
        lines.append("")
        lines.append("No direct KB support found for this CPT code.")
        return "\n".join(lines)

    for index, item in enumerate(candidates, start=1):
        score = item.get("score", "0")
        evidence_type = item.get("evidence_type", "General guideline support")
        source = format_source(item.get("pdf_base", ""), item.get("page_number", ""))
        text = clean_text(item.get("text", ""))

        lines.append("")
        lines.append(f"KB Match {index} | Score: {score}")
        lines.append("")
        lines.append("Evidence type:")
        lines.append(evidence_type)
        lines.append("")
        lines.append("Source:")
        lines.append(source)
        lines.append("")
        lines.append("Supporting Guideline:")
        lines.append(text)

    return "\n".join(lines)


def format_structured_note_evidence(note_text: str) -> str:
    module = load_note_evidence_module()

    if module and hasattr(module, "format_structured_note_evidence"):
        return module.format_structured_note_evidence(note_text)

    lines = []
    lines.append("Supporting Note Evidence")
    lines.append("-" * 80)
    lines.append("")
    lines.append("Structured note evidence extractor not found.")
    lines.append(f"Expected file: {NOTE_EVIDENCE_EXTRACTOR_PATH}")
    return "\n".join(lines)


def build_coder_summary(cpt_codes: List[str], icd_codes: List[str]) -> str:
    lines = []
    lines.append("Coder-Friendly Audit Summary")
    lines.append("=" * 80)

    lines.append("")
    lines.append("CPT Codes Found:")
    if cpt_codes:
        for code in cpt_codes:
            lines.append(f"- {code}")
    else:
        lines.append("- No CPT codes detected in note.")

    lines.append("")
    lines.append("ICD Codes Found:")
    if icd_codes:
        for code in icd_codes:
            lines.append(f"- {code}")
    else:
        lines.append("- No ICD codes detected in note.")

    return "\n".join(lines)


def build_explanation(note_path: Path) -> str:
    note_text = read_text_file(note_path)
    cpt_codes = extract_cpt_codes(note_text)
    icd_codes = extract_icd_codes(note_text)

    output = []

    output.append("CPT Explanation Builder")
    output.append("=" * 80)
    output.append(f"Input note: {note_path}")
    output.append(f"Database:   {DATABASE_PATH}")
    output.append("")

    output.append(build_coder_summary(cpt_codes, icd_codes))
    output.append("")
    output.append(format_structured_note_evidence(note_text))

    con = connect_db()

    try:
        for cpt_code in cpt_codes:
            output.append("")
            output.append("=" * 80)
            output.append(f"CPT {cpt_code}")
            output.append("=" * 80)

            candidates = get_kb_candidates_for_cpt(con, cpt_code, limit=5)
            output.append(format_kb_support(candidates))

    finally:
        con.close()

    return "\n".join(output)


def resolve_note_path_from_args() -> Path:
    if len(sys.argv) >= 2:
        note_path = Path(sys.argv[1])
        if not note_path.is_absolute():
            note_path = PROJECT_ROOT / note_path
        return note_path

    return DEFAULT_NOTE_PATH


def main() -> None:
    print("CPT Explanation Builder")
    print("=" * 80)

    note_path = resolve_note_path_from_args()

    if not note_path.exists():
        print(f"Input note not found: {note_path}")
        return

    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    print(build_explanation(note_path))


if __name__ == "__main__":
    main()