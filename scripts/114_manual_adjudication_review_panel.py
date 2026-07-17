from pathlib import Path
import json
import csv
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

EVIDENCE_JSON = PROJECT_ROOT / "analytics" / "adjudication_evidence" / "adjudication_evidence_packets.json"
ENGINE_CONSENSUS_JSON = PROJECT_ROOT / "analytics" / "adjudication_results" / "adjudication_results.json"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "manual_adjudication"
OUTPUT_JSON = OUTPUT_DIR / "manual_adjudication_results.json"
OUTPUT_CSV = OUTPUT_DIR / "manual_adjudication_results.csv"
OUTPUT_TXT = OUTPUT_DIR / "manual_adjudication_results.txt"


OUTCOME_OPTIONS = {
    "1": "PROVIDER_CORRECT",
    "2": "ENGINE_CORRECT",
    "3": "BOTH_DEFENSIBLE",
    "4": "NEITHER_CORRECT",
    "5": "INSUFFICIENT_EVIDENCE",
    "6": "DEFER_REVIEW",
}


def load_json(path, default=None):
    if default is None:
        default = {}

    if not path.exists():
        return default

    with path.open("r", encoding="utf-8", errors="ignore") as f:
        return json.load(f)


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def text(value):
    if value is None:
        return ""
    return str(value).strip()


def get_evidence_packets():
    data = load_json(EVIDENCE_JSON, default={})

    if isinstance(data, dict) and isinstance(data.get("packets"), list):
        return data["packets"]

    if isinstance(data, list):
        return data

    return []


def get_engine_consensus_results():
    data = load_json(ENGINE_CONSENSUS_JSON, default={})

    results = {}

    if isinstance(data, dict):
        rows = data.get("case_results", [])
    elif isinstance(data, list):
        rows = data
    else:
        rows = []

    for row in rows:
        key = build_case_key(row)
        results[key] = row

    return results


def build_case_key(row):
    encounter_id = text(row.get("encounter_id"))
    patient_name = text(row.get("patient_name"))
    case_number = text(row.get("case_number"))

    if encounter_id:
        return encounter_id

    if patient_name:
        return patient_name.lower()

    return case_number


def extract_best_evidence_summary(packet):
    lines = []

    for evidence_file in packet.get("evidence_files", []):
        file_type = text(evidence_file.get("file_type"))
        file_path = text(evidence_file.get("file"))

        if file_type not in ["audit_findings", "encounter_justification", "modifier_25"]:
            continue

        lines.append("")
        lines.append(f"[{file_type}] {file_path}")

        json_signals = evidence_file.get("json_signals", {})
        if json_signals:
            lines.append("JSON Signals:")
            for key, value in list(json_signals.items())[:10]:
                lines.append(f"- {key}: {value}")

        excerpts = evidence_file.get("excerpts", [])
        if excerpts:
            lines.append("Key Excerpts:")
            for excerpt in excerpts[:6]:
                excerpt_text = str(excerpt).strip()
                if excerpt_text:
                    lines.append(excerpt_text)
                    lines.append("")

    return "\n".join(lines).strip()


def load_existing_results():
    data = load_json(OUTPUT_JSON, default={})

    if not data:
        return {
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "project_root": str(PROJECT_ROOT),
            "input_evidence_file": str(EVIDENCE_JSON),
            "input_engine_consensus_file": str(ENGINE_CONSENSUS_JSON),
            "manual_results": [],
        }

    if "manual_results" not in data:
        data["manual_results"] = []

    return data


def already_adjudicated(existing_data):
    completed = set()

    for row in existing_data.get("manual_results", []):
        if text(row.get("manual_outcome")) and row.get("manual_outcome") != "DEFER_REVIEW":
            completed.add(build_case_key(row))

    return completed


def print_header():
    print("")
    print("Manual Adjudication Review Panel")
    print("=" * 100)
    print(f"Project Root:            {PROJECT_ROOT}")
    print(f"Evidence Packets Input:  {EVIDENCE_JSON}")
    print(f"Engine Consensus Input:  {ENGINE_CONSENSUS_JSON}")
    print(f"Output Dir:              {OUTPUT_DIR}")
    print("")
    print("Purpose")
    print("-" * 100)
    print("This tool captures human adjudication decisions for provider/engine E/M disagreements.")
    print("This is the step that converts concordance and engine-consensus into true validation.")
    print("")
    print("Progress is saved after every case.")
    print("Press Ctrl+C at any time; you can rerun the script later to continue.")
    print("")


def print_case(packet, consensus):
    print("")
    print("=" * 100)
    print(f"Adjudication Case {packet.get('case_number')}: {packet.get('patient_name')}")
    print("=" * 100)
    print(f"Encounter ID:        {packet.get('encounter_id')}")
    print(f"Date of Service:     {packet.get('date_of_service')}")
    print("")
    print("E/M Disagreement")
    print("-" * 100)
    print(f"Provider E/M:        {packet.get('documented_em')}")
    print(f"Engine E/M:          {packet.get('recommended_em')}")
    print(f"Original Status:     {packet.get('em_match_status')}")
    print(f"Modifier 25 Status:  {packet.get('modifier_25_status')}")
    print("")

    if consensus:
        print("Engine Consensus Summary")
        print("-" * 100)
        print(f"Consensus E/M:       {consensus.get('consensus_supported_em')}")
        print(f"Consensus Strength:  {consensus.get('consensus_strength')}")
        print(f"Suggested Outcome:   {consensus.get('adjudication_outcome')}")
        print(f"Confidence:          {consensus.get('confidence')}%")
        print(f"MDM Problems:        {consensus.get('mdm_problems')}")
        print(f"MDM Data:            {consensus.get('mdm_data')}")
        print(f"MDM Risk:            {consensus.get('mdm_risk')}")
        print(f"MDM Overall:         {consensus.get('mdm_overall')}")
        print("")

    print("Original Recommendation")
    print("-" * 100)
    print(packet.get("recommendation") or "No recommendation found.")
    print("")

    quality = packet.get("quality_review", {})
    print("Evidence Quality")
    print("-" * 100)
    print(f"Related Files:       {quality.get('related_file_count')}")
    print(f"Excerpts:            {quality.get('total_excerpt_count')}")
    print(f"JSON Signals:        {quality.get('total_json_signal_count')}")
    print(f"Sufficiency:         {quality.get('sufficiency')}")
    print("")

    print("Core Evidence Summary")
    print("-" * 100)
    evidence_summary = extract_best_evidence_summary(packet)

    if evidence_summary:
        print(evidence_summary[:8000])
        if len(evidence_summary) > 8000:
            print("")
            print("[Evidence truncated in console view. Full evidence remains in Script 112 output.]")
    else:
        print("No core evidence summary available.")

    print("")


def prompt_outcome():
    print("")
    print("Manual Adjudication Decision")
    print("-" * 100)
    print("1. Provider correct")
    print("2. Engine correct")
    print("3. Both defensible")
    print("4. Neither correct")
    print("5. Insufficient evidence")
    print("6. Defer / review later")
    print("")

    while True:
        choice = input("Select 1-6: ").strip()

        if choice in OUTCOME_OPTIONS:
            return OUTCOME_OPTIONS[choice]

        print("Invalid selection. Please enter 1, 2, 3, 4, 5, or 6.")


def prompt_text(label, required=False):
    while True:
        value = input(f"{label}: ").strip()

        if value or not required:
            return value

        print("This field is required.")


def build_manual_result(packet, consensus, outcome):
    provider_correct = outcome in ["PROVIDER_CORRECT", "BOTH_DEFENSIBLE"]
    engine_correct = outcome in ["ENGINE_CORRECT", "BOTH_DEFENSIBLE"]

    reason = prompt_text("Reason", required=True)
    evidence_relied_on = prompt_text("Evidence relied on", required=False)
    calibration_note = prompt_text("Calibration note", required=False)

    result = {
        "adjudicated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "case_number": packet.get("case_number"),
        "patient_name": packet.get("patient_name"),
        "encounter_id": packet.get("encounter_id"),
        "date_of_service": packet.get("date_of_service"),
        "provider_em": packet.get("documented_em"),
        "engine_em": packet.get("recommended_em"),
        "original_match_status": packet.get("em_match_status"),
        "modifier_25_status": packet.get("modifier_25_status"),
        "engine_consensus_em": consensus.get("consensus_supported_em") if consensus else "",
        "engine_consensus_strength": consensus.get("consensus_strength") if consensus else "",
        "engine_suggested_outcome": consensus.get("adjudication_outcome") if consensus else "",
        "manual_outcome": outcome,
        "provider_correct": provider_correct,
        "engine_correct": engine_correct,
        "reason": reason,
        "evidence_relied_on": evidence_relied_on,
        "calibration_note": calibration_note,
    }

    return result


def upsert_result(existing_data, result):
    key = build_case_key(result)

    updated = False
    rows = []

    for row in existing_data.get("manual_results", []):
        if build_case_key(row) == key:
            rows.append(result)
            updated = True
        else:
            rows.append(row)

    if not updated:
        rows.append(result)

    existing_data["manual_results"] = rows
    existing_data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    save_json(OUTPUT_JSON, existing_data)


def summarize_manual_results(rows):
    total = len(rows)

    completed_rows = [
        row for row in rows
        if text(row.get("manual_outcome")) and row.get("manual_outcome") != "DEFER_REVIEW"
    ]

    completed = len(completed_rows)

    provider_correct = sum(1 for row in completed_rows if row.get("provider_correct"))
    engine_correct = sum(1 for row in completed_rows if row.get("engine_correct"))
    both_defensible = sum(1 for row in completed_rows if row.get("manual_outcome") == "BOTH_DEFENSIBLE")
    neither = sum(1 for row in completed_rows if row.get("manual_outcome") == "NEITHER_CORRECT")
    insufficient = sum(1 for row in completed_rows if row.get("manual_outcome") == "INSUFFICIENT_EVIDENCE")
    deferred = sum(1 for row in rows if row.get("manual_outcome") == "DEFER_REVIEW")

    outcome_counts = {}
    for row in rows:
        outcome = row.get("manual_outcome") or "UNKNOWN"
        outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1

    def pct(value):
        if completed == 0:
            return 0.0
        return round((value / completed) * 100, 1)

    return {
        "total_manual_rows": total,
        "completed_adjudications": completed,
        "deferred_cases": deferred,
        "provider_correct_count": provider_correct,
        "engine_correct_count": engine_correct,
        "both_defensible_count": both_defensible,
        "neither_correct_count": neither,
        "insufficient_evidence_count": insufficient,
        "provider_accuracy_percent": pct(provider_correct),
        "engine_accuracy_percent": pct(engine_correct),
        "both_defensible_percent": pct(both_defensible),
        "outcome_counts": outcome_counts,
    }


def write_csv(data):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    rows = data.get("manual_results", [])

    fields = [
        "adjudicated_at",
        "case_number",
        "patient_name",
        "encounter_id",
        "date_of_service",
        "provider_em",
        "engine_em",
        "original_match_status",
        "modifier_25_status",
        "engine_consensus_em",
        "engine_consensus_strength",
        "engine_suggested_outcome",
        "manual_outcome",
        "provider_correct",
        "engine_correct",
        "reason",
        "evidence_relied_on",
        "calibration_note",
    ]

    with OUTPUT_CSV.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()

        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def write_txt(data):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    rows = data.get("manual_results", [])
    summary = summarize_manual_results(rows)

    lines = []

    lines.append("MANUAL ADJUDICATION RESULTS")
    lines.append("=" * 100)
    lines.append(f"Created:     {data.get('created_at')}")
    lines.append(f"Updated:     {data.get('updated_at')}")
    lines.append(f"Project:     {data.get('project_root')}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append("This report contains human adjudication decisions for provider/engine disagreements.")
    lines.append("This is the true validation layer, separate from provider/engine concordance and")
    lines.append("separate from engine-consensus scoring.")
    lines.append("")

    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Total manual rows:              {summary.get('total_manual_rows')}")
    lines.append(f"Completed adjudications:        {summary.get('completed_adjudications')}")
    lines.append(f"Deferred cases:                 {summary.get('deferred_cases')}")
    lines.append(f"Provider correct count:         {summary.get('provider_correct_count')}")
    lines.append(f"Engine correct count:           {summary.get('engine_correct_count')}")
    lines.append(f"Both defensible count:          {summary.get('both_defensible_count')}")
    lines.append(f"Neither correct count:          {summary.get('neither_correct_count')}")
    lines.append(f"Insufficient evidence count:    {summary.get('insufficient_evidence_count')}")
    lines.append("")
    lines.append(f"Provider accuracy percent:      {summary.get('provider_accuracy_percent')}%")
    lines.append(f"Engine accuracy percent:        {summary.get('engine_accuracy_percent')}%")
    lines.append(f"Both defensible percent:        {summary.get('both_defensible_percent')}%")
    lines.append("")

    lines.append("Outcome Counts")
    lines.append("-" * 100)
    for outcome, count in summary.get("outcome_counts", {}).items():
        lines.append(f"{outcome}: {count}")
    lines.append("")

    for row in rows:
        lines.append("")
        lines.append("=" * 100)
        lines.append(f"Case {row.get('case_number')}: {row.get('patient_name')}")
        lines.append("=" * 100)
        lines.append(f"Encounter ID:             {row.get('encounter_id')}")
        lines.append(f"Date of Service:          {row.get('date_of_service')}")
        lines.append(f"Provider E/M:             {row.get('provider_em')}")
        lines.append(f"Engine E/M:               {row.get('engine_em')}")
        lines.append(f"Original Status:          {row.get('original_match_status')}")
        lines.append(f"Modifier 25:              {row.get('modifier_25_status')}")
        lines.append("")
        lines.append("Engine Consensus")
        lines.append("-" * 100)
        lines.append(f"Consensus E/M:            {row.get('engine_consensus_em')}")
        lines.append(f"Consensus Strength:       {row.get('engine_consensus_strength')}")
        lines.append(f"Engine Suggested Outcome: {row.get('engine_suggested_outcome')}")
        lines.append("")
        lines.append("Manual Adjudication")
        lines.append("-" * 100)
        lines.append(f"Manual Outcome:           {row.get('manual_outcome')}")
        lines.append(f"Provider Correct:         {row.get('provider_correct')}")
        lines.append(f"Engine Correct:           {row.get('engine_correct')}")
        lines.append("")
        lines.append("Reason")
        lines.append("-" * 100)
        lines.append(row.get("reason") or "")
        lines.append("")
        lines.append("Evidence Relied On")
        lines.append("-" * 100)
        lines.append(row.get("evidence_relied_on") or "")
        lines.append("")
        lines.append("Calibration Note")
        lines.append("-" * 100)
        lines.append(row.get("calibration_note") or "")

    with OUTPUT_TXT.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def rebuild_outputs(data):
    save_json(OUTPUT_JSON, data)
    write_csv(data)
    write_txt(data)


def main():
    print_header()

    packets = get_evidence_packets()

    if not packets:
        print("ERROR: No evidence packets found.")
        print(f"Expected: {EVIDENCE_JSON}")
        return

    consensus_results = get_engine_consensus_results()
    existing_data = load_existing_results()
    completed = already_adjudicated(existing_data)

    print("Loaded")
    print("-" * 100)
    print(f"Evidence packets:      {len(packets)}")
    print(f"Consensus results:     {len(consensus_results)}")
    print(f"Completed cases:       {len(completed)}")
    print("")

    try:
        for packet in packets:
            key = build_case_key(packet)

            if key in completed:
                continue

            consensus = consensus_results.get(key, {})

            print_case(packet, consensus)
            outcome = prompt_outcome()

            result = build_manual_result(packet, consensus, outcome)
            upsert_result(existing_data, result)
            rebuild_outputs(existing_data)

            print("")
            print("Saved.")
            print(f"JSON: {OUTPUT_JSON}")
            print(f"TXT:  {OUTPUT_TXT}")
            print("")

            if outcome == "DEFER_REVIEW":
                print("Case deferred. It will remain available for future review.")

    except KeyboardInterrupt:
        print("")
        print("Interrupted by user.")
        print("Progress already saved through the last completed case.")
        print("")

    rebuild_outputs(existing_data)

    summary = summarize_manual_results(existing_data.get("manual_results", []))

    print("")
    print("Manual Adjudication Summary")
    print("=" * 100)
    print(f"Completed adjudications:     {summary.get('completed_adjudications')}")
    print(f"Deferred cases:              {summary.get('deferred_cases')}")
    print(f"Provider correct count:      {summary.get('provider_correct_count')}")
    print(f"Engine correct count:        {summary.get('engine_correct_count')}")
    print(f"Provider accuracy percent:   {summary.get('provider_accuracy_percent')}%")
    print(f"Engine accuracy percent:     {summary.get('engine_accuracy_percent')}%")
    print("")
    print("Outputs")
    print("-" * 100)
    print(f"JSON: {OUTPUT_JSON}")
    print(f"CSV:  {OUTPUT_CSV}")
    print(f"TXT:  {OUTPUT_TXT}")
    print("")


if __name__ == "__main__":
    main()