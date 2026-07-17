import json
import math
import sqlite3
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"

OLLAMA_MODEL = "nomic-embed-text"


def get_ollama_embedding(text):
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": text,
    }

    result = subprocess.run(
        ["ollama", "embeddings"],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())

    response = json.loads(result.stdout)

    if "embedding" not in response:
        raise RuntimeError(f"Ollama response did not include embedding: {response}")

    return response["embedding"]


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
        embedding = json.loads(row[5])

        rows.append({
            "embedding_id": row[0],
            "source_table": row[1],
            "source_id": row[2],
            "source_type": row[3],
            "text_for_embedding": row[4],
            "embedding": embedding,
        })

    return rows


def search(query, limit=10):
    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
        AND name = 'kb_embeddings'
    """)

    if cursor.fetchone() is None:
        print("kb_embeddings table not found.")
        print("Run this first:")
        print("  python scripts\\23_build_embeddings.py")
        conn.close()
        return

    embeddings = load_embeddings(cursor)

    if not embeddings:
        print("No embeddings found.")
        print("Run this first:")
        print("  python scripts\\23_build_embeddings.py")
        conn.close()
        return

    query_embedding = get_ollama_embedding(query)

    scored_results = []

    for item in embeddings:
        score = cosine_similarity(query_embedding, item["embedding"])
        scored_results.append({
            **item,
            "score": score,
        })

    scored_results.sort(key=lambda item: item["score"], reverse=True)

    print()
    print("VECTOR SEARCH RESULTS")
    print("=" * 60)
    print(f"Query: {query}")
    print(f"Model: {OLLAMA_MODEL}")
    print(f"Embeddings searched: {len(embeddings)}")
    print()

    for rank, item in enumerate(scored_results[:limit], start=1):
        print("-" * 60)
        print(f"Rank: {rank}")
        print(f"Score: {item['score']:.4f}")
        print(f"Source table: {item['source_table']}")
        print(f"Source ID: {item['source_id']}")
        print(f"Source type: {item['source_type']}")
        print()
        print("Text:")
        print(item["text_for_embedding"][:1000])
        print()

    conn.close()


def main():
    print()
    print("Local KB Vector Search")
    print("=" * 60)
    print("Type a search query, then press Enter.")
    print("Example: What documentation supports medical decision making?")
    print()

    query = input("Search query: ").strip()

    if not query:
        print("No query entered.")
        return

    search(query, limit=10)


if __name__ == "__main__":
    main()