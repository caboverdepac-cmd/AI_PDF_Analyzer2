import json
import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent

PROVIDER_SUMMARY_DIR = PROJECT_ROOT / "output" / "provider_action_summaries"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_reasoning_summaries"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write_text(path: Path, text: str):
    path.write_text(text, encoding="utf-8")


def find_latest_provider_summary():
    candidates = list(PROVIDER_SUMMARY_DIR.rglob("provider_action_summary.txt"))
    candidates += list(PROVIDER_SUMMARY_DIR.rglob("*provider_action_summary*.txt"))

    if not candidates:
        fallback = PROJECT_ROOT / "provider_action_summary.txt"
        if fallback.exists():
            return fallback
        raise FileNotFoundError("No provider_action_summary.txt file found.")

    return max(candidates, key=lambda p: p.stat().st_mtime)


def extract_header_value(text: str, label: str):
    pattern = rf"^{re.escape(label)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def parse_action_items(summary_text: str):
    parts = re.split(r"\nAction Item\s+\d+:\s+", summary_text)
    items = []

    for part in parts[1:]:
        first_line, _, body = part.partition("\n")
        patient_name = first_line.strip()

        item = {
            "patient_name": patient_name,
            "encounter_id": extract_header_value(body, "Encounter ID"),
            "note_id": extract_header_value(body, "Note ID"),
            "dob": extract_header_value(body, "DOB"),
            "dos": extract_header_value(body, "DOS"),
            "account": extract_header_value(body, "Account"),
            "documented_em": extract_header_value(body, "Documented E/M"),
            "recommended_em": extract_header_value(body, "Recommended E/M"),
            "documented_cpts": extract_header_value(body, "Documented CPTs"),
            "recommended_cpts": extract_header_value(body, "Recommended CPTs"),
            "mdm_overall": extract_header_value(body, "MDM Overall"),
            "modifier_25": extract_header_value(body, "Modifier 25"),
            "change_type": extract_header_value(body, "Change Type"),
            "reason": extract_header_value(body, "Reason"),
            "manifest_path": "",
            "raw_body": body,
        }

        manifest_match = re.search(r"Manifest:\s*(.+\.json)", body)
        if manifest_match:
            item["manifest_path"] = manifest_match.group(1).strip()

        items.append(item)

    return items


def load_manifest(path_text: str):
    if not path_text:
        return {}

    path = Path(path_text)
    if not path.exists():
        return {
            "_manifest_load_error": f"Manifest not found: {path_text}"
        }

    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            return json.load(f)
    except Exception as exc:
        return {
            "_manifest_load_error": f"Manifest could not be loaded: {exc}"
        }


def flatten_manifest_strings(data, max_items=80):
    results = []

    def walk(value, prefix=""):
        if len(results) >= max_items:
            return

        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{prefix}.{k}" if prefix else str(k))
        elif isinstance(value, list):
            for idx, v in enumerate(value):
                walk(v, f"{prefix}[{idx}]")
        else:
            if value is None:
                return
            text = str(value).strip()
            if not text:
                return
            if len(text) > 300:
                text = text[:300] + "..."
            results.append((prefix, text))

    walk(data)
    return results


def find_manifest_clues(manifest):
    clues = {
        "diagnoses": [],
        "orders": [],
        "medications": [],
        "procedures": [],
        "mdm": [],
        "modifier": [],
        "problems": [],
        "risk": [],
        "data": [],
    }

    flat = flatten_manifest_strings(manifest, max_items=200)

    for key, value in flat:
        lower_key = key.lower()
        lower_value = value.lower()
        combined = f"{lower_key} {lower_value}"

        if any(term in combined for term in ["diagnosis", "diagnoses", "icd"]):
            clues["diagnoses"].append(value)

        if any(term in combined for term in ["order", "ordered", "ct", "mri", "ultrasound", "audiogram", "tympanometry", "barium"]):
            clues["orders"].append(value)

        if any(term in combined for term in ["medication", "prescription", "rx", "augmentin", "fluticasone", "omeprazole", "famotidine", "spray"]):
            clues["medications"].append(value)

        if any(term in combined for term in ["procedure", "cpt", "31575", "31231", "92504", "69210", "92567"]):
            clues["procedures"].append(value)

        if "mdm" in combined or "medical decision" in combined:
            clues["mdm"].append(value)

        if "modifier" in combined or "-25" in combined:
            clues["modifier"].append(value)

        if any(term in combined for term in ["problem", "chronic", "acute", "stable", "worsening", "new"]):
            clues["problems"].append(value)

        if any(term in combined for term in ["risk", "surgery", "malignancy", "complication", "adverse", "side effect"]):
            clues["risk"].append(value)

        if any(term in combined for term in ["review", "reviewed", "independent", "outside", "record", "test"]):
            clues["data"].append(value)

    for key in clues:
        deduped = []
        seen = set()
        for item in clues[key]:
            normalized = item.lower()
            if normalized not in seen:
                seen.add(normalized)
                deduped.append(item)
        clues[key] = deduped[:8]

    return clues


def em_family(code: str):
    code = str(code or "").strip()
    if code in {"99202", "99203", "99204", "99205"}:
        return "new"
    if code in {"99212", "99213", "99214", "99215"}:
        return "established"
    return "unknown"


def code_level(code: str):
    try:
        return int(str(code).strip()[-1])
    except Exception:
        return None


def describe_em_change(documented, recommended):
    doc_level = code_level(documented)
    rec_level = code_level(recommended)

    if not documented or not recommended:
        return "The documented and recommended E/M levels could not be fully compared."

    if documented == recommended:
        return f"The documented E/M code {documented} matches the current recommended E/M code {recommended}."

    if doc_level is not None and rec_level is not None:
        if rec_level > doc_level:
            return f"The documented E/M code {documented} appears lower than the recommended E/M code {recommended}, suggesting possible undercoding."
        if rec_level < doc_level:
            return f"The documented E/M code {documented} appears higher than the recommended E/M code {recommended}, suggesting possible overcoding or need for compliance review."

    return f"The documented E/M code {documented} differs from the recommended E/M code {recommended}."


def mdm_reasoning(item, clues):
    mdm = (item.get("mdm_overall") or "").upper()

    if mdm == "HIGH":
        base = "The extracted MDM level is HIGH. High-level MDM generally requires documentation supporting high complexity in at least two of the major MDM elements: problems addressed, data reviewed or ordered, and risk of management."
    elif mdm == "MODERATE":
        base = "The extracted MDM level is MODERATE. Moderate MDM is generally supported when the note documents a meaningful combination of active problems, data review or diagnostic testing, prescription management, diagnostic uncertainty, or elevated management risk."
    elif mdm == "LOW":
        base = "The extracted MDM level is LOW. Low MDM is generally consistent with stable or uncomplicated problems, limited data, and low-risk management."
    elif mdm == "STRAIGHTFORWARD":
        base = "The extracted MDM level is STRAIGHTFORWARD. Straightforward MDM usually reflects minimal problems, minimal data, and minimal management risk."
    else:
        base = "The MDM level requires review because the available summary does not clearly identify a supported MDM category."

    details = []

    if clues["problems"]:
        details.append("Problem complexity clues include: " + "; ".join(clues["problems"][:3]) + ".")

    if clues["orders"] or clues["data"]:
        data_items = (clues["orders"] + clues["data"])[:3]
        details.append("Data/order clues include: " + "; ".join(data_items) + ".")

    if clues["medications"]:
        details.append("Management/risk clues include medication or prescription activity: " + "; ".join(clues["medications"][:3]) + ".")

    if clues["risk"]:
        details.append("Additional risk-related clues include: " + "; ".join(clues["risk"][:3]) + ".")

    if not details:
        details.append("The current manifest reference did not expose enough detailed note-level clues to generate a fully specific MDM explanation; consider expanding upstream manifest evidence fields.")

    return base + " " + " ".join(details)


def modifier_25_reasoning(item, clues):
    status = (item.get("modifier_25") or "").upper()
    documented_cpts = item.get("documented_cpts") or ""
    recommended_cpts = item.get("recommended_cpts") or ""

    procedure_codes = []
    for code in ["31575", "31231", "92504", "69210", "92567"]:
        if code in documented_cpts or code in recommended_cpts:
            procedure_codes.append(code)

    if status == "SUPPORTED":
        text = "Modifier 25 appears supported because the summary indicates a separately identifiable E/M service in addition to a same-day procedure."
    elif status == "NOT_SUPPORTED":
        text = "Modifier 25 is not currently supported by the audit output. This means the documentation may not clearly separate the cognitive E/M work from the procedural work."
    elif status == "REVIEW":
        text = "Modifier 25 requires manual review. The system detected a possible same-day procedure or procedure-like service, but the documentation should be checked to confirm that the E/M service is significant and separately identifiable."
    else:
        text = "Modifier 25 status is not clearly defined in the current output."

    if procedure_codes:
        text += f" Procedure codes relevant to this review include: {', '.join(procedure_codes)}."

    if clues["procedures"]:
        text += " Procedure documentation clues include: " + "; ".join(clues["procedures"][:3]) + "."

    return text


def payer_reasoning(item):
    documented_cpts = item.get("documented_cpts") or ""
    recommended_cpts = item.get("recommended_cpts") or ""
    patient = item.get("patient_name") or ""

    if "G2211" not in documented_cpts and "G2211" not in recommended_cpts:
        return ""

    return (
        "G2211 requires payer-specific review. If the patient has traditional Medicare or a Medicare Advantage plan that follows CMS payment rules, "
        "G2211 may be appropriate when longitudinal care complexity is documented. If the patient has a commercial plan, reimbursement may be denied or payer policy may differ."
    )


def build_action_text(item, manifest):
    clues = find_manifest_clues(manifest)

    lines = []
    lines.append(f"Action Item: {item['patient_name']}")
    lines.append("-" * 100)
    lines.append(f"Encounter ID:      {item.get('encounter_id')}")
    lines.append(f"Note ID:           {item.get('note_id')}")
    lines.append(f"DOB:               {item.get('dob')}")
    lines.append(f"DOS:               {item.get('dos')}")
    lines.append(f"Account:           {item.get('account')}")
    lines.append("")
    lines.append(f"Documented E/M:    {item.get('documented_em')}")
    lines.append(f"Recommended E/M:   {item.get('recommended_em')}")
    lines.append(f"Documented CPTs:   {item.get('documented_cpts')}")
    lines.append(f"Recommended CPTs:  {item.get('recommended_cpts')}")
    lines.append(f"MDM Overall:       {item.get('mdm_overall')}")
    lines.append(f"Modifier 25:       {item.get('modifier_25')}")
    lines.append(f"Change Type:       {item.get('change_type')}")
    lines.append("")
    lines.append("Clinical Coding Reasoning:")
    lines.append(describe_em_change(item.get("documented_em"), item.get("recommended_em")))
    lines.append(mdm_reasoning(item, clues))
    lines.append("")
    lines.append("Modifier / Procedure Reasoning:")
    lines.append(modifier_25_reasoning(item, clues))

    payer_text = payer_reasoning(item)
    if payer_text:
        lines.append("")
        lines.append("Payer-Specific Consideration:")
        lines.append(payer_text)

    lines.append("")
    lines.append("Provider Action:")
    lines.append(build_provider_action(item))
    lines.append("")
    lines.append("Source Reference:")
    if item.get("manifest_path"):
        lines.append(f"  - Manifest: {item.get('manifest_path')}")
    if manifest.get("_manifest_load_error"):
        lines.append(f"  - Warning: {manifest.get('_manifest_load_error')}")

    return "\n".join(lines)


def build_provider_action(item):
    documented = item.get("documented_em")
    recommended = item.get("recommended_em")
    modifier = (item.get("modifier_25") or "").upper()
    change_type = item.get("change_type") or ""

    actions = []

    if documented and recommended and documented != recommended:
        doc_level = code_level(documented)
        rec_level = code_level(recommended)

        if doc_level is not None and rec_level is not None:
            if rec_level > doc_level:
                actions.append(f"Review whether the encounter supports increasing the E/M from {documented} to {recommended}.")
            elif rec_level < doc_level:
                actions.append(f"Review whether the encounter should remain {documented} or be reduced to {recommended} for compliance.")
        else:
            actions.append(f"Review the discrepancy between documented E/M {documented} and recommended E/M {recommended}.")
    else:
        actions.append(f"No E/M level change is currently recommended; documented E/M {documented} matches the recommendation.")

    if modifier == "REVIEW":
        actions.append("Manually review modifier -25 support if a same-day procedure was performed.")
    elif modifier == "NOT_SUPPORTED":
        actions.append("Do not append modifier -25 unless documentation clearly supports a significant, separately identifiable E/M service.")
    elif modifier == "SUPPORTED":
        actions.append("Modifier -25 appears supportable if the payer requires it for the same-day E/M and procedure combination.")

    if "Undercoded" in change_type:
        actions.append("This item may represent lost revenue if the higher level is clinically and compliantly supported.")
    if "Overcoded" in change_type:
        actions.append("This item should be reviewed carefully because it may represent compliance risk.")

    return " ".join(actions)


def build_report(summary_path: Path):
    summary_text = read_text(summary_path)
    items = parse_action_items(summary_text)

    run_id = extract_header_value(summary_text, "Run ID")
    batch_id = extract_header_value(summary_text, "Batch ID")
    source_file = extract_header_value(summary_text, "Source File")

    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = []
    lines.append("Provider Reasoning Summary")
    lines.append("=" * 100)
    lines.append(f"Created:                   {generated}")
    lines.append(f"Source Provider Summary:   {summary_path}")
    lines.append(f"Run ID:                    {run_id}")
    lines.append(f"Batch ID:                  {batch_id}")
    lines.append(f"Source File:               {source_file}")
    lines.append(f"Actionable Rows:           {len(items)}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append(
        "This report converts the machine-readable Provider Action Summary into a more provider-facing clinical coding narrative. "
        "It is intended to explain why an E/M level, modifier, or procedure-related review item may be appropriate."
    )
    lines.append("")
    lines.append("Important Limitation")
    lines.append("-" * 100)
    lines.append(
        "This script depends on the evidence available in each linked manifest. If the manifest does not expose enough detailed clinical evidence, "
        "the reasoning will be less specific. In that case, the next hardening step should be expanding the upstream manifest evidence fields."
    )
    lines.append("")

    for index, item in enumerate(items, start=1):
        manifest = load_manifest(item.get("manifest_path", ""))
        lines.append(f"Reasoning Item {index}")
        lines.append(build_action_text(item, manifest))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        summary_path = Path(sys.argv[1])
    else:
        summary_path = find_latest_provider_summary()

    if not summary_path.exists():
        print(f"ERROR: Provider action summary not found: {summary_path}")
        sys.exit(1)

    report_text = build_report(summary_path)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"provider_reasoning_summary_{timestamp}.txt"
    write_text(output_path, report_text)

    print("Provider Reasoning Summary Builder")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {summary_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open report with:")
    print(f'notepad "{output_path}"')


if __name__ == "__main__":
    main()
