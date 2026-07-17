import re
import sqlite3
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "cpt_explanations"

COMMON_CPTS = {
    "99214": "Established patient office visit, moderate MDM",
    "99213": "Established patient office visit, low MDM",
    "99215": "Established patient office visit, high MDM",
    "31231": "Diagnostic nasal endoscopy",
    "31575": "Flexible fiberoptic laryngoscopy",
    "92557": "Comprehensive audiometry",
    "92567": "Tympanometry",
    "96127": "Brief emotional/behavioral assessment",
    "69210": "Cerumen removal requiring instrumentation",
}

CPT_KEYWORDS = {
    "99214": [
        "moderate",
        "prescription",
        "chronic",
        "exacerbation",
        "progression",
        "data",
        "risk",
        "medical decision making",
    ],
    "99213": [
        "low",
        "stable chronic",
        "acute uncomplicated",
        "low risk",
        "medical decision making",
    ],
    "99215": [
        "high",
        "severe",
        "threat",
        "hospital",
        "intensive monitoring",
        "medical decision making",
    ],
    "31231": [
        "nasal endoscopy",
        "diagnostic nasal endoscopy",
        "endoscope",
        "septum",
        "turbinates",
        "polyps",
        "nasopharynx",
    ],
    "31575": [
        "flexible laryngoscopy",
        "fiberoptic laryngoscopy",
        "larynx",
        "vocal cords",
        "true vocal folds",
        "hypopharynx",
    ],
    "92557": [
        "audiogram",
        "audiometry",
        "pure tone",
        "speech recognition",
        "word recognition",
    ],
    "92567": [
        "tympanometry",
        "tympanogram",
        "middle ear pressure",
    ],
    "96127": [
        "phq",
        "phq-9",
        "gad",
        "gad-7",
        "screening",
        "score",
        "depression",
        "anxiety",
    ],
    "69210": [
        "cerumen",
        "impaction",
        "instrumentation",
        "microscope",
        "curette",
        "suction",
    ],
}


def read_note():
    if not INPUT_NOTE.exists():
        raise FileNotFoundError(f"Input note not found: {INPUT_NOTE}")

    return INPUT_NOTE.read_text(encoding="utf-8", errors="ignore")


def normalize(text):
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def extract_cpts(note_text):
    found = sorted(set(re.findall(r"\b\d{5}\b", note_text)))
    return [code for code in found if code in COMMON_CPTS]


def find_note_evidence(note_text, cpt_code):
    normalized = normalize(note_text)
    evidence = []

    for keyword in CPT_KEYWORDS.get(cpt_code, []):
        if normalize(keyword) in normalized:
            evidence.append(keyword)

    return evidence


def search_kb_for_cpt(cpt_code, limit=5):
    if not DB_PATH.exists():
        return []

    keywords = CPT_KEYWORDS.get(cpt_code, [])
    query_terms = [cpt_code] + keywords

    where_parts = []
    params = []

    for term in query_terms:
        where_parts.append("LOWER(text_for_embedding) LIKE ?")
        params.append(f"%{term.lower()}%")

    sql = f"""
        SELECT
            source_table,
            source_id,
            source_type,
            text_for_embedding
        FROM kb_embeddings
        WHERE {" OR ".join(where_parts)}
        LIMIT ?
    """

    params.append(limit)

    rows = []

    with sqlite3.connect(DB_PATH) as con:
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        cur.execute(sql, params)

        for row in cur.fetchall():
            rows.append(dict(row))

    return rows


def summarize_kb_rows(rows):
    summaries = []

    for row in rows:
        text = row.get("text_for_embedding", "")
        text = re.sub(r"\s+", " ", text).strip()

        if len(text) > 500:
            text = text[:500] + "..."

        summaries.append({
            "source_table": row.get("source_table", ""),
            "source_id": row.get("source_id", ""),
            "source_type": row.get("source_type", ""),
            "excerpt": text,
        })

    return summaries


def build_explanation(note_text, cpt_code):
    name = COMMON_CPTS.get(cpt_code, "Unknown CPT")
    note_evidence = find_note_evidence(note_text, cpt_code)
    kb_rows = search_kb_for_cpt(cpt_code)
    kb_support = summarize_kb_rows(kb_rows)

    if note_evidence:
        support_status = "SUPPORTED_OR_REVIEW_SUPPORTED"
    else:
        support_status = "REVIEW_NEEDED_NO_DIRECT_NOTE_EVIDENCE"

    return {
        "cpt": cpt_code,
        "name": name,
        "support_status": support_status,
        "note_evidence": note_evidence,
        "kb_support": kb_support,
    }


def build_report(explanations):
    lines = []

    lines.append("CPT Explanation Engine")
    lines.append("=" * 100)
    lines.append(f"Input note: {INPUT_NOTE}")
    lines.append(f"Database:   {DB_PATH}")
    lines.append(f"Run time:   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    if not explanations:
        lines.append("No supported common CPT codes were found in the note.")
        return "\n".join(lines)

    for item in explanations:
        lines.append("")
        lines.append("=" * 100)
        lines.append(f"CPT:    {item['cpt']}")
        lines.append(f"Name:   {item['name']}")
        lines.append(f"Status: {item['support_status']}")
        lines.append("")

        lines.append("Why this CPT may be supported by the note")
        lines.append("-" * 100)

        if item["note_evidence"]:
            for evidence in item["note_evidence"]:
                lines.append(f"  - Note contains: {evidence}")
        else:
            lines.append("  - No direct keyword evidence found in the note.")

        lines.append("")
        lines.append("Knowledge Base Support")
        lines.append("-" * 100)

        if item["kb_support"]:
            for index, kb in enumerate(item["kb_support"], start=1):
                lines.append(f"KB Match {index}")
                lines.append(f"  Source table: {kb['source_table']}")
                lines.append(f"  Source ID:    {kb['source_id']}")
                lines.append(f"  Source type:  {kb['source_type']}")
                lines.append("  Excerpt:")
                lines.append(f"    {kb['excerpt']}")
                lines.append("")
        else:
            lines.append("  - No matching KB support found.")

    lines.append("")
    lines.append("=" * 100)
    lines.append("CPT explanation complete.")

    return "\n".join(lines)


def main():
    print()
    print("CPT Explanation Engine")
    print("=" * 100)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    note_text = read_note()
    cpt_codes = extract_cpts(note_text)

    explanations = []

    for code in cpt_codes:
        explanations.append(build_explanation(note_text, code))

    report = build_report(explanations)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"cpt_explanation_report_{timestamp}.txt"

    output_path.write_text(report, encoding="utf-8")

    print(report)
    print()
    print(f"Saved report: {output_path}")


if __name__ == "__main__":
    main()