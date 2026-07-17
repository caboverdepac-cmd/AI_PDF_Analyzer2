#!/usr/bin/env python
"""
81_html_audit_dashboard_v2.py

Professional HTML coding audit dashboard.

Reads the latest text report from:
    output\encounter_justifications

Creates an enhanced dashboard with:
- Recommended billing card
- ICD validation table
- CPT validation table
- MDM table
- Audit findings
- Modifier 25 review
- Collapsible evidence sections
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = PROJECT_ROOT / "output" / "encounter_justifications"
OUTPUT_DIR = PROJECT_ROOT / "output" / "html_audit_reports"


SECTION_NAMES = [
    "Recommended Coding Summary",
    "Problems Addressed",
    "Procedure Documentation",
    "Data Reviewed",
    "Risk",
    "MDM Assessment",
    "CPT Guideline Evidence",
    "Coder-Facing Justification",
]


ICD_DESCRIPTIONS = {
    "R49.0": "Dysphonia",
    "J30.1": "Allergic rhinitis due to pollen",
    "R09.81": "Nasal congestion",
    "H69.82": "Other specified disorders of Eustachian tube",
    "R09.82": "Postnasal drip",
    "R04.0": "Epistaxis",
    "J32.9": "Chronic sinusitis, unspecified",
    "J01.90": "Acute sinusitis, unspecified",
}


CPT_DESCRIPTIONS = {
    "99212": "Established patient office visit, minimal MDM",
    "99213": "Established patient office visit, low MDM",
    "99214": "Established patient office visit, moderate MDM",
    "99215": "Established patient office visit, high MDM",
    "31231": "Diagnostic nasal endoscopy",
    "96127": "Brief emotional/behavioral assessment",
}


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def find_latest_report() -> Path:
    files = sorted(
        INPUT_DIR.glob("*_encounter_justification_*.txt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not files:
        raise FileNotFoundError(f"No encounter justification reports found in: {INPUT_DIR}")

    return files[0]


def split_sections(report: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"Header": []}
    current = "Header"

    for raw_line in report.splitlines():
        line = raw_line.rstrip()

        if line.strip() in SECTION_NAMES:
            current = line.strip()
            sections[current] = []
            continue

        if re.fullmatch(r"[-=]{5,}", line.strip()):
            continue

        sections.setdefault(current, []).append(line)

    return sections


def extract_summary(sections: dict[str, list[str]]) -> dict[str, str]:
    summary = {
        "recommended_em": "Not identified",
        "documented_cpt": "None identified",
        "documented_icd": "None identified",
    }

    for line in sections.get("Recommended Coding Summary", []):
        if line.startswith("Recommended E/M CPT:"):
            summary["recommended_em"] = line.split(":", 1)[1].strip()
        elif line.startswith("Documented CPT Codes:"):
            summary["documented_cpt"] = line.split(":", 1)[1].strip()
        elif line.startswith("Documented ICD Codes:"):
            summary["documented_icd"] = line.split(":", 1)[1].strip()

    return summary


def extract_mdm(sections: dict[str, list[str]]) -> dict[str, str]:
    mdm = {
        "Problems": "Not identified",
        "Data": "Not identified",
        "Risk": "Not identified",
        "Overall": "Not identified",
    }

    for line in sections.get("MDM Assessment", []):
        if ":" not in line:
            continue

        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()

        if key in mdm:
            mdm[key] = value

    return mdm


def lines_to_items(lines: list[str]) -> list[str]:
    items = []

    for line in lines:
        clean = normalize_space(line)

        if not clean:
            continue

        if clean.startswith("- "):
            clean = clean[2:].strip()

        if clean:
            items.append(clean)

    return items


def split_codes(raw: str) -> list[str]:
    if not raw or raw.lower() in {"none identified", "not identified"}:
        return []

    return [code.strip() for code in raw.split(",") if code.strip()]


def badge_class(value: str) -> str:
    lower = value.lower()

    if lower in {"supported", "pass", "moderate", "99214"}:
        return "badge green"

    if lower in {"review", "warning", "limited", "low", "99213"}:
        return "badge yellow"

    if lower in {"not supported", "fail", "high risk"}:
        return "badge red"

    return "badge gray"


def render_badge(value: str) -> str:
    return f"<span class='{badge_class(value)}'>{esc(value)}</span>"


def code_in_items(code: str, items: list[str]) -> bool:
    joined = " | ".join(items).lower()
    return code.lower() in joined


def build_icd_rows(icd_codes: list[str], problems: list[str]) -> str:
    rows = []

    for code in icd_codes:
        desc = ICD_DESCRIPTIONS.get(code, "Description not mapped")
        status = "Supported" if code_in_items(code, problems) or desc.lower() in " | ".join(problems).lower() else "Review"

        rows.append(
            f"""
            <tr>
              <td><strong>{esc(code)}</strong></td>
              <td>{esc(desc)}</td>
              <td>{render_badge(status)}</td>
            </tr>
            """
        )

    if not rows:
        return """
        <tr>
          <td colspan="3" class="muted">No documented ICD codes identified.</td>
        </tr>
        """

    return "".join(rows)


def build_cpt_rows(cpt_codes: list[str], recommended_em: str, procedures: list[str], mdm: dict[str, str]) -> str:
    rows = []

    for code in cpt_codes:
        desc = CPT_DESCRIPTIONS.get(code, "Description not mapped")
        status = "Review"
        rationale = "Needs additional validation."

        if code == recommended_em:
            status = "Supported"
            rationale = f"Recommended E/M level matches overall MDM: {mdm.get('Overall', 'Not identified')}."

        elif code == "31231":
            if any("Diagnostic nasal endoscopy performed" in item for item in procedures):
                status = "Supported"
                rationale = "Diagnostic nasal endoscopy documentation identified."
            else:
                status = "Review"
                rationale = "CPT 31231 documented, but endoscopy documentation was not clearly extracted."

        elif code == "96127":
            status = "Review"
            rationale = "Questionnaire/brief assessment code detected. Evidence retrieval should be reviewed."

        rows.append(
            f"""
            <tr>
              <td><strong>{esc(code)}</strong></td>
              <td>{esc(desc)}</td>
              <td>{render_badge(status)}</td>
              <td>{esc(rationale)}</td>
            </tr>
            """
        )

    if not rows:
        return """
        <tr>
          <td colspan="4" class="muted">No documented CPT codes identified.</td>
        </tr>
        """

    return "".join(rows)


def build_audit_findings(
    recommended_em: str,
    cpt_codes: list[str],
    procedures: list[str],
    risk: list[str],
    mdm: dict[str, str],
) -> list[tuple[str, str, str]]:
    findings = []

    if recommended_em == "99214" and mdm.get("Overall") == "Moderate":
        findings.append(("PASS", "Moderate MDM supports 99214", "Overall MDM is Moderate."))

    if "31231" in cpt_codes and any("Diagnostic nasal endoscopy performed" in item for item in procedures):
        findings.append(("PASS", "Diagnostic nasal endoscopy documented", "Procedure documentation supports CPT 31231 review."))

    if any("Prescription medication management" in item for item in risk):
        findings.append(("PASS", "Prescription medication management documented", "Risk element supports moderate risk."))

    if "96127" in cpt_codes:
        findings.append(("WARNING", "96127 requires focused evidence review", "Current guideline evidence may not be specific enough."))

    if "31231" in cpt_codes and recommended_em.startswith("992"):
        findings.append(("WARNING", "Modifier 25 review recommended", "Separate E/M with procedure may require modifier 25 depending on payer rules."))

    if not findings:
        findings.append(("REVIEW", "No automated audit findings generated", "Manual review recommended."))

    return findings


def render_recommended_billing(recommended_em: str, cpt_codes: list[str]) -> str:
    recommended_codes = []

    if recommended_em and recommended_em != "Not identified":
        recommended_codes.append(recommended_em)

    for code in cpt_codes:
        if code not in recommended_codes:
            recommended_codes.append(code)

    chips = "".join(f"<span class='code-chip'>{esc(code)}</span>" for code in recommended_codes)

    return f"""
    <section class="card recommendation">
      <h2>Recommended Billing</h2>
      <div class="code-row">{chips}</div>
      <p class="muted">Final billing should be confirmed by coder review, payer policy, and documentation requirements.</p>
    </section>
    """


def render_simple_list(title: str, items: list[str]) -> str:
    if items:
        body = "<ul>" + "".join(f"<li>{esc(item)}</li>" for item in items) + "</ul>"
    else:
        body = "<p class='muted'>None identified.</p>"

    return f"""
    <section class="card">
      <h2>{esc(title)}</h2>
      {body}
    </section>
    """


def render_mdm(mdm: dict[str, str]) -> str:
    rows = ""

    for key in ["Problems", "Data", "Risk", "Overall"]:
        value = mdm.get(key, "Not identified")
        rows += f"""
        <tr>
          <td>{esc(key)}</td>
          <td>{render_badge(value)}</td>
        </tr>
        """

    return f"""
    <section class="card">
      <h2>MDM Assessment</h2>
      <table>
        <tbody>{rows}</tbody>
      </table>
    </section>
    """


def render_icd_table(icd_codes: list[str], problems: list[str]) -> str:
    return f"""
    <section class="card">
      <h2>ICD Validation</h2>
      <table>
        <thead>
          <tr>
            <th>ICD</th>
            <th>Description</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {build_icd_rows(icd_codes, problems)}
        </tbody>
      </table>
    </section>
    """


def render_cpt_table(cpt_codes: list[str], recommended_em: str, procedures: list[str], mdm: dict[str, str]) -> str:
    return f"""
    <section class="card">
      <h2>CPT Validation</h2>
      <table>
        <thead>
          <tr>
            <th>CPT</th>
            <th>Description</th>
            <th>Status</th>
            <th>Rationale</th>
          </tr>
        </thead>
        <tbody>
          {build_cpt_rows(cpt_codes, recommended_em, procedures, mdm)}
        </tbody>
      </table>
    </section>
    """


def render_audit_findings(findings: list[tuple[str, str, str]]) -> str:
    cards = []

    for status, title, detail in findings:
        cards.append(
            f"""
            <div class="finding">
              <div>{render_badge(status)}</div>
              <div>
                <strong>{esc(title)}</strong>
                <p>{esc(detail)}</p>
              </div>
            </div>
            """
        )

    return f"""
    <section class="card">
      <h2>Audit Findings</h2>
      {''.join(cards)}
    </section>
    """


def render_modifier_review(cpt_codes: list[str], recommended_em: str) -> str:
    if "31231" in cpt_codes and recommended_em.startswith("992"):
        status = "Review"
        text = (
            "Modifier 25 may be required when a separately identifiable E/M service "
            "is billed on the same date as diagnostic nasal endoscopy."
        )
    else:
        status = "Not indicated"
        text = "No same-day E/M plus procedure combination was identified."

    return f"""
    <section class="card">
      <h2>Modifier Review</h2>
      <table>
        <tbody>
          <tr>
            <td>Modifier 25 Candidate</td>
            <td>{render_badge(status)}</td>
          </tr>
          <tr>
            <td>Reason</td>
            <td>{esc(text)}</td>
          </tr>
        </tbody>
      </table>
    </section>
    """


def render_evidence(lines: list[str]) -> str:
    clean_lines = [line.rstrip() for line in lines if line.strip()]

    if not clean_lines:
        return """
        <section class="card">
          <h2>CPT Guideline Evidence</h2>
          <p class="muted">No evidence available.</p>
        </section>
        """

    blocks = []
    current_code = None
    current_lines = []

    for line in clean_lines:
        if re.fullmatch(r"\d{5}:", line.strip()):
            if current_code:
                blocks.append((current_code, current_lines))
            current_code = line.strip().replace(":", "")
            current_lines = []
        else:
            current_lines.append(line)

    if current_code:
        blocks.append((current_code, current_lines))

    if not blocks:
        return f"""
        <section class="card">
          <h2>CPT Guideline Evidence</h2>
          <pre>{esc(chr(10).join(clean_lines))}</pre>
        </section>
        """

    html_blocks = []

    for code, evidence_lines in blocks:
        html_blocks.append(
            f"""
            <details>
              <summary>CPT {esc(code)}</summary>
              <pre>{esc(chr(10).join(evidence_lines))}</pre>
            </details>
            """
        )

    return f"""
    <section class="card">
      <h2>CPT Guideline Evidence</h2>
      {''.join(html_blocks)}
    </section>
    """


def render_justification(lines: list[str]) -> str:
    paragraphs = []

    for line in lines:
        clean = normalize_space(line)
        if clean:
            paragraphs.append(f"<p>{esc(clean)}</p>")

    if not paragraphs:
        paragraphs.append("<p class='muted'>No justification available.</p>")

    return f"""
    <section class="card">
      <h2>Coder-Facing Justification</h2>
      {''.join(paragraphs)}
    </section>
    """


def build_html(report_path: Path, report_text: str) -> str:
    sections = split_sections(report_text)
    summary = extract_summary(sections)
    mdm = extract_mdm(sections)

    recommended_em = summary["recommended_em"]
    cpt_codes = split_codes(summary["documented_cpt"])
    icd_codes = split_codes(summary["documented_icd"])

    problems = lines_to_items(sections.get("Problems Addressed", []))
    procedures = lines_to_items(sections.get("Procedure Documentation", []))
    data = lines_to_items(sections.get("Data Reviewed", []))
    risk = lines_to_items(sections.get("Risk", []))

    findings = build_audit_findings(recommended_em, cpt_codes, procedures, risk, mdm)
    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>AI Coding Audit Dashboard</title>
  <style>
    :root {{
      --bg: #f3f4f6;
      --card: #ffffff;
      --text: #111827;
      --muted: #6b7280;
      --border: #d1d5db;
      --blue: #2563eb;
      --green: #16a34a;
      --yellow: #ca8a04;
      --red: #dc2626;
      --gray: #6b7280;
      --dark: #0f172a;
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Arial, Helvetica, sans-serif;
      line-height: 1.5;
    }}

    .page {{
      max-width: 1200px;
      margin: 0 auto;
      padding: 32px;
    }}

    .hero {{
      background: linear-gradient(135deg, #0f172a, #1d4ed8);
      color: white;
      border-radius: 20px;
      padding: 30px;
      margin-bottom: 24px;
    }}

    .hero h1 {{
      margin: 0 0 8px 0;
      font-size: 34px;
    }}

    .hero p {{
      margin: 4px 0;
      opacity: 0.92;
    }}

    .grid-3 {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 16px;
      margin-bottom: 20px;
    }}

    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 16px;
    }}

    .metric,
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 18px;
      box-shadow: 0 5px 18px rgba(15, 23, 42, 0.08);
    }}

    .metric {{
      padding: 18px;
    }}

    .metric-label {{
      color: var(--muted);
      text-transform: uppercase;
      font-size: 12px;
      letter-spacing: 0.06em;
      margin-bottom: 8px;
    }}

    .metric-value {{
      font-weight: bold;
      font-size: 24px;
    }}

    .card {{
      padding: 22px;
      margin-bottom: 18px;
    }}

    .card h2 {{
      margin: 0 0 14px 0;
      padding-bottom: 8px;
      border-bottom: 1px solid var(--border);
      font-size: 21px;
    }}

    .recommendation {{
      border-left: 8px solid var(--green);
    }}

    .code-row {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      margin: 14px 0;
    }}

    .code-chip {{
      background: #eef2ff;
      border: 1px solid #c7d2fe;
      color: #1e3a8a;
      border-radius: 999px;
      padding: 8px 14px;
      font-weight: bold;
      font-size: 18px;
    }}

    .badge {{
      display: inline-block;
      color: white;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      font-weight: bold;
      text-transform: uppercase;
    }}

    .green {{
      background: var(--green);
    }}

    .yellow {{
      background: var(--yellow);
    }}

    .red {{
      background: var(--red);
    }}

    .gray {{
      background: var(--gray);
    }}

    table {{
      width: 100%;
      border-collapse: collapse;
    }}

    th {{
      text-align: left;
      color: #374151;
      background: #f9fafb;
      border-bottom: 1px solid var(--border);
      padding: 10px;
    }}

    td {{
      border-bottom: 1px solid var(--border);
      padding: 10px;
      vertical-align: top;
    }}

    ul {{
      margin: 0;
      padding-left: 22px;
    }}

    li {{
      margin: 6px 0;
    }}

    .finding {{
      display: grid;
      grid-template-columns: 100px 1fr;
      gap: 12px;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
      margin-bottom: 10px;
      background: #f9fafb;
    }}

    .finding p {{
      margin: 4px 0 0 0;
      color: var(--muted);
    }}

    details {{
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px 14px;
      margin-bottom: 12px;
      background: #f9fafb;
    }}

    summary {{
      cursor: pointer;
      font-weight: bold;
    }}

    pre {{
      white-space: pre-wrap;
      word-wrap: break-word;
      background: var(--dark);
      color: white;
      border-radius: 10px;
      padding: 14px;
      overflow-x: auto;
      font-size: 13px;
    }}

    .muted {{
      color: var(--muted);
    }}

    .footer {{
      text-align: center;
      color: var(--muted);
      font-size: 12px;
      margin-top: 28px;
    }}

    @media print {{
      body {{
        background: white;
      }}

      .page {{
        max-width: none;
        padding: 0;
      }}

      .metric,
      .card {{
        box-shadow: none;
      }}

      details,
      .card {{
        page-break-inside: avoid;
      }}
    }}

    @media (max-width: 900px) {{
      .grid-3,
      .grid-2 {{
        grid-template-columns: 1fr;
      }}

      .page {{
        padding: 16px;
      }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <header class="hero">
      <h1>AI Coding Audit Dashboard</h1>
      <p><strong>Generated:</strong> {esc(generated)}</p>
      <p><strong>Source:</strong> {esc(report_path)}</p>
    </header>

    <section class="grid-3">
      <div class="metric">
        <div class="metric-label">Recommended E/M</div>
        <div class="metric-value">{render_badge(recommended_em)}</div>
      </div>
      <div class="metric">
        <div class="metric-label">MDM Overall</div>
        <div class="metric-value">{render_badge(mdm.get("Overall", "Not identified"))}</div>
      </div>
      <div class="metric">
        <div class="metric-label">Modifier 25</div>
        <div class="metric-value">{render_badge("Review" if "31231" in cpt_codes and recommended_em.startswith("992") else "Not indicated")}</div>
      </div>
    </section>

    {render_recommended_billing(recommended_em, cpt_codes)}

    <section class="grid-2">
      {render_simple_list("Problems Addressed", problems)}
      {render_simple_list("Risk", risk)}
    </section>

    <section class="grid-2">
      {render_simple_list("Procedure Documentation", procedures)}
      {render_simple_list("Data Reviewed", data)}
    </section>

    {render_mdm(mdm)}
    {render_icd_table(icd_codes, problems)}
    {render_cpt_table(cpt_codes, recommended_em, procedures, mdm)}
    {render_modifier_review(cpt_codes, recommended_em)}
    {render_audit_findings(findings)}
    {render_evidence(sections.get("CPT Guideline Evidence", []))}
    {render_justification(sections.get("Coder-Facing Justification", []))}

    <div class="footer">
      Generated by AI_PDF_Analyzer local coding audit pipeline.
    </div>
  </div>
</body>
</html>
"""


def save_html(html_doc: str, report_path: Path) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = report_path.stem.replace("_encounter_justification", "_dashboard_v2")
    out_path = OUTPUT_DIR / f"{base}_{timestamp}.html"

    out_path.write_text(html_doc, encoding="utf-8")
    return out_path


def main() -> None:
    if len(sys.argv) >= 2:
        report_path = Path(sys.argv[1])
    else:
        report_path = find_latest_report()

    if not report_path.exists():
        print(f"ERROR: Report file not found: {report_path}")
        sys.exit(1)

    report_text = read_text(report_path)
    html_doc = build_html(report_path, report_text)
    out_path = save_html(html_doc, report_path)

    print("HTML Audit Dashboard v2 Generated")
    print("=" * 80)
    print(f"Input report: {report_path}")
    print(f"HTML report:  {out_path}")
    print("")
    print("Open it with:")
    print(f"start {out_path}")


if __name__ == "__main__":
    main()