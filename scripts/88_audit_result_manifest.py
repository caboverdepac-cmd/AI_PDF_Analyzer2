from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
MANIFEST_DIR = OUTPUT_DIR / "manifests"

MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

MDM_LEVELS = ["MINIMAL", "STRAIGHTFORWARD", "LOW", "MODERATE", "HIGH"]
EM_CODES = {
    "99202",
    "99203",
    "99204",
    "99205",
    "99211",
    "99212",
    "99213",
    "99214",
    "99215",
}


def now_timestamp() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"<script\b[^>]*>.*?</script>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<style\b[^>]*>.*?</style>", " ", value, flags=re.I | re.S)
    value = re.sub(r"<[^>]+>", " ", value)
    value = value.replace("\xa0", " ")
    value = re.sub(r"[ \t\r\f\v]+", " ", value)
    value = re.sub(r"\n+", "\n", value)
    return value.strip()


def read_text(path: Path | None) -> str:
    if not path or not path.exists():
        return ""

    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def newest_matching_file(patterns: list[str], note_stem: str | None = None) -> Path | None:
    files: list[Path] = []

    for pattern in patterns:
        files.extend(OUTPUT_DIR.rglob(pattern))

    if note_stem:
        note_stem_lower = note_stem.lower()
        note_files = [
            p for p in files
            if note_stem_lower in p.name.lower() or note_stem_lower in str(p).lower()
        ]

        if note_files:
            files = note_files

    if not files:
        return None

    return max(files, key=lambda p: p.stat().st_mtime)


def normalize_level(value: str | None) -> str | None:
    if not value:
        return None

    value = value.strip().upper()
    value = re.sub(r"[^A-Z]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()

    if value == "STRAIGHTFORWARD":
        return "MINIMAL"

    for level in MDM_LEVELS:
        if value == level:
            return level

    for level in MDM_LEVELS:
        if re.search(rf"\b{level}\b", value):
            if level == "STRAIGHTFORWARD":
                return "MINIMAL"
            return level

    return None


def extract_recommended_em(text: str) -> str | None:
    patterns = [
        r"Recommended\s+E/?M(?:\s+CPT)?\s*[:\-]\s*(99\d{3})",
        r"Recommended\s+CPT\s*[:\-]\s*(99\d{3})",
        r"Recommended\s+Code\s*[:\-]\s*(99\d{3})",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, flags=re.I | re.S)
        if match:
            code = match.group(1)
            if code in EM_CODES:
                return code

    return None


def extract_mdm_overall(text: str) -> str | None:
    """
    Extract MDM overall only from the structured encounter justification text.

    Do not pass combined report/evidence text into this function. Evidence quality
    reports may contain unrelated phrases such as "moderate medical decision making"
    for CPT descriptors, which can falsely inflate the manifest MDM level.
    """

    text = clean_text(text)
    compact = re.sub(r"\s+", " ", text).strip()

    structured_patterns = [
        r"Problems\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Data\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Risk\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Overall\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"MDM\s+Assessment.*?Problems\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High).*?Data\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High).*?Risk\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High).*?Overall\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Problems\s+(Straightforward|Minimal|Low|Moderate|High).*?Data\s+(Straightforward|Minimal|Low|Moderate|High).*?Risk\s+(Straightforward|Minimal|Low|Moderate|High).*?Overall\s+(Straightforward|Minimal|Low|Moderate|High)",
    ]

    for pattern in structured_patterns:
        match = re.search(pattern, compact, flags=re.I | re.S)
        if match:
            return normalize_level(match.group(4))

    direct_patterns = [
        r"MDM\s+Overall\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Overall\s+MDM\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Final\s+MDM\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"MDM\s+Level\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"\bOverall\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
    ]

    for pattern in direct_patterns:
        match = re.search(pattern, compact, flags=re.I | re.S)
        if match:
            return normalize_level(match.group(1))

    return None


def extract_modifier_25(texts_by_priority: list[str]) -> str | None:
    supported_patterns = [
        r"Modifier\s+25\s*[:\-]\s*SUPPORTED\b",
        r"Modifier\s+25\b.{0,200}\bSUPPORTED\b",
        r"Modifier\s+25\s+SUPPORTED\b",
    ]

    not_supported_patterns = [
        r"Modifier\s+25\s*[:\-]\s*(?:NOT_SUPPORTED|NOT\s+SUPPORTED|UNSUPPORTED)\b",
        r"Modifier\s+25\b.{0,200}\b(?:NOT_SUPPORTED|NOT\s+SUPPORTED|UNSUPPORTED)\b",
    ]

    review_patterns = [
        r"Modifier\s+25\s*[:\-]\s*REVIEW\b",
        r"Modifier\s+25\b.{0,200}\bREVIEW\b",
    ]

    for raw_text in texts_by_priority:
        text = clean_text(raw_text)
        compact = re.sub(r"\s+", " ", text).strip()

        for pattern in not_supported_patterns:
            if re.search(pattern, compact, flags=re.I):
                return "NOT_SUPPORTED"

        for pattern in supported_patterns:
            if re.search(pattern, compact, flags=re.I):
                return "SUPPORTED"

        for pattern in review_patterns:
            if re.search(pattern, compact, flags=re.I):
                return "REVIEW"

    return None


def extract_section(text: str, heading: str) -> str:
    lines = clean_text(text).splitlines()
    captured: list[str] = []
    capturing = False

    heading_lower = heading.lower()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        if heading_lower in stripped.lower():
            capturing = True
            continue

        if capturing:
            if re.match(r"^[A-Z][A-Za-z /&()'-]{3,}$", stripped) and not re.search(r"\b[A-Z]\d", stripped):
                break
            if re.match(r"^-{5,}$", stripped):
                continue
            captured.append(stripped)

    return "\n".join(captured)


def extract_codes_from_section(section_text: str) -> list[str]:
    codes: list[str] = []

    for line in section_text.splitlines():
        line = line.strip()
        if not line:
            continue

        cpt_match = re.match(r"^-?\s*(\d{5})\b", line)
        if cpt_match:
            codes.append(cpt_match.group(1))
            continue

        icd_match = re.match(r"^-?\s*([A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?)\b", line)
        if icd_match:
            codes.append(icd_match.group(1))

    return sorted(set(codes))


def extract_documented_cpts(encounter_text: str) -> list[str]:
    section_names = [
        "Documented CPT Codes",
        "Documented CPT",
        "CPT Codes Found",
        "Documented Procedures",
    ]

    found: set[str] = set()

    for section_name in section_names:
        section = extract_section(encounter_text, section_name)
        found.update(
            code for code in extract_codes_from_section(section)
            if re.fullmatch(r"\d{5}", code)
        )

    if not found:
        match = re.search(
            r"Documented\s+CPT\s+Codes\s*[:\-]\s*([0-9,\s]+)",
            encounter_text,
            flags=re.I,
        )
        if match:
            found.update(re.findall(r"\b\d{5}\b", match.group(1)))

    return sorted(found)


def extract_documented_icds(encounter_text: str) -> list[str]:
    section_names = [
        "Documented ICD Codes",
        "Documented ICD",
        "ICD Codes Found",
        "Problems Addressed",
    ]

    found: set[str] = set()

    for section_name in section_names:
        section = extract_section(encounter_text, section_name)
        found.update(
            code for code in extract_codes_from_section(section)
            if re.fullmatch(r"[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?", code)
        )

    if not found:
        match = re.search(
            r"Documented\s+ICD\s+Codes\s*[:\-]\s*([A-Z0-9.,\s]+)",
            encounter_text,
            flags=re.I,
        )
        if match:
            found.update(
                re.findall(
                    r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b",
                    match.group(1),
                )
            )

    return sorted(found)


def extract_recommended_cpts(encounter_text: str) -> list[str]:
    section_names = [
        "Recommended CPT Codes",
        "Recommended Coding Summary",
    ]

    found: set[str] = set()

    for section_name in section_names:
        section = extract_section(encounter_text, section_name)
        found.update(re.findall(r"\b\d{5}\b", section))

    return sorted(found)


def extract_recommended_icds(encounter_text: str) -> list[str]:
    section_names = [
        "Recommended ICD Codes",
        "Recommended ICD",
    ]

    found: set[str] = set()

    for section_name in section_names:
        section = extract_section(encounter_text, section_name)
        found.update(
            re.findall(
                r"\b[A-TV-Z][0-9][0-9A-Z](?:\.[0-9A-Z]{1,4})?\b",
                section,
            )
        )

    return sorted(found)


def normalize_recommended_cpts(recommended_cpts: list[str], recommended_em: str | None) -> list[str]:
    cleaned = []

    for code in recommended_cpts:
        code = str(code).strip()
        if not code:
            continue

        if code in EM_CODES:
            continue

        cleaned.append(code)

    if recommended_em:
        recommended_em = str(recommended_em).strip()
        if recommended_em in EM_CODES:
            cleaned.append(recommended_em)

    return sorted(set(cleaned))


def build_manifest(note_path_or_name: str) -> tuple[dict, Path]:
    note_stem = Path(note_path_or_name).stem

    encounter_file = newest_matching_file(
        ["*encounter_justification*.txt"],
        note_stem,
    )
    dashboard_file = newest_matching_file(
        ["*dashboard*.html"],
        note_stem,
    )
    html_report_file = newest_matching_file(
        ["*html_audit*.html"],
        note_stem,
    )
    pdf_report_file = newest_matching_file(
        ["*.pdf"],
        note_stem,
    )
    modifier_file = newest_matching_file(
        ["*modifier*25*.txt", "*modifier_25*.txt"],
        note_stem,
    )
    evidence_file = newest_matching_file(
        ["*evidence_quality*.txt", "*evidence_quality*.csv"],
        note_stem,
    )
    run_log_file = newest_matching_file(
        ["*unified_audit*.txt"],
        note_stem,
    )

    encounter_text = read_text(encounter_file)
    dashboard_text = read_text(dashboard_file)
    html_report_text = read_text(html_report_file)
    modifier_text = read_text(modifier_file)
    run_log_text = read_text(run_log_file)

    combined_for_em = "\n".join(
        [
            run_log_text,
            encounter_text,
            dashboard_text,
            html_report_text,
        ]
    )

    modifier_25 = extract_modifier_25(
        [
            run_log_text,
            modifier_text,
            encounter_text,
            dashboard_text,
            html_report_text,
        ]
    )

    documented_cpts = extract_documented_cpts(encounter_text)
    documented_icds = extract_documented_icds(encounter_text)

    recommended_cpts = extract_recommended_cpts(encounter_text)
    recommended_icds = extract_recommended_icds(encounter_text)

    recommended_em = extract_recommended_em(combined_for_em)

    # Critical fix:
    # MDM overall must come from the encounter justification only, not combined
    # text that includes CPT evidence descriptors.
    mdm_overall = extract_mdm_overall(encounter_text)

    recommended_cpts = normalize_recommended_cpts(
        recommended_cpts=recommended_cpts,
        recommended_em=recommended_em,
    )

    manifest = {
        "note_name": note_stem,
        "recommended_em": recommended_em,
        "mdm_overall": mdm_overall,
        "modifier_25": modifier_25,
        "documented_cpts": documented_cpts,
        "recommended_cpts": recommended_cpts,
        "documented_icds": documented_icds,
        "recommended_icds": recommended_icds,
        "evidence_sources": {
            "encounter_justification": str(encounter_file) if encounter_file else None,
            "dashboard": str(dashboard_file) if dashboard_file else None,
            "html_report": str(html_report_file) if html_report_file else None,
            "pdf_report": str(pdf_report_file) if pdf_report_file else None,
            "modifier_report": str(modifier_file) if modifier_file else None,
            "evidence_quality": str(evidence_file) if evidence_file else None,
            "run_log": str(run_log_file) if run_log_file else None,
        },
        "timestamp": now_timestamp(),
    }

    output_file = MANIFEST_DIR / f"{note_stem}_manifest.json"
    output_file.write_text(json.dumps(manifest, indent=4), encoding="utf-8")

    return manifest, output_file


def print_summary(manifest: dict, output_file: Path) -> None:
    print()
    print("Audit Result Manifest")
    print("=" * 100)
    print(f"Note:             {manifest.get('note_name')}")
    print(f"Recommended E/M:  {manifest.get('recommended_em') or 'Not found'}")
    print(f"MDM Overall:      {manifest.get('mdm_overall') or 'Not found'}")
    print(f"Modifier 25:      {manifest.get('modifier_25') or 'Not found'}")
    print()
    print("Documented CPTs:")
    for code in manifest.get("documented_cpts", []):
        print(f"  - {code}")
    if not manifest.get("documented_cpts"):
        print("  - None found")
    print()
    print("Recommended CPTs:")
    for code in manifest.get("recommended_cpts", []):
        print(f"  - {code}")
    if not manifest.get("recommended_cpts"):
        print("  - None found")
    print()
    print(f"Output: {output_file}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build structured audit result manifest for a note."
    )
    parser.add_argument(
        "note",
        help="Note path, note filename, or note stem such as 5_5_2026_A_003",
    )

    args = parser.parse_args()

    manifest, output_file = build_manifest(args.note)
    print_summary(manifest, output_file)


if __name__ == "__main__":
    main()