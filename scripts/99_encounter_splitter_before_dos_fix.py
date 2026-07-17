import json
import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_DIR = PROJECT_ROOT / "input"
SPLIT_OUTPUT_DIR = INPUT_DIR / "split_encounters"
SPLITTER_OUTPUT_DIR = PROJECT_ROOT / "output" / "encounter_splitter"

MIN_COMPLETE_ENCOUNTER_CHARS = 2500

TESSERACT_EXE = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
OCR_MIN_USABLE_CHARS = 250
OCR_MIN_ALPHA_RATIO = 0.35
OCR_RENDER_ZOOM = 3.0

CLINICAL_CONTENT_PATTERNS = [
    r"\bAssessment\b",
    r"\bAssessments\b",
    r"\bTreatment\b",
    r"\bPlan\b",
    r"\bPlan Summary\b",
    r"\bHistory of Present Illness\b",
    r"\bHPI\b",
    r"\bReview of Systems\b",
    r"\bExamination\b",
    r"\bProcedure Codes\b",
    r"\bProcedures\b",
    r"\bCurrent Medications\b",
    r"\bFollow Up\b",
    r"\bMDM\b",
]


def ensure_dirs():
    SPLIT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    SPLITTER_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def safe_filename(value: str):
    value = value.strip()
    value = re.sub(r"[^a-zA-Z0-9_-]+", "_", value)
    value = re.sub(r"_+", "_", value)
    return value.strip("_") or "unknown"


def read_txt(path: Path):
    return path.read_text(encoding="utf-8", errors="replace")


def text_quality(text: str):
    stripped = (text or "").strip()
    total = len(stripped)

    if total == 0:
        return {
            "usable": False,
            "reason": "empty_text",
            "length": 0,
            "alpha_ratio": 0.0,
        }

    alpha_count = sum(1 for char in stripped if char.isalpha())
    alpha_ratio = alpha_count / max(total, 1)

    usable = total >= OCR_MIN_USABLE_CHARS and alpha_ratio >= OCR_MIN_ALPHA_RATIO

    reason = "usable"
    if total < OCR_MIN_USABLE_CHARS:
        reason = "short_text"
    elif alpha_ratio < OCR_MIN_ALPHA_RATIO:
        reason = "low_alpha_ratio"

    return {
        "usable": usable,
        "reason": reason,
        "length": total,
        "alpha_ratio": round(alpha_ratio, 3),
    }


def ocr_page_with_tesseract(page):
    try:
        import fitz
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        return "", f"ocr_import_failed: {exc}"

    if TESSERACT_EXE.exists():
        pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_EXE)

    try:
        matrix = fitz.Matrix(OCR_RENDER_ZOOM, OCR_RENDER_ZOOM)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)

        image = Image.frombytes(
            "RGB",
            [pixmap.width, pixmap.height],
            pixmap.samples,
        )

        text = pytesseract.image_to_string(
            image,
            config="--oem 3 --psm 6",
        )

        return text or "", "ocr_success"

    except Exception as exc:
        return "", f"ocr_failed: {exc}"


def read_pdf(path: Path):
    try:
        import fitz
    except ImportError:
        print("ERROR: PyMuPDF is not installed.")
        print("Install it with:")
        print("pip install pymupdf")
        sys.exit(1)

    doc = fitz.open(str(path))
    pages = []

    for index, page in enumerate(doc, start=1):
        extracted_text = page.get_text("text") or ""
        extracted_quality = text_quality(extracted_text)

        final_text = extracted_text
        extraction_method = "pymupdf_text"
        ocr_status = "not_needed"

        if not extracted_quality["usable"]:
            ocr_text, ocr_status = ocr_page_with_tesseract(page)
            ocr_quality = text_quality(ocr_text)

            if ocr_quality["usable"]:
                final_text = ocr_text
                extraction_method = "ocr_fallback"
            else:
                final_text = extracted_text if len(extracted_text.strip()) >= len(ocr_text.strip()) else ocr_text
                extraction_method = f"low_quality_text|{extracted_quality['reason']}|{ocr_status}|ocr_{ocr_quality['reason']}"

        pages.append(
            {
                "page_number": index,
                "text": final_text,
                "extraction_method": extraction_method,
                "text_quality": text_quality(final_text),
            }
        )

    return pages


def get_pages(input_path: Path):
    suffix = input_path.suffix.lower()

    if suffix == ".pdf":
        return read_pdf(input_path)

    if suffix == ".txt":
        text = read_txt(input_path)
        return [
            {
                "page_number": 1,
                "text": text,
                "extraction_method": "txt",
                "text_quality": text_quality(text),
            }
        ]

    print(f"ERROR: Unsupported input file type: {input_path.suffix}")
    print("Supported types: .pdf, .txt")
    sys.exit(1)


def clean_name(name: str):
    name = re.sub(r"\s+", " ", name).strip()
    parts = name.split(",", 1)

    if len(parts) == 2:
        last = parts[0].strip().upper()
        first = parts[1].strip()
        return f"{last}, {first}"

    return name


def find_body_demographic_block(text: str):
    pattern = re.compile(
        r"""
        (?P<name>[A-Z][A-Za-z'\-]+,\s+[A-Z][A-Za-z'\-]+(?:\s+[A-Z])?)
        \s*\n
        (?P<age_sex>.+?\b(?:old|yo)\s+(?:Male|Female|M|F).*?DOB:\s*(?P<dob>\d{2}/\d{2}/\d{4}))
        \s*\n
        Account\s+Number:\s*(?P<account>[A-Za-z0-9\-]+)
        """,
        re.IGNORECASE | re.VERBOSE,
    )

    match = pattern.search(text)

    if not match:
        return None

    return {
        "patient_name": clean_name(match.group("name")),
        "dob": match.group("dob").strip(),
        "account_number": match.group("account").strip(),
        "confidence": "high",
        "split_method": "body_demographic_block",
    }


def find_header_identity(text: str):
    first_lines = "\n".join(text.splitlines()[:12])

    pattern = re.compile(
        r"""
        (?P<name>[A-Z][A-Z'\-]+,\s+[A-Za-z][A-Za-z'\-]+(?:\s+[A-Z])?)
        \s+DOB:\s*(?P<dob>\d{2}/\d{2}/\d{4})
        .*?
        (?:Acc\s+No\.?|Account\s+Number)[:\s]+(?P<account>[A-Za-z0-9\-]+)
        .*?
        DOS:\s*(?P<dos>\d{2}/\d{2}/\d{4})
        """,
        re.IGNORECASE | re.VERBOSE | re.DOTALL,
    )

    match = pattern.search(first_lines)

    if not match:
        return None

    return {
        "patient_name": clean_name(match.group("name")),
        "dob": match.group("dob").strip(),
        "account_number": match.group("account").strip(),
        "dos": match.group("dos").strip(),
        "confidence": "medium",
        "split_method": "page_header_identity",
    }


def extract_dos(text: str):
    patterns = [
        r"\bDOS:\s*(\d{2}/\d{2}/\d{4})",
        r"\bDate:\s*(\d{2}/\d{2}/\d{4})",
        r"\b(\d{2}/\d{2}/\d{4})\s+Marcos\s+J\s+Caboverde",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()

    return None


def normalize_for_match(value):
    return (value or "").strip().lower()


def same_identity(a: dict, b: dict):
    if not a or not b:
        return False

    return (
        normalize_for_match(a.get("patient_name")) == normalize_for_match(b.get("patient_name"))
        and a.get("dob", "") == b.get("dob", "")
        and normalize_for_match(a.get("account_number")) == normalize_for_match(b.get("account_number"))
    )


def same_patient_account_dos(a: dict, b: dict):
    if not a or not b:
        return False

    a_dos = a.get("dos")
    b_dos = b.get("dos")

    if not a_dos or not b_dos:
        return False

    return (
        normalize_for_match(a.get("patient_name")) == normalize_for_match(b.get("patient_name"))
        and normalize_for_match(a.get("account_number")) == normalize_for_match(b.get("account_number"))
        and normalize_for_match(a_dos) == normalize_for_match(b_dos)
    )


def is_sequential_page(current: dict, page_number: int):
    if not current or not current.get("pages"):
        return False

    return max(current["pages"]) + 1 == page_number


def should_merge_header_continuation(current: dict, identity: dict, page_number: int):
    if not current or not identity:
        return False

    if identity.get("split_method") != "page_header_identity":
        return False

    return same_patient_account_dos(current.get("identity"), identity) and is_sequential_page(current, page_number)


def has_clinical_content(text: str) -> bool:
    for pattern in CLINICAL_CONTENT_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return True
    return False


def has_billing_content(text: str) -> bool:
    return bool(
        re.search(r"\bProcedure\s+Codes\b", text, flags=re.IGNORECASE)
        or re.search(r"\b99[0-9]{3}\b", text)
        or re.search(r"\b9[0-9]{4}\b", text)
        or re.search(r"\bG2211\b", text, flags=re.IGNORECASE)
    )


def assess_encounter_quality(text: str, page_count: int):
    text_length = len(text.strip())
    clinical_content = has_clinical_content(text)
    billing_content = has_billing_content(text)

    is_demographic_only = (
        text_length < MIN_COMPLETE_ENCOUNTER_CHARS
        and not clinical_content
        and not billing_content
    )

    is_incomplete = is_demographic_only or (
        page_count == 1
        and text_length < MIN_COMPLETE_ENCOUNTER_CHARS
        and not billing_content
    )

    if is_demographic_only:
        quality = "demographic_only"
        confidence_override = "low"
        exclude_from_provider_summary = True
    elif is_incomplete:
        quality = "possibly_incomplete"
        confidence_override = "low"
        exclude_from_provider_summary = True
    else:
        quality = "complete"
        confidence_override = None
        exclude_from_provider_summary = False

    return {
        "text_length": text_length,
        "has_clinical_content": clinical_content,
        "has_billing_content": billing_content,
        "encounter_quality": quality,
        "exclude_from_provider_summary": exclude_from_provider_summary,
        "confidence_override": confidence_override,
    }


def split_pages_into_encounters(pages):
    encounters = []
    current = None

    for page in pages:
        page_number = page["page_number"]
        text = page["text"]
        extraction_method = page.get("extraction_method", "unknown")
        page_quality = page.get("text_quality", {})

        body_identity = find_body_demographic_block(text)
        header_identity = find_header_identity(text)

        identity = body_identity or header_identity

        if identity:
            if "dos" not in identity or not identity.get("dos"):
                identity["dos"] = extract_dos(text)

            should_start_new = False

            if current is None:
                should_start_new = True
            elif should_merge_header_continuation(current, identity, page_number):
                should_start_new = False
            elif body_identity and not same_identity(current["identity"], identity):
                should_start_new = True
            elif header_identity and not same_identity(current["identity"], identity):
                should_start_new = True

            if should_start_new:
                if current:
                    encounters.append(current)

                current = {
                    "identity": identity,
                    "pages": [],
                    "text_parts": [],
                    "extraction_methods": [],
                    "page_qualities": [],
                }

        if current is None:
            current = {
                "identity": {
                    "patient_name": "Unknown",
                    "dob": None,
                    "account_number": None,
                    "dos": extract_dos(text),
                    "confidence": "low",
                    "split_method": "unknown_initial_page",
                },
                "pages": [],
                "text_parts": [],
                "extraction_methods": [],
                "page_qualities": [],
            }

        current["pages"].append(page_number)
        current["extraction_methods"].append(extraction_method)
        current["page_qualities"].append(page_quality)
        current["text_parts"].append(f"\n\n--- PAGE {page_number} ---\n\n{text}")

    if current:
        encounters.append(current)

    return encounters


def summarize_extraction_methods(methods):
    counts = {}
    for method in methods:
        counts[method] = counts.get(method, 0) + 1
    return counts


def save_encounters(input_path: Path, encounters):
    batch_id = safe_filename(input_path.stem)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    batch_folder = SPLIT_OUTPUT_DIR / f"{batch_id}_{timestamp}"
    batch_folder.mkdir(parents=True, exist_ok=True)

    manifest = {
        "batch_id": batch_id,
        "source_file": str(input_path),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "encounter_count": len(encounters),
        "output_folder": str(batch_folder),
        "encounters": [],
    }

    for index, encounter in enumerate(encounters, start=1):
        identity = encounter["identity"]

        patient_name = identity.get("patient_name") or "Unknown"
        account_number = identity.get("account_number") or "unknown_account"
        dob = identity.get("dob") or "unknown_dob"
        dos = identity.get("dos") or "unknown_dos"

        short_name = safe_filename(patient_name.replace(",", ""))
        safe_account = safe_filename(account_number)
        safe_dos = safe_filename(dos.replace("/", "-"))

        encounter_id = f"encounter_{index:03d}"
        filename = f"{encounter_id}_{short_name}_{safe_dos}_{safe_account}.txt"
        output_path = batch_folder / filename

        full_text = "\n".join(encounter["text_parts"]).strip()
        output_path.write_text(full_text, encoding="utf-8")

        quality = assess_encounter_quality(full_text, len(encounter["pages"]))

        confidence = identity.get("confidence")
        if quality.get("confidence_override"):
            confidence = quality["confidence_override"]

        split_method = identity.get("split_method")
        if quality["encounter_quality"] != "complete":
            split_method = f"{split_method}|{quality['encounter_quality']}"

        extraction_summary = summarize_extraction_methods(
            encounter.get("extraction_methods", [])
        )

        manifest["encounters"].append(
            {
                "encounter_id": encounter_id,
                "patient_name": patient_name,
                "dob": dob,
                "account_number": account_number,
                "dos": dos,
                "page_start": min(encounter["pages"]),
                "page_end": max(encounter["pages"]),
                "pages": encounter["pages"],
                "page_count": len(encounter["pages"]),
                "text_length": quality["text_length"],
                "has_clinical_content": quality["has_clinical_content"],
                "has_billing_content": quality["has_billing_content"],
                "encounter_quality": quality["encounter_quality"],
                "exclude_from_provider_summary": quality["exclude_from_provider_summary"],
                "confidence": confidence,
                "split_method": split_method,
                "extraction_methods": extraction_summary,
                "output_file": str(output_path),
            }
        )

    manifest_path = SPLITTER_OUTPUT_DIR / f"{batch_id}_split_manifest_{timestamp}.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    return batch_folder, manifest_path, manifest


def print_summary(manifest):
    print("PASS: Encounter split completed.")
    print(f"Batch ID: {manifest['batch_id']}")
    print(f"Encounter Count: {manifest['encounter_count']}")
    print(f"Output Folder: {manifest['output_folder']}")
    print("")

    for item in manifest["encounters"]:
        excluded = " | EXCLUDED" if item.get("exclude_from_provider_summary") else ""
        extraction_methods = item.get("extraction_methods", {})
        print(
            f"{item['encounter_id']} | "
            f"{item['patient_name']} | "
            f"DOB {item['dob']} | "
            f"DOS {item['dos']} | "
            f"Pages {item['page_start']}-{item['page_end']} | "
            f"{item['confidence']} | "
            f"{item['split_method']} | "
            f"{item.get('encounter_quality')} | "
            f"{item.get('text_length')} chars | "
            f"extraction {extraction_methods}"
            f"{excluded}"
        )


def main():
    ensure_dirs()

    if len(sys.argv) < 2:
        print("Usage:")
        print("python scripts\\99_encounter_splitter.py <path_to_pdf_or_txt>")
        sys.exit(1)

    input_path = Path(sys.argv[1])

    if not input_path.is_absolute():
        input_path = PROJECT_ROOT / input_path

    if not input_path.exists():
        print(f"ERROR: Input file not found: {input_path}")
        sys.exit(1)

    pages = get_pages(input_path)
    encounters = split_pages_into_encounters(pages)
    batch_folder, manifest_path, manifest = save_encounters(input_path, encounters)

    print_summary(manifest)
    print("")
    print(f"Manifest: {manifest_path}")


if __name__ == "__main__":
    main()