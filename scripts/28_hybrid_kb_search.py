import json
import math
import re
import sqlite3
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORTS_DIR = PROJECT_ROOT / "output" / "reports"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_MODEL = "nomic-embed-text"
OLLAMA_EMBEDDING_URL = "http://localhost:11434/api/embeddings"


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def clean_text(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def get_query_terms(query):
    terms = re.findall(r"[A-Za-z0-9\-\/]+", query.lower())
    stopwords = {
        "the", "a", "an", "and", "or", "of", "for", "to", "in", "on", "is",
        "are", "what", "when", "how", "does", "do", "with", "by", "from"
    }
    return [term for term in terms if term not in stopwords and len(term) > 1]


def get_query_codes(query):
    return re.findall(r"\b\d{5}\b|\b[A-TV-Z][0-9][0-9AB](?:\.[A-Z0-9]{1,4})?\b", query, re.IGNORECASE)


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


def keyword_score(query_terms, query_codes, text):
    text_lower = text.lower()
    score = 0.0

    for term in query_terms:
        if term in text_lower:
            score += 0.03

    for code in query_codes:
        if code.lower() in text_lower:
            score += 0.20

    return min(score, 0.40)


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


def build_search_blob(item, metadata):
    pieces = [
        item.get("text_for_embedding", ""),
        metadata.get("rule_text", ""),
        metadata.get("context", ""),
        metadata.get("chunk_text", ""),
        metadata.get("cpt_codes", ""),
        metadata.get("cpt_ranges", ""),
        metadata.get("cpt_range_hint", ""),
        metadata.get("category", ""),
        metadata.get("category_key", ""),
        metadata.get("rule_type", ""),
        metadata.get("chunk_type", ""),
        metadata.get("reference_type", ""),
    ]

    return clean_text(" ".join(str(piece) for piece in pieces if piece is not None))


def shorten(text, length=800):
    text = clean_text(text)
    if len(text) <= length:
        return text
    return text[:length] + "..."


def hybrid_search(question, limit=15):
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    embeddings = load_embeddings(cursor)

    if not embeddings:
        conn.close()
        return []

    query_embedding = get_ollama_embedding(question)
    query_terms = get_query_terms(question)
    query_codes = get_query_codes(question)

    scored = []

    for item in embeddings:
        metadata = fetch_source_metadata(cursor, item["source_table"], item["source_id"])
        blob = build_search_blob(item, metadata)

        vector_score = cosine_similarity(query_embedding, item["embedding"])
        keyword_boost = keyword_score(query_terms, query_codes, blob)
        hybrid_score = vector_score + keyword_boost

        scored.append({
            **item,
            "metadata": metadata,
            "vector_score": vector_score,
            "keyword_boost": keyword_boost,
            "hybrid_score": hybrid_score,
        })

    conn.close()

    scored.sort(key=lambda row: row["hybrid_score"], reverse=True)
    return scored[:limit]


def format_results(question, results):
    lines = []

    lines.append("HYBRID CODING KB SEARCH")
    lines.append("=" * 70)
    lines.append(f"Question: {question}")
    lines.append(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    lines.append(f"Embedding model: {OLLAMA_MODEL}")
    lines.append("Scoring: vector similarity + keyword/code boost")
    lines.append("")

    if not results:
        lines.append("No results found.")
        return "\n".join(lines)

    for rank, item in enumerate(results, start=1):
        metadata = item["metadata"]

        lines.append("-" * 70)
        lines.append(f"Rank: {rank}")
        lines.append(f"Hybrid score: {item['hybrid_score']:.4f}")
        lines.append(f"Vector score: {item['vector_score']:.4f}")
        lines.append(f"Keyword/code boost: {item['keyword_boost']:.4f}")
        lines.append(f"Source type: {item['source_type']}")
        lines.append(f"Source table: {item['source_table']}")
        lines.append(f"Source ID: {item['source_id']}")

        page_number = metadata.get("page_number", "")
        source_file = metadata.get("source_file", "")
        rule_type = metadata.get("rule_type", "")
        chunk_type = metadata.get("chunk_type", "")
        category = metadata.get("category", "")
        category_key = metadata.get("category_key", "")
        reference_type = metadata.get("reference_type", "")

        if page_number != "":
            lines.append(f"Page: {page_number}")

        if rule_type:
            lines.append(f"Rule type: {rule_type}")

        if chunk_type:
            lines.append(f"Chunk type: {chunk_type}")

        if category:
            lines.append(f"Category: {category}")

        if category_key:
            lines.append(f"Category key: {category_key}")

        if reference_type:
            lines.append(f"Reference type: {reference_type}")

        if source_file:
            lines.append(f"Source file: {source_file}")

        lines.append("")
        lines.append("Evidence:")
        lines.append(shorten(item["text_for_embedding"]))
        lines.append("")

    return "\n".join(lines)


def save_report(text):
    path = REPORTS_DIR / f"hybrid_kb_search_{timestamp()}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def main():
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    print()
    print("Hybrid Local Coding KB Search")
    print("=" * 70)
    print("This combines semantic vector search with exact keyword/code boosts.")
    print()

    question = input("Question: ").strip()

    if not question:
        print("No question entered.")
        return

    results = hybrid_search(question, limit=15)
    report_text = format_results(question, results)
    report_path = save_report(report_text)

    print()
    print(report_text)
    print()
    print(f"Saved report: {report_path}")


if __name__ == "__main__":
    main()