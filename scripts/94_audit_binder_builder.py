from pathlib import Path
from datetime import datetime
import sys
import json
import re

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"
BINDER_DIR = OUTPUT_DIR / "audit_binders"


GUARDRAIL_STATEMENT = """
PubMed literature may support clinical evidence, medical necessity context, and documentation coaching.

PubMed literature must NOT determine CPT coding, ICD coding, E/M level selection, Modifier 25 decisions, or billing decisions.

Coding recommendations must come from the local coding audit systems, payer/CPT/ICD documentation logic, and the generated audit outputs. Literature is included only as clinical support and educational context.
""".strip()


def ensure_dirs():
    BINDER_DIR.mkdir(parents=True, exist_ok=True)


def normalize_note_name(value):
    if not value:
        return "test_note_001"
    return Path(str(value).strip()).stem


def safe_read_text(path):
    if not path:
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def safe_read_json(path):
    if not path:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}


def find_latest_file(note_name, patterns, allow_global_fallback=False):
    candidates = []

    for pattern in patterns:
        candidates.extend(OUTPUT_DIR.rglob(pattern))

    note_candidates = []
    for path in candidates:
        if note_name.lower() in path.name.lower():
            note_candidates.append(path)

    if note_candidates:
        return max(note_candidates, key=lambda p: p.stat().st_mtime)

    if allow_global_fallback and candidates:
        return max(candidates, key=lambda p: p.stat().st_mtime)

    return None


def find_manifest(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*manifest*.json",
            f"*{note_name}*audit_result*.json",
        ],
    )


def find_encounter_justification(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*encounter_justification*.txt",
        ],
    )


def find_modifier_25(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*modifier_25*.txt",
            f"*{note_name}*modifier25*.txt",
            f"*modifier_25*{note_name}*.txt",
        ],
    )


def find_evidence_quality(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*evidence_quality*.txt",
            f"*evidence_quality*{note_name}*.txt",
            "evidence_quality_*.txt",
        ],
        allow_global_fallback=True,
    )


def find_evidence_packet(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*evidence_packet*.json",
            f"*{note_name}*clinical_evidence*.json",
        ],
    )


def find_documentation_improvement(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*documentation_improvement*.txt",
            f"*documentation_improvement*{note_name}*.txt",
        ],
    )


def find_defense_packet(note_name):
    return find_latest_file(
        note_name,
        [
            f"*{note_name}*defense_packet*.txt",
        ],
    )


def find_defense_packet_pdf(note_name):
    pdf_dir = OUTPUT_DIR / "defense_packets_pdf"
    if not pdf_dir.exists():
        return None

    candidates = list(pdf_dir.glob(f"*{note_name}*defense_packet*.pdf"))

    if not candidates:
        return None

    return max(candidates, key=lambda p: p.stat().st_mtime)


def get_list(data, key):
    value = data.get(key, [])
    if isinstance(value, list):
        return value
    if value is None:
        return []
    return [value]


def format_list(items, empty="None found"):
    if not items:
        return f"- {empty}"
    return "\n".join(f"- {item}" for item in items)


def clip_text(text, max_chars=6000):
    text = (text or "").strip()
    if not text:
        return "Not available."

    if len(text) <= max_chars:
        return text

    return text[:max_chars].rstrip() + "\n\n[Truncated in audit binder. See source file for full report.]"


def summarize_manifest(manifest, note_name):
    return {
        "note_name": manifest.get("note_name", note_name),
        "recommended_em": manifest.get("recommended_em", "Not found"),
        "mdm_overall": manifest.get("mdm_overall", "Not found"),
        "modifier_25": manifest.get("modifier_25", "Not found"),
        "documented_cpts": get_list(manifest, "documented_cpts"),
        "recommended_cpts": get_list(manifest, "recommended_cpts"),
        "documented_icds": get_list(manifest, "documented_icds"),
        "recommended_icds": get_list(manifest, "recommended_icds"),
    }


def summarize_pubmed_packet(packet):
    topics = packet.get("evidence_topics", [])
    if not isinstance(topics, list):
        topics = []

    if not topics:
        return "No PubMed evidence topics found."

    lines = []
    for topic in topics:
        topic_name = topic.get("topic", "Untitled topic")
        articles_found = topic.get("articles_found", 0)
        top_articles = topic.get("top_articles", [])

        lines.append(f"Topic: {topic_name}")
        lines.append(f"Articles Retrieved: {articles_found}")

        for article in top_articles[:3]:
            lines.append(f"- PMID: {article.get('pmid', 'No PMID')}")
            lines.append(f"  Year: {article.get('year', 'No year')}")
            lines.append(f"  Journal: {article.get('journal', 'No journal')}")
            lines.append(f"  Title: {article.get('title', 'No title')}")
            lines.append(f"  Score: {article.get('score', 'No score')}")
            lines.append(f"  Semantic Similarity: {article.get('semantic_similarity', 'No similarity')}")

        lines.append("")

    return "\n".join(lines).strip()


def section(title, content):
    return f"""
{title}
{'=' * 100}
{content.strip() if content else 'Not available.'}

""".lstrip()


def subsection(title, content):
    return f"""
{title}
{'-' * 100}
{content.strip() if content else 'Not available.'}

""".lstrip()


def build_binder(note_name):
    ensure_dirs()

    manifest_path = find_manifest(note_name)
    encounter_path = find_encounter_justification(note_name)
    modifier_path = find_modifier_25(note_name)
    evidence_quality_path = find_evidence_quality(note_name)
    evidence_packet_path = find_evidence_packet(note_name)
    documentation_improvement_path = find_documentation_improvement(note_name)
    defense_packet_path = find_defense_packet(note_name)
    defense_packet_pdf_path = find_defense_packet_pdf(note_name)

    manifest = safe_read_json(manifest_path)
    evidence_packet = safe_read_json(evidence_packet_path)
    summary = summarize_manifest(manifest, note_name)

    source_files = {
        "Audit Manifest": manifest_path,
        "Encounter Justification": encounter_path,
        "Modifier 25 Report": modifier_path,
        "Evidence Quality Report": evidence_quality_path,
        "PubMed Evidence Packet": evidence_packet_path,
        "Documentation Improvement Report": documentation_improvement_path,
        "Defense Packet Text": defense_packet_path,
        "Defense Packet PDF": defense_packet_pdf_path,
    }

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = BINDER_DIR / f"{note_name}_audit_binder_{timestamp}.txt"

    cover = f"""
AI_PDF_ANALYZER AUDIT BINDER
================================================================================
Note: {summary["note_name"]}
Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
Project Root: {PROJECT_ROOT}

Purpose:
This binder consolidates the generated audit outputs for one encounter into a single review document.

Core Guardrail:
Coding and billing determinations come from local audit logic and coding documentation outputs.
PubMed literature is included only for clinical support, medical necessity context, and documentation coaching.
""".strip()

    executive_summary = f"""
Recommended E/M: {summary["recommended_em"]}
MDM Overall: {summary["mdm_overall"]}
Modifier 25 Status: {summary["modifier_25"]}

Documented CPT Codes:
{format_list(summary["documented_cpts"])}

Recommended CPT Codes:
{format_list(summary["recommended_cpts"])}

Documented ICD Codes:
{format_list(summary["documented_icds"])}

Recommended ICD Codes:
{format_list(summary["recommended_icds"])}
""".strip()

    source_file_summary = "\n".join(
        f"{label}: {path if path else 'Not found'}"
        for label, path in source_files.items()
    )

    binder = ""
    binder += section("COVER PAGE", cover)
    binder += section("1. EXECUTIVE SUMMARY", executive_summary)
    binder += section("2. SOURCE FILE INDEX", source_file_summary)

    binder += section(
        "3. AUDIT MANIFEST SUMMARY",
        json.dumps(manifest, indent=2) if manifest else "Manifest not found.",
    )

    binder += section(
        "4. ENCOUNTER JUSTIFICATION REPORT",
        f"Source: {encounter_path if encounter_path else 'Not found'}\n\n"
        + clip_text(safe_read_text(encounter_path), 8000),
    )

    binder += section(
        "5. MODIFIER 25 REPORT",
        f"Source: {modifier_path if modifier_path else 'Not found'}\n\n"
        + clip_text(safe_read_text(modifier_path), 8000),
    )

    binder += section(
        "6. EVIDENCE QUALITY REPORT",
        f"Source: {evidence_quality_path if evidence_quality_path else 'Not found'}\n\n"
        + clip_text(safe_read_text(evidence_quality_path), 8000),
    )

    binder += section(
        "7. DOCUMENTATION IMPROVEMENT REPORT",
        f"Source: {documentation_improvement_path if documentation_improvement_path else 'Not found'}\n\n"
        + clip_text(safe_read_text(documentation_improvement_path), 10000),
    )

    binder += section(
        "8. PUBMED CLINICAL LITERATURE SUPPORT",
        f"Source: {evidence_packet_path if evidence_packet_path else 'Not found'}\n"
        f"Retrieval Method: {evidence_packet.get('retrieval_method', 'Not found')}\n"
        f"Chroma Collection: {evidence_packet.get('chroma_collection', 'Not found')}\n\n"
        + summarize_pubmed_packet(evidence_packet),
    )

    binder += section(
        "9. DEFENSE PACKET",
        f"Source: {defense_packet_path if defense_packet_path else 'Not found'}\n\n"
        + clip_text(safe_read_text(defense_packet_path), 12000),
    )

    binder += section(
        "10. GUARDRAIL STATEMENT",
        GUARDRAIL_STATEMENT,
    )

    binder += section(
        "11. REVIEW NOTES",
        """
Reviewer Notes:
- Confirm encounter-specific documentation supports the final E/M level.
- Confirm separately identifiable E/M service if Modifier 25 is used.
- Confirm procedure indication and procedure note support documented CPT codes.
- Confirm ICD codes are supported by assessment, plan, and documented clinical findings.
- Confirm PubMed citations are used only for clinical context and documentation coaching.
""".strip(),
    )

    binder += "\nEND OF AUDIT BINDER\n"

    output_path.write_text(binder, encoding="utf-8")

    return output_path, source_files


def main():
    raw_note = sys.argv[1] if len(sys.argv) > 1 else "test_note_001"
    note_name = normalize_note_name(raw_note)

    print()
    print("Audit Binder Builder")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Note:         {note_name}")
    print()

    try:
        output_path, source_files = build_binder(note_name)
    except Exception as exc:
        print("ERROR")
        print("-" * 100)
        print(str(exc))
        print()
        sys.exit(1)

    print("Source Files")
    print("-" * 100)
    for label, path in source_files.items():
        print(f"{label}: {path if path else 'Not found'}")

    print()
    print("Audit Binder Complete")
    print("=" * 100)
    print(f"Output: {output_path}")
    print()


if __name__ == "__main__":
    main()