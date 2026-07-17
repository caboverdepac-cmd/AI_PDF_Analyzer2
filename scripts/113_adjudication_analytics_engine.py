from pathlib import Path
import json
import csv
import re
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_JSON = PROJECT_ROOT / "analytics" / "adjudication_evidence" / "adjudication_evidence_packets.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "adjudication_results"
OUTPUT_JSON = OUTPUT_DIR / "adjudication_results.json"
OUTPUT_CSV = OUTPUT_DIR / "adjudication_results.csv"
OUTPUT_TXT = OUTPUT_DIR / "adjudication_results.txt"


ESTABLISHED_CODES = {
    "99211": 1,
    "99212": 2,
    "99213": 3,
    "99214": 4,
    "99215": 5,
}

NEW_CODES = {
    "99202": 2,
    "99203": 3,
    "99204": 4,
    "99205": 5,
}

LEVEL_TO_ESTABLISHED_CODE = {
    1: "99211",
    2: "99212",
    3: "99213",
    4: "99214",
    5: "99215",
}

LEVEL_TO_NEW_CODE = {
    2: "99202",
    3: "99203",
    4: "99204",
    5: "99205",
}


MDM_RANKS = {
    "NONE": 0,
    "MINIMAL": 1,
    "STRAIGHTFORWARD": 1,
    "LOW": 2,
    "LIMITED": 2,
    "MODERATE": 3,
    "HIGH": 4,
}


def safe_json_load(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing required input file: {path}")

    with path.open("r", encoding="utf-8", errors="ignore") as f:
        return json.load(f)


def text(value):
    if value is None:
        return ""
    return str(value).strip()


def code(value):
    match = re.search(r"\b99\d{3}\b", text(value))
    if match:
        return match.group(0)
    return ""


def code_family(em_code):
    em_code = code(em_code)

    if em_code in ESTABLISHED_CODES:
        return "established"

    if em_code in NEW_CODES:
        return "new"

    return "unknown"


def code_level(em_code):
    em_code = code(em_code)

    if em_code in ESTABLISHED_CODES:
        return ESTABLISHED_CODES[em_code]

    if em_code in NEW_CODES:
        return NEW_CODES[em_code]

    return 0


def level_to_code(level, family):
    if family == "new":
        return LEVEL_TO_NEW_CODE.get(level, "")
    return LEVEL_TO_ESTABLISHED_CODE.get(level, "")


def normalize_mdm(value):
    value = text(value).upper()

    if "HIGH" in value:
        return "HIGH"
    if "MODERATE" in value:
        return "MODERATE"
    if "LOW" in value:
        return "LOW"
    if "LIMITED" in value:
        return "LIMITED"
    if "MINIMAL" in value:
        return "MINIMAL"
    if "STRAIGHTFORWARD" in value:
        return "MINIMAL"
    if "NONE" in value or "NOT IDENTIFIED" in value:
        return "NONE"

    return ""


def mdm_rank(value):
    return MDM_RANKS.get(normalize_mdm(value), 0)


def rank_to_mdm(rank):
    if rank >= 4:
        return "HIGH"
    if rank == 3:
        return "MODERATE"
    if rank == 2:
        return "LOW"
    if rank == 1:
        return "MINIMAL"
    return ""


def mdm_to_level(mdm, family):
    mdm = normalize_mdm(mdm)

    if family == "new":
        if mdm == "HIGH":
            return 5
        if mdm == "MODERATE":
            return 4
        if mdm == "LOW":
            return 3
        if mdm in ["MINIMAL", "STRAIGHTFORWARD"]:
            return 2

    if mdm == "HIGH":
        return 5
    if mdm == "MODERATE":
        return 4
    if mdm == "LOW":
        return 3
    if mdm in ["MINIMAL", "STRAIGHTFORWARD"]:
        return 2

    return 0


def get_packets(source):
    if isinstance(source, dict) and isinstance(source.get("packets"), list):
        return source["packets"]

    if isinstance(source, list):
        return source

    return []


def collect_json_signals(packet):
    signals = {}

    for evidence_file in packet.get("evidence_files", []):
        file_type = evidence_file.get("file_type", "")
        file_path = evidence_file.get("file", "")

        for key, value in evidence_file.get("json_signals", {}).items():
            full_key = f"{file_type}:{key}"
            signals[full_key] = value

            simple_key = str(key).split(".")[-1]
            if simple_key not in signals:
                signals[simple_key] = value

        if "manifest" in file_path.lower():
            for key, value in evidence_file.get("json_signals", {}).items():
                signals[f"manifest:{key}"] = value

        if "audit_findings" in file_path.lower():
            for key, value in evidence_file.get("json_signals", {}).items():
                signals[f"audit:{key}"] = value

    return signals


def collect_all_excerpts(packet):
    chunks = []

    for evidence_file in packet.get("evidence_files", []):
        file_label = f"{evidence_file.get('file_type', '')} | {evidence_file.get('file', '')}"
        chunks.append(file_label)

        for excerpt in evidence_file.get("excerpts", []):
            chunks.append(str(excerpt))

    return "\n".join(chunks)


def find_first_mdm_line(text_block, label):
    pattern = rf"{label}\s*:\s*(None identified|Minimal|Limited|Low|Moderate|High)"
    match = re.search(pattern, text_block, re.IGNORECASE)

    if match:
        return normalize_mdm(match.group(1))

    return ""


def extract_structured_mdm(packet):
    signals = collect_json_signals(packet)
    excerpts = collect_all_excerpts(packet)

    result = {
        "problems": "",
        "data": "",
        "risk": "",
        "overall": "",
        "recommended_em_from_audit": "",
        "recommended_em_from_justification": "",
        "recommended_em_from_manifest": "",
        "source": "",
        "warnings": [],
    }

    for key, value in signals.items():
        key_lower = str(key).lower()

        if "recommended_em" in key_lower and not result["recommended_em_from_audit"]:
            result["recommended_em_from_audit"] = code(value)

        if "summary.recommended_em" in key_lower or "manifest:summary.recommended_em" in key_lower:
            result["recommended_em_from_manifest"] = code(value)

        if key_lower.endswith("mdm") or "mdm_overall" in key_lower or key_lower.endswith("mdm_overall"):
            possible = normalize_mdm(value)
            if possible and not result["overall"]:
                result["overall"] = possible
                result["source"] = f"json_signal:{key}"

    justification_match = re.search(r"Recommended E/M CPT:\s*(99\d{3})", excerpts, re.IGNORECASE)
    if justification_match:
        result["recommended_em_from_justification"] = justification_match.group(1)

    result["problems"] = find_first_mdm_line(excerpts, "Problems")
    result["data"] = find_first_mdm_line(excerpts, "Data")
    result["risk"] = find_first_mdm_line(excerpts, "Risk")
    direct_overall = find_first_mdm_line(excerpts, "Overall")

    if direct_overall:
        result["overall"] = direct_overall
        result["source"] = "encounter_justification_mdm_assessment"

    if not result["overall"]:
        result["overall"] = derive_mdm_by_two_of_three(
            result["problems"],
            result["data"],
            result["risk"],
        )
        if result["overall"]:
            result["source"] = "derived_two_of_three"

    if result["recommended_em_from_audit"] and result["recommended_em_from_justification"]:
        if result["recommended_em_from_audit"] != result["recommended_em_from_justification"]:
            result["warnings"].append(
                "Audit finding recommended E/M and encounter justification recommended E/M disagree."
            )

    return result


def derive_mdm_by_two_of_three(problems, data, risk):
    ranks = [
        mdm_rank(problems),
        mdm_rank(data),
        mdm_rank(risk),
    ]

    ranks = [rank for rank in ranks if rank > 0]

    if not ranks:
        return ""

    ranks.sort(reverse=True)

    if len(ranks) >= 2:
        return rank_to_mdm(ranks[1])

    return rank_to_mdm(ranks[0])


def determine_supported_codes(packet, mdm):
    provider = code(packet.get("documented_em"))
    engine = code(packet.get("recommended_em"))

    family = code_family(provider)
    if family == "unknown":
        family = code_family(engine)

    supported_from_mdm = ""
    if mdm.get("overall"):
        supported_level = mdm_to_level(mdm.get("overall"), family)
        supported_from_mdm = level_to_code(supported_level, family)

    supported_from_audit = mdm.get("recommended_em_from_audit")
    supported_from_justification = mdm.get("recommended_em_from_justification")
    supported_from_manifest = mdm.get("recommended_em_from_manifest")

    votes = []

    for source, value in [
        ("mdm", supported_from_mdm),
        ("audit", supported_from_audit),
        ("justification", supported_from_justification),
        ("manifest", supported_from_manifest),
    ]:
        value = code(value)
        if value:
            votes.append({"source": source, "code": value})

    vote_counts = {}
    for vote in votes:
        vote_counts[vote["code"]] = vote_counts.get(vote["code"], 0) + 1

    consensus_code = ""
    consensus_strength = "NONE"

    if vote_counts:
        sorted_votes = sorted(vote_counts.items(), key=lambda item: item[1], reverse=True)
        consensus_code = sorted_votes[0][0]
        top_count = sorted_votes[0][1]

        if top_count >= 3:
            consensus_strength = "STRONG"
        elif top_count == 2:
            consensus_strength = "MODERATE"
        else:
            consensus_strength = "WEAK"

    return {
        "family": family,
        "supported_from_mdm": supported_from_mdm,
        "supported_from_audit": supported_from_audit,
        "supported_from_justification": supported_from_justification,
        "supported_from_manifest": supported_from_manifest,
        "votes": votes,
        "vote_counts": vote_counts,
        "consensus_code": consensus_code,
        "consensus_strength": consensus_strength,
    }


def determine_defensibility(provider, engine, support):
    provider = code(provider)
    engine = code(engine)

    consensus = code(support.get("consensus_code"))
    strength = support.get("consensus_strength")

    supported_values = set()
    for field in [
        "supported_from_mdm",
        "supported_from_audit",
        "supported_from_justification",
        "supported_from_manifest",
    ]:
        value = code(support.get(field))
        if value:
            supported_values.add(value)

    provider_supported = provider in supported_values
    engine_supported = engine in supported_values

    if not consensus:
        return {
            "outcome": "INSUFFICIENT_EVIDENCE",
            "provider_correct": False,
            "engine_correct": False,
            "both_defensible": False,
            "confidence": 30,
            "reason": "No reliable supported E/M code could be determined from structured evidence.",
        }

    if provider_supported and engine_supported:
        return {
            "outcome": "BOTH_DEFENSIBLE",
            "provider_correct": True,
            "engine_correct": True,
            "both_defensible": True,
            "confidence": 75,
            "reason": "Both provider and engine E/M levels appear in structured support sources.",
        }

    if provider == consensus and engine != consensus:
        confidence = 90 if strength == "STRONG" else 80 if strength == "MODERATE" else 65
        return {
            "outcome": "PROVIDER_CORRECT",
            "provider_correct": True,
            "engine_correct": False,
            "both_defensible": False,
            "confidence": confidence,
            "reason": "Provider E/M matches the structured evidence consensus.",
        }

    if engine == consensus and provider != consensus:
        confidence = 90 if strength == "STRONG" else 80 if strength == "MODERATE" else 65
        return {
            "outcome": "ENGINE_CORRECT",
            "provider_correct": False,
            "engine_correct": True,
            "both_defensible": False,
            "confidence": confidence,
            "reason": "Engine E/M matches the structured evidence consensus.",
        }

    if provider_supported and not engine_supported:
        return {
            "outcome": "PROVIDER_DEFENSIBLE_REVIEW",
            "provider_correct": True,
            "engine_correct": False,
            "both_defensible": False,
            "confidence": 70,
            "reason": "Provider E/M is supported by at least one structured source, but not by consensus.",
        }

    if engine_supported and not provider_supported:
        return {
            "outcome": "ENGINE_DEFENSIBLE_REVIEW",
            "provider_correct": False,
            "engine_correct": True,
            "both_defensible": False,
            "confidence": 70,
            "reason": "Engine E/M is supported by at least one structured source, but not by consensus.",
        }

    provider_level = code_level(provider)
    engine_level = code_level(engine)
    consensus_level = code_level(consensus)

    if provider_level and engine_level and consensus_level:
        provider_distance = abs(provider_level - consensus_level)
        engine_distance = abs(engine_level - consensus_level)

        if provider_distance == engine_distance:
            return {
                "outcome": "NEITHER_CLEARLY_CORRECT",
                "provider_correct": False,
                "engine_correct": False,
                "both_defensible": False,
                "confidence": 50,
                "reason": "Neither code matches consensus and both are equally distant.",
            }

        if provider_distance < engine_distance:
            return {
                "outcome": "PROVIDER_CLOSER_REVIEW",
                "provider_correct": True,
                "engine_correct": False,
                "both_defensible": False,
                "confidence": 60,
                "reason": "Neither code matches consensus, but provider is closer.",
            }

        return {
            "outcome": "ENGINE_CLOSER_REVIEW",
            "provider_correct": False,
            "engine_correct": True,
            "both_defensible": False,
            "confidence": 60,
            "reason": "Neither code matches consensus, but engine is closer.",
        }

    return {
        "outcome": "INSUFFICIENT_EVIDENCE",
        "provider_correct": False,
        "engine_correct": False,
        "both_defensible": False,
        "confidence": 30,
        "reason": "Unable to compare provider, engine, and structured consensus reliably.",
    }


def detect_modifier_25(packet):
    status = text(packet.get("modifier_25_status")).upper()
    excerpts = collect_all_excerpts(packet).upper()

    if "UNSUPPORTED" in status or "NOT SUPPORTED" in status:
        return "NOT_SUPPORTED"

    if "SUPPORTED" in status and "UNSUPPORTED" not in status:
        return "SUPPORTED"

    if "REVIEW" in status:
        return "REVIEW"

    if "RECOMMENDATION: NOT SUPPORTED" in excerpts:
        return "NOT_SUPPORTED"

    if "RECOMMENDATION: SUPPORTED" in excerpts:
        return "SUPPORTED"

    if "RECOMMENDATION: REVIEW" in excerpts:
        return "REVIEW"

    return "UNKNOWN"


def build_case_result(packet):
    provider = code(packet.get("documented_em"))
    engine = code(packet.get("recommended_em"))

    mdm = extract_structured_mdm(packet)
    support = determine_supported_codes(packet, mdm)
    adjudication = determine_defensibility(provider, engine, support)

    result = {
        "case_number": packet.get("case_number"),
        "patient_name": packet.get("patient_name"),
        "encounter_id": packet.get("encounter_id"),
        "date_of_service": packet.get("date_of_service"),
        "provider_em": provider,
        "engine_em": engine,
        "em_family": support.get("family"),
        "mdm_problems": mdm.get("problems"),
        "mdm_data": mdm.get("data"),
        "mdm_risk": mdm.get("risk"),
        "mdm_overall": mdm.get("overall"),
        "mdm_source": mdm.get("source"),
        "supported_from_mdm": support.get("supported_from_mdm"),
        "supported_from_audit": support.get("supported_from_audit"),
        "supported_from_justification": support.get("supported_from_justification"),
        "supported_from_manifest": support.get("supported_from_manifest"),
        "consensus_supported_em": support.get("consensus_code"),
        "consensus_strength": support.get("consensus_strength"),
        "vote_counts": support.get("vote_counts"),
        "modifier_25_status": detect_modifier_25(packet),
        "original_match_status": packet.get("em_match_status"),
        "validation_severity": packet.get("validation_severity"),
        "adjudication_outcome": adjudication.get("outcome"),
        "provider_correct": adjudication.get("provider_correct"),
        "engine_correct": adjudication.get("engine_correct"),
        "both_defensible": adjudication.get("both_defensible"),
        "confidence": adjudication.get("confidence"),
        "reason": adjudication.get("reason"),
        "warnings": mdm.get("warnings", []),
        "related_file_count": packet.get("quality_review", {}).get("related_file_count"),
        "evidence_sufficiency": packet.get("quality_review", {}).get("sufficiency"),
    }

    return result


def summarize(results):
    total = len(results)

    provider_correct = sum(1 for row in results if row.get("provider_correct"))
    engine_correct = sum(1 for row in results if row.get("engine_correct"))
    both_defensible = sum(1 for row in results if row.get("both_defensible"))
    insufficient = sum(1 for row in results if row.get("adjudication_outcome") == "INSUFFICIENT_EVIDENCE")
    neither = sum(1 for row in results if row.get("adjudication_outcome") == "NEITHER_CLEARLY_CORRECT")

    outcome_counts = {}
    for row in results:
        outcome = row.get("adjudication_outcome") or "UNKNOWN"
        outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1

    def pct(count):
        if total == 0:
            return 0.0
        return round((count / total) * 100, 1)

    return {
        "total_disagreement_cases": total,
        "provider_correct_count": provider_correct,
        "engine_correct_count": engine_correct,
        "both_defensible_count": both_defensible,
        "neither_clearly_correct_count": neither,
        "insufficient_evidence_count": insufficient,
        "provider_accuracy_estimate_percent": pct(provider_correct),
        "engine_accuracy_estimate_percent": pct(engine_correct),
        "both_defensible_percent": pct(both_defensible),
        "outcome_counts": outcome_counts,
    }


def write_json(report):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)


def write_csv(results):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    fields = [
        "case_number",
        "patient_name",
        "encounter_id",
        "date_of_service",
        "provider_em",
        "engine_em",
        "em_family",
        "mdm_problems",
        "mdm_data",
        "mdm_risk",
        "mdm_overall",
        "mdm_source",
        "supported_from_mdm",
        "supported_from_audit",
        "supported_from_justification",
        "supported_from_manifest",
        "consensus_supported_em",
        "consensus_strength",
        "modifier_25_status",
        "original_match_status",
        "validation_severity",
        "adjudication_outcome",
        "provider_correct",
        "engine_correct",
        "both_defensible",
        "confidence",
        "reason",
        "warnings",
        "related_file_count",
        "evidence_sufficiency",
    ]

    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()

        for row in results:
            writable = dict(row)
            writable["warnings"] = "; ".join(row.get("warnings", []))
            writer.writerow({field: writable.get(field, "") for field in fields})


def write_txt(report):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    summary = report.get("summary", {})
    results = report.get("case_results", [])

    lines = []

    lines.append("STRUCTURED ADJUDICATION ANALYTICS RESULTS")
    lines.append("=" * 100)
    lines.append(f"Generated: {report.get('generated_at')}")
    lines.append(f"Input:     {report.get('input_file')}")
    lines.append("")

    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("This report performs conservative adjudication of provider/engine E/M disagreements.")
    lines.append("It uses structured evidence votes from audit findings, encounter justification reports,")
    lines.append("manifest summaries, and extracted MDM assessment rather than relying only on text snippets.")
    lines.append("")

    lines.append("Guardrail")
    lines.append("-" * 100)
    lines.append("This is an automated adjudication aid. It is not a final billing determination.")
    lines.append("Cases marked REVIEW, DEFENSIBLE_REVIEW, CLOSER_REVIEW, or low confidence should be")
    lines.append("reviewed manually before inclusion in provider calibration metrics.")
    lines.append("")

    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Total disagreement cases:       {summary.get('total_disagreement_cases')}")
    lines.append(f"Provider correct count:         {summary.get('provider_correct_count')}")
    lines.append(f"Engine correct count:           {summary.get('engine_correct_count')}")
    lines.append(f"Both defensible count:          {summary.get('both_defensible_count')}")
    lines.append(f"Neither clearly correct count:  {summary.get('neither_clearly_correct_count')}")
    lines.append(f"Insufficient evidence count:    {summary.get('insufficient_evidence_count')}")
    lines.append("")
    lines.append(f"Provider accuracy estimate:     {summary.get('provider_accuracy_estimate_percent')}%")
    lines.append(f"Engine accuracy estimate:       {summary.get('engine_accuracy_estimate_percent')}%")
    lines.append(f"Both defensible percent:        {summary.get('both_defensible_percent')}%")
    lines.append("")

    lines.append("Outcome Counts")
    lines.append("-" * 100)
    for outcome, count in summary.get("outcome_counts", {}).items():
        lines.append(f"{outcome}: {count}")
    lines.append("")

    for row in results:
        lines.append("")
        lines.append("=" * 100)
        lines.append(f"Adjudication Case {row.get('case_number')}: {row.get('patient_name')}")
        lines.append("=" * 100)
        lines.append(f"Encounter ID:       {row.get('encounter_id')}")
        lines.append(f"Date of Service:    {row.get('date_of_service')}")
        lines.append("")

        lines.append("E/M Comparison")
        lines.append("-" * 100)
        lines.append(f"Provider E/M:       {row.get('provider_em')}")
        lines.append(f"Engine E/M:         {row.get('engine_em')}")
        lines.append(f"Consensus E/M:      {row.get('consensus_supported_em')}")
        lines.append(f"Consensus Strength: {row.get('consensus_strength')}")
        lines.append(f"E/M Family:         {row.get('em_family')}")
        lines.append("")

        lines.append("Structured Evidence Votes")
        lines.append("-" * 100)
        lines.append(f"MDM-derived E/M:          {row.get('supported_from_mdm')}")
        lines.append(f"Audit finding E/M:        {row.get('supported_from_audit')}")
        lines.append(f"Justification E/M:        {row.get('supported_from_justification')}")
        lines.append(f"Manifest summary E/M:     {row.get('supported_from_manifest')}")
        lines.append(f"Vote counts:              {row.get('vote_counts')}")
        lines.append("")

        lines.append("Extracted MDM")
        lines.append("-" * 100)
        lines.append(f"Problems:           {row.get('mdm_problems')}")
        lines.append(f"Data:               {row.get('mdm_data')}")
        lines.append(f"Risk:               {row.get('mdm_risk')}")
        lines.append(f"Overall:            {row.get('mdm_overall')}")
        lines.append(f"MDM Source:         {row.get('mdm_source')}")
        lines.append("")

        lines.append("Adjudication Result")
        lines.append("-" * 100)
        lines.append(f"Outcome:            {row.get('adjudication_outcome')}")
        lines.append(f"Provider correct:   {row.get('provider_correct')}")
        lines.append(f"Engine correct:     {row.get('engine_correct')}")
        lines.append(f"Both defensible:    {row.get('both_defensible')}")
        lines.append(f"Confidence:         {row.get('confidence')}%")
        lines.append(f"Modifier 25:        {row.get('modifier_25_status')}")
        lines.append("")

        lines.append("Reason")
        lines.append("-" * 100)
        lines.append(row.get("reason") or "")
        lines.append("")

        if row.get("warnings"):
            lines.append("Warnings")
            lines.append("-" * 100)
            for warning in row.get("warnings", []):
                lines.append(f"- {warning}")
            lines.append("")

        lines.append("Evidence Quality")
        lines.append("-" * 100)
        lines.append(f"Related files:      {row.get('related_file_count')}")
        lines.append(f"Sufficiency:        {row.get('evidence_sufficiency')}")
        lines.append("")

    with OUTPUT_TXT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    print("")
    print("Structured Adjudication Analytics Engine")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Input:        {INPUT_JSON}")
    print(f"Output Dir:   {OUTPUT_DIR}")
    print("")

    source = safe_json_load(INPUT_JSON)
    packets = get_packets(source)

    if not packets:
        print("ERROR: No adjudication evidence packets found.")
        return

    results = [build_case_result(packet) for packet in packets]
    summary = summarize(results)

    report = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "project_root": str(PROJECT_ROOT),
        "input_file": str(INPUT_JSON),
        "summary": summary,
        "case_results": results,
    }

    write_json(report)
    write_csv(results)
    write_txt(report)

    print("Summary")
    print("-" * 100)
    print(f"Total disagreement cases:      {summary.get('total_disagreement_cases')}")
    print(f"Provider correct count:        {summary.get('provider_correct_count')}")
    print(f"Engine correct count:          {summary.get('engine_correct_count')}")
    print(f"Both defensible count:         {summary.get('both_defensible_count')}")
    print(f"Insufficient evidence count:   {summary.get('insufficient_evidence_count')}")
    print("")
    print(f"Provider accuracy estimate:    {summary.get('provider_accuracy_estimate_percent')}%")
    print(f"Engine accuracy estimate:      {summary.get('engine_accuracy_estimate_percent')}%")
    print("")
    print("Outputs")
    print("-" * 100)
    print(f"JSON: {OUTPUT_JSON}")
    print(f"CSV:  {OUTPUT_CSV}")
    print(f"TXT:  {OUTPUT_TXT}")
    print("")


if __name__ == "__main__":
    main()