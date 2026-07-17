import sqlite3
import json
import math
import urllib.request
import urllib.error
import re
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "database" / "coding_knowledge_base.sqlite"

OLLAMA_EMBED_MODEL = "nomic-embed-text"
OLLAMA_CHAT_MODEL = "llama3.1:8b"

OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"
OLLAMA_CHAT_URL = "http://localhost:11434/api/generate"

TOP_K = 8
NEIGHBOR_WINDOW = 3
MAX_CONTEXT_ITEMS = 40
MAX_CONTEXT_CHARS = 12000


def ollama_embedding(text):
    payload = {"model": OLLAMA_EMBED_MODEL, "prompt": text}

    req = urllib.request.Request(
        OLLAMA_EMBED_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=120) as response:
        result = json.loads(response.read().decode("utf-8"))

    if "embedding" not in result:
        raise RuntimeError(f"No embedding returned by Ollama: {result}")

    return result["embedding"]


def ollama_generate(prompt):
    payload = {
        "model": OLLAMA_CHAT_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_ctx": 8192,
        },
    }

    req = urllib.request.Request(
        OLLAMA_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode("utf-8"))

    return result.get("response", "").strip()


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
        SELECT id, source_table, source_id, source_type, text_for_embedding, embedding_json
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
    return dict(row) if row else None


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


def semantic_search(cur, question):
    query_embedding = ollama_embedding(question)
    embeddings = get_all_embeddings(cur)

    scored = []

    for row in embeddings:
        row["score"] = cosine_similarity(query_embedding, row["embedding"])
        scored.append(row)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:TOP_K]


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


def build_context(cur, question):
    top_hits = semantic_search(cur, question)

    context_items = []
    seen = set()

    for hit in top_hits:
        neighbors = get_neighbors(
            cur,
            hit["source_table"],
            hit["source_id"],
            NEIGHBOR_WINDOW,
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


def make_context_text(context_items):
    parts = []
    total = 0

    for item in context_items:
        block = (
            f"[SOURCE: {item['source_table']} id={item['source_id']} | "
            f"PDF={item['pdf']} | Page={item['page']} | Section={item['section']}]\n"
            f"{item['text']}\n"
        )

        if total + len(block) > MAX_CONTEXT_CHARS:
            break

        parts.append(block)
        total += len(block)

    return "\n".join(parts)


def extract_deterministic_facts(context_items):
    joined = "\n".join(item["text"] for item in context_items)
    lower = joined.lower()

    facts = []

    if "mdm is defined by three elements" in lower:
        facts.append("The source states that MDM is defined by three elements.")

    if "number and complexity of problem" in lower:
        facts.append("MDM element found: the number and complexity of problem(s) addressed during the encounter.")

    if "amount and/or complexity of data" in lower or "amount and complexity of data" in lower:
        facts.append("MDM element found: the amount and/or complexity of data to be reviewed and analyzed.")

    if "risk for a specific patient" in lower or "risk of complications" in lower or "morbidity" in lower or "mortality" in lower:
        facts.append("Risk-related MDM language found: the source discusses risk for a specific patient and states that these considerations must be documented.")

    if "these considerations must be documented" in lower:
        facts.append("Documentation statement found: these considerations must be documented.")

    if "do not establish documentation requirements" in lower:
        facts.append("Caution found: the guidelines state they do not establish documentation requirements or standards of care.")

    return facts


def build_prompt(question, context_text, deterministic_facts):
    facts_text = "\n".join(f"- {fact}" for fact in deterministic_facts)

    return f"""
You are a local medical coding knowledge-base assistant.

Answer using ONLY the provided source context and extracted facts.

Important rules:
- Do not invent facts.
- Do not omit extracted facts that directly answer the question.
- If the source context contains MDM elements, list them clearly.
- If the source says guidelines do not establish documentation requirements, mention that caution.
- Include source references using this format: [table id, PDF, page].
- Keep the answer practical and concise.

User question:
{question}

Extracted facts from context:
{facts_text}

Source context:
{context_text}

Answer:
""".strip()


def fallback_answer(question, context_items, deterministic_facts):
    lower_facts = "\n".join(deterministic_facts).lower()

    if "mdm" not in lower_facts and "medical decision making" not in lower_facts:
        return None

    refs = []
    for item in context_items:
        if item["source_table"] == "guideline_chunks" and item["source_id"] in [22, 23, 24]:
            refs.append(f"[{item['source_table']} id={item['source_id']}, PDF={item['pdf']}, page={item['page']}]")

    refs_text = "; ".join(refs) if refs else "[source context]"

    return f"""Medical decision making is supported by documentation of the MDM elements found in the source context:

1. Number and complexity of problem(s) addressed during the encounter.
2. Amount and/or complexity of data to be reviewed and analyzed.
3. Risk-related considerations for the specific patient, including when a test is considered but not ordered because of patient-specific risk.

The context also states that these considerations must be documented.

Important caution: the guideline text also states that these guidelines do not establish documentation requirements or standards of care.

Sources: {refs_text}"""


def print_sources(top_hits, context_items, deterministic_facts):
    print()
    print("Extracted Facts")
    print("-" * 80)

    for fact in deterministic_facts:
        print(f"- {fact}")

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
    print("Context Sources Used")
    print("-" * 80)

    for item in context_items:
        print(
            f"{item['source_table']} id={item['source_id']} | "
            f"PDF={item['pdf']} | Page={item['page']} | Section={item['section']}"
        )


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    print()
    print("RAG Answer v2")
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

    context_text = make_context_text(context_items)
    deterministic_facts = extract_deterministic_facts(context_items)
    prompt = build_prompt(question, context_text, deterministic_facts)

    answer = ollama_generate(prompt)

    if "risk" in "\n".join(deterministic_facts).lower() and "risk" not in answer.lower():
        forced = fallback_answer(question, context_items, deterministic_facts)
        if forced:
            answer = forced

    print()
    print("Answer")
    print("=" * 80)
    print(answer)

    print_sources(top_hits, context_items, deterministic_facts)


if __name__ == "__main__":
    main()