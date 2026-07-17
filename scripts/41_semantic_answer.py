import sqlite3
import json
import math
import requests
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"

OLLAMA_URL = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"
ANSWER_MODEL = "llama3.1:8b"

TOP_K = 8
MAX_CONTEXT_CHARS = 12000


def get_embedding(text):
    response = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={
            "model": EMBED_MODEL,
            "prompt": text
        },
        timeout=120
    )
    response.raise_for_status()
    return response.json()["embedding"]


def cosine_similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x * x for x in a))
    mag_b = math.sqrt(sum(y * y for y in b))

    if mag_a == 0 or mag_b == 0:
        return 0.0

    return dot / (mag_a * mag_b)


def load_embeddings():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("PRAGMA table_info(kb_embeddings)")
    columns = [row["name"] for row in cur.fetchall()]

    required = ["source_table", "source_id", "embedding_json"]
    missing = [col for col in required if col not in columns]

    if missing:
        raise RuntimeError(
            f"kb_embeddings is missing required columns: {missing}\n"
            f"Found columns: {columns}"
        )

    cur.execute("""
        SELECT source_table, source_id, source_type, text_for_embedding, embedding_json
        FROM kb_embeddings
    """)

    rows = cur.fetchall()
    conn.close()

    embeddings = []

    for row in rows:
        try:
            vector = json.loads(row["embedding_json"])
        except Exception:
            continue

        embeddings.append({
            "source_table": row["source_table"],
            "source_id": row["source_id"],
            "source_type": row["source_type"],
            "text_for_embedding": row["text_for_embedding"],
            "embedding": vector
        })

    return embeddings


def get_table_columns(cur, table_name):
    cur.execute(f"PRAGMA table_info({table_name})")
    return [row["name"] for row in cur.fetchall()]


def pick_text_column(columns):
    preferred = [
        "text",
        "content",
        "chunk_text",
        "rule_text",
        "description",
        "matched_text",
        "text_for_embedding",
        "category",
        "title"
    ]

    for col in preferred:
        if col in columns:
            return col

    for col in columns:
        if col not in ["id", "source_document_id", "document_id", "page_number", "created_at"]:
            return col

    return None


def fetch_source_rows(matches):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    results = []

    for match in matches:
        table = match["source_table"]
        source_id = match["source_id"]

        columns = get_table_columns(cur, table)
        text_col = pick_text_column(columns)

        source_text = match.get("text_for_embedding") or ""

        page = "N/A"
        document_name = "Unknown document"

        if text_col:
            try:
                cur.execute(f"SELECT * FROM {table} WHERE id = ?", (source_id,))
                row = cur.fetchone()

                if row:
                    row_dict = dict(row)

                    candidate_text = str(row_dict.get(text_col, "")).strip()
                    if candidate_text:
                        source_text = candidate_text

                    page = (
                        row_dict.get("page_number")
                        or row_dict.get("page")
                        or row_dict.get("page_num")
                        or "N/A"
                    )

                    source_document_id = (
                        row_dict.get("source_document_id")
                        or row_dict.get("document_id")
                    )

                    if source_document_id:
                        try:
                            cur.execute(
                                "SELECT * FROM source_documents WHERE id = ?",
                                (source_document_id,)
                            )
                            doc = cur.fetchone()

                            if doc:
                                doc_dict = dict(doc)
                                document_name = (
                                    doc_dict.get("file_name")
                                    or doc_dict.get("filename")
                                    or doc_dict.get("document_name")
                                    or doc_dict.get("pdf_name")
                                    or document_name
                                )
                        except Exception:
                            pass

            except Exception:
                pass

        results.append({
            "similarity": match["similarity"],
            "source_table": table,
            "source_id": source_id,
            "source_type": match.get("source_type", ""),
            "text": source_text,
            "page": page,
            "document": document_name
        })

    conn.close()
    return results


def semantic_search(question):
    question_embedding = get_embedding(question)
    stored_embeddings = load_embeddings()

    scored = []

    for item in stored_embeddings:
        similarity = cosine_similarity(question_embedding, item["embedding"])

        scored.append({
            "source_table": item["source_table"],
            "source_id": item["source_id"],
            "source_type": item.get("source_type", ""),
            "text_for_embedding": item.get("text_for_embedding", ""),
            "similarity": similarity
        })

    scored.sort(key=lambda x: x["similarity"], reverse=True)

    top_matches = scored[:TOP_K]
    return fetch_source_rows(top_matches)


def build_context(source_rows):
    chunks = []
    total_chars = 0

    for i, row in enumerate(source_rows, start=1):
        chunk = (
            f"[Source {i}]\n"
            f"Document: {row['document']}\n"
            f"Table: {row['source_table']}\n"
            f"Source Type: {row['source_type']}\n"
            f"Row ID: {row['source_id']}\n"
            f"Page: {row['page']}\n"
            f"Similarity: {row['similarity']:.4f}\n"
            f"Text:\n{row['text']}\n"
        )

        if total_chars + len(chunk) > MAX_CONTEXT_CHARS:
            break

        chunks.append(chunk)
        total_chars += len(chunk)

    return "\n---\n".join(chunks)


def generate_answer(question, context):
    prompt = f"""
You are a local medical coding knowledge base assistant.

Answer the user's question using ONLY the provided source context.

Rules:
- Do not invent information.
- If the sources do not fully answer the question, say that clearly.
- Be concise but clinically useful.
- Include source references in the answer using Source numbers, such as [Source 1].
- Focus on coding, documentation, audit, compliance, CPT, ICD, and E/M guidance.

User question:
{question}

Source context:
{context}

Answer:
""".strip()

    response = requests.post(
        f"{OLLAMA_URL}/api/generate",
        json={
            "model": ANSWER_MODEL,
            "prompt": prompt,
            "stream": False
        },
        timeout=300
    )

    response.raise_for_status()
    return response.json()["response"].strip()


def print_sources(source_rows):
    print("\n")
    print("Sources")
    print("=" * 100)

    for i, row in enumerate(source_rows, start=1):
        print(f"\n[Source {i}]")
        print(f"Document:    {row['document']}")
        print(f"Table:       {row['source_table']}")
        print(f"Source Type: {row['source_type']}")
        print(f"Row ID:      {row['source_id']}")
        print(f"Page:        {row['page']}")
        print(f"Similarity:  {row['similarity']:.4f}")
        print("-" * 100)
        print(row["text"][:1200])


def main():
    print("Local Semantic Coding Assistant")
    print("=" * 100)
    print("Ask a coding, documentation, CPT, ICD, or audit question.")
    print("Type 'exit' to quit.")
    print("=" * 100)

    while True:
        question = input("\nQuestion: ").strip()

        if question.lower() in ["exit", "quit", "q"]:
            print("Goodbye.")
            break

        if not question:
            continue

        print("\nSearching local knowledge base...")
        source_rows = semantic_search(question)

        if not source_rows:
            print("No relevant KB sources found.")
            continue

        context = build_context(source_rows)

        print("Generating local answer with Ollama...")
        answer = generate_answer(question, context)

        print("\n")
        print("Answer")
        print("=" * 100)
        print(answer)

        print_sources(source_rows)


if __name__ == "__main__":
    main()