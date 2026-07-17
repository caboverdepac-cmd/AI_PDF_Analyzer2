import json
import math
import sqlite3
import urllib.request
import urllib.error
from collections import defaultdict
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"

OLLAMA_MODEL = "nomic-embed-text"
OLLAMA_EMBEDDING_URL = "http://localhost:11434/api/embeddings"


SOURCE_TYPE_LABELS = {
    "guideline_chunk": "Guideline Chunks",
    "time_rule": "Time Rules",
    "mdm_rule": "MDM Rules",
    "documentation_rule": "Documentation Rules",
    "cpt_range": "CPT Ranges",
    "icd_rule": "ICD Rules",
    "em_category": "E/M Categories",
    "table_reference": "Table References",
}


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


def load_embeddings(cursor):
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
    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = ?
    """, (source_table,))

    if cursor.fetchone() is None:
        return {}

    cursor.execute(f"PRAGMA table_info({source_table})")
    columns = [row[1] for row in cursor.fetchall()]

    cursor.execute(f"SELECT * FROM {source_table} WHERE id = ?", (source_id,))
    row = cursor.fetchone()

    if row is None:
        return {}

    return dict(zip(columns, row))


def shorten(text, length=700):
    text = str(text).replace("\n", " ").strip()
    if len(text) <= length:
        return text
    return text[:length] + "..."


def semantic_search(query, limit=12):
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    embeddings = load_embeddings(cursor)

    if not embeddings:
        print("No embeddings found.")
        print("Run this first:")
        print("  python scripts\\23_build_embeddings.py")
        conn.close()
        return

    query_embedding = get_ollama_embedding(query)

    scored = []

    for item in embeddings:
        score = cosine_similarity(query_embedding, item["embedding"])
        metadata = fetch_source_metadata(cursor, item["source_table"], item["source_id"])

        scored.append({
            **item,
            "score": score,
            "metadata": metadata,
        })

    scored.sort(key=lambda item: item["score"], reverse=True)

    top_results = scored[:limit]

    grouped = defaultdict(list)
    for item in top_results:
        grouped[item["source_type"]].append(item)

    print()
    print("SEMANTIC QUERY RESULTS")
    print("=" * 70)
    print(f"Question: {query}")
    print(f"Model: {OLLAMA_MODEL}")
    print(f"Embeddings searched: {len(embeddings)}")
    print()

    print("TOP MATCHES BY SOURCE TYPE")
    print("=" * 70)

    for source_type, items in grouped.items():
        label = SOURCE_TYPE_LABELS.get(source_type, source_type)

        print()
        print(label.upper())
        print("-" * 70)

        for item in items:
            metadata = item["metadata"]

            page_number = metadata.get("page_number", "")
            source_file = metadata.get("source_file", "")
            rule_type = metadata.get("rule_type", "")
            category = metadata.get("category", "")
            category_key = metadata.get("category_key", "")
            reference_type = metadata.get("reference_type", "")
            chunk_type = metadata.get("chunk_type", "")

            print(f"Score: {item['score']:.4f}")
            print(f"Source: {item['source_table']} id {item['source_id']}")

            if page_number != "":
                print(f"Page: {page_number}")

            if rule_type:
                print(f"Rule type: {rule_type}")

            if chunk_type:
                print(f"Chunk type: {chunk_type}")

            if category:
                print(f"Category: {category}")

            if category_key:
                print(f"Category key: {category_key}")

            if reference_type:
                print(f"Reference type: {reference_type}")

            if source_file:
                print(f"Source file: {source_file}")

            print()
            print(shorten(item["text_for_embedding"]))
            print()

    print("=" * 70)
    print("END OF RESULTS")

    conn.close()


def main():
    print()
    print("Local Semantic Coding KB Query")
    print("=" * 70)
    print("Ask a coding-guideline question.")
    print()

    query = input("Question: ").strip()

    if not query:
        print("No question entered.")
        return

    semantic_search(query, limit=12)


if __name__ == "__main__":
    main()