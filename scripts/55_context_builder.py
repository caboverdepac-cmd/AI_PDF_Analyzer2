import sqlite3
import json
import math
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite"
REPORT_DIR = Path(__file__).resolve().parent.parent / "output" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_MODEL = "nomic-embed-text"
OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"

TOP_K = 8
NEIGHBOR_WINDOW = 3
MAX_CONTEXT_ITEMS = 40


def embed_text(text):
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": text,
    }

    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError("Could not connect to Ollama. Make sure Ollama is running.") from e

    if "embedding" not in result:
        raise RuntimeError(f"Ollama did not return an embedding: {result}")

    return result["embedding"]


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))

    if mag_a == 0 or mag_b == 0:
        return 0

    return dot / (mag_a * mag_b)


def get_columns(cur, table):
    cur.execute(f"PRAGMA table_info({table})")
    return [r["name"] for r in cur.fetchall()]


def get_all_embeddings(cur):
    cur.execute("""
        SELECT
            id,
            source_table,
            source_id,
            source_type,
            text_for_embedding,
            embedding_json
        FROM kb_embeddings
    """)

    rows = []

    for row in cur.fetchall():
        try:
            embedding = json.loads(row["embedding_json"])
        except Exception:
            continue

        rows.append({
            "embedding_id": row["id"],
            "source_table": row["source_table"],
            "source_id": row["source_id"],
            "source_type": row["source_type"],
            "text_for_embedding": row["text_for_embedding"],
            "embedding": embedding,
        })

    return rows


def source_row(cur, table, source_id):
    columns = get_columns(cur, table)

    if "id" not in columns:
        return None

    cur.execute(f"SELECT * FROM {table} WHERE id = ?", (source_id,))
    row = cur.fetchone()

    if not row:
        return None

    return dict(row)


def pick_text(row):
    for col in [
        "chunk_text",
        "text",
        "content",
        "rule_text",
        "description",
        "table_text",
        "raw_text",
        "extracted_text",
    ]:
        if col in row and row[col]:
            return str(row[col]).strip()

    return ""


def pick_pdf(row):
    for col in ["pdf_base", "pdf", "source_pdf", "document_name", "source_document"]:
        if col in row and row[col]:
            return str(row[col]).strip()

    return ""


def pick_page(row):
    for col in ["page_number", "page", "start_page"]:
        if col in row and row[col] is not None:
            return row[col]

    return None


def pick_section(row):
    for col in ["section_title", "section", "heading", "category", "rule_type", "chunk_type"]:
        if col in row and row[col]:
            return str(row[col]).strip()

    return ""


def get_neighbors(cur, table, source_id, window):
    current = source_row(cur, table, source_id)

    if not current:
        return []

    current_pdf = pick_pdf(current)
    current_page = pick_page(current)

    low_id = max(1, int(source_id) - window)
    high_id = int(source_id) + window

    cur.execute(
        f"""
        SELECT *
        FROM {table}
        WHERE id BETWEEN ? AND ?
        ORDER BY id
        """,
        (low_id, high_id),
    )

    candidates = [dict(r) for r in cur.fetchall()]
    neighbors = []

    for row in candidates:
        same_pdf = True
        same_page = True

        if current_pdf:
            same_pdf = pick_pdf(row) == current_pdf

        if current_page is not None:
            same_page = pick_page(row) == current_page

        if same_pdf and same_page:
            neighbors.append(row)

    return neighbors


def semantic_search(cur, question, top_k):
    query_embedding = embed_text(question)
    embeddings = get_all_embeddings(cur)

    scored = []

    for row in embeddings:
        row["score"] = cosine_similarity(query_embedding, row["embedding"])
        scored.append(row)

    scored.sort(key=lambda x: x["score"], reverse=True)

    return scored[:top_k]


def sort_context_item(item):
    pdf = item.get("pdf") or ""

    try:
        page = int(item.get("page") or 0)
    except Exception:
        page = 0

    try:
        source_id = int(item.get("source_id") or 0)
    except Exception:
        source_id = 0

    return (pdf, page, item.get("source_table") or "", source_id)


def build_context(cur, question, top_k=TOP_K, neighbor_window=NEIGHBOR_WINDOW):
    top_hits = semantic_search(cur, question, top_k)

    context_items = []
    seen = set()

    for hit in top_hits:
        neighbors = get_neighbors(
            cur,
            hit["source_table"],
            hit["source_id"],
            neighbor_window,
        )

        for neighbor in neighbors:
            source_id = neighbor.get("id")
            key = (hit["source_table"], source_id)

            if key in seen:
                continue

            seen.add(key)

            text = pick_text(neighbor)

            if not text:
                continue

            context_items.append({
                "source_table": hit["source_table"],
                "source_id": source_id,
                "source_type": hit["source_type"],
                "score": hit["score"],
                "pdf": pick_pdf(neighbor),
                "page": pick_page(neighbor),
                "section": pick_section(neighbor),
                "text": text,
            })

    context_items.sort(key=sort_context_item)

    return top_hits, context_items[:MAX_CONTEXT_ITEMS]


def write_context_report(question, top_hits, context_items):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = REPORT_DIR / f"context_builder_report_{timestamp}.txt"

    with report_path.open("w", encoding="utf-8") as f:
        f.write("Context Builder Report\n")
        f.write("=" * 100 + "\n\n")
        f.write(f"Question: {question}\n")
        f.write(f"Top K: {TOP_K}\n")
        f.write(f"Neighbor Window: {NEIGHBOR_WINDOW}\n")
        f.write(f"Context Items: {len(context_items)}\n\n")

        f.write("Top Semantic Hits\n")
        f.write("-" * 100 + "\n")

        for i, hit in enumerate(top_hits, start=1):
            f.write(
                f"{i}. score={hit['score']:.4f} | "
                f"{hit['source_table']} id={hit['source_id']} | "
                f"type={hit['source_type']}\n"
            )

        f.write("\n\nExpanded Context\n")
        f.write("=" * 100 + "\n")

        for item in context_items:
            f.write("\n")
            f.write(
                f"[{item['source_table']} id={item['source_id']} | "
                f"PDF={item['pdf']} | Page={item['page']} | Section={item['section']}]\n"
            )
            f.write(item["text"] + "\n")

    return report_path


def print_context_summary(question, top_hits, context_items, report_path):
    print()
    print("Context Builder Complete")
    print("=" * 80)
    print(f"Question: {question}")
    print(f"Top semantic hits: {len(top_hits)}")
    print(f"Expanded context items: {len(context_items)}")
    print(f"Report: {report_path}")
    print()

    print("Top Semantic Hits")
    print("-" * 80)

    for i, hit in enumerate(top_hits, start=1):
        print(
            f"{i}. score={hit['score']:.4f} | "
            f"{hit['source_table']} id={hit['source_id']} | "
            f"type={hit['source_type']}"
        )

    print()
    print("First 10 Context Items")
    print("-" * 80)

    for item in context_items[:10]:
        preview = item["text"].replace("\n", " ")[:220]
        print(
            f"{item['source_table']} id={item['source_id']} | "
            f"PDF={item['pdf']} | Page={item['page']} | Section={item['section']}"
        )
        print(f"  {preview}")
        print()


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    print()
    print("Reusable RAG Context Builder")
    print("=" * 80)

    question = input("Question: ").strip()

    if not question:
        print("No question entered.")
        return

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    top_hits, context_items = build_context(cur, question)

    con.close()

    report_path = write_context_report(question, top_hits, context_items)
    print_context_summary(question, top_hits, context_items, report_path)


if __name__ == "__main__":
    main()