from pathlib import Path
import json
import html
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROVIDER_SUMMARY_DIR = PROJECT_ROOT / "output" / "provider_action_summaries"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_review_dashboard"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def esc(value):
    if value is None:
        return ""
    return html.escape(str(value))


def normalize_list(value):
    if not value:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, dict):
        return [f"{k}: {v}" for k, v in value.items()]
    return [v.strip() for v in str(value).split(",") if v.strip()]


def find_latest_provider_summary():
    candidates = list(PROVIDER_SUMMARY_DIR.rglob("provider_action_summary.json"))
    if not candidates:
        raise FileNotFoundError(f"No provider_action_summary.json found under {PROVIDER_SUMMARY_DIR}")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def collect_encounters(summary):
    if isinstance(summary.get("action_items"), list) and summary["action_items"]:
        return summary["action_items"]

    if isinstance(summary.get("all_encounters"), list):
        return summary["all_encounters"]

    return []


def render_list(items):
    items = normalize_list(items)
    if not items:
        return "<span class='muted'>None identified</span>"
    return "<ul>" + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"


def em_status_class(documented_em, recommended_em):
    documented_em = str(documented_em or "").strip()
    recommended_em = str(recommended_em or "").strip()

    if documented_em and recommended_em and documented_em == recommended_em:
        return "match"

    if documented_em and recommended_em and documented_em != recommended_em:
        return "review"

    return "unknown"


def find_related_links(note_id):
    links = []

    if not note_id:
        return links

    search_roots = [
        PROJECT_ROOT / "output" / "provider_friendly_reports",
        PROJECT_ROOT / "output" / "defense_packets",
        PROJECT_ROOT / "output" / "audit_binders",
        PROJECT_ROOT / "output" / "audit_findings",
        PROJECT_ROOT / "output" / "manifests",
    ]

    for root in search_roots:
        if not root.exists():
            continue

        for path in root.rglob("*"):
            if not path.is_file():
                continue

            if note_id.lower() in path.name.lower():
                rel = path.relative_to(PROJECT_ROOT).as_posix()
                links.append((path.name, rel))

    return links


def render_dashboard(summary_path, summary):
    encounters = collect_encounters(summary)

    cards = []

    for enc in encounters:
        patient_name = enc.get("patient_name") or enc.get("patient") or "Unknown Patient"
        encounter_id = enc.get("encounter_id") or ""
        note_id = enc.get("note_id") or ""
        dob = enc.get("dob") or ""
        dos = enc.get("dos") or ""
        account_number = enc.get("account_number") or enc.get("account") or ""

        documented_em = enc.get("documented_em") or ""
        recommended_em = enc.get("recommended_em") or ""
        change_type = enc.get("change_type") or "Review"
        reason = enc.get("reason") or ""

        documented_cpts = enc.get("documented_cpts") or enc.get("billed_cpt") or []
        recommended_cpts = enc.get("recommended_cpts") or enc.get("recommended_cpt") or []

        documented_icds = enc.get("documented_icds") or []
        recommended_icds = enc.get("recommended_icds") or []

        mdm_overall = enc.get("mdm_overall") or ""
        modifier_25 = enc.get("modifier_25") or ""

        supporting_evidence = enc.get("supporting_evidence") or []
        documentation_opportunities = enc.get("documentation_opportunities") or enc.get("opportunities") or []

        links = find_related_links(note_id)

        if links:
            link_html = "<ul>" + "".join(
                f"<li><a href='../{esc(rel)}'>{esc(label)}</a></li>"
                for label, rel in links
            ) + "</ul>"
        else:
            link_html = "<span class='muted'>No linked files found</span>"

        badge_class = em_status_class(documented_em, recommended_em)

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
                <div class="badge {badge_class}">
                    {esc(change_type)}
                </div>
            </div>

            <div class="grid">
                <div class="panel">
                    <h3>E/M Review</h3>
                    <table>
                        <tr>
                            <th>Documented E/M</th>
                            <td>{esc(documented_em) or "—"}</td>
                        </tr>
                        <tr>
                            <th>Analyzer E/M</th>
                            <td>{esc(recommended_em) or "—"}</td>
                        </tr>
                        <tr>
                            <th>Review Type</th>
                            <td>{esc(change_type) or "—"}</td>
                        </tr>
                        <tr>
                            <th>Reason</th>
                            <td>{esc(reason) or "—"}</td>
                        </tr>
                    </table>
                </div>

                <div class="panel">
                    <h3>MDM / Modifier</h3>
                    <table>
                        <tr>
                            <th>Overall MDM</th>
                            <td>{esc(mdm_overall) or "—"}</td>
                        </tr>
                        <tr>
                            <th>Modifier 25</th>
                            <td>{esc(modifier_25) or "—"}</td>
                        </tr>
                    </table>
                </div>

                <div class="panel">
                    <h3>CPT Comparison</h3>
                    <h4>Documented CPTs</h4>
                    {render_list(documented_cpts)}
                    <h4>Analyzer CPTs</h4>
                    {render_list(recommended_cpts)}
                </div>

                <div class="panel">
                    <h3>ICD Comparison</h3>
                    <h4>Documented ICDs</h4>
                    {render_list(documented_icds)}
                    <h4>Analyzer ICDs</h4>
                    {render_list(recommended_icds)}
                </div>

                <div class="panel">
                    <h3>Supporting Evidence</h3>
                    {render_list(supporting_evidence)}
                </div>

                <div class="panel">
                    <h3>Linked Review Files</h3>
                    {link_html}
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
    <title>Provider Review Dashboard v1</title>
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
            margin-bottom: 28px;
            font-size: 15px;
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
            grid-template-columns: repeat(2, minmax(320px, 1fr));
            gap: 16px;
        }}

        .panel {{
            background: #f9fafb;
            border: 1px solid #e5e7eb;
            border-radius: 10px;
            padding: 15px;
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
            width: 160px;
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
    <h1>Provider Review Dashboard v1</h1>
    <div class="subtitle">
        Generated: {esc(generated)}<br>
        Source: {esc(source_display)}
    </div>

    {''.join(cards) if cards else "<p>No encounter records found.</p>"}
</body>
</html>
"""

    output_path = OUTPUT_DIR / "provider_review_dashboard_v1.html"
    output_path.write_text(html_doc, encoding="utf-8")
    return output_path, len(cards)


def main():
    print()
    print("Provider Review Dashboard v1")
    print("=" * 100)

    summary_path = find_latest_provider_summary()
    summary = load_json(summary_path)

    output_path, card_count = render_dashboard(summary_path, summary)

    print(f"Source: {summary_path}")
    print(f"Patient cards created: {card_count}")
    print(f"Output: {output_path}")
    print()
    print("Open with:")
    print(f'ii "{output_path}"')


if __name__ == "__main__":
    main()