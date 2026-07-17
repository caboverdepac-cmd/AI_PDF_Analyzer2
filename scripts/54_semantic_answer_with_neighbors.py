import sqlite3
import json
import math
import urllib.request
import urllib.error
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite"
OLLAMA_MODEL = "nomic-embed-text"
OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"

TOP_K = 8
NEIGHBOR_WINDOW = 3


def embed_query(text):
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": text,
    }

    data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError(
            "Could not connect to Ollama. Make sure Ollama is running."
        ) from e

    if "embedding" not in result:
        raise RuntimeError(f"Ollama did not return an embedding. Response: {result}")

    return result["embedding"]


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))
    if mag_a == 0 or mag_b == 0:
        return 0
    return dot / (mag_a * mag_b)


def get_table_columns(cur, table):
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
            emb = json.loads(row["embedding_json"])
        except Exception:
            continue

        rows.append({
            "embedding_id": row["id"],
            "source_table": row["source_table"],
            "source_id": row["source_id"],
            "source_type": row["source_type"],
            "text_for_embedding": row["text_for_embedding"],
            "embedding": emb,
        })

    return rows


def get_source_row(cur, table, source_id):
    columns = get_table_columns(cur, table)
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
            return str(row[col])
    return ""


def pick_pdf(row):
    for col in ["pdf_base", "pdf", "source_pdf", "document_name", "source_document"]:
        if col in row and row[col]:
            return str(row[col])
    return ""


def pick_page(row):
    for col in ["page_number", "page", "start_page"]:
        if col in row and row[col] is not None:
            return row[col]
    return None


def pick_section(row):
    for col in ["section_title", "section", "heading", "category", "rule_type", "chunk_type"]:
        if col in row and row[col]:
            return str(row[col])
    return ""


def get_neighbor_rows(cur, table, source_id, window=3):
    current = get_source_row(cur, table, source_id)
    if not current:
        return []

    pdf = pick_pdf(current)
    page = pick_page(current)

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

    filtered = []
    for row in candidates:
        same_pdf = True
        same_page = True

        if pdf:
            same_pdf = pick_pdf(row) == pdf

        if page is not None:
            same_page = pick_page(row) == page

        if same_pdf and same_page:
            filtered.append(row)

    return filtered


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    print()
    print("Semantic Answer With Neighbor Context")
    print("=" * 80)

    question = input("Question: ").strip()
    if not question:
        print("No question entered.")
        return

    query_embedding = embed_query(question)

    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    embeddings = get_all_embeddings(cur)

    scored = []
    for row in embeddings:
        row["score"] = cosine_similarity(query_embedding, row["embedding"])
        scored.append(row)

    scored.sort(key=lambda x: x["score"], reverse=True)
    top_hits = scored[:TOP_K]

    print()
    print("Top Semantic Hits")
    print("-" * 80)

    expanded_context = []
    seen = set()

    for rank, hit in enumerate(top_hits, start=1):
        print(
            f"{rank}. score={hit['score']:.4f} | "
            f"{hit['source_table']} id={hit['source_id']} | type={hit['source_type']}"
        )

        neighbors = get_neighbor_rows(
            cur,
            hit["source_table"],
            hit["source_id"],
            NEIGHBOR_WINDOW,
        )

        for n in neighbors:
            key = (hit["source_table"], n.get("id"))
            if key in seen:
                continue

            seen.add(key)

            expanded_context.append({
                "source_table": hit["source_table"],
                "id": n.get("id"),
                "pdf": pick_pdf(n),
                "page": pick_page(n),
                "section": pick_section(n),
                "text": pick_text(n),
            })

    con.close()

    print()
    print("Expanded Neighbor Context")
    print("=" * 80)

    for item in expanded_context:
        print()
        print(
            f"[{item['source_table']} id={item['id']} | "
            f"PDF={item['pdf']} | Page={item['page']} | Section={item['section']}]"
        )
        print(item["text"])

    joined_context = "\n".join([x["text"] for x in expanded_context])
    lower_context = joined_context.lower()

    print()
    print("Answer Draft")
    print("=" * 80)

    if "medical decision making" in lower_context or "mdm" in lower_context:
        print("Documentation supporting medical decision making should support the documented MDM elements:")

        if "number and complexity" in lower_context or "problem" in lower_context:
            print("1. Number and complexity of problems addressed during the encounter.")

        if "amount and/or complexity of data" in lower_context or "data to be reviewed and analyzed" in lower_context:
            print("2. Amount and/or complexity of data reviewed and analyzed.")

        if "risk" in lower_context or "morbidity" in lower_context or "mortality" in lower_context:
            print("3. Risk of complications and/or morbidity or mortality of patient management.")

        print()
        print("Source-based note:")
        print("The database is storing the MDM concept across neighboring chunks, so neighbor expansion improves answer completeness.")
    else:
        print("The expanded context did not contain enough MDM language to draft a confident answer.")


if __name__ == "__main__":
    main()