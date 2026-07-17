#!/usr/bin/env python3
"""
103_import_cpt_2026_dataset.py

Imports the AMA CPT 2026 Standard Update ZIP into the local SQLite knowledge base.

Input:
  input\\reference_data\\cpt.zip

Creates / replaces:
  cpt_master
  cpt_clinician_descriptors
  cpt_modifiers
  cpt_import_log
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATABASE_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
DEFAULT_ZIP_PATH = PROJECT_ROOT / "input" / "reference_data" / "cpt.zip"

TARGET_FILES = {
    "consolidated": "ConsolidatedCodeList.txt",
    "clinician": "ClinicianDescriptor.txt",
    "modifiers": "Modifiers.txt",
}


def now_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def normalize_header(value: str) -> str:
    value = value.strip().lower().replace("\ufeff", "")
    value = value.replace("®", "").replace("/", "_").replace("-", "_").replace(" ", "_")
    value = value.replace("__", "_")
    return value.strip("_")


def clean_cell(value: Optional[str]) -> str:
    if value is None:
        return ""
    return str(value).replace("\x00", "").strip()


def find_zip_path() -> Path:
    if len(sys.argv) >= 2:
        p = Path(sys.argv[1])
        if p.exists():
            return p
        p2 = PROJECT_ROOT / sys.argv[1]
        if p2.exists():
            return p2
        raise FileNotFoundError(f"CPT ZIP not found: {sys.argv[1]}")

    if DEFAULT_ZIP_PATH.exists():
        return DEFAULT_ZIP_PATH

    raise FileNotFoundError(f"CPT ZIP not found: {DEFAULT_ZIP_PATH}")


def locate_file(zf: zipfile.ZipFile, target_filename: str) -> Optional[str]:
    matches = [name for name in zf.namelist() if name.lower().endswith(target_filename.lower())]

    if not matches:
        return None

    preferred = [
        name for name in matches
        if "current format" in name.lower() and "primary data files" in name.lower()
    ]

    return sorted(preferred or matches, key=len)[0]


def decode_zip_text(zf: zipfile.ZipFile, member_name: str) -> str:
    raw = zf.read(member_name)

    for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass

    return raw.decode("utf-8", errors="replace")


def parse_tab_file(text: str) -> Tuple[List[str], List[Dict[str, str]]]:
    lines = text.splitlines()
    header_index = None

    for i, line in enumerate(lines):
        if "\t" not in line:
            continue

        lower = line.lower()

        if (
            "cpt code" in lower
            or "modifier" in lower
            or "concept id" in lower
            or "conceptid" in lower
            or "descriptor" in lower
        ):
            header_index = i
            break

    if header_index is None:
        raise ValueError("Could not locate tab-delimited header row.")

    data_text = "\n".join(lines[header_index:])
    reader = csv.DictReader(io.StringIO(data_text), delimiter="\t")

    if not reader.fieldnames:
        raise ValueError("No field names detected.")

    original_headers = [clean_cell(h) for h in reader.fieldnames]
    normalized_headers = [normalize_header(h) for h in original_headers]

    rows: List[Dict[str, str]] = []

    for raw_row in reader:
        row: Dict[str, str] = {}

        for original, normalized in zip(original_headers, normalized_headers):
            row[normalized] = clean_cell(raw_row.get(original, ""))

        if any(row.values()):
            rows.append(row)

    return normalized_headers, rows


def get_value(row: Dict[str, str], candidates: List[str]) -> str:
    for c in candidates:
        if c in row:
            return clean_cell(row.get(c))
    return ""


def connect_db() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DATABASE_PATH)
    con.row_factory = sqlite3.Row
    return con


def create_tables(con: sqlite3.Connection) -> None:
    cur = con.cursor()

    cur.execute("DROP TABLE IF EXISTS cpt_master")
    cur.execute("DROP TABLE IF EXISTS cpt_clinician_descriptors")
    cur.execute("DROP TABLE IF EXISTS cpt_modifiers")
    cur.execute("DROP TABLE IF EXISTS cpt_import_log")

    cur.execute("""
        CREATE TABLE cpt_master (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            concept_id TEXT,
            cpt_code TEXT NOT NULL,
            long_descriptor TEXT,
            medium_descriptor TEXT,
            short_descriptor TEXT,
            consumer_descriptor TEXT,
            spanish_consumer_descriptor TEXT,
            current_descriptor_effective_date TEXT,
            test_name TEXT,
            lab_name TEXT,
            manufacturer_name TEXT,
            source_file TEXT,
            imported_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE cpt_clinician_descriptors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            concept_id TEXT,
            cpt_code TEXT NOT NULL,
            clinician_descriptor_id TEXT,
            clinician_descriptor TEXT,
            source_file TEXT,
            imported_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE cpt_modifiers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            concept_id TEXT,
            modifier TEXT NOT NULL,
            level_i_ii TEXT,
            modifier_effective_date TEXT,
            modifier_name TEXT,
            modifier_descriptor TEXT,
            section TEXT,
            source_file TEXT,
            imported_at TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE cpt_import_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            imported_at TEXT,
            zip_path TEXT,
            database_path TEXT,
            source_files_json TEXT,
            cpt_master_rows INTEGER,
            clinician_descriptor_rows INTEGER,
            modifier_rows INTEGER,
            status TEXT,
            notes TEXT
        )
    """)

    cur.execute("CREATE INDEX idx_cpt_master_code ON cpt_master(cpt_code)")
    cur.execute("CREATE INDEX idx_cpt_clinician_code ON cpt_clinician_descriptors(cpt_code)")
    cur.execute("CREATE INDEX idx_cpt_modifiers_modifier ON cpt_modifiers(modifier)")

    con.commit()


def import_cpt_master(con: sqlite3.Connection, rows: List[Dict[str, str]], source_file: str, imported_at: str) -> int:
    cur = con.cursor()
    count = 0

    for row in rows:
        cpt_code = get_value(row, ["cpt_code", "code"])
        if not cpt_code:
            continue

        cur.execute("""
            INSERT INTO cpt_master (
                concept_id, cpt_code, long_descriptor, medium_descriptor, short_descriptor,
                consumer_descriptor, spanish_consumer_descriptor, current_descriptor_effective_date,
                test_name, lab_name, manufacturer_name, source_file, imported_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            get_value(row, ["concept_id", "conceptid"]),
            cpt_code,
            get_value(row, ["long"]),
            get_value(row, ["medium"]),
            get_value(row, ["short"]),
            get_value(row, ["consumer"]),
            get_value(row, ["spanish_consumer"]),
            get_value(row, ["current_descriptor_effective_date"]),
            get_value(row, ["test_name"]),
            get_value(row, ["lab_name"]),
            get_value(row, ["manufacturer_name"]),
            source_file,
            imported_at,
        ))

        count += 1

    con.commit()
    return count


def import_clinician_descriptors(con: sqlite3.Connection, rows: List[Dict[str, str]], source_file: str, imported_at: str) -> int:
    cur = con.cursor()
    count = 0

    for row in rows:
        cpt_code = get_value(row, ["cpt_code", "code"])
        if not cpt_code:
            continue

        cur.execute("""
            INSERT INTO cpt_clinician_descriptors (
                concept_id, cpt_code, clinician_descriptor_id, clinician_descriptor,
                source_file, imported_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            get_value(row, ["concept_id", "conceptid"]),
            cpt_code,
            get_value(row, ["clinician_descriptor_id"]),
            get_value(row, ["clinician_descriptor"]),
            source_file,
            imported_at,
        ))

        count += 1

    con.commit()
    return count


def import_modifiers(con: sqlite3.Connection, rows: List[Dict[str, str]], source_file: str, imported_at: str) -> int:
    cur = con.cursor()
    count = 0

    for row in rows:
        modifier = get_value(row, ["modifier", "modifier_code", "mod"])

        if not modifier:
            continue

        cur.execute("""
            INSERT INTO cpt_modifiers (
                concept_id, modifier, level_i_ii, modifier_effective_date,
                modifier_name, modifier_descriptor, section, source_file, imported_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            get_value(row, ["conceptid", "concept_id"]),
            modifier,
            get_value(row, ["level_i_ii"]),
            get_value(row, ["modifier_descriptor_effective"]),
            get_value(row, ["modifier_name"]),
            get_value(row, ["modifier_description", "modifier_descriptor"]),
            get_value(row, ["section_(main_section)", "section_main_section", "section"]),
            source_file,
            imported_at,
        ))

        count += 1

    con.commit()
    return count


def write_import_log(
    con: sqlite3.Connection,
    zip_path: Path,
    source_files: Dict[str, str],
    master_rows: int,
    clinician_rows: int,
    modifier_rows: int,
    status: str,
    notes: str,
    imported_at: str,
) -> None:
    cur = con.cursor()

    cur.execute("""
        INSERT INTO cpt_import_log (
            imported_at, zip_path, database_path, source_files_json,
            cpt_master_rows, clinician_descriptor_rows, modifier_rows,
            status, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        imported_at,
        str(zip_path),
        str(DATABASE_PATH),
        json.dumps(source_files, indent=2),
        master_rows,
        clinician_rows,
        modifier_rows,
        status,
        notes,
    ))

    con.commit()


def preview_sample_rows(con: sqlite3.Connection) -> None:
    cur = con.cursor()

    print()
    print("Sample CPT Master Rows")
    print("-" * 100)

    for code in ["99213", "99214", "31231", "31575", "92511"]:
        row = cur.execute("""
            SELECT cpt_code, short_descriptor, medium_descriptor
            FROM cpt_master
            WHERE cpt_code = ?
            LIMIT 1
        """, (code,)).fetchone()

        if row:
            print(f"{row['cpt_code']}: {row['short_descriptor'] or row['medium_descriptor']}")
        else:
            print(f"{code}: not found")

    print()
    print("Sample Modifier Rows")
    print("-" * 100)

    for modifier in ["25", "59", "24", "57"]:
        row = cur.execute("""
            SELECT modifier, modifier_name, modifier_descriptor
            FROM cpt_modifiers
            WHERE modifier = ?
            LIMIT 1
        """, (modifier,)).fetchone()

        if row:
            print(f"{row['modifier']}: {row['modifier_name']} - {row['modifier_descriptor']}")
        else:
            print(f"{modifier}: not found")


def main() -> None:
    print()
    print("CPT 2026 Dataset Importer")
    print("=" * 100)

    zip_path = find_zip_path()
    imported_at = now_stamp()

    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Database:     {DATABASE_PATH}")
    print(f"ZIP File:     {zip_path}")
    print()

    source_files: Dict[str, str] = {}
    parsed_data: Dict[str, Dict[str, object]] = {}

    with zipfile.ZipFile(zip_path, "r") as zf:
        for key, filename in TARGET_FILES.items():
            located = locate_file(zf, filename)
            if not located:
                raise FileNotFoundError(f"Could not find {filename} inside ZIP.")
            source_files[key] = located

        print("Located Source Files")
        print("-" * 100)
        for key, value in source_files.items():
            print(f"{key}: {value}")

        for key, member_name in source_files.items():
            text = decode_zip_text(zf, member_name)
            headers, rows = parse_tab_file(text)
            parsed_data[key] = {"headers": headers, "rows": rows}

            print()
            print(f"Parsed {key}")
            print("-" * 100)
            print(f"Rows:    {len(rows)}")
            print(f"Headers: {', '.join(headers)}")

    con = connect_db()

    try:
        create_tables(con)

        master_rows = import_cpt_master(con, parsed_data["consolidated"]["rows"], source_files["consolidated"], imported_at)
        clinician_rows = import_clinician_descriptors(con, parsed_data["clinician"]["rows"], source_files["clinician"], imported_at)
        modifier_rows = import_modifiers(con, parsed_data["modifiers"]["rows"], source_files["modifiers"], imported_at)

        write_import_log(
            con,
            zip_path,
            source_files,
            master_rows,
            clinician_rows,
            modifier_rows,
            "PASS",
            "Imported CPT 2026 structured reference tables.",
            imported_at,
        )

        print()
        print("Import Complete")
        print("-" * 100)
        print(f"cpt_master rows:                  {master_rows}")
        print(f"cpt_clinician_descriptors rows:   {clinician_rows}")
        print(f"cpt_modifiers rows:               {modifier_rows}")

        preview_sample_rows(con)

    finally:
        con.close()


if __name__ == "__main__":
    main()