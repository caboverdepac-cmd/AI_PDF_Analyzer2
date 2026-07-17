import json
import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"

DEFENSE_PACKET_TXT_DIR = OUTPUT_DIR / "defense_packets"
AUDIT_BINDER_TXT_DIR = OUTPUT_DIR / "audit_binders"
MANIFEST_DIR = OUTPUT_DIR / "manifests"
EVIDENCE_PACKET_DIR = OUTPUT_DIR / "clinical_evidence"
DOC_IMPROVEMENT_DIR = OUTPUT_DIR / "documentation_improvement"
EXECUTIVE_SUMMARY_DIR = OUTPUT_DIR / "executive_summaries"


def ensure_output_dirs():
    EXECUTIVE_SUMMARY_DIR.mkdir(parents=True, exist_ok=True)


def read_text_file(path: Path):
    if not path or not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def find_latest_file(folder: Path, note_id: str, extensions):
    if not folder.exists():
        return None

    matches = []
    for extension in extensions:
        matches.extend(folder.glob(f"{note_id}*{extension}"))

    if not matches:
        return None

    return max(matches, key=lambda path: path.stat().st_mtime)


def find_latest_text_source(note_id: str):
    candidates = []

    for folder in [DEFENSE_PACKET_TXT_DIR, AUDIT_BINDER_TXT_DIR, DOC_IMPROVEMENT_DIR]:
        if folder.exists():
            candidates.extend(folder.glob(f"{note_id}*.txt"))
            candidates.extend(folder.glob(f"{note_id}*.md"))

    if not candidates:
        for folder in [DEFENSE_PACKET_TXT_DIR, AUDIT_BINDER_TXT_DIR, DOC_IMPROVEMENT_DIR]:
            if folder.exists():
                candidates.extend(folder.glob("*.txt"))
                candidates.extend(folder.glob("*.md"))

    return sorted(candidates, key=lambda path: path.stat().st_mtime, reverse=True)[:10]


def count_patterns(text: str, patterns):
    total = 0
    for pattern in patterns:
        total += len(re.findall(pattern, text, flags=re.IGNORECASE | re.DOTALL))
    return total


def extract_encounter_count(text: str):
    direct_patterns = [
        r"\bPatient\s+\d+\b",
        r"\bEncounter\s+\d+\b",
        r"\bVisit\s+\d+\b",
        r"\bCase\s+\d+\b",
        r"\bChart\s+\d+\b",
    ]

    found = set()

    for pattern in direct_patterns:
        for match in re.findall(pattern, text, flags=re.IGNORECASE):
            found.add(match.lower())

    if found:
        return len(found)

    summary_patterns = [
        r"Total\s+Encounters\s+Reviewed\s*[:\-]\s*(\d+)",
        r"Encounters\s+Reviewed\s*[:\-]\s*(\d+)",
        r"Total\s+Patients\s+Reviewed\s*[:\-]\s*(\d+)",
        r"Patients\s+Reviewed\s*[:\-]\s*(\d+)",
    ]

    for pattern in summary_patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))

    table_like_rows = re.findall(
        r"\n\s*(?:\d+|[A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+)?)\s+[-–]\s+.*?(?:appropriate|undercoded|overcoded|missing)",
        text,
        flags=re.IGNORECASE,
    )

    if table_like_rows:
        return len(table_like_rows)

    em_recommendation_rows = re.findall(
        r"(?:9921[1-5]|9920[2-5])[\s\S]{0,160}(?:appropriate|undercoded|overcoded|missing|modifier|not\s+billed)",
        text,
        flags=re.IGNORECASE,
    )

    if em_recommendation_rows:
        return len(em_recommendation_rows)

    return 0


def estimate_risk_level(summary):
    if not summary["source_text_found"]:
        return "Unknown"

    high_risk_items = (
        summary["missing_em_count"]
        + summary["potentially_overcoded_em_count"]
        + summary["modifier_25_issue_count"]
        + summary["99211_modifier_25_issue_count"]
    )

    moderate_items = (
        summary["likely_undercoded_em_count"]
        + summary["missing_billable_service_count"]
        + summary["missing_procedure_code_count"]
    )

    if high_risk_items >= 5:
        return "High"

    if high_risk_items >= 2 or moderate_items >= 8:
        return "Moderate"

    if moderate_items >= 3:
        return "Low-Moderate"

    return "Low"


def estimate_documentation_score(summary):
    if not summary["source_text_found"]:
        return None

    score = 100
    score -= summary["missing_em_count"] * 10
    score -= summary["potentially_overcoded_em_count"] * 8
    score -= summary["modifier_25_issue_count"] * 5
    score -= summary["99211_modifier_25_issue_count"] * 8
    score -= summary["missing_billable_service_count"] * 2
    score -= summary["missing_procedure_code_count"] * 2

    return max(score, 0)


def build_recommendations(summary):
    recommendations = []

    if not summary["source_text_found"]:
        return [
            "Executive summary JSON was created, but no readable TXT or MD source report was found for this note ID."
        ]

    if summary["modifier_25_issue_count"] > 0:
        recommendations.append("Strengthen Modifier 25 documentation by clearly separating the E/M service from same-day procedures.")

    if summary["missing_phq9_count"] > 0:
        recommendations.append("When PHQ-9 is administered and scored, confirm whether 96127 should be billed.")

    if summary["missing_tobacco_cessation_count"] > 0:
        recommendations.append("When tobacco cessation counseling is documented, include time spent and consider whether 99406 or 99407 is supported.")

    if summary["missing_em_count"] > 0:
        recommendations.append("Review encounters with no E/M code billed when separately identifiable medical decision-making was documented.")

    if summary["likely_undercoded_em_count"] > 0:
        recommendations.append("Review likely undercoded E/M encounters for documented complexity, medication management, diagnostics ordered, and risk.")

    if summary["potentially_overcoded_em_count"] > 0:
        recommendations.append("Review potentially overcoded E/M encounters to confirm the note supports the selected level.")

    if summary["missing_procedure_code_count"] > 0:
        recommendations.append("Review documented procedures that appear performed but not billed.")

    if not recommendations:
        recommendations.append("No major documentation improvement opportunities were detected from the available text outputs.")

    return recommendations


def build_summary(note_id: str):
    defense_txt = find_latest_file(DEFENSE_PACKET_TXT_DIR, note_id, [".txt"])
    audit_binder_txt = find_latest_file(AUDIT_BINDER_TXT_DIR, note_id, [".txt"])
    manifest_json = find_latest_file(MANIFEST_DIR, note_id, [".json"])
    evidence_json = find_latest_file(EVIDENCE_PACKET_DIR, note_id, [".json"])

    source_files = []
    if defense_txt:
        source_files.append(defense_txt)
    if audit_binder_txt:
        source_files.append(audit_binder_txt)

    if not source_files:
        source_files = find_latest_text_source(note_id)

    combined_text = "\n\n".join(read_text_file(path) for path in source_files)
    source_text_found = bool(combined_text.strip())

    summary = {
        "note_id": note_id,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_text_found": source_text_found,
        "source_files_used": [str(path.relative_to(PROJECT_ROOT)) for path in source_files],
        "source_files": {
            "defense_packet_txt": str(defense_txt.relative_to(PROJECT_ROOT)) if defense_txt else None,
            "audit_binder_txt": str(audit_binder_txt.relative_to(PROJECT_ROOT)) if audit_binder_txt else None,
            "manifest_json": str(manifest_json.relative_to(PROJECT_ROOT)) if manifest_json else None,
            "evidence_json": str(evidence_json.relative_to(PROJECT_ROOT)) if evidence_json else None,
        },
        "encounters_reviewed": extract_encounter_count(combined_text),
        "likely_undercoded_em_count": count_patterns(combined_text, [r"likely\s+undercoded", r"undercoded\s+E/M", r"undercoded\s+EM"]),
        "potentially_overcoded_em_count": count_patterns(combined_text, [r"potentially\s+overcoded", r"overcoded\s+E/M", r"overcoded\s+EM"]),
        "missing_em_count": count_patterns(combined_text, [r"no\s+E/M\s+code\s+was\s+billed", r"missing\s+E/M", r"missing\s+EM", r"missing\s+E/M\s+code"]),
        "modifier_25_issue_count": count_patterns(combined_text, [r"modifier\s+25\s+needed", r"missing\s+modifier\s+25", r"should\s+carry\s+modifier\s+25", r"modifier\s+25\s+is\s+needed"]),
        "99211_modifier_25_issue_count": count_patterns(combined_text, [r"99211.{0,80}modifier\s+25", r"99211\s+is\s+not\s+billable\s+when\s+modifier\s+25"]),
        "missing_phq9_count": count_patterns(combined_text, [r"PHQ-?9.{0,120}not\s+billed", r"96127.{0,120}not\s+billed", r"missing.{0,40}96127"]),
        "missing_tobacco_cessation_count": count_patterns(combined_text, [r"tobacco\s+cessation.{0,120}not\s+billed", r"99406.{0,120}not\s+billed", r"99407.{0,120}not\s+billed"]),
        "missing_procedure_code_count": count_patterns(combined_text, [r"laryngoscopy.{0,120}not\s+billed", r"tympanometry.{0,120}not\s+billed", r"stroboscopy.{0,120}not\s+billed", r"cerumen.{0,120}not\s+billed", r"consider\s+adding\s+31575", r"consider\s+adding\s+92567", r"consider\s+billing", r"missing\s+procedure\s+code"]),
    }

    summary["missing_billable_service_count"] = (
        summary["missing_phq9_count"]
        + summary["missing_tobacco_cessation_count"]
        + summary["missing_procedure_code_count"]
    )

    summary["audit_risk_level"] = estimate_risk_level(summary)
    summary["documentation_score"] = estimate_documentation_score(summary)
    summary["recommendations"] = build_recommendations(summary)

    return summary


def save_summary(note_id: str, summary: dict):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = EXECUTIVE_SUMMARY_DIR / f"{note_id}_executive_summary_{timestamp}.json"

    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return output_path


def main():
    ensure_output_dirs()

    if len(sys.argv) < 2:
        print("Usage: python scripts\\98_executive_summary_generator.py <note_id>")
        sys.exit(1)

    note_id = sys.argv[1].strip()

    if not note_id:
        print("ERROR: note_id is required.")
        sys.exit(1)

    summary = build_summary(note_id)
    output_path = save_summary(note_id, summary)

    print("PASS: Executive summary generated.")
    print(f"Note ID: {note_id}")
    print(f"Output: {output_path.relative_to(PROJECT_ROOT)}")
    print(f"Source Text Found: {summary['source_text_found']}")
    print(f"Source Files Used: {len(summary['source_files_used'])}")
    print(f"Audit Risk: {summary['audit_risk_level']}")
    print(f"Documentation Score: {summary['documentation_score']}")
    print(f"Encounters Reviewed: {summary['encounters_reviewed']}")


if __name__ == "__main__":
    main()