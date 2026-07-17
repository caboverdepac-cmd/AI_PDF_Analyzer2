import json
import math
import sqlite3
import urllib.request
import urllib.error
from collections import defaultdict
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_MODEL = "nomic-embed-text"
OLLAMA_EMBEDDING_URL = "http://localhost:11434/api/embeddings"


SOURCE_TYPE_LABELS = {
    "guideline_chunk": "Guideline Evidence",
    "time_rule": "Time Rule Evidence",
    "mdm_rule": "MDM Rule Evidence",
    "documentation_rule": "Documentation Evidence",
    "cpt_range": "CPT Range Evidence",
    "icd_rule": "ICD Evidence",
    "em_category": "E/M Category Evidence",
    "table_reference": "Table Reference Evidence",
}


PRIORITY_ORDER = [
    "mdm_rule",
    "time_rule",
    "documentation_rule",
    "guideline_chunk",
    "em_category",
    "cpt_range",
    "table_reference",
    "icd_rule",
]


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def get_ollama_embedding(text):
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": text,
    }

    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        OLLAMA_EMBEDDING_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response_text = response.read().decode("utf-8")
            result = json.loads(response_text)
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not connect to Ollama. Make sure Ollama is running. Error: {error}")

    if "embedding" not in result:
        raise RuntimeError(f"Ollama response did not include embedding: {result}")

    return result["embedding"]


def cosine_similarity(vector_a, vector_b):
    dot_product = sum(a * b for a, b in zip(vector_a, vector_b))
    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


def shorten(text, length=900):
    text = str(text).replace("\n", " ").strip()
    if len(text) <= length:
        return text
    return text[:length] + "..."


def table_exists(cursor, table_name):
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
    """, (table_name,))
    return cursor.fetchone() is not None


def load_embeddings(cursor):
    if not table_exists(cursor, "kb_embeddings"):
        return []

    cursor.execute("""
        SELECT
            id,
            source_table,
            source_id,
            source_type,
            text_for_embedding,
            embedding_json
        FROM kb_embeddings
        WHERE embedding_model = ?
    """, (OLLAMA_MODEL,))

    rows = []

    for row in cursor.fetchall():
        rows.append({
            "embedding_id": row[0],
            "source_table": row[1],
            "source_id": row[2],
            "source_type": row[3],
            "text_for_embedding": row[4],
            "embedding": json.loads(row[5]),
        })

    return rows


def fetch_source_metadata(cursor, source_table, source_id):
    if not table_exists(cursor, source_table):
        return {}

    cursor.execute(f"PRAGMA table_info({source_table})")
    columns = [row[1] for row in cursor.fetchall()]

    cursor.execute(f"SELECT * FROM {source_table} WHERE id = ?", (source_id,))
    row = cursor.fetchone()

    if row is None:
        return {}

    return dict(zip(columns, row))


def semantic_search(cursor, question, limit=15):
    embeddings = load_embeddings(cursor)

    if not embeddings:
        return []

    question_embedding = get_ollama_embedding(question)

    results = []

    for item in embeddings:
        score = cosine_similarity(question_embedding, item["embedding"])
        metadata = fetch_source_metadata(cursor, item["source_table"], item["source_id"])

        results.append({
            **item,
            "score": score,
            "metadata": metadata,
        })

    results.sort(key=lambda item: item["score"], reverse=True)

    return results[:limit]


def sort_grouped_results(grouped):
    ordered = {}

    for source_type in PRIORITY_ORDER:
        if source_type in grouped:
            ordered[source_type] = grouped[source_type]

    for source_type in grouped:
        if source_type not in ordered:
            ordered[source_type] = grouped[source_type]

    return ordered


def build_answer(question, results):
    lines = []

    grouped = defaultdict(list)

    for item in results:
        grouped[item["source_type"]].append(item)

    grouped = sort_grouped_results(grouped)

    source_pages = sorted(set(
        str(item["metadata"].get("page_number"))
        for item in results
        if item["metadata"].get("page_number") is not None
    ))

    lines.append("CODING KNOWLEDGE BASE SEARCH RESULT")
    lines.append("=" * 70)
    lines.append(f"Question: {question}")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Embedding model: {OLLAMA_MODEL}")
    lines.append("")

    if source_pages:
        lines.append("Source pages found:")
        lines.append(", ".join(source_pages))
        lines.append("")

    lines.append("SHORT ANSWER")
    lines.append("-" * 70)

    if not results:
        lines.append("No matching knowledge-base entries were found.")
        return "\n".join(lines)

    best = results[0]
    lines.append("The most relevant evidence found in the local coding knowledge base is shown below.")
    lines.append(
        "Use this as source-backed guidance from the indexed reference material, not as a final coding decision by itself."
    )
    lines.append(f"Top match score: {best['score']:.4f}")
    lines.append("")

    lines.append("EVIDENCE GROUPS")
    lines.append("=" * 70)

    for source_type, items in grouped.items():
        label = SOURCE_TYPE_LABELS.get(source_type, source_type)

        lines.append("")
        lines.append(label.upper())
        lines.append("-" * 70)

        for item in items:
            metadata = item["metadata"]

            page_number = metadata.get("page_number", "")
            source_file = metadata.get("source_file", "")
            rule_type = metadata.get("rule_type", "")
            chunk_type = metadata.get("chunk_type", "")
            context_type = metadata.get("context_type", "")
            category = metadata.get("category", "")
            category_key = metadata.get("category_key", "")
            reference_type = metadata.get("reference_type", "")
            cpt_codes = metadata.get("cpt_codes", "")
            cpt_ranges = metadata.get("cpt_ranges", "")
            cpt_range_hint = metadata.get("cpt_range_hint", "")

            lines.append(f"Score: {item['score']:.4f}")
            lines.append(f"Source table: {item['source_table']}")
            lines.append(f"Source ID: {item['source_id']}")

            if page_number != "":
                lines.append(f"Page: {page_number}")

            if rule_type:
                lines.append(f"Rule type: {rule_type}")

            if chunk_type:
                lines.append(f"Chunk type: {chunk_type}")

            if context_type:
                lines.append(f"Context type: {context_type}")

            if category:
                lines.append(f"Category: {category}")

            if category_key:
                lines.append(f"Category key: {category_key}")

            if reference_type:
                lines.append(f"Reference type: {reference_type}")

            if cpt_codes:
                lines.append(f"CPT codes: {cpt_codes}")

            if cpt_ranges:
                lines.append(f"CPT ranges: {cpt_ranges}")

            if cpt_range_hint:
                lines.append(f"CPT range hint: {cpt_range_hint}")

            if source_file:
                lines.append(f"Source file: {source_file}")

            lines.append("")
            lines.append("Evidence text:")
            lines.append(shorten(item["text_for_embedding"]))
            lines.append("")

    lines.append("=" * 70)
    lines.append("END OF SEARCH RESULT")

    return "\n".join(lines)


def save_report(answer_text):
    report_path = REPORTS_DIR / f"coding_kb_search_{timestamp()}.txt"
    report_path.write_text(answer_text, encoding="utf-8")
    return report_path


def main():
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    print()
    print("Local Coding Knowledge Base Search")
    print("=" * 70)
    print("Ask a coding knowledge question.")
    print("Example: What are the requirements for medical decision making?")
    print()

    question = input("Question: ").strip()

    if not question:
        print("No question entered.")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    results = semantic_search(cursor, question, limit=15)

    conn.close()

    answer_text = build_answer(question, results)
    report_path = save_report(answer_text)

    print()
    print(answer_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()