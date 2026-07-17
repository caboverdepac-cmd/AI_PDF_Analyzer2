import re
import shutil
import sqlite3
from pathlib import Path
from datetime import datetime


PROJECT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = PROJECT_DIR / "database" / "coding_knowledge_base.sqlite"
BACKUP_DIR = PROJECT_DIR / "database" / "backups"

OCR_CLEAN_DIR = PROJECT_DIR / "output" / "extracted_text" / "clean_pages"
REPORT_DIR = PROJECT_DIR / "output" / "reports"

PDFS_TO_REPLACE = [
    "endoscopies",
    "ear",
    "em3",
]

WORDS_PER_CHUNK = 250
OVERLAP_WORDS = 50


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def timestamp_text():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def ensure_dirs():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)


def backup_database():
    timestamp = timestamp_text()
    backup_path = BACKUP_DIR / f"coding_knowledge_base_before_selected_ocr_replace_{timestamp}.sqlite"
    shutil.copy2(DB_PATH, backup_path)
    return backup_path


def clean_encoding_artifacts(text):
    replacements = {
        "â€™": "'",
        "â€œ": '"',
        "â€": '"',
        "â€“": "-",
        "â€”": "-",
        "Â©": "(C)",
        "Â®": "(R)",
        "Â": "",
        "™": "",
        "®": "",
        "©": "(C)",
    }

    for bad, good in replacements.items():
        text = text.replace(bad, good)

    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def extract_page_number(pdf_base, path):
    pattern = rf"{re.escape(pdf_base)}_page_(\d+)_clean\.txt$"
    match = re.search(pattern, path.name)
    if not match:
        return None
    return int(match.group(1))


def get_ocr_files(pdf_base):
    files = []

    for path in OCR_CLEAN_DIR.glob(f"{pdf_base}_page_*_clean.txt"):
        page_number = extract_page_number(pdf_base, path)
        if page_number is not None:
            files.append((page_number, path))

    files.sort(key=lambda item: item[0])
    return files


def extract_cpt_codes(text):
    codes = sorted(set(re.findall(r"\b\d{5}\b", text)))
    return ", ".join(codes)


def extract_icd_codes(text):
    codes = sorted(set(re.findall(r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b", text)))
    return ", ".join(codes)


def guess_section_title(pdf_base, text, page_number):
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    for line in lines[:8]:
        if len(line) <= 90 and not re.match(r"^\d{5}\b", line):
            return line

    return f"{pdf_base} OCR Page {page_number}"


def guess_chunk_type(text):
    lower = text.lower()

    if "medical decision making" in lower or "mdm" in lower:
        return "mdm_guideline"

    if re.search(r"\b\d{5}\b", text):
        return "cpt_guideline"

    if "time" in lower or "minutes" in lower:
        return "time_rule"

    if "documentation" in lower or "documented" in lower:
        return "documentation_rule"

    return "ocr_guideline"


def chunk_words(words, words_per_chunk=WORDS_PER_CHUNK, overlap_words=OVERLAP_WORDS):
    chunks = []

    if not words:
        return chunks

    start = 0

    while start < len(words):
        end = min(start + words_per_chunk, len(words))
        chunks.append(words[start:end])

        if end >= len(words):
            break

        start = max(0, end - overlap_words)

    return chunks


def get_or_create_document_id(cur, pdf_base):
    document_file_name = f"{pdf_base}.pdf"

    cur.execute(
        "SELECT id FROM source_documents WHERE pdf_base = ? ORDER BY id LIMIT 1",
        (pdf_base,)
    )
    row = cur.fetchone()

    if row:
        document_id = row[0]
        cur.execute(
            """
            UPDATE source_documents
            SET ingest_status = ?,
                last_seen_at = ?,
                notes = ?
            WHERE id = ?
            """,
            (
                "kb_ready_pending_embeddings",
                now_text(),
                f"Replaced garbled {pdf_base} chunks with OCR-derived readable text.",
                document_id,
            )
        )
        return document_id

    created_at = now_text()

    cur.execute(
        """
        INSERT INTO source_documents
        (
            pdf_base,
            created_at,
            file_path,
            file_name,
            file_hash,
            file_size_bytes,
            ingest_status,
            ingested_at,
            last_seen_at,
            notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            pdf_base,
            created_at,
            str(PROJECT_DIR / "pdfs" / document_file_name),
            document_file_name,
            "",
            0,
            "kb_ready_pending_embeddings",
            created_at,
            created_at,
            "Created during OCR replacement import.",
        )
    )

    return cur.lastrowid


def delete_old_rows(cur, pdf_base):
    cur.execute(
        """
        SELECT id
        FROM guideline_chunks
        WHERE pdf_base = ?
        """,
        (pdf_base,)
    )
    old_ids = [row[0] for row in cur.fetchall()]

    old_chunk_count = len(old_ids)
    old_embedding_count = 0

    if old_ids:
        placeholders = ",".join("?" for _ in old_ids)

        cur.execute(
            f"""
            SELECT COUNT(*)
            FROM kb_embeddings
            WHERE source_table = 'guideline_chunks'
              AND source_id IN ({placeholders})
            """,
            old_ids
        )
        old_embedding_count = cur.fetchone()[0]

        cur.execute(
            f"""
            DELETE FROM kb_embeddings
            WHERE source_table = 'guideline_chunks'
              AND source_id IN ({placeholders})
            """,
            old_ids
        )

        cur.execute(
            """
            DELETE FROM guideline_chunks
            WHERE pdf_base = ?
            """,
            (pdf_base,)
        )

    return old_chunk_count, old_embedding_count


def insert_ocr_chunks(cur, pdf_base, document_id, ocr_files):
    inserted_rows = []
    created_at = now_text()

    for page_number, path in ocr_files:
        raw_text = path.read_text(encoding="utf-8", errors="ignore")
        text = clean_encoding_artifacts(raw_text)

        if not text.strip():
            continue

        section_title = guess_section_title(pdf_base, text, page_number)
        words = text.split()
        page_chunks = chunk_words(words)

        for index, chunk_word_list in enumerate(page_chunks, start=1):
            chunk_text = " ".join(chunk_word_list).strip()

            if not chunk_text:
                continue

            chunk_id = f"{pdf_base}_p{page_number:04d}_c{index:03d}"

            cpt_codes = extract_cpt_codes(chunk_text)
            icd_codes = extract_icd_codes(chunk_text)
            chunk_type = guess_chunk_type(chunk_text)
            word_count = len(chunk_text.split())

            cur.execute(
                """
                INSERT INTO guideline_chunks
                (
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
                    index,
                    section_title,
                    chunk_type,
                    word_count,
                    cpt_codes,
                    icd_codes,
                    chunk_text,
                    str(path),
                    created_at,
                )
            )

            inserted_rows.append({
                "id": cur.lastrowid,
                "pdf_base": pdf_base,
                "page_number": page_number,
                "chunk_id": chunk_id,
                "word_count": word_count,
                "chunk_type": chunk_type,
                "cpt_codes": cpt_codes,
                "source_file": str(path),
            })

    return inserted_rows


def write_report(backup_path, results):
    timestamp = timestamp_text()
    report_path = REPORT_DIR / f"selected_ocr_kb_replacement_report_{timestamp}.txt"

    lines = [
        "Selected OCR KB Replacement Report",
        "=" * 100,
        f"Run time: {now_text()}",
        f"Database: {DB_PATH}",
        f"Backup created: {backup_path}",
        "",
    ]

    for result in results:
        lines.extend([
            f"PDF base: {result['pdf_base']}",
            "-" * 100,
            f"OCR clean files found: {result['ocr_file_count']}",
            f"Old guideline_chunks deleted: {result['old_chunk_count']}",
            f"Old embeddings deleted: {result['old_embedding_count']}",
            f"New OCR-derived chunks inserted: {result['inserted_count']}",
            f"Total OCR chunk words inserted: {result['total_words']}",
            "",
            "Sample inserted chunks:",
        ])

        for row in result["inserted_rows"][:10]:
            lines.append(
                f"DB id {row['id']} | page {row['page_number']} | "
                f"{row['chunk_id']} | {row['word_count']} words | "
                f"{row['chunk_type']} | CPT: {row['cpt_codes']}"
            )

        lines.append("")

    lines.extend([
        "Next commands:",
        r"python scripts\32_kb_document_dashboard.py",
        r"python scripts\38_embed_missing_rows.py",
        r"python scripts\32_kb_document_dashboard.py",
        r"python scripts\75_explanation_builder.py",
    ])

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def main():
    print()
    print("Replace selected garbled KB chunks with OCR-derived chunks")
    print("=" * 100)

    ensure_dirs()

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    if not OCR_CLEAN_DIR.exists():
        raise FileNotFoundError(f"OCR clean text folder not found: {OCR_CLEAN_DIR}")

    backup_path = backup_database()
    print(f"Database backup created: {backup_path}")

    con = sqlite3.connect(DB_PATH)

    results = []

    try:
        cur = con.cursor()

        for pdf_base in PDFS_TO_REPLACE:
            print()
            print("=" * 100)
            print(f"Processing OCR replacement for: {pdf_base}")
            print("=" * 100)

            ocr_files = get_ocr_files(pdf_base)

            if not ocr_files:
                print(f"No OCR files found for {pdf_base}. Skipping.")
                continue

            print(f"OCR clean files found: {len(ocr_files)}")
            print(f"First file: {ocr_files[0][1]}")
            print(f"Last file:  {ocr_files[-1][1]}")

            document_id = get_or_create_document_id(cur, pdf_base)
            print(f"Document id for {pdf_base}: {document_id}")

            old_chunk_count, old_embedding_count = delete_old_rows(cur, pdf_base)

            print(f"Old {pdf_base} chunks deleted: {old_chunk_count}")
            print(f"Old {pdf_base} embeddings deleted: {old_embedding_count}")

            inserted_rows = insert_ocr_chunks(cur, pdf_base, document_id, ocr_files)

            print(f"New OCR-derived {pdf_base} chunks inserted: {len(inserted_rows)}")

            results.append({
                "pdf_base": pdf_base,
                "ocr_file_count": len(ocr_files),
                "old_chunk_count": old_chunk_count,
                "old_embedding_count": old_embedding_count,
                "inserted_count": len(inserted_rows),
                "total_words": sum(row["word_count"] for row in inserted_rows),
                "inserted_rows": inserted_rows,
            })

        con.commit()

        report_path = write_report(backup_path, results)

        print()
        print("=" * 100)
        print("Replacement complete.")
        print(f"Saved report: {report_path}")

        print()
        print("Next commands:")
        print(r"  python scripts\32_kb_document_dashboard.py")
        print(r"  python scripts\38_embed_missing_rows.py")
        print(r"  python scripts\32_kb_document_dashboard.py")
        print(r"  python scripts\75_explanation_builder.py")

    except Exception:
        con.rollback()
        print()
        print("ERROR: Replacement failed. Database changes were rolled back.")
        print(f"Backup is still available here: {backup_path}")
        raise

    finally:
        con.close()


if __name__ == "__main__":
    main()