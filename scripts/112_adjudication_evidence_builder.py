from pathlib import Path
import json
import re
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

ANALYTICS_DIR = PROJECT_ROOT / "analytics"
OUTPUT_DIR = ANALYTICS_DIR / "adjudication_evidence"

VALIDATION_JSON = ANALYTICS_DIR / "provider_accuracy_validation.json"

SEARCH_DIRS = [
    PROJECT_ROOT / "output" / "audit_findings",
    PROJECT_ROOT / "output" / "encounter_justifications",
    PROJECT_ROOT / "output" / "modifier_25",
    PROJECT_ROOT / "output" / "documentation_improvements",
    PROJECT_ROOT / "output" / "documentation_opportunities",
    PROJECT_ROOT / "output" / "provider_summaries",
    PROJECT_ROOT / "output" / "batch_reports",
    PROJECT_ROOT / "output",
]

JSON_OUTPUT = OUTPUT_DIR / "adjudication_evidence_packets.json"
TXT_OUTPUT = OUTPUT_DIR / "adjudication_evidence_packets.txt"


def safe_read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        try:
            return path.read_text(errors="ignore")
        except Exception:
            return ""


def load_json(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        return json.load(f)


def normalize(value):
    if value is None:
        return ""
    return str(value).strip()


def normalize_for_search(value):
    value = normalize(value).lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def get_records(validation_data):
    if isinstance(validation_data, list):
        return validation_data

    if isinstance(validation_data, dict):
        for key in [
            "records",
            "validation_records",
            "encounters",
            "results",
            "provider_accuracy_validation",
        ]:
            if isinstance(validation_data.get(key), list):
                return validation_data[key]

    return []


def is_disagreement(record):
    documented = normalize(record.get("documented_em") or record.get("provider_em") or record.get("provider_billed_em"))
    recommended = normalize(record.get("recommended_em") or record.get("engine_em") or record.get("engine_recommended_em"))
    status = normalize(record.get("em_match_status")).upper()

    if documented and recommended and documented != recommended:
        return True

    disagreement_terms = [
        "OVER_CODED",
        "UNDER_CODED",
        "DISAGREE",
        "MISMATCH",
        "NOT_MATCH",
        "DIFFERENT",
    ]

    return any(term in status for term in disagreement_terms)


def collect_files():
    files = []
    for folder in SEARCH_DIRS:
        if folder.exists():
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix.lower() in [".txt", ".json", ".csv", ".html"]:
                    files.append(path)
    return files


def file_score(path, content, record):
    score = 0

    encounter_id = normalize(record.get("encounter_id"))
    patient_name = normalize(record.get("patient_name"))
    documented_em = normalize(record.get("documented_em") or record.get("provider_em") or record.get("provider_billed_em"))
    recommended_em = normalize(record.get("recommended_em") or record.get("engine_em") or record.get("engine_recommended_em"))

    searchable_path = normalize_for_search(str(path))
    searchable_content = normalize_for_search(content[:30000])

    if encounter_id:
        eid = normalize_for_search(encounter_id)
        if eid in searchable_path:
            score += 20
        if eid in searchable_content:
            score += 10

    if patient_name:
        pname = normalize_for_search(patient_name)
        parts = [p for p in pname.split() if len(p) >= 3]
        if pname and pname in searchable_content:
            score += 25
        for part in parts:
            if part in searchable_path:
                score += 8
            if part in searchable_content:
                score += 5

    if documented_em and documented_em in content:
        score += 4

    if recommended_em and recommended_em in content:
        score += 4

    category_bonus = {
        "audit_findings": 12,
        "encounter_justifications": 12,
        "modifier_25": 8,
        "documentation_improvements": 8,
        "documentation_opportunities": 6,
        "provider_summaries": 5,
    }

    path_text = str(path).lower()
    for key, bonus in category_bonus.items():
        if key in path_text:
            score += bonus

    return score


def classify_file(path):
    lower = str(path).lower()

    if "audit_findings" in lower:
        return "audit_findings"
    if "encounter_justifications" in lower:
        return "encounter_justification"
    if "modifier_25" in lower:
        return "modifier_25"
    if "documentation_improvements" in lower:
        return "documentation_improvement"
    if "documentation_opportunities" in lower:
        return "documentation_opportunity"
    if "provider_summaries" in lower:
        return "provider_summary"
    if "batch_reports" in lower:
        return "batch_report"

    return "other"


def extract_lines_near_terms(content, terms, context=2, max_hits=40):
    lines = content.splitlines()
    hits = []

    clean_terms = [t.lower() for t in terms if t]

    for idx, line in enumerate(lines):
        line_lower = line.lower()
        if any(term in line_lower for term in clean_terms):
            start = max(0, idx - context)
            end = min(len(lines), idx + context + 1)
            excerpt = "\n".join(lines[start:end]).strip()
            if excerpt and excerpt not in hits:
                hits.append(excerpt)

        if len(hits) >= max_hits:
            break

    return hits


def extract_json_signals(content):
    signals = {}

    try:
        data = json.loads(content)
    except Exception:
        return signals

    interesting_keys = [
        "recommended_em",
        "documented_em",
        "mdm_level",
        "mdm_overall",
        "problems_addressed",
        "data_reviewed",
        "risk_level",
        "risk",
        "modifier_25",
        "modifier_25_status",
        "cpt_codes",
        "icd_codes",
        "recommendation",
        "rationale",
        "assessment",
        "plan",
        "documentation_opportunities",
    ]

    def walk(obj, prefix=""):
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_text = str(key)
                next_prefix = f"{prefix}.{key_text}" if prefix else key_text

                if key_text in interesting_keys or any(k in key_text.lower() for k in ["mdm", "risk", "rationale", "modifier", "recommend"]):
                    if isinstance(value, (str, int, float, bool)) or value is None:
                        signals[next_prefix] = value
                    elif isinstance(value, list):
                        signals[next_prefix] = value[:10]
                    elif isinstance(value, dict):
                        signals[next_prefix] = value

                walk(value, next_prefix)

        elif isinstance(obj, list):
            for i, item in enumerate(obj[:20]):
                walk(item, f"{prefix}[{i}]")

    walk(data)

    return signals


def build_evidence_from_file(path, record):
    content = safe_read_text(path)
    file_type = classify_file(path)

    patient_name = normalize(record.get("patient_name"))
    encounter_id = normalize(record.get("encounter_id"))
    documented_em = normalize(record.get("documented_em") or record.get("provider_em") or record.get("provider_billed_em"))
    recommended_em = normalize(record.get("recommended_em") or record.get("engine_em") or record.get("engine_recommended_em"))

    terms = [
        patient_name,
        encounter_id,
        documented_em,
        recommended_em,
        "MDM",
        "medical decision making",
        "problems addressed",
        "data reviewed",
        "risk",
        "prescription",
        "surgery",
        "procedure",
        "modifier 25",
        "assessment",
        "plan",
        "recommendation",
        "rationale",
        "99212",
        "99213",
        "99214",
        "99215",
        "99203",
        "99204",
        "99205",
    ]

    excerpts = extract_lines_near_terms(content, terms)
    json_signals = extract_json_signals(content) if path.suffix.lower() == ".json" else {}

    return {
        "file": str(path),
        "file_type": file_type,
        "size_bytes": path.stat().st_size if path.exists() else None,
        "excerpts": excerpts,
        "json_signals": json_signals,
    }


def find_related_files(record, all_files, max_files=12):
    scored = []

    for path in all_files:
        content = safe_read_text(path)
        score = file_score(path, content, record)

        if score > 0:
            scored.append((score, path))

    scored.sort(key=lambda item: item[0], reverse=True)

    selected = []
    seen = set()

    for score, path in scored:
        path_key = str(path).lower()
        if path_key not in seen:
            selected.append((score, path))
            seen.add(path_key)

        if len(selected) >= max_files:
            break

    return selected


def summarize_packet_quality(packet):
    related_files = packet.get("related_files", [])
    evidence_files = packet.get("evidence_files", [])

    total_excerpts = 0
    total_json_signals = 0
    file_types = set()

    for item in evidence_files:
        file_types.add(item.get("file_type", "other"))
        total_excerpts += len(item.get("excerpts", []))
        total_json_signals += len(item.get("json_signals", {}))

    has_audit = "audit_findings" in file_types
    has_justification = "encounter_justification" in file_types
    has_modifier = "modifier_25" in file_types
    has_doc_improvement = "documentation_improvement" in file_types or "documentation_opportunity" in file_types

    if not related_files:
        sufficiency = "INSUFFICIENT - no related files located"
    elif total_excerpts == 0 and total_json_signals == 0:
        sufficiency = "WEAK - related files found but little useful evidence extracted"
    elif has_audit and has_justification and total_excerpts >= 5:
        sufficiency = "GOOD - likely sufficient for adjudication"
    elif total_excerpts >= 5 or total_json_signals >= 3:
        sufficiency = "MODERATE - useful evidence present but may need more context"
    else:
        sufficiency = "LIMITED - some evidence present but likely needs improvement"

    return {
        "related_file_count": len(related_files),
        "evidence_file_count": len(evidence_files),
        "total_excerpt_count": total_excerpts,
        "total_json_signal_count": total_json_signals,
        "file_types_found": sorted(file_types),
        "has_audit_findings": has_audit,
        "has_encounter_justification": has_justification,
        "has_modifier_25": has_modifier,
        "has_documentation_improvement": has_doc_improvement,
        "sufficiency": sufficiency,
    }


def build_packets():
    validation_data = load_json(VALIDATION_JSON)
    records = get_records(validation_data)

    if not records:
        raise ValueError("No validation records found in provider_accuracy_validation.json")

    disagreement_records = [record for record in records if is_disagreement(record)]
    all_files = collect_files()

    packets = []

    for index, record in enumerate(disagreement_records, start=1):
        related = find_related_files(record, all_files)

        evidence_files = []
        for score, path in related:
            evidence = build_evidence_from_file(path, record)
            evidence["match_score"] = score
            evidence_files.append(evidence)

        documented_em = normalize(record.get("documented_em") or record.get("provider_em") or record.get("provider_billed_em"))
        recommended_em = normalize(record.get("recommended_em") or record.get("engine_em") or record.get("engine_recommended_em"))

        packet = {
            "case_number": index,
            "patient_name": normalize(record.get("patient_name")),
            "encounter_id": normalize(record.get("encounter_id")),
            "date_of_service": normalize(record.get("date_of_service") or record.get("dos")),
            "documented_em": documented_em,
            "recommended_em": recommended_em,
            "em_match_status": normalize(record.get("em_match_status")),
            "modifier_25_status": normalize(record.get("modifier_25_status")),
            "validation_severity": normalize(record.get("validation_severity")),
            "recommendation": normalize(record.get("recommendation")),
            "source_validation_record": record,
            "related_files": [
                {
                    "file": str(path),
                    "file_type": classify_file(path),
                    "match_score": score,
                }
                for score, path in related
            ],
            "evidence_files": evidence_files,
        }

        packet["quality_review"] = summarize_packet_quality(packet)

        packet["adjudication_question"] = (
            "Based on the extracted evidence, determine whether the provider E/M level, "
            "the engine E/M level, both levels, or neither level are defensible."
        )

        packets.append(packet)

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "project_root": str(PROJECT_ROOT),
        "input_validation_file": str(VALIDATION_JSON),
        "total_validation_records": len(records),
        "disagreement_cases": len(disagreement_records),
        "search_directories": [str(path) for path in SEARCH_DIRS],
        "packets": packets,
    }


def write_json(report):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with JSON_OUTPUT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


def write_txt(report):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    lines = []

    lines.append("ADJUDICATION EVIDENCE PACKETS")
    lines.append("=" * 100)
    lines.append(f"Generated:              {report.get('generated_at')}")
    lines.append(f"Project Root:           {report.get('project_root')}")
    lines.append(f"Input Validation File:  {report.get('input_validation_file')}")
    lines.append(f"Total Validation Rows:  {report.get('total_validation_records')}")
    lines.append(f"Disagreement Cases:     {report.get('disagreement_cases')}")
    lines.append("")

    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("This report supports manual adjudication of provider/engine E/M disagreements.")
    lines.append("The current validation rate is concordance, not true provider accuracy.")
    lines.append("These packets are intended to help determine whether the provider, the engine, both,")
    lines.append("or neither are defensible based on available documentation evidence.")
    lines.append("")

    for packet in report.get("packets", []):
        quality = packet.get("quality_review", {})

        lines.append("")
        lines.append("=" * 100)
        lines.append(f"Adjudication Case {packet.get('case_number')}")
        lines.append("=" * 100)
        lines.append(f"Patient:                 {packet.get('patient_name')}")
        lines.append(f"Encounter ID:            {packet.get('encounter_id')}")
        lines.append(f"Date of Service:         {packet.get('date_of_service')}")
        lines.append("")
        lines.append("E/M Disagreement")
        lines.append("-" * 100)
        lines.append(f"Provider documented E/M: {packet.get('documented_em')}")
        lines.append(f"Engine recommended E/M:  {packet.get('recommended_em')}")
        lines.append(f"Match Status:            {packet.get('em_match_status')}")
        lines.append(f"Validation Severity:     {packet.get('validation_severity')}")
        lines.append(f"Modifier 25 Status:      {packet.get('modifier_25_status')}")
        lines.append("")
        lines.append("Original Recommendation")
        lines.append("-" * 100)
        lines.append(packet.get("recommendation") or "No recommendation text found.")
        lines.append("")
        lines.append("Evidence Packet Quality")
        lines.append("-" * 100)
        lines.append(f"Related files found:          {quality.get('related_file_count')}")
        lines.append(f"Evidence files analyzed:      {quality.get('evidence_file_count')}")
        lines.append(f"Total excerpts extracted:     {quality.get('total_excerpt_count')}")
        lines.append(f"Total JSON signals extracted: {quality.get('total_json_signal_count')}")
        lines.append(f"File types found:             {', '.join(quality.get('file_types_found', []))}")
        lines.append(f"Sufficiency:                  {quality.get('sufficiency')}")
        lines.append("")

        lines.append("Related Files")
        lines.append("-" * 100)

        related_files = packet.get("related_files", [])
        if not related_files:
            lines.append("No related files located.")
        else:
            for item in related_files:
                lines.append(f"- [{item.get('file_type')}] score={item.get('match_score')} | {item.get('file')}")

        lines.append("")

        lines.append("Extracted Evidence")
        lines.append("-" * 100)

        evidence_files = packet.get("evidence_files", [])
        if not evidence_files:
            lines.append("No extracted evidence available.")
        else:
            for evidence in evidence_files:
                lines.append("")
                lines.append(f"FILE: {evidence.get('file')}")
                lines.append(f"TYPE: {evidence.get('file_type')}")
                lines.append(f"MATCH SCORE: {evidence.get('match_score')}")
                lines.append("")

                json_signals = evidence.get("json_signals", {})
                if json_signals:
                    lines.append("JSON Signals:")
                    for key, value in list(json_signals.items())[:25]:
                        value_text = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
                        lines.append(f"- {key}: {value_text}")
                    lines.append("")

                excerpts = evidence.get("excerpts", [])
                if excerpts:
                    lines.append("Text Excerpts:")
                    for i, excerpt in enumerate(excerpts[:12], start=1):
                        lines.append("")
                        lines.append(f"Excerpt {i}:")
                        lines.append(excerpt)
                else:
                    lines.append("No useful text excerpts extracted from this file.")

                lines.append("")

        lines.append("Adjudication Question")
        lines.append("-" * 100)
        lines.append(packet.get("adjudication_question"))
        lines.append("")
        lines.append("Manual Adjudication Fields")
        lines.append("-" * 100)
        lines.append("Provider correct / Engine correct / Both defensible / Neither / Insufficient evidence:")
        lines.append("Reason:")
        lines.append("Evidence relied on:")
        lines.append("Calibration note:")
        lines.append("")

    with TXT_OUTPUT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    print("")
    print("Adjudication Evidence Builder")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Input:        {VALIDATION_JSON}")
    print(f"Output Dir:   {OUTPUT_DIR}")
    print("")

    if not VALIDATION_JSON.exists():
        print("ERROR: provider_accuracy_validation.json not found.")
        print(f"Expected: {VALIDATION_JSON}")
        return

    report = build_packets()
    write_json(report)
    write_txt(report)

    print("Summary")
    print("-" * 100)
    print(f"Total validation records: {report.get('total_validation_records')}")
    print(f"Disagreement cases:       {report.get('disagreement_cases')}")
    print("")
    print("Outputs")
    print("-" * 100)
    print(f"JSON: {JSON_OUTPUT}")
    print(f"TXT:  {TXT_OUTPUT}")
    print("")
    print("Next Step")
    print("-" * 100)
    print("Open the TXT file and review whether the extracted evidence is sufficient for adjudication.")
    print("")


if __name__ == "__main__":
    main()