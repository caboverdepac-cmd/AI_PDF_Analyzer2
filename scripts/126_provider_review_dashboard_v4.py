from pathlib import Path
import json
import html
import re
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

PROVIDER_SUMMARY_DIR = PROJECT_ROOT / "output" / "provider_action_summaries"
OUTPUT_DIR = PROJECT_ROOT / "output" / "provider_review_dashboard"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_HTML = OUTPUT_DIR / "provider_review_dashboard_v4.html"


def esc(value):
    return html.escape("" if value is None else str(value))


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


def latest_provider_summary_json():
    if not PROVIDER_SUMMARY_DIR.exists():
        return None

    candidates = list(PROVIDER_SUMMARY_DIR.rglob("provider_action_summary.json"))

    if not candidates:
        return None

    return max(candidates, key=lambda p: p.stat().st_mtime)


def normalize_list(value):
    if value is None:
        return []

    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]

    if isinstance(value, str):
        return [v.strip() for v in value.split(",") if v.strip()]

    return [str(value).strip()] if str(value).strip() else []


def code_string(value):
    items = normalize_list(value)
    return ", ".join(items) if items else ""


def get_first(data, keys, default=""):
    if not isinstance(data, dict):
        return default

    for key in keys:
        value = data.get(key)
        if value not in [None, "", []]:
            return value

    return default


def note_id_from_value(value):
    value = str(value or "")
    match = re.search(r"(5_5_2026_A_\d{3}|[A-Za-z0-9]+_\d{3})", value)
    if match:
        return match.group(1)
    return ""


def parse_patient_from_legacy_name(name):
    text = str(name or "")
    match = re.search(r"encounter_\d+_([A-Z]+_[A-Za-z]+(?:_[A-Z])?)_", text)
    if not match:
        return ""

    return match.group(1).replace("_", ", ", 1).replace("_", " ")


def load_batch_manifest(summary):
    source_manifest = summary.get("source_manifest") if isinstance(summary, dict) else None

    if source_manifest and Path(source_manifest).exists():
        data = load_json(source_manifest)
        if isinstance(data, dict):
            return data

    return None


def flatten_encounter_record(record):
    if not isinstance(record, dict):
        return {}

    note_id = get_first(record, ["note_id", "copied_note_id", "encounter_note_id"])
    if not note_id:
        note_id = note_id_from_value(json.dumps(record, default=str))

    source_encounter_file = get_first(record, ["source_encounter_file", "source_file", "encounter_file"])
    copied_note_file = get_first(record, ["copied_note_file", "note_file"])

    patient = get_first(
        record,
        [
            "patient",
            "patient_name",
            "name",
        ],
    )

    if not patient:
        patient = parse_patient_from_legacy_name(source_encounter_file)

    excluded = bool(record.get("excluded_from_audit") or record.get("excluded"))
    exclusion_reason = get_first(record, ["exclusion_reason", "reason"])

    return {
        "note_id": note_id,
        "patient_name": patient,
        "dob": get_first(record, ["dob", "date_of_birth"]),
        "dos": get_first(record, ["dos", "date_of_service"]),
        "account_number": get_first(record, ["account_number", "account"]),
        "excluded": excluded,
        "exclusion_reason": exclusion_reason,
        "source_encounter_file": source_encounter_file,
        "copied_note_file": copied_note_file,
    }


def gather_all_encounters(summary):
    records = []

    batch_manifest = load_batch_manifest(summary)

    if isinstance(batch_manifest, dict):
        for item in batch_manifest.get("encounters", []):
            flat = flatten_encounter_record(item)
            if flat.get("note_id") or flat.get("patient_name"):
                records.append(flat)

    return records


def index_action_items(summary):
    indexed = {}

    for item in summary.get("action_items", []):
        note_id = item.get("note_id") or ""
        if not note_id:
            note_id = note_id_from_value(json.dumps(item, default=str))

        if note_id:
            indexed[note_id] = item

    return indexed


def action_status(action, excluded=False):
    if excluded:
        return "Excluded"

    if not action:
        return "No change"

    change_type = str(action.get("change_type") or "").strip()

    if "Overcoded" in change_type:
        return "Review - possible overcoding"

    if "Undercoded" in change_type:
        return "Review - possible undercoding"

    if "Modifier 25" in change_type:
        return "Review Modifier 25"

    if change_type:
        return change_type

    return "Review"


def action_class(status):
    low = status.lower()

    if "excluded" in low:
        return "excluded"

    if "no change" in low:
        return "ok"

    if "overcoding" in low:
        return "warning"

    if "undercoding" in low:
        return "info"

    if "modifier" in low:
        return "modifier"

    return "review"


def simple_reason(action):
    if not action:
        return "No coding review item identified."

    reason = str(action.get("reason") or "").strip()

    if not reason:
        return "Review recommended based on analyzer findings."

    reason = re.sub(r"\s+", " ", reason)

    if len(reason) > 220:
        reason = reason[:217].rstrip() + "..."

    return reason


def guideline_note(action):
    if not action:
        return "No guideline issue flagged."

    change_type = str(action.get("change_type") or "").lower()
    documented_em = str(action.get("documented_em") or "").strip()
    recommended_em = str(action.get("recommended_em") or "").strip()
    mdm = str(action.get("mdm_overall") or "").strip()
    modifier = str(action.get("modifier_25") or "").strip()

    if "modifier 25" in change_type:
        return (
            "Modifier 25 generally requires a significant, separately identifiable E/M service "
            "on the same day as a procedure. Review whether the documentation supports separate E/M work."
        )

    if documented_em and recommended_em and documented_em != recommended_em:
        return (
            f"Office/outpatient E/M level selection should be supported by documented MDM or time. "
            f"The analyzer found MDM overall: {mdm or 'not found'}."
        )

    return (
        "Review coding only if the documentation does not clearly support the charged services."
    )


def supporting_links(action):
    links = []

    if not action:
        return links

    manifest = action.get("source_manifest")
    if manifest:
        links.append(("Manifest", manifest))

    for evidence in action.get("supporting_evidence", []):
        text = str(evidence)
        if text.lower().startswith("manifest:"):
            path = text.split(":", 1)[1].strip()
            links.append(("Manifest", path))

    unique = []
    seen = set()

    for label, path in links:
        if path in seen:
            continue
        seen.add(path)
        unique.append((label, path))

    return unique


def build_rows(summary):
    action_index = index_action_items(summary)
    all_encounters = gather_all_encounters(summary)

    rows = []

    if all_encounters:
        for enc in all_encounters:
            note_id = enc.get("note_id", "")
            action = action_index.get(note_id)

            patient_name = enc.get("patient_name") or (action or {}).get("patient_name") or (action or {}).get("patient") or note_id
            dob = enc.get("dob") or (action or {}).get("dob") or ""
            dos = enc.get("dos") or (action or {}).get("dos") or ""
            account = enc.get("account_number") or (action or {}).get("account_number") or ""

            excluded = enc.get("excluded", False)

            charged_cpts = code_string((action or {}).get("documented_cpts") or (action or {}).get("billed_cpt"))
            ai_cpts = code_string((action or {}).get("recommended_cpts") or (action or {}).get("recommended_cpt"))

            status = action_status(action, excluded=excluded)

            rows.append(
                {
                    "note_id": note_id,
                    "patient_name": patient_name,
                    "dob": dob,
                    "dos": dos,
                    "account_number": account,
                    "charged_cpts": charged_cpts,
                    "ai_cpts": ai_cpts,
                    "documented_em": (action or {}).get("documented_em", ""),
                    "recommended_em": (action or {}).get("recommended_em", ""),
                    "mdm_overall": (action or {}).get("mdm_overall", ""),
                    "modifier_25": (action or {}).get("modifier_25", ""),
                    "status": status,
                    "status_class": action_class(status),
                    "reason": enc.get("exclusion_reason") if excluded else simple_reason(action),
                    "guideline_note": "Excluded from audit." if excluded else guideline_note(action),
                    "action": action,
                    "excluded": excluded,
                }
            )

        return rows

    for action in summary.get("action_items", []):
        status = action_status(action, excluded=False)

        rows.append(
            {
                "note_id": action.get("note_id", ""),
                "patient_name": action.get("patient_name") or action.get("patient") or "",
                "dob": action.get("dob", ""),
                "dos": action.get("dos", ""),
                "account_number": action.get("account_number", ""),
                "charged_cpts": code_string(action.get("documented_cpts") or action.get("billed_cpt")),
                "ai_cpts": code_string(action.get("recommended_cpts") or action.get("recommended_cpt")),
                "documented_em": action.get("documented_em", ""),
                "recommended_em": action.get("recommended_em", ""),
                "mdm_overall": action.get("mdm_overall", ""),
                "modifier_25": action.get("modifier_25", ""),
                "status": status,
                "status_class": action_class(status),
                "reason": simple_reason(action),
                "guideline_note": guideline_note(action),
                "action": action,
                "excluded": False,
            }
        )

    return rows


def sort_rows(rows):
    def key(row):
        note_id = row.get("note_id", "")
        match = re.search(r"_(\d{3})$", note_id)
        if match:
            return int(match.group(1))
        return 9999

    return sorted(rows, key=key)


def build_detail_sections(rows):
    sections = []

    for row in rows:
        if row.get("status") in ["No change", "Excluded"]:
            continue

        action = row.get("action") or {}

        links = supporting_links(action)

        link_html = ""
        if links:
            items = []
            for label, path in links:
                try:
                    href = Path(path).resolve().as_uri()
                    items.append(f'<li><a href="{esc(href)}">{esc(label)}</a></li>')
                except Exception:
                    items.append(f"<li>{esc(label)}: {esc(path)}</li>")
            link_html = "<ul>" + "".join(items) + "</ul>"
        else:
            link_html = "<p>No supporting file link available.</p>"

        sections.append(
            f"""
            <section class="detail-card">
              <h3>{esc(row.get("patient_name"))}</h3>
              <p><strong>Charged CPTs:</strong> {esc(row.get("charged_cpts"))}</p>
              <p><strong>Analyzer Recommendation:</strong> {esc(row.get("ai_cpts"))}</p>
              <p><strong>Issue:</strong> {esc(row.get("status"))}</p>
              <p><strong>Reason:</strong> {esc(row.get("reason"))}</p>
              <p><strong>Reference / documentation guideline note:</strong> {esc(row.get("guideline_note"))}</p>
              <p><strong>MDM Overall:</strong> {esc(row.get("mdm_overall"))}</p>
              <p><strong>Modifier 25:</strong> {esc(row.get("modifier_25"))}</p>
              <div><strong>Supporting files:</strong>{link_html}</div>
            </section>
            """
        )

    if not sections:
        return "<p>No detailed review items.</p>"

    return "\n".join(sections)


def html_document(summary, rows, source_json):
    total = summary.get("total_encounters_in_batch", len(rows))
    reviewed = summary.get("total_encounters_reviewed", "")
    excluded = summary.get("excluded_encounters", "")
    actionable = len([r for r in rows if r.get("status") not in ["No change", "Excluded"]])

    generated = datetime.now().isoformat(timespec="seconds")

    table_rows = []

    for row in rows:
        cls = row.get("status_class", "review")

        table_rows.append(
            f"""
            <tr class="{esc(cls)}">
              <td>{esc(row.get("note_id"))}</td>
              <td>{esc(row.get("patient_name"))}</td>
              <td>{esc(row.get("dob"))}</td>
              <td>{esc(row.get("dos"))}</td>
              <td>{esc(row.get("account_number"))}</td>
              <td>{esc(row.get("charged_cpts"))}</td>
              <td>{esc(row.get("ai_cpts"))}</td>
              <td>{esc(row.get("documented_em"))}</td>
              <td>{esc(row.get("recommended_em"))}</td>
              <td>{esc(row.get("mdm_overall"))}</td>
              <td><span class="badge {esc(cls)}">{esc(row.get("status"))}</span></td>
              <td>{esc(row.get("reason"))}</td>
            </tr>
            """
        )

    details = build_detail_sections(rows)

    return f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>Provider Review Dashboard v4</title>
  <style>
    body {{
      font-family: Arial, Helvetica, sans-serif;
      margin: 24px;
      background: #f6f8fb;
      color: #1f2937;
    }}
    h1 {{
      margin-bottom: 4px;
    }}
    .subtitle {{
      color: #6b7280;
      margin-top: 0;
    }}
    .summary {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin: 20px 0;
    }}
    .metric {{
      background: white;
      border: 1px solid #d1d5db;
      border-radius: 10px;
      padding: 14px 18px;
      min-width: 150px;
      box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }}
    .metric .number {{
      font-size: 26px;
      font-weight: 700;
    }}
    .metric .label {{
      color: #6b7280;
      font-size: 13px;
      margin-top: 4px;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: white;
      border: 1px solid #d1d5db;
      border-radius: 10px;
      overflow: hidden;
      box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }}
    th {{
      background: #111827;
      color: white;
      text-align: left;
      padding: 10px;
      font-size: 13px;
      position: sticky;
      top: 0;
    }}
    td {{
      padding: 9px 10px;
      border-top: 1px solid #e5e7eb;
      vertical-align: top;
      font-size: 13px;
    }}
    tr.ok {{
      background: #f0fdf4;
    }}
    tr.warning {{
      background: #fff7ed;
    }}
    tr.info {{
      background: #eff6ff;
    }}
    tr.modifier {{
      background: #fdf4ff;
    }}
    tr.excluded {{
      background: #f3f4f6;
      color: #6b7280;
    }}
    .badge {{
      display: inline-block;
      border-radius: 999px;
      padding: 4px 8px;
      font-size: 12px;
      font-weight: 700;
      white-space: nowrap;
    }}
    .badge.ok {{
      background: #bbf7d0;
      color: #166534;
    }}
    .badge.warning {{
      background: #fed7aa;
      color: #9a3412;
    }}
    .badge.info {{
      background: #bfdbfe;
      color: #1e40af;
    }}
    .badge.modifier {{
      background: #f5d0fe;
      color: #86198f;
    }}
    .badge.excluded {{
      background: #e5e7eb;
      color: #374151;
    }}
    .badge.review {{
      background: #fde68a;
      color: #92400e;
    }}
    .section-title {{
      margin-top: 34px;
      border-bottom: 2px solid #d1d5db;
      padding-bottom: 8px;
    }}
    .detail-card {{
      background: white;
      border: 1px solid #d1d5db;
      border-radius: 10px;
      padding: 16px;
      margin: 14px 0;
      box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }}
    .note {{
      background: #fffbeb;
      border: 1px solid #fde68a;
      border-radius: 10px;
      padding: 12px 14px;
      margin: 16px 0;
    }}
    a {{
      color: #2563eb;
    }}
  </style>
</head>
<body>
  <h1>Provider Review Dashboard v4</h1>
  <p class="subtitle">Simplified provider worklist generated {esc(generated)}</p>

  <div class="summary">
    <div class="metric"><div class="number">{esc(total)}</div><div class="label">Total Encounters</div></div>
    <div class="metric"><div class="number">{esc(reviewed)}</div><div class="label">Reviewed</div></div>
    <div class="metric"><div class="number">{esc(excluded)}</div><div class="label">Excluded</div></div>
    <div class="metric"><div class="number">{esc(actionable)}</div><div class="label">Action Needed</div></div>
  </div>

  <div class="note">
    <strong>Purpose:</strong> This dashboard is a provider-facing worklist. The main table shows each patient, the CPT codes charged, the analyzer recommendation, and whether review is needed. Detailed guideline notes are listed below only for review items.
  </div>

  <h2 class="section-title">Patient Coding Worklist</h2>

  <table>
    <thead>
      <tr>
        <th>Note</th>
        <th>Patient</th>
        <th>DOB</th>
        <th>DOS</th>
        <th>Account</th>
        <th>CPTs Charged</th>
        <th>AI Recommended CPTs</th>
        <th>Doc E/M</th>
        <th>AI E/M</th>
        <th>MDM</th>
        <th>Status</th>
        <th>Reason</th>
      </tr>
    </thead>
    <tbody>
      {"".join(table_rows)}
    </tbody>
  </table>

  <h2 class="section-title">Review Notes and Documentation References</h2>
  {details}

  <h2 class="section-title">Source</h2>
  <p>Provider action summary: {esc(source_json)}</p>
</body>
</html>
"""


def main():
    source_json = latest_provider_summary_json()

    if not source_json:
        print("Provider Review Dashboard v4")
        print("=" * 100)
        print("FAIL: No provider_action_summary.json found.")
        print(f"Searched: {PROVIDER_SUMMARY_DIR}")
        return

    summary = load_json(source_json)

    if not isinstance(summary, dict):
        print("Provider Review Dashboard v4")
        print("=" * 100)
        print(f"FAIL: Could not load JSON: {source_json}")
        return

    rows = sort_rows(build_rows(summary))

    html_text = html_document(summary, rows, source_json)

    OUTPUT_HTML.write_text(html_text, encoding="utf-8")

    print()
    print("Provider Review Dashboard v4")
    print("=" * 100)
    print(f"Source summary: {source_json}")
    print(f"Rows:           {len(rows)}")
    print(f"Output:         {OUTPUT_HTML}")
    print()
    print("Open with:")
    print(f'start "{OUTPUT_HTML}"')


if __name__ == "__main__":
    main()
