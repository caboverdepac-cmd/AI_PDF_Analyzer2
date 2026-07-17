import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_narrative_summaries"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def write_text(path: Path, text: str):
    path.write_text(text, encoding="utf-8")


def extract_header_value(text: str, label: str):
    pattern = rf"^{re.escape(label)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def parse_action_items(summary_text: str):
    parts = re.split(r"\nAction Item\s+\d+:\s+", summary_text)
    items = []

    for part in parts[1:]:
        patient_name, _, body = part.partition("\n")

        manifest_match = re.search(r"Manifest:\s*(.+?\.json)", body)

        items.append({
            "patient_name": patient_name.strip(),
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
            "manifest_path": manifest_match.group(1).strip() if manifest_match else "",
        })

    return items


def find_justification_file(note_id: str):
    folder = PROJECT_ROOT / "output" / "encounter_justifications"

    if not folder.exists():
        return None

    matches = list(folder.glob(f"{note_id}_encounter_justification_*.txt"))

    if not matches:
        return None

    return max(matches, key=lambda p: p.stat().st_mtime)


def extract_section(text: str, heading: str):
    pattern = (
        rf"{re.escape(heading)}\n"
        rf"-+\n"
        rf"(?P<body>.*?)(?=\n[A-Z][A-Za-z /-]+\n-+|\Z)"
    )
    match = re.search(pattern, text, flags=re.DOTALL)
    return match.group("body").strip() if match else ""


def bullet_items(section_text: str):
    items = []
    for line in section_text.splitlines():
        line = line.strip()
        if line.startswith("- "):
            items.append(line[2:].strip())
    return items


def parse_mdm(section_text: str):
    mdm = {}
    for line in section_text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            mdm[key.strip().lower()] = value.strip()
    return mdm


def em_change_sentence(documented, recommended):
    if documented == recommended:
        return f"The documented E/M code {documented} matches the recommended E/M code {recommended}."

    try:
        doc_level = int(documented[-1])
        rec_level = int(recommended[-1])
    except Exception:
        return f"The documented E/M code {documented} differs from the recommended E/M code {recommended}."

    if rec_level > doc_level:
        return f"The documented E/M code {documented} is lower than the evidence-supported recommendation of {recommended}, suggesting possible undercoding."
    if rec_level < doc_level:
        return f"The documented E/M code {documented} is higher than the evidence-supported recommendation of {recommended}, suggesting possible overcoding or need for compliance review."

    return f"The documented E/M code {documented} differs from the recommended E/M code {recommended}."


def sentence_list(items):
    if not items:
        return ""

    if len(items) == 1:
        return items[0]

    if len(items) == 2:
        return f"{items[0]} and {items[1]}"

    return ", ".join(items[:-1]) + f", and {items[-1]}"


def build_narrative(item, justification_text, justification_path):
    problems = bullet_items(extract_section(justification_text, "Problems Addressed"))
    procedures = bullet_items(extract_section(justification_text, "Procedure Documentation"))
    data = bullet_items(extract_section(justification_text, "Data Reviewed"))
    risk = bullet_items(extract_section(justification_text, "Risk"))
    mdm = parse_mdm(extract_section(justification_text, "MDM Assessment"))
    coder_justification = extract_section(justification_text, "Coder-Facing Justification")

    lines = []

    lines.append(f"Patient: {item['patient_name']}")
    lines.append("-" * 100)
    lines.append(f"Encounter ID:      {item['encounter_id']}")
    lines.append(f"Note ID:           {item['note_id']}")
    lines.append(f"DOB:               {item['dob']}")
    lines.append(f"DOS:               {item['dos']}")
    lines.append(f"Account:           {item['account']}")
    lines.append("")
    lines.append(f"Documented E/M:    {item['documented_em']}")
    lines.append(f"Recommended E/M:   {item['recommended_em']}")
    lines.append(f"Documented CPTs:   {item['documented_cpts']}")
    lines.append(f"Recommended CPTs:  {item['recommended_cpts']}")
    lines.append(f"MDM Overall:       {item['mdm_overall']}")
    lines.append(f"Modifier 25:       {item['modifier_25']}")
    lines.append(f"Change Type:       {item['change_type']}")
    lines.append("")

    lines.append("Provider-Facing Coding Rationale:")
    lines.append(em_change_sentence(item["documented_em"], item["recommended_em"]))

    if problems:
        lines.append(
            "The note documents active problem management involving "
            + sentence_list(problems[:5])
            + "."
        )

    if data:
        lines.append(
            "Data reviewed or considered included "
            + sentence_list(data[:4])
            + "."
        )

    if risk:
        lines.append(
            "Risk is supported by "
            + sentence_list(risk[:4])
            + "."
        )

    if mdm:
        lines.append(
            "The extracted MDM profile was "
            f"Problems: {mdm.get('problems', 'not specified')}, "
            f"Data: {mdm.get('data', 'not specified')}, "
            f"Risk: {mdm.get('risk', 'not specified')}, "
            f"Overall: {mdm.get('overall', item['mdm_overall'])}."
        )

    if coder_justification:
        cleaned = " ".join(coder_justification.split())
        lines.append(cleaned)

    lines.append("")

    lines.append("Procedure / Modifier Reasoning:")
    if procedures:
        lines.append(
            "Procedure documentation noted: "
            + sentence_list(procedures[:5])
            + "."
        )
    else:
        lines.append("No detailed procedure documentation was found in the encounter justification report.")

    modifier = item["modifier_25"].upper()
    if modifier == "SUPPORTED":
        lines.append(
            "Modifier -25 appears supportable when the E/M service is significant and separately identifiable from the same-day procedure."
        )
    elif modifier == "NOT_SUPPORTED":
        lines.append(
            "Modifier -25 is not currently supported by the audit output; review whether the note clearly separates E/M work from procedural work."
        )
    elif modifier == "REVIEW":
        lines.append(
            "Modifier -25 requires manual review because the system detected a possible same-day procedure or procedure-like service."
        )
    else:
        lines.append("Modifier -25 status was not clearly defined.")

    lines.append("")

    lines.append("Suggested Provider Action:")
    lines.append(build_action_sentence(item))
    lines.append("")

    lines.append("Evidence Source:")
    if justification_path:
        lines.append(f"  - Encounter Justification: {justification_path}")
    if item.get("manifest_path"):
        lines.append(f"  - Manifest: {item['manifest_path']}")

    return "\n".join(lines)


def build_action_sentence(item):
    documented = item["documented_em"]
    recommended = item["recommended_em"]
    modifier = item["modifier_25"].upper()

    actions = []

    if documented != recommended:
        try:
            doc_level = int(documented[-1])
            rec_level = int(recommended[-1])

            if rec_level > doc_level:
                actions.append(f"Review whether documentation supports increasing the E/M level from {documented} to {recommended}.")
            elif rec_level < doc_level:
                actions.append(f"Review whether the encounter should remain {documented} or be reduced to {recommended} for compliance.")
        except Exception:
            actions.append(f"Review the discrepancy between documented E/M {documented} and recommended E/M {recommended}.")
    else:
        actions.append(f"No E/M level change is recommended based on the current audit output.")

    if modifier == "REVIEW":
        actions.append("Manually review modifier -25 support.")
    elif modifier == "SUPPORTED":
        actions.append("Modifier -25 appears supportable if required by payer policy.")
    elif modifier == "NOT_SUPPORTED":
        actions.append("Do not append modifier -25 unless separately identifiable E/M documentation is clarified.")

    return " ".join(actions)


def build_report(provider_summary_path: Path):
    summary_text = read_text(provider_summary_path)
    items = parse_action_items(summary_text)

    run_id = extract_header_value(summary_text, "Run ID")
    batch_id = extract_header_value(summary_text, "Batch ID")
    source_file = extract_header_value(summary_text, "Source File")

    lines = []
    lines.append("Provider Narrative Coding Summary")
    lines.append("=" * 100)
    lines.append(f"Created:                   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Source Provider Summary:   {provider_summary_path}")
    lines.append(f"Run ID:                    {run_id}")
    lines.append(f"Batch ID:                  {batch_id}")
    lines.append(f"Source File:               {source_file}")
    lines.append(f"Actionable Rows:           {len(items)}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append(
        "This report converts provider action items into a narrative coding review using the encounter justification reports as the primary evidence source."
    )
    lines.append("")

    for idx, item in enumerate(items, start=1):
        justification_path = find_justification_file(item["note_id"])

        lines.append(f"Narrative Item {idx}")
        if justification_path and justification_path.exists():
            justification_text = read_text(justification_path)
            lines.append(build_narrative(item, justification_text, justification_path))
        else:
            lines.append(f"Patient: {item['patient_name']}")
            lines.append("-" * 100)
            lines.append("No encounter justification report was found for this note.")
            lines.append(f"Note ID: {item['note_id']}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main():
    ensure_dirs()

    if len(sys.argv) < 2:
        print("Usage:")
        print("python scripts\\107_provider_narrative_summary_builder.py <provider_action_summary.txt>")
        sys.exit(1)

    provider_summary_path = Path(sys.argv[1])

    if not provider_summary_path.exists():
        print(f"ERROR: Provider action summary not found: {provider_summary_path}")
        sys.exit(1)

    report = build_report(provider_summary_path)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"provider_narrative_summary_{timestamp}.txt"
    write_text(output_path, report)

    print("Provider Narrative Summary Builder")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {provider_summary_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open report with:")
    print(f'notepad "{output_path}"')


if __name__ == "__main__":
    main()
