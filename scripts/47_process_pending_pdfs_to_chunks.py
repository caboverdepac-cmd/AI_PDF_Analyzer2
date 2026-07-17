import os
import re
import sqlite3
from pathlib import Path
from datetime import datetime

import fitz
import pdfplumber


PROJECT_DIR = Path(__file__).resolve().parent.parent
PDF_DIR = PROJECT_DIR / "pdfs"
DB_PATH = PROJECT_DIR / "database" / "coding_knowledge_base.sqlite"

CLEAN_TEXT_DIR = PROJECT_DIR / "output" / "extracted_text" / "clean_pages"
REPORT_DIR = PROJECT_DIR / "output" / "reports"

CLEAN_TEXT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

CPT_PATTERN = re.compile(r"\b\d{5}\b")
ICD10_PATTERN = re.compile(
    r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b",
    re.IGNORECASE,
)

SECTION_HINTS = [
    "Guidelines",
    "Overview",
    "Classification",
    "Definitions",
    "Instructions",
    "Medical Decision Making",
    "Time",
    "Unlisted Service",
    "Special Report",
]


def clean_text(text):
    if not text:
        return ""

    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def extract_page_text(pdf_path, page_index):
    text = ""

    try:
        with fitz.open(pdf_path) as doc:
            page = doc[page_index]
            text = page.get_text("text") or ""
    except Exception:
        text = ""

    if len(text.strip()) < 50:
        try:
            with pdfplumber.open(pdf_path) as pdf:
                page = pdf.pages[page_index]
                text = page.extract_text() or ""
        except Exception:
            pass

    return clean_text(text)


def split_into_chunks(text, max_words=140, overlap_words=25):
    words = text.split()

    if not words:
        return []

    chunks = []
    start = 0

    while start < len(words):
        end = min(start + max_words, len(words))
        chunk = " ".join(words[start:end])
        chunks.append(chunk)

        if end == len(words):
            break

        start = max(0, end - overlap_words)

    return chunks


def infer_section_title(text):
    for hint in SECTION_HINTS:
        if hint.lower() in text.lower():
            return hint

    first_line = text.strip().split("\n")[0] if text.strip() else "Unknown"
    return first_line[:80]


def infer_chunk_type(chunk):
    lower = chunk.lower()

    if "medical decision making" in lower or "mdm" in lower:
        return "medical_decision_making"

    if "time" in lower or "minutes" in lower:
        return "time_guideline"

    if "unlisted" in lower or "special report" in lower:
        return "unlisted_service"

    if "documentation" in lower or "documented" in lower or "document" in lower:
        return "documentation_guideline"

    if "cpt" in lower or CPT_PATTERN.search(chunk):
        return "cpt_reference"

    if "icd" in lower or ICD10_PATTERN.search(chunk):
        return "icd_reference"

    return "general_guideline"


def get_source_documents_columns(cur):
    cur.execute("PRAGMA table_info(source_documents)")
    return [row["name"] for row in cur.fetchall()]


def get_pending_documents(cur):
    columns = get_source_documents_columns(cur)

    pdf_base_col = "pdf_base" if "pdf_base" in columns else None
    file_col = "file_name" if "file_name" in columns else None
    file_path_col = "file_path" if "file_path" in columns else None
    status_col = "ingest_status" if "ingest_status" in columns else None

    if not pdf_base_col or not status_col:
        raise RuntimeError(
            "Could not identify required source_documents columns.\n"
            f"Found columns: {columns}"
        )

    cur.execute(f"""
        SELECT *
        FROM source_documents
        WHERE {status_col} = 'registered_pending_processing'
        ORDER BY id
    """)

    rows = cur.fetchall()
    docs = []

    for row in rows:
        row_dict = dict(row)

        pdf_base = row_dict.get(pdf_base_col)
        file_name = row_dict.get(file_col) if file_col else None
        file_path = row_dict.get(file_path_col) if file_path_col else None

        if not file_name:
            file_name = f"{pdf_base}.pdf"

        docs.append({
            "id": row_dict["id"],
            "pdf_base": pdf_base,
            "file_name": file_name,
            "file_path": file_path,
            "status_col": status_col
        })

    return docs


def delete_existing_rows_for_document(cur, document_id):
    tables = [
        "guideline_chunks",
        "cpt_mentions",
        "time_rules",
        "mdm_rules",
        "documentation_rules",
        "cpt_ranges",
        "icd_rules",
        "em_categories",
        "table_references",
    ]

    for table in tables:
        try:
            cur.execute(f"DELETE FROM {table} WHERE document_id = ?", (document_id,))
        except Exception:
            pass


def insert_guideline_chunk(
    cur,
    document_id,
    pdf_base,
    page_number,
    chunk_number,
    section_title,
    chunk_type,
    chunk_text,
    source_file
):
    cpt_codes = ", ".join(sorted(set(CPT_PATTERN.findall(chunk_text))))
    icd_codes = ", ".join(sorted(set(ICD10_PATTERN.findall(chunk_text))))

    chunk_id = f"{pdf_base}_p{page_number:04d}_c{chunk_number:03d}"

    cur.execute(
        """
        INSERT INTO guideline_chunks (
            document_id,
            pdf_base,
            page_number,
            chunk_id,
            chunk_number_on_page,
            section_title,
            chunk_type,
            word_count,
            cpt_codes,
            icd_codes,
            chunk_text,
            source_file,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_id,
            pdf_base,
            page_number,
            chunk_id,
            chunk_number,
            section_title,
            chunk_type,
            len(chunk_text.split()),
            cpt_codes,
            icd_codes,
            chunk_text,
            str(source_file),
            datetime.now().isoformat(timespec="seconds"),
        )
    )


def update_document_status(cur, document_id, status_col, status):
    cur.execute(
        f"""
        UPDATE source_documents
        SET {status_col} = ?
        WHERE id = ?
        """,
        (status, document_id)
    )


def resolve_pdf_path(doc):
    pdf_base = doc["pdf_base"]
    file_name = doc["file_name"]
    file_path = doc.get("file_path")

    possible_paths = []

    if file_path:
        possible_paths.append(Path(file_path))

    if file_name:
        possible_paths.append(PDF_DIR / file_name)

    possible_paths.append(PDF_DIR / f"{pdf_base}.pdf")

    for path in possible_paths:
        if path.exists():
            return path

    return possible_paths[0]


def process_document(cur, doc):
    document_id = doc["id"]
    pdf_base = doc["pdf_base"]
    status_col = doc["status_col"]

    pdf_path = resolve_pdf_path(doc)

    if not pdf_path.exists():
        print(f"FAILED: Missing PDF for {pdf_base}: {pdf_path}")
        update_document_status(
            cur,
            document_id,
            status_col,
            "processing_failed_missing_pdf"
        )
        return 0

    print("\n" + "=" * 100)
    print(f"Processing document ID: {document_id}")
    print(f"PDF base: {pdf_base}")
    print(f"PDF path: {pdf_path}")
    print("=" * 100)

    delete_existing_rows_for_document(cur, document_id)

    try:
        with fitz.open(pdf_path) as pdf:
            page_count = len(pdf)
    except Exception as e:
        print(f"FAILED: Could not open PDF: {e}")
        update_document_status(
            cur,
            document_id,
            status_col,
            "processing_failed_pdf_open"
        )
        return 0

    total_chunks = 0

    for page_index in range(page_count):
        page_number = page_index + 1

        text = extract_page_text(pdf_path, page_index)

        if not text:
            print(f"Page {page_number}: no extractable text")
            continue

        clean_file = CLEAN_TEXT_DIR / f"{pdf_base}_page_{page_number:04d}_clean.txt"
        clean_file.write_text(text, encoding="utf-8", errors="ignore")

        section_title = infer_section_title(text)
        chunks = split_into_chunks(text)

        for chunk_number, chunk_text in enumerate(chunks, start=1):
            chunk_type = infer_chunk_type(chunk_text)

            insert_guideline_chunk(
                cur=cur,
                document_id=document_id,
                pdf_base=pdf_base,
                page_number=page_number,
                chunk_number=chunk_number,
                section_title=section_title,
                chunk_type=chunk_type,
                chunk_text=chunk_text,
                source_file=clean_file
            )

            total_chunks += 1

        print(f"Page {page_number}: {len(chunks)} chunks")

    if total_chunks > 0:
        update_document_status(
            cur,
            document_id,
            status_col,
            "kb_ready_pending_embeddings"
        )
    else:
        update_document_status(
            cur,
            document_id,
            status_col,
            "processing_failed_no_chunks"
        )

    print(f"Total chunks inserted: {total_chunks}")

    return total_chunks


def main():
    print("\nPending PDF to Guideline Chunks Processor")
    print("=" * 100)

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    pending_docs = get_pending_documents(cur)

    if not pending_docs:
        print("No pending PDFs found.")
        conn.close()
        return

    print(f"Pending PDFs found: {len(pending_docs)}")

    grand_total_chunks = 0

    for doc in pending_docs:
        chunks = process_document(cur, doc)
        grand_total_chunks += chunks
        conn.commit()

    conn.close()

    print("\n" + "=" * 100)
    print("Processing complete")
    print(f"Total chunks inserted: {grand_total_chunks}")
    print("=" * 100)

    print("\nNext recommended steps:")
    print("  python scripts\\32_kb_document_dashboard.py")
    print("  python scripts\\38_embed_missing_rows.py")
    print("  python scripts\\37_embedding_coverage_report.py")
    print("  python scripts\\37_embedding_coverage_report.py")
    print("  python scripts\\41_semantic_answer.py")


if __name__ == "__main__":
    main()