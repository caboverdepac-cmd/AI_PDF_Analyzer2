import sqlite3
import json
import math
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = PROJECT_ROOT / "output" / "reports"

EMBED_MODEL = "nomic-embed-text"
OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"


def embed_text(text):
    payload = {
        "model": EMBED_MODEL,
        "prompt": text,
    }

    request_data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=request_data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            response_text = response.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Could not connect to Ollama at {OLLAMA_EMBED_URL}: {e}")

    data = json.loads(response_text)
    embedding = data.get("embedding")

    if not isinstance(embedding, list):
        raise RuntimeError("Ollama did not return an embedding list.")

    return embedding


def cosine_similarity(vec_a, vec_b):
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0

    for a, b in zip(vec_a, vec_b):
        dot += a * b
        norm_a += a * a
        norm_b += b * b

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def get_all_embeddings(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT
            id,
            source_table,
            source_id,
            source_type,
            text_for_embedding,
            embedding_json
        FROM kb_embeddings
        ORDER BY id
    """)

    rows = []

    for row in cur.fetchall():
        embedding_id, source_table, source_id, source_type, text_for_embedding, embedding_json = row

        try:
            embedding = json.loads(embedding_json)
        except Exception:
            continue

        if not isinstance(embedding, list):
            continue

        rows.append({
            "embedding_id": embedding_id,
            "source_table": source_table,
            "source_id": source_id,
            "source_type": source_type,
            "text_for_embedding": text_for_embedding,
            "embedding": embedding,
        })

    return rows


def table_exists(conn, table_name):
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
    return cur.fetchone() is not None


def table_columns(conn, table_name):
    cur = conn.cursor()
    cur.execute(f"PRAGMA table_info({table_name})")
    return [row[1] for row in cur.fetchall()]


def get_source_metadata(conn, source_table, source_id):
    if not table_exists(conn, source_table):
        return {}

    columns = table_columns(conn, source_table)

    cur = conn.cursor()
    cur.execute(f"SELECT * FROM {source_table} WHERE id=?", (source_id,))
    row = cur.fetchone()

    if not row:
        return {}

    data = dict(zip(columns, row))

    return {
        "pdf_base": data.get("pdf_base", ""),
        "page_number": data.get("page_number", ""),
        "source_file": data.get("source_file", ""),
        "cpt_code": data.get("cpt_code", ""),
        "context_type": data.get("context_type", ""),
        "rule_type": data.get("rule_type", ""),
        "section_title": data.get("section_title", ""),
        "category": data.get("category", ""),
    }


def shorten_text(text, max_chars=700):
    text = " ".join(str(text).split())

    if len(text) <= max_chars:
        return text

    return text[:max_chars].rstrip() + "..."


def write_report(query, results):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"semantic_kb_search_{timestamp}.txt"

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("SEMANTIC KB SEARCH REPORT\n")
        f.write("=" * 80 + "\n")
        f.write(f"Generated: {datetime.now().isoformat(timespec='seconds')}\n")
        f.write(f"Query: {query}\n")
        f.write(f"Model: {EMBED_MODEL}\n\n")

        for i, result in enumerate(results, start=1):
            f.write(f"RESULT {i}\n")
            f.write("-" * 80 + "\n")
            f.write(f"Score: {result['score']:.4f}\n")
            f.write(f"Table: {result['source_table']}\n")
            f.write(f"Source ID: {result['source_id']}\n")
            f.write(f"Type: {result['source_type']}\n")
            f.write(f"PDF: {result['metadata'].get('pdf_base', '')}\n")
            f.write(f"Page: {result['metadata'].get('page_number', '')}\n")
            f.write(f"CPT: {result['metadata'].get('cpt_code', '')}\n")
            f.write(f"Rule type: {result['metadata'].get('rule_type', '')}\n")
            f.write(f"Category: {result['metadata'].get('category', '')}\n")
            f.write("\n")
            f.write(result["text"])
            f.write("\n\n")

    return report_path


def run_search(query, top_k=8):
    if not DB_PATH.exists():
        print(f"Database not found: {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)

    try:
        print()
        print("Embedding query...")
        query_embedding = embed_text(query)

        print("Loading KB embeddings...")
        kb_embeddings = get_all_embeddings(conn)

        if not kb_embeddings:
            print("No KB embeddings found.")
            return

        scored = []

        for item in kb_embeddings:
            score = cosine_similarity(query_embedding, item["embedding"])
            metadata = get_source_metadata(conn, item["source_table"], item["source_id"])

            scored.append({
                "score": score,
                "source_table": item["source_table"],
                "source_id": item["source_id"],
                "source_type": item["source_type"],
                "metadata": metadata,
                "text": item["text_for_embedding"],
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        results = scored[:top_k]

        print()
        print("Semantic KB Search Results")
        print("=" * 100)
        print(f"Query: {query}")
        print(f"Top results: {top_k}")
        print()

        for i, result in enumerate(results, start=1):
            metadata = result["metadata"]

            print(f"RESULT {i}")
            print("-" * 100)
            print(f"Score:      {result['score']:.4f}")
            print(f"Table:      {result['source_table']}")
            print(f"Source ID:  {result['source_id']}")
            print(f"Type:       {result['source_type']}")
            print(f"PDF:        {metadata.get('pdf_base', '')}")
            print(f"Page:       {metadata.get('page_number', '')}")

            if metadata.get("cpt_code"):
                print(f"CPT:        {metadata.get('cpt_code')}")

            if metadata.get("rule_type"):
                print(f"Rule type:  {metadata.get('rule_type')}")

            if metadata.get("category"):
                print(f"Category:   {metadata.get('category')}")

            print()
            print(shorten_text(result["text"]))
            print()

        report_path = write_report(query, results)

        print("=" * 100)
        print(f"Saved report: {report_path}")

    finally:
        conn.close()


def main():
    print()
    print("Semantic KB Search")
    print("=" * 80)
    print("Type a coding/documentation question and press Enter.")
    print("Example: What supports moderate medical decision making?")
    print()

    query = input("Search query: ").strip()

    if not query:
        print("No query entered.")
        return

    run_search(query)


if __name__ == "__main__":
    main()