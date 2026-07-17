#!/usr/bin/env python
"""
82_evidence_quality_scorer.py

Scores CPT guideline evidence quality from the SQLite knowledge base.

Purpose:
- Identify strong vs weak evidence for each CPT code.
- Penalize noisy CPT-list chunks.
- Reward exact descriptors and clinically relevant wording.
- Prepare evidence strength scores for future dashboard integration.

Usage:
    python scripts\82_evidence_quality_scorer.py

Optional:
    python scripts\82_evidence_quality_scorer.py 99214 31231 96127
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
OUTPUT_DIR = PROJECT_ROOT / "output" / "evidence_quality"


DEFAULT_CODES = ["99214", "31231", "96127"]


CPT_EXPECTED_TERMS = {
    "99214": [
        "office or other outpatient visit",
        "established patient",
        "moderate level of medical decision making",
        "moderate medical decision making",
        "30 minutes",
    ],
    "31231": [
        "nasal/sinus endoscope",
        "diagnostic evaluation",
        "inspect the interior of the nasal cavity",
        "middle and superior meatus",
        "turbinates",
        "spheno-ethmoid recess",
        "nasal endoscopy",
        "sinus endoscopy",
    ],
    "96127": [
        "brief emotional",
        "behavioral assessment",
        "standardized instrument",
        "scoring",
        "depression",
        "anxiety",
        "screening",
        "questionnaire",
        "phq",
        "gad",
    ],
}


CPT_BAD_TERMS = {
    "96127": [
        "99483",
        "cognitive",
        "neuro-cognitive",
        "caregiver",
        "dementia",
        "adult day programs",
    ],
    "31231": [
        "31553",
        "31554",
        "31560",
        "31561",
        "31570",
        "laryngoscopy",
        "vocal cord",
        "arytenoidectomy",
    ],
    "99214": [
        "99415",
        "99416",
        "99417",
        "99358",
        "99359",
        "prolonged clinical staff",
    ],
}


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def connect_db(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    return con


def table_exists(con: sqlite3.Connection, table: str) -> bool:
    cur = con.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,))
    return cur.fetchone() is not None


def get_table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    cur = con.cursor()
    cur.execute(f"PRAGMA table_info({table})")
    return [row["name"] for row in cur.fetchall()]


def resolve_guideline_columns(con: sqlite3.Connection) -> tuple[str, str | None, str | None, str | None]:
    if not table_exists(con, "guideline_chunks"):
        raise RuntimeError("Table not found: guideline_chunks")

    cols = get_table_columns(con, "guideline_chunks")

    text_col = next((c for c in ["chunk_text", "text", "content", "clean_text"] if c in cols), None)
    pdf_col = next((c for c in ["pdf_base", "source_pdf", "document_name"] if c in cols), None)
    page_col = next((c for c in ["page_number", "page"] if c in cols), None)
    id_col = next((c for c in ["id", "chunk_id"] if c in cols), None)

    if not text_col:
        raise RuntimeError("No usable text column found in guideline_chunks")

    return text_col, pdf_col, page_col, id_col


def fetch_candidate_chunks(con: sqlite3.Connection, code: str, limit: int = 50) -> list[sqlite3.Row]:
    text_col, pdf_col, page_col, id_col = resolve_guideline_columns(con)

    select_cols = [text_col]

    if pdf_col:
        select_cols.append(pdf_col)

    if page_col:
        select_cols.append(page_col)

    if id_col:
        select_cols.append(id_col)

    sql = f"""
        SELECT {", ".join(select_cols)}
        FROM guideline_chunks
        WHERE {text_col} LIKE ?
        LIMIT ?
    """

    cur = con.cursor()
    return cur.execute(sql, (f"%{code}%", limit)).fetchall()


def count_cpt_codes(text: str) -> int:
    return len(set(re.findall(r"\b[0-9]{5}\b", text)))


def exact_code_score(code: str, text: str) -> int:
    if re.search(rf"\b{re.escape(code)}\b", text):
        return 35
    return 0


def descriptor_score(code: str, text: str) -> int:
    terms = CPT_EXPECTED_TERMS.get(code, [])
    lower = text.lower()

    score = 0

    for term in terms:
        if term.lower() in lower:
            score += 12

    return min(score, 45)


def bad_term_penalty(code: str, text: str) -> int:
    bad_terms = CPT_BAD_TERMS.get(code, [])
    lower = text.lower()

    penalty = 0

    for term in bad_terms:
        if term.lower() in lower:
            penalty += 12

    return min(penalty, 45)


def cpt_density_penalty(text: str) -> int:
    count = count_cpt_codes(text)

    if count <= 4:
        return 0

    if count <= 8:
        return 10

    if count <= 15:
        return 25

    return 40


def source_bonus(code: str, source: str) -> int:
    lower = source.lower()

    if code.startswith("992") and "em" in lower:
        return 8

    if code == "31231" and "endoscop" in lower:
        return 12

    if code == "96127" and ("em" in lower or "cpt" in lower):
        return 4

    return 0


def clean_evidence_text(text: str, max_chars: int = 700) -> str:
    clean = normalize_space(text)
    if len(clean) <= max_chars:
        return clean
    return clean[:max_chars].rstrip() + "..."


def score_chunk(code: str, text: str, source: str = "") -> dict[str, object]:
    clean = normalize_space(text)

    score = 0
    reasons = []

    exact = exact_code_score(code, clean)
    if exact:
        score += exact
        reasons.append(f"exact CPT match +{exact}")

    descriptor = descriptor_score(code, clean)
    if descriptor:
        score += descriptor
        reasons.append(f"descriptor match +{descriptor}")

    src_bonus = source_bonus(code, source)
    if src_bonus:
        score += src_bonus
        reasons.append(f"source relevance +{src_bonus}")

    density_pen = cpt_density_penalty(clean)
    if density_pen:
        score -= density_pen
        reasons.append(f"CPT density penalty -{density_pen}")

    bad_pen = bad_term_penalty(code, clean)
    if bad_pen:
        score -= bad_pen
        reasons.append(f"unrelated term penalty -{bad_pen}")

    score = max(0, min(100, score))

    if score >= 80:
        grade = "Strong"
    elif score >= 60:
        grade = "Good"
    elif score >= 40:
        grade = "Weak"
    else:
        grade = "Poor"

    return {
        "score": score,
        "grade": grade,
        "reasons": reasons,
        "cpt_density": count_cpt_codes(clean),
    }


def score_code(con: sqlite3.Connection, code: str) -> list[dict[str, object]]:
    rows = fetch_candidate_chunks(con, code, limit=50)
    text_col, pdf_col, page_col, id_col = resolve_guideline_columns(con)

    scored = []

    for row in rows:
        text = normalize_space(row[text_col])
        source = str(row[pdf_col]) if pdf_col else "guideline_chunks"
        page = str(row[page_col]) if page_col else ""
        chunk_id = str(row[id_col]) if id_col else ""

        scoring = score_chunk(code, text, source)

        scored.append(
            {
                "code": code,
                "score": scoring["score"],
                "grade": scoring["grade"],
                "source": source,
                "page": page,
                "chunk_id": chunk_id,
                "cpt_density": scoring["cpt_density"],
                "reasons": scoring["reasons"],
                "text": clean_evidence_text(text),
            }
        )

    scored.sort(key=lambda item: int(item["score"]), reverse=True)
    return scored


def format_code_report(code: str, scored_items: list[dict[str, object]], top_n: int = 5) -> str:
    lines = []
    lines.append(f"CPT {code}")
    lines.append("=" * 80)

    if not scored_items:
        lines.append("No candidate evidence found.")
        lines.append("")
        return "\n".join(lines)

    best = scored_items[0]

    lines.append(f"Best Evidence Score: {best['score']}%")
    lines.append(f"Best Evidence Grade: {best['grade']}")
    lines.append(f"Best Source: {best['source']} page {best['page']}")
    lines.append("")

    for idx, item in enumerate(scored_items[:top_n], start=1):
        lines.append(f"Candidate #{idx}")
        lines.append("-" * 80)
        lines.append(f"Score: {item['score']}%")
        lines.append(f"Grade: {item['grade']}")
        lines.append(f"Source: {item['source']} page {item['page']}")
        if item.get("chunk_id"):
            lines.append(f"Chunk ID: {item['chunk_id']}")
        lines.append(f"CPT Density: {item['cpt_density']}")
        lines.append("Reasons:")
        reasons = item.get("reasons") or []
        if reasons:
            for reason in reasons:
                lines.append(f"- {reason}")
        else:
            lines.append("- No scoring reasons identified")
        lines.append("")
        lines.append("Evidence:")
        lines.append(item["text"])
        lines.append("")

    return "\n".join(lines)


def save_report(report: str, codes: list[str]) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    code_part = "_".join(codes)
    out_path = OUTPUT_DIR / f"evidence_quality_{code_part}_{timestamp}.txt"

    out_path.write_text(report, encoding="utf-8")
    return out_path


def main() -> None:
    codes = sys.argv[1:] if len(sys.argv) > 1 else DEFAULT_CODES
    codes = [code.strip() for code in codes if code.strip()]

    con = connect_db(DEFAULT_DB)

    all_lines = []
    all_lines.append("EVIDENCE QUALITY SCORER")
    all_lines.append("=" * 80)
    all_lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    all_lines.append(f"Database: {DEFAULT_DB}")
    all_lines.append(f"Codes: {', '.join(codes)}")
    all_lines.append("")

    for code in codes:
        scored = score_code(con, code)
        all_lines.append(format_code_report(code, scored, top_n=5))
        all_lines.append("")

    con.close()

    report = "\n".join(all_lines)
    out_path = save_report(report, codes)

    print(report)
    print("=" * 80)
    print(f"Saved report: {out_path}")


if __name__ == "__main__":
    main()