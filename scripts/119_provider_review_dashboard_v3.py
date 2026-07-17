from pathlib import Path
import json
import html
import re
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROVIDER_SUMMARY_DIR = PROJECT_ROOT / "output" / "provider_action_summaries"
DOCUMENTATION_IMPROVEMENT_DIR = PROJECT_ROOT / "output" / "documentation_improvements"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_review_dashboard"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

NEW_PATIENT_LEVELS = {
    "2": "99202",
    "3": "99203",
    "4": "99204",
    "5": "99205",
}

ESTABLISHED_PATIENT_LEVELS = {
    "2": "99212",
    "3": "99213",
    "4": "99214",
    "5": "99215",
}

EM_CODES = set(NEW_PATIENT_LEVELS.values()) | set(ESTABLISHED_PATIENT_LEVELS.values())


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return None


def read_text(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def esc(value):
    return html.escape("" if value is None else str(value))


def normalize_list(value):
    if not value:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, dict):
        return [f"{k}: {v}" for k, v in value.items()]
    return [v.strip() for v in str(value).split(",") if v.strip()]


def dedupe(items):
    seen = set()
    output = []

    for item in items:
        clean = str(item).strip()
        if not clean:
            continue

        key = clean.lower()
        if key not in seen:
            seen.add(key)
            output.append(clean)

    return output


def em_family(code):
    code = str(code or "").strip()

    if code in NEW_PATIENT_LEVELS.values():
        return "new"

    if code in ESTABLISHED_PATIENT_LEVELS.values():
        return "established"

    return ""


def em_level(code):
    code = str(code or "").strip()

    if code in ["99202", "99212"]:
        return "2"
    if code in ["99203", "99213"]:
        return "3"
    if code in ["99204", "99214"]:
        return "4"
    if code in ["99205", "99215"]:
        return "5"

    return ""


def family_label(family):
    if family == "new":
        return "New patient family"
    if family == "established":
        return "Established patient family"
    return "Unknown family"


def family_preserved_em(documented_em, raw_recommended_em):
    documented_family = em_family(documented_em)
    raw_level = em_level(raw_recommended_em)

    if not documented_family or not raw_level:
        return raw_recommended_em or ""

    if documented_family == "new":
        return NEW_PATIENT_LEVELS.get(raw_level, raw_recommended_em or "")

    if documented_family == "established":
        return ESTABLISHED_PATIENT_LEVELS.get(raw_level, raw_recommended_em or "")

    return raw_recommended_em or ""


def displayed_em_change_type(documented_em, raw_recommended_em, displayed_recommended_em):
    documented_em = str(documented_em or "").strip()
    raw_recommended_em = str(raw_recommended_em or "").strip()
    displayed_recommended_em = str(displayed_recommended_em or "").strip()

    if not documented_em and displayed_recommended_em:
        return "Missing documented E/M"

    if documented_em and not displayed_recommended_em:
        return "Documented E/M only"

    if not documented_em and not displayed_recommended_em:
        return "No E/M comparison"

    if documented_em == displayed_recommended_em:
        if raw_recommended_em and raw_recommended_em != displayed_recommended_em:
            return "Raw family mismatch normalized"
        return "No same-family E/M change"

    documented_level = em_level(documented_em)
    displayed_level = em_level(displayed_recommended_em)

    if documented_level and displayed_level:
        if int(documented_level) < int(displayed_level):
            return "Same-family E/M elevation"
        if int(documented_level) > int(displayed_level):
            return "Same-family E/M downgrade"

    return "E/M review"


def family_preservation_note(documented_em, raw_recommended_em, displayed_recommended_em):
    documented_family = em_family(documented_em)
    raw_family = em_family(raw_recommended_em)

    if documented_em and raw_recommended_em and documented_family and raw_family and documented_family != raw_family:
        return (
            f"Raw analyzer E/M {raw_recommended_em} is from a different E/M family than documented E/M "
            f"{documented_em}. Dashboard preserves the documented {family_label(documented_family).lower()} "
            f"and converts the MDM-equivalent level to {displayed_recommended_em} for provider review."
        )

    if documented_em and displayed_recommended_em and documented_em != displayed_recommended_em:
        return (
            f"Recommendation preserves the documented {family_label(documented_family).lower()} and adjusts "
            f"only the visit level."
        )

    return "Recommendation preserves the documented E/M family when possible."


def find_latest_provider_summary():
    candidates = list(PROVIDER_SUMMARY_DIR.rglob("provider_action_summary.json"))
    if not candidates:
        raise FileNotFoundError("No provider_action_summary.json found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def collect_encounters(summary):
    if isinstance(summary.get("action_items"), list) and summary["action_items"]:
        return summary["action_items"]
    if isinstance(summary.get("all_encounters"), list):
        return summary["all_encounters"]
    return []


def find_manifest(enc):
    source_manifest = enc.get("source_manifest")
    if source_manifest and Path(source_manifest).exists():
        return Path(source_manifest)

    note_id = enc.get("note_id")
    if note_id:
        candidates = list((PROJECT_ROOT / "output" / "manifests").rglob(f"{note_id}_manifest.json"))
        if candidates:
            return candidates[0]

    return None


def find_encounter_justification(enc):
    manifest_path = find_manifest(enc)
    manifest = load_json(manifest_path) if manifest_path else None

    if isinstance(manifest, dict):
        evidence_sources = manifest.get("evidence_sources", {})
        if isinstance(evidence_sources, dict):
            candidate = evidence_sources.get("encounter_justification")
            if candidate and Path(candidate).exists():
                return Path(candidate)

    note_id = enc.get("note_id") or ""
    if note_id:
        root = PROJECT_ROOT / "output" / "encounter_justifications"
        if root.exists():
            matches = [
                p for p in root.rglob("*.txt")
                if note_id.lower() in p.name.lower()
            ]
            if matches:
                return max(matches, key=lambda p: p.stat().st_mtime)

    return None


def find_documentation_improvement_file(enc):
    note_id = enc.get("note_id") or ""
    if not note_id:
        return None

    direct = DOCUMENTATION_IMPROVEMENT_DIR / f"{note_id}_documentation_improvement.txt"
    if direct.exists():
        return direct

    if DOCUMENTATION_IMPROVEMENT_DIR.exists():
        matches = [
            p for p in DOCUMENTATION_IMPROVEMENT_DIR.rglob("*.txt")
            if note_id.lower() in p.name.lower()
        ]
        if matches:
            return max(matches, key=lambda p: p.stat().st_mtime)

    return None


def parse_mdm_from_justification(text):
    result = {
        "problems": "",
        "data": "",
        "risk": "",
        "overall": "",
    }

    patterns = {
        "problems": r"(?im)^\s*Problems\s*:\s*(.+?)\s*$",
        "data": r"(?im)^\s*Data\s*:\s*(.+?)\s*$",
        "risk": r"(?im)^\s*Risk\s*:\s*(.+?)\s*$",
        "overall": r"(?im)^\s*Overall\s*:\s*(.+?)\s*$",
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        if match:
            result[key] = match.group(1).strip()

    return result


def extract_section_items(text, section_name):
    pattern = rf"(?ims)^\s*{re.escape(section_name)}\s*\n[-=]+\s*\n(.*?)(?=\n[A-Z][A-Za-z /]+?\n[-=]+|\Z)"
    match = re.search(pattern, text)
    if not match:
        return []

    body = match.group(1)
    items = []

    for line in body.splitlines():
        line = line.strip()
        if line.startswith("-"):
            item = line.lstrip("-").strip()
            if item:
                items.append(item)

    return dedupe(items)


def extract_mdm_components(enc):
    justification_path = find_encounter_justification(enc)

    if justification_path:
        text = read_text(justification_path)
        parsed = parse_mdm_from_justification(text)

        problems = parsed.get("problems") or "Not found"
        data = parsed.get("data") or "Not found"
        risk = parsed.get("risk") or "Not found"
        overall = parsed.get("overall") or enc.get("mdm_overall") or "Not found"

        return problems, data, risk, overall

    return (
        "Not found",
        "Not found",
        "Not found",
        enc.get("mdm_overall") or "Not found",
    )


def extract_mdm_support_details(enc):
    justification_path = find_encounter_justification(enc)
    if not justification_path:
        return [], [], []

    text = read_text(justification_path)

    problems = extract_section_items(text, "Problems Addressed")
    data = extract_section_items(text, "Data Reviewed")
    risk = extract_section_items(text, "Risk")

    return problems, data, risk


def find_documentation_opportunities(enc):
    opportunities = []

    direct = enc.get("documentation_opportunities") or enc.get("opportunities") or []
    opportunities.extend(normalize_list(direct))

    improvement_path = find_documentation_improvement_file(enc)

    if improvement_path:
        text = read_text(improvement_path)

        section_names = [
            "Topic-Based Documentation Opportunities",
            "General Documentation Improvement Opportunities",
            "Suggested Note Improvements",
        ]

        for section_name in section_names:
            opportunities.extend(extract_section_items(text, section_name))

    opportunities = [
        item for item in dedupe(opportunities)
        if len(item) <= 260
    ]

    return opportunities[:12]


def render_list(items, empty_text="None identified"):
    items = normalize_list(items)
    if not items:
        return f"<span class='muted'>{esc(empty_text)}</span>"
    return "<ul>" + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"


def render_badge_value(value):
    level = str(value or "").strip().lower()
    class_name = "level neutral"

    if "high" in level:
        class_name = "level high"
    elif "moderate" in level:
        class_name = "level moderate"
    elif "low" in level or "minimal" in level:
        class_name = "level low"

    return f"<span class='{class_name}'>{esc(value)}</span>"


def cpt_diff(documented, recommended):
    documented_set = set(normalize_list(documented))
    recommended_set = set(normalize_list(recommended))

    documented_non_em = {code for code in documented_set if code not in EM_CODES}
    recommended_non_em = {code for code in recommended_set if code not in EM_CODES}

    additions = sorted(recommended_non_em - documented_non_em)
    removals = sorted(documented_non_em - recommended_non_em)

    return additions, removals


def clean_file_links(enc):
    note_id = enc.get("note_id") or ""
    manifest_path = find_manifest(enc)
    justification_path = find_encounter_justification(enc)
    improvement_path = find_documentation_improvement_file(enc)

    link_map = {}

    provider_report = PROJECT_ROOT / "output" / "provider_friendly_reports" / f"{note_id}_provider_friendly_report.html"
    if provider_report.exists():
        link_map["Provider Report"] = provider_report

    if manifest_path and manifest_path.exists():
        link_map["Manifest"] = manifest_path

    if justification_path and justification_path.exists():
        link_map["Encounter Justification"] = justification_path

    if improvement_path and improvement_path.exists():
        link_map["Documentation Improvement"] = improvement_path

    search_roots = [
        PROJECT_ROOT / "output" / "defense_packets",
        PROJECT_ROOT / "output" / "audit_binders",
        PROJECT_ROOT / "output" / "audit_binders_pdf",
    ]

    for root in search_roots:
        if not root.exists() or not note_id:
            continue

        matches = [
            p for p in root.rglob("*")
            if p.is_file() and note_id.lower() in p.name.lower()
        ]

        if not matches:
            continue

        newest = max(matches, key=lambda p: p.stat().st_mtime)
        root_name = root.name.lower()

        if "defense" in root_name:
            link_map["Defense Packet"] = newest
        elif "binder" in root_name:
            link_map["Audit Binder"] = newest

    if not link_map:
        return "<span class='muted'>No linked files found</span>"

    parts = []
    for label, path in link_map.items():
        rel = path.relative_to(PROJECT_ROOT).as_posix()
        parts.append(f"<a class='button' href='../{esc(rel)}'>{esc(label)}</a>")

    return "<div class='button-row'>" + "".join(parts) + "</div>"


def batch_stats(summary, encounters):
    return {
        "Run ID": summary.get("run_id", ""),
        "Batch ID": summary.get("batch_id", ""),
        "Total Encounters": summary.get("total_encounters_in_batch", len(encounters)),
        "Reviewed": summary.get("total_encounters_reviewed", ""),
        "Excluded": summary.get("excluded_encounters", ""),
        "Actionable": summary.get("actionable_encounters", len(encounters)),
    }


def badge_class(documented_em, displayed_recommended_em):
    if documented_em and displayed_recommended_em and documented_em == displayed_recommended_em:
        return "match"
    if documented_em and displayed_recommended_em and documented_em != displayed_recommended_em:
        return "review"
    return "unknown"


def render_dashboard(summary_path, summary):
    encounters = collect_encounters(summary)
    stats = batch_stats(summary, encounters)

    stat_cards = "".join(
        f"<div class='stat'><div class='stat-label'>{esc(k)}</div><div class='stat-value'>{esc(v) or '—'}</div></div>"
        for k, v in stats.items()
    )

    cards = []

    for enc in encounters:
        patient_name = enc.get("patient_name") or enc.get("patient") or "Unknown Patient"
        encounter_id = enc.get("encounter_id") or ""
        note_id = enc.get("note_id") or ""
        dob = enc.get("dob") or ""
        dos = enc.get("dos") or ""
        account_number = enc.get("account_number") or enc.get("account") or ""

        documented_em = enc.get("documented_em") or ""
        raw_recommended_em = enc.get("recommended_em") or ""
        displayed_recommended_em = family_preserved_em(documented_em, raw_recommended_em)

        dashboard_change_type = displayed_em_change_type(
            documented_em,
            raw_recommended_em,
            displayed_recommended_em,
        )

        preservation_note = family_preservation_note(
            documented_em,
            raw_recommended_em,
            displayed_recommended_em,
        )

        original_change_type = enc.get("change_type") or "Review"
        reason = enc.get("reason") or ""

        documented_cpts = enc.get("documented_cpts") or enc.get("billed_cpt") or []
        recommended_cpts = enc.get("recommended_cpts") or enc.get("recommended_cpt") or []
        procedure_additions, procedure_removals = cpt_diff(documented_cpts, recommended_cpts)

        documented_icds = enc.get("documented_icds") or []
        recommended_icds = enc.get("recommended_icds") or []

        problems, data, risk, overall = extract_mdm_components(enc)
        problem_details, data_details, risk_details = extract_mdm_support_details(enc)

        modifier_25 = enc.get("modifier_25") or ""
        supporting_evidence = enc.get("supporting_evidence") or []
        documentation_opportunities = find_documentation_opportunities(enc)

        card = f"""
        <section class="card">
            <div class="card-header">
                <div>
                    <h2>{esc(patient_name)}</h2>
                    <div class="meta">
                        DOB: {esc(dob) or "—"} |
                        DOS: {esc(dos) or "—"} |
                        Account: {esc(account_number) or "—"} |
                        Encounter: {esc(encounter_id) or "—"} |
                        Note ID: {esc(note_id) or "—"}
                    </div>
                </div>
                <div class="badge {badge_class(documented_em, displayed_recommended_em)}">{esc(dashboard_change_type)}</div>
            </div>

            <div class="grid">
                <div class="panel important">
                    <h3>E/M Review</h3>
                    <table>
                        <tr><th>Documented E/M</th><td>{esc(documented_em) or "—"}</td></tr>
                        <tr><th>Analyzer Raw E/M</th><td>{esc(raw_recommended_em) or "—"}</td></tr>
                        <tr><th>Family-Preserved Recommendation</th><td><strong>{esc(displayed_recommended_em) or "—"}</strong></td></tr>
                        <tr><th>Dashboard Review Type</th><td>{esc(dashboard_change_type)}</td></tr>
                        <tr><th>Original Pipeline Review Type</th><td>{esc(original_change_type)}</td></tr>
                        <tr><th>Family Rule</th><td>{esc(preservation_note)}</td></tr>
                        <tr><th>Original Reason</th><td>{esc(reason) or "—"}</td></tr>
                    </table>
                </div>

                <div class="panel">
                    <h3>MDM Breakdown</h3>
                    <table>
                        <tr><th>Problems</th><td>{render_badge_value(problems)}</td></tr>
                        <tr><th>Data</th><td>{render_badge_value(data)}</td></tr>
                        <tr><th>Risk</th><td>{render_badge_value(risk)}</td></tr>
                        <tr><th>Overall</th><td>{render_badge_value(overall)}</td></tr>
                        <tr><th>Modifier 25</th><td>{esc(modifier_25) or "—"}</td></tr>
                    </table>
                </div>

                <div class="panel">
                    <h3>CPT Analysis</h3>
                    <h4>Documented CPTs</h4>
                    {render_list(documented_cpts)}
                    <h4>Analyzer Raw CPTs</h4>
                    {render_list(recommended_cpts)}
                    <h4>Procedure Additions</h4>
                    {render_list(procedure_additions, "No procedure additions")}
                    <h4>Procedure Removals</h4>
                    {render_list(procedure_removals, "No procedure removals")}
                </div>

                <div class="panel">
                    <h3>ICD Analysis</h3>
                    <h4>Documented ICDs</h4>
                    {render_list(documented_icds)}
                    <h4>Analyzer ICD Recommendations</h4>
                    {render_list(recommended_icds, "No additional ICD recommendations")}
                </div>

                <div class="panel">
                    <h3>MDM Supporting Details</h3>
                    <h4>Problems Addressed</h4>
                    {render_list(problem_details)}
                    <h4>Data Reviewed / Ordered</h4>
                    {render_list(data_details)}
                    <h4>Risk</h4>
                    {render_list(risk_details)}
                </div>

                <div class="panel">
                    <h3>Review Files</h3>
                    {clean_file_links(enc)}
                </div>

                <div class="panel">
                    <h3>Supporting Evidence</h3>
                    {render_list(supporting_evidence)}
                </div>

                <div class="panel wide">
                    <h3>Documentation Opportunities</h3>
                    {render_list(documentation_opportunities)}
                </div>
            </div>
        </section>
        """

        cards.append(card)

    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    source_display = summary_path.relative_to(PROJECT_ROOT)

    html_doc = f"""
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <title>Provider Review Dashboard v3</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            margin: 24px;
            background: #f5f7fb;
            color: #111827;
        }}

        h1 {{
            margin-bottom: 4px;
            font-size: 40px;
        }}

        .subtitle {{
            color: #6b7280;
            margin-bottom: 22px;
            font-size: 15px;
        }}

        .stats {{
            display: grid;
            grid-template-columns: repeat(6, minmax(130px, 1fr));
            gap: 12px;
            margin-bottom: 24px;
        }}

        .stat {{
            background: white;
            border: 1px solid #d1d5db;
            border-radius: 12px;
            padding: 14px;
        }}

        .stat-label {{
            color: #6b7280;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: .04em;
        }}

        .stat-value {{
            font-weight: bold;
            font-size: 18px;
            margin-top: 4px;
        }}

        .card {{
            background: white;
            border: 1px solid #d1d5db;
            border-radius: 14px;
            padding: 22px;
            margin-bottom: 26px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }}

        .card-header {{
            display: flex;
            justify-content: space-between;
            gap: 16px;
            align-items: flex-start;
            border-bottom: 1px solid #e5e7eb;
            padding-bottom: 16px;
            margin-bottom: 18px;
        }}

        h2 {{
            margin: 0;
            font-size: 30px;
        }}

        h3 {{
            margin-top: 0;
            border-bottom: 1px solid #e5e7eb;
            padding-bottom: 7px;
        }}

        h4 {{
            margin-bottom: 4px;
        }}

        .meta {{
            color: #4b5563;
            margin-top: 7px;
            font-size: 14px;
        }}

        .badge {{
            padding: 9px 14px;
            border-radius: 999px;
            font-weight: bold;
            font-size: 13px;
            white-space: nowrap;
        }}

        .badge.match {{
            background: #dcfce7;
            color: #166534;
        }}

        .badge.review {{
            background: #fef3c7;
            color: #92400e;
        }}

        .badge.unknown {{
            background: #e5e7eb;
            color: #374151;
        }}

        .grid {{
            display: grid;
            grid-template-columns: repeat(2, minmax(340px, 1fr));
            gap: 16px;
        }}

        .panel {{
            background: #f9fafb;
            border: 1px solid #e5e7eb;
            border-radius: 10px;
            padding: 15px;
        }}

        .important {{
            background: #fff7ed;
            border-color: #fed7aa;
        }}

        .wide {{
            grid-column: span 2;
        }}

        table {{
            width: 100%;
            border-collapse: collapse;
        }}

        th {{
            text-align: left;
            width: 210px;
            color: #374151;
            padding: 6px 10px 6px 0;
            vertical-align: top;
        }}

        td {{
            padding: 6px 0;
            vertical-align: top;
        }}

        ul {{
            margin-top: 6px;
            padding-left: 22px;
        }}

        li {{
            margin-bottom: 4px;
        }}

        a {{
            color: #2563eb;
            text-decoration: none;
        }}

        a:hover {{
            text-decoration: underline;
        }}

        .button-row {{
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
        }}

        .button {{
            display: inline-block;
            background: #2563eb;
            color: white;
            padding: 8px 12px;
            border-radius: 8px;
            font-weight: bold;
        }}

        .button:hover {{
            background: #1d4ed8;
            text-decoration: none;
        }}

        .level {{
            display: inline-block;
            padding: 4px 9px;
            border-radius: 999px;
            font-weight: bold;
            font-size: 13px;
        }}

        .level.low {{
            background: #dcfce7;
            color: #166534;
        }}

        .level.moderate {{
            background: #fef3c7;
            color: #92400e;
        }}

        .level.high {{
            background: #fee2e2;
            color: #991b1b;
        }}

        .level.neutral {{
            background: #e5e7eb;
            color: #374151;
        }}

        .muted {{
            color: #6b7280;
        }}

        @media print {{
            body {{
                background: white;
            }}

            .card {{
                break-inside: avoid;
                box-shadow: none;
            }}
        }}
    </style>
</head>
<body>
    <h1>Provider Review Dashboard v3</h1>
    <div class="subtitle">
        Generated: {esc(generated)}<br>
        Source: {esc(source_display)}
    </div>

    <div class="stats">
        {stat_cards}
    </div>

    {''.join(cards) if cards else "<p>No encounter records found.</p>"}
</body>
</html>
"""

    output_path = OUTPUT_DIR / "provider_review_dashboard_v3.html"
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path, len(cards)


def main():
    print()
    print("Provider Review Dashboard v3")
    print("=" * 100)

    summary_path = find_latest_provider_summary()
    summary = load_json(summary_path)

    if not summary:
        raise RuntimeError(f"Could not load summary JSON: {summary_path}")

    output_path, card_count = render_dashboard(summary_path, summary)

    print(f"Source: {summary_path}")
    print(f"Patient cards created: {card_count}")
    print(f"Output: {output_path}")
    print()
    print("Open with:")
    print(f'ii "{output_path}"')


if __name__ == "__main__":
    main()