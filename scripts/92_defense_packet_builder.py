from pathlib import Path
from datetime import datetime
import json
import sys
import re

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output"

DEFENSE_PACKET_DIR = OUTPUT_DIR / "defense_packets"


GUARDRAIL_STATEMENT = """
PubMed literature may support clinical evidence, medical necessity context, and documentation coaching.

PubMed literature must NOT determine CPT coding, ICD coding, E/M level selection, Modifier 25 decisions, or billing decisions.

Coding recommendations must come from the local coding audit systems, payer/CPT/ICD documentation logic, and the generated audit outputs. Literature is included only as clinical support and educational context.
""".strip()


def safe_read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def safe_read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}


def ensure_dirs():
    DEFENSE_PACKET_DIR.mkdir(parents=True, exist_ok=True)


def normalize_note_name(value):
    if not value:
        return "test_note_001"

    value = str(value).strip()
    value = Path(value).stem
    return value


def find_latest_file(note_name, patterns, allow_global_fallback=False):
    candidates = []

    for pattern in patterns:
        candidates.extend(OUTPUT_DIR.rglob(pattern))

    note_candidates = []
    for path in candidates:
        name_lower = path.name.lower()
        if note_name.lower() in name_lower:
            note_candidates.append(path)

    if note_candidates:
        return max(note_candidates, key=lambda p: p.stat().st_mtime)

    if allow_global_fallback and candidates:
        return max(candidates, key=lambda p: p.stat().st_mtime)

    return None


def find_manifest(note_name):
    patterns = [
        f"*{note_name}*manifest*.json",
        f"*{note_name}*audit_result*.json",
    ]
    return find_latest_file(note_name, patterns)


def find_evidence_packet(note_name):
    patterns = [
        f"*{note_name}*evidence_packet*.json",
        f"*{note_name}*clinical_evidence*.json",
    ]
    return find_latest_file(note_name, patterns)


def find_encounter_justification(note_name):
    patterns = [
        f"*{note_name}*encounter_justification*.txt",
    ]
    return find_latest_file(note_name, patterns)


def find_modifier_25_report(note_name):
    patterns = [
        f"*{note_name}*modifier_25*.txt",
        f"*{note_name}*modifier25*.txt",
        f"*modifier_25*{note_name}*.txt",
    ]
    return find_latest_file(note_name, patterns)


def find_evidence_quality_report(note_name):
    patterns = [
        f"*{note_name}*evidence_quality*.txt",
        f"*evidence_quality*{note_name}*.txt",
        "evidence_quality_*.txt",
    ]
    return find_latest_file(note_name, patterns, allow_global_fallback=True)


def find_documentation_improvement_report(note_name):
    patterns = [
        f"*{note_name}*documentation_improvement*.txt",
        f"*documentation_improvement*{note_name}*.txt",
    ]
    return find_latest_file(note_name, patterns)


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


def clip_text(text, max_chars=3500):
    text = (text or "").strip()
    if not text:
        return "Not available."

    if len(text) <= max_chars:
        return text

    return text[:max_chars].rstrip() + "\n\n[Truncated for defense packet summary.]"


def summarize_manifest(manifest):
    note_name = manifest.get("note_name", "Not found")
    recommended_em = manifest.get("recommended_em", "Not found")
    mdm_overall = manifest.get("mdm_overall", "Not found")
    modifier_25 = manifest.get("modifier_25", "Not found")

    documented_cpts = get_list(manifest, "documented_cpts")
    recommended_cpts = get_list(manifest, "recommended_cpts")
    documented_icds = get_list(manifest, "documented_icds")
    recommended_icds = get_list(manifest, "recommended_icds")

    return {
        "note_name": note_name,
        "recommended_em": recommended_em,
        "mdm_overall": mdm_overall,
        "modifier_25": modifier_25,
        "documented_cpts": documented_cpts,
        "recommended_cpts": recommended_cpts,
        "documented_icds": documented_icds,
        "recommended_icds": recommended_icds,
    }


def summarize_evidence_packet(packet):
    topics = packet.get("evidence_topics", [])
    if not isinstance(topics, list):
        topics = []

    lines = []

    for topic in topics:
        topic_name = topic.get("topic", "Untitled topic")
        articles_found = topic.get("articles_found", 0)
        top_articles = topic.get("top_articles", [])

        lines.append(f"Topic: {topic_name}")
        lines.append(f"Articles Retrieved: {articles_found}")

        if not top_articles:
            lines.append("Top Articles: None found")
            lines.append("")
            continue

        for article in top_articles[:5]:
            pmid = article.get("pmid", "No PMID")
            year = article.get("year", "No year")
            journal = article.get("journal", "No journal")
            title = article.get("title", "No title")
            score = article.get("score", "No score")
            similarity = article.get("semantic_similarity", "No similarity")

            lines.append(f"- PMID: {pmid}")
            lines.append(f"  Year: {year}")
            lines.append(f"  Journal: {journal}")
            lines.append(f"  Title: {title}")
            lines.append(f"  Score: {score}")
            lines.append(f"  Semantic Similarity: {similarity}")

        lines.append("")

    if not lines:
        return "No PubMed evidence topics found."

    return "\n".join(lines).strip()


def build_defense_narrative(summary):
    return f"""
This defense packet consolidates the local audit outputs generated for this encounter.

The recommended E/M level is {summary["recommended_em"]}, with MDM overall assessed as {summary["mdm_overall"]}. The documented and recommended CPT/ICD findings are summarized from the local audit manifest and related audit reports.

Modifier 25 status is {summary["modifier_25"]}. This determination is based on the local Modifier 25 audit logic and supporting documentation, not on PubMed literature.

The clinical literature section is included only to support medical necessity context, clinical background, and documentation improvement opportunities. It does not independently determine coding, billing, ICD selection, CPT selection, E/M level, or Modifier 25 eligibility.
""".strip()


def build_packet(note_name):
    ensure_dirs()

    manifest_path = find_manifest(note_name)
    evidence_packet_path = find_evidence_packet(note_name)
    encounter_path = find_encounter_justification(note_name)
    modifier_path = find_modifier_25_report(note_name)
    evidence_quality_path = find_evidence_quality_report(note_name)
    documentation_improvement_path = find_documentation_improvement_report(note_name)

    manifest = safe_read_json(manifest_path) if manifest_path else {}
    evidence_packet = safe_read_json(evidence_packet_path) if evidence_packet_path else {}

    encounter_text = safe_read_text(encounter_path) if encounter_path else ""
    modifier_text = safe_read_text(modifier_path) if modifier_path else ""
    evidence_quality_text = safe_read_text(evidence_quality_path) if evidence_quality_path else ""
    documentation_improvement_text = safe_read_text(documentation_improvement_path) if documentation_improvement_path else ""

    summary = summarize_manifest(manifest)

    if summary["note_name"] == "Not found":
        summary["note_name"] = note_name

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = DEFENSE_PACKET_DIR / f"{note_name}_defense_packet_{timestamp}.txt"

    source_files = {
        "Manifest": manifest_path,
        "Encounter Justification": encounter_path,
        "Modifier 25 Report": modifier_path,
        "Evidence Quality Report": evidence_quality_path,
        "Documentation Improvement Report": documentation_improvement_path,
        "PubMed Evidence Packet": evidence_packet_path,
    }

    clinical_literature_summary = summarize_evidence_packet(evidence_packet)
    defense_narrative = build_defense_narrative(summary)

    packet = f"""
DEFENSE PACKET
================================================================================
Note: {summary["note_name"]}
Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
Project Root: {PROJECT_ROOT}

1. EXECUTIVE SUMMARY
--------------------------------------------------------------------------------
This packet combines the audit manifest, encounter justification, Modifier 25 report, evidence quality report, documentation improvement report, and PubMed evidence packet into one consolidated defense document.

Recommended E/M: {summary["recommended_em"]}
MDM Overall: {summary["mdm_overall"]}
Modifier 25: {summary["modifier_25"]}

2. CODING RECOMMENDATION SUMMARY
--------------------------------------------------------------------------------
Documented CPT Codes:
{format_list(summary["documented_cpts"])}

Recommended CPT Codes:
{format_list(summary["recommended_cpts"])}

Documented ICD Codes:
{format_list(summary["documented_icds"])}

Recommended ICD Codes:
{format_list(summary["recommended_icds"])}

Coding source: Local audit manifest and local audit engine outputs.

3. MDM SUPPORT SUMMARY
--------------------------------------------------------------------------------
MDM Overall: {summary["mdm_overall"]}
Recommended E/M: {summary["recommended_em"]}

Encounter Justification Source:
{str(encounter_path) if encounter_path else "Not found"}

Encounter Justification Extract:
{clip_text(encounter_text)}

4. MODIFIER 25 DEFENSE SUMMARY
--------------------------------------------------------------------------------
Modifier 25 Status: {summary["modifier_25"]}

Modifier 25 Source:
{str(modifier_path) if modifier_path else "Not found"}

Modifier 25 Report Extract:
{clip_text(modifier_text)}

5. PROCEDURE MEDICAL NECESSITY SUMMARY
--------------------------------------------------------------------------------
Procedure medical necessity is supported by the local audit outputs and encounter-specific documentation.

Procedure-related CPT Codes:
{format_list(summary["recommended_cpts"])}

Clinical literature may provide background support for medical necessity, but it does not determine whether the procedure code is billable or whether documentation satisfies payer requirements.

6. EVIDENCE QUALITY SUMMARY
--------------------------------------------------------------------------------
Evidence Quality Source:
{str(evidence_quality_path) if evidence_quality_path else "Not found"}

Evidence Quality Extract:
{clip_text(evidence_quality_text)}

7. DOCUMENTATION IMPROVEMENT SUMMARY
--------------------------------------------------------------------------------
Documentation Improvement Source:
{str(documentation_improvement_path) if documentation_improvement_path else "Not found"}

Documentation Improvement Extract:
{clip_text(documentation_improvement_text)}

8. CLINICAL LITERATURE SUPPORT SUMMARY
--------------------------------------------------------------------------------
PubMed Evidence Packet Source:
{str(evidence_packet_path) if evidence_packet_path else "Not found"}

Retrieval Method: {evidence_packet.get("retrieval_method", "Not found")}
Chroma Collection: {evidence_packet.get("chroma_collection", "Not found")}

{clinical_literature_summary}

9. AUDIT DEFENSE NARRATIVE
--------------------------------------------------------------------------------
{defense_narrative}

10. SOURCE FILES USED
--------------------------------------------------------------------------------
""".lstrip()

    for label, path in source_files.items():
        packet += f"{label}: {path if path else 'Not found'}\n"

    packet += f"""

11. GUARDRAIL STATEMENT
--------------------------------------------------------------------------------
{GUARDRAIL_STATEMENT}

================================================================================
END OF DEFENSE PACKET
================================================================================
"""

    output_path.write_text(packet, encoding="utf-8")

    return output_path, source_files


def main():
    raw_note = sys.argv[1] if len(sys.argv) > 1 else "test_note_001"
    note_name = normalize_note_name(raw_note)

    print()
    print("Defense Packet Builder")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Note:         {note_name}")
    print()

    output_path, source_files = build_packet(note_name)

    print("Source Files")
    print("-" * 100)
    for label, path in source_files.items():
        print(f"{label}: {path if path else 'Not found'}")

    print()
    print("Defense Packet Complete")
    print("=" * 100)
    print(f"Output: {output_path}")
    print()


if __name__ == "__main__":
    main()