#!/usr/bin/env python
"""
80_html_audit_report.py

Generate a professional HTML coder audit report from the latest
encounter justification text report created by script 79.

Usage:
    python scripts\80_html_audit_report.py

Optional:
    python scripts\80_html_audit_report.py path\to\encounter_justification.txt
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


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def find_latest_report() -> Path:
    files = sorted(
        INPUT_DIR.glob("*_encounter_justification_*.txt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not files:
        raise FileNotFoundError(f"No encounter justification reports found in: {INPUT_DIR}")

    return files[0]


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def split_sections(report: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "Header"
    sections[current] = []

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
    summary_lines = sections.get("Recommended Coding Summary", [])
    summary = {
        "recommended_em": "Not identified",
        "documented_cpt": "Not identified",
        "documented_icd": "Not identified",
    }

    for line in summary_lines:
        if line.startswith("Recommended E/M CPT:"):
            summary["recommended_em"] = line.split(":", 1)[1].strip()
        elif line.startswith("Documented CPT Codes:"):
            summary["documented_cpt"] = line.split(":", 1)[1].strip()
        elif line.startswith("Documented ICD Codes:"):
            summary["documented_icd"] = line.split(":", 1)[1].strip()

    return summary


def extract_mdm(sections: dict[str, list[str]]) -> dict[str, str]:
    mdm_lines = sections.get("MDM Assessment", [])
    mdm = {
        "Problems": "Not identified",
        "Data": "Not identified",
        "Risk": "Not identified",
        "Overall": "Not identified",
    }

    for line in mdm_lines:
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            if key in mdm:
                mdm[key] = value

    return mdm


def lines_to_bullets(lines: list[str]) -> list[str]:
    bullets = []

    for line in lines:
        clean = line.strip()
        if not clean:
            continue

        if clean.startswith("- "):
            clean = clean[2:].strip()

        bullets.append(clean)

    return bullets


def badge_class(value: str) -> str:
    lower = value.lower()

    if lower in {"moderate", "99214"}:
        return "badge green"

    if lower in {"low", "limited", "99213"}:
        return "badge yellow"

    if lower in {"minimal", "99212", "none identified", "not identified"}:
        return "badge gray"

    return "badge blue"


def html_escape(text: str) -> str:
    return html.escape(text, quote=True)


def render_bullet_section(title: str, items: list[str], empty_text: str = "None identified") -> str:
    if not items:
        body = f"<p class='muted'>{html_escape(empty_text)}</p>"
    else:
        bullet_items = "\n".join(f"<li>{html_escape(item)}</li>" for item in items)
        body = f"<ul>{bullet_items}</ul>"

    return f"""
    <section class="card">
      <h2>{html_escape(title)}</h2>
      {body}
    </section>
    """


def render_mdm_card(mdm: dict[str, str]) -> str:
    rows = []

    for key in ["Problems", "Data", "Risk", "Overall"]:
        value = mdm.get(key, "Not identified")
        rows.append(
            f"""
            <tr>
              <td>{html_escape(key)}</td>
              <td><span class="{badge_class(value)}">{html_escape(value)}</span></td>
            </tr>
            """
        )

    return f"""
    <section class="card">
      <h2>MDM Assessment</h2>
      <table>
        <tbody>
          {''.join(rows)}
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
          <p class="muted">No guideline evidence found.</p>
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
        evidence_text = "<pre>" + html_escape("\n".join(clean_lines)) + "</pre>"
        return f"""
        <section class="card">
          <h2>CPT Guideline Evidence</h2>
          {evidence_text}
        </section>
        """

    rendered_blocks = []

    for code, evidence_lines in blocks:
        evidence_html = "<pre>" + html_escape("\n".join(evidence_lines)) + "</pre>"
        rendered_blocks.append(
            f"""
            <details open>
              <summary>CPT {html_escape(code)}</summary>
              {evidence_html}
            </details>
            """
        )

    return f"""
    <section class="card">
      <h2>CPT Guideline Evidence</h2>
      {''.join(rendered_blocks)}
    </section>
    """


def render_justification(lines: list[str]) -> str:
    paragraphs = []

    for line in lines:
        clean = normalize_space(line)
        if clean:
            paragraphs.append(f"<p>{html_escape(clean)}</p>")

    if not paragraphs:
        paragraphs.append("<p class='muted'>No coder-facing justification available.</p>")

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

    problems = lines_to_bullets(sections.get("Problems Addressed", []))
    procedures = lines_to_bullets(sections.get("Procedure Documentation", []))
    data = lines_to_bullets(sections.get("Data Reviewed", []))
    risk = lines_to_bullets(sections.get("Risk", []))

    generated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    recommended_em = summary["recommended_em"]
    documented_cpt = summary["documented_cpt"]
    documented_icd = summary["documented_icd"]

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>AI Coding Audit Report</title>
  <style>
    :root {{
      --bg: #f4f6f8;
      --card: #ffffff;
      --text: #1f2937;
      --muted: #6b7280;
      --border: #d1d5db;
      --blue: #2563eb;
      --green: #16a34a;
      --yellow: #ca8a04;
      --red: #dc2626;
      --gray: #6b7280;
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin: 0;
      padding: 0;
      background: var(--bg);
      color: var(--text);
      font-family: Arial, Helvetica, sans-serif;
      line-height: 1.5;
    }}

    .page {{
      max-width: 1100px;
      margin: 0 auto;
      padding: 32px;
    }}

    .hero {{
      background: linear-gradient(135deg, #1e3a8a, #2563eb);
      color: white;
      border-radius: 18px;
      padding: 28px;
      margin-bottom: 24px;
      box-shadow: 0 10px 25px rgba(0,0,0,0.12);
    }}

    .hero h1 {{
      margin: 0 0 8px 0;
      font-size: 32px;
    }}

    .hero p {{
      margin: 4px 0;
      opacity: 0.92;
    }}

    .grid {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 16px;
      margin-bottom: 24px;
    }}

    .metric {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px;
      box-shadow: 0 4px 14px rgba(0,0,0,0.06);
    }}

    .metric .label {{
      color: var(--muted);
      font-size: 13px;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      margin-bottom: 8px;
    }}

    .metric .value {{
      font-size: 22px;
      font-weight: bold;
    }}

    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 22px;
      margin-bottom: 18px;
      box-shadow: 0 4px 14px rgba(0,0,0,0.06);
    }}

    .card h2 {{
      margin: 0 0 14px 0;
      font-size: 21px;
      color: #111827;
      border-bottom: 1px solid var(--border);
      padding-bottom: 8px;
    }}

    ul {{
      margin: 0;
      padding-left: 22px;
    }}

    li {{
      margin: 6px 0;
    }}

    table {{
      width: 100%;
      border-collapse: collapse;
    }}

    td {{
      border-bottom: 1px solid var(--border);
      padding: 10px 8px;
    }}

    td:first-child {{
      font-weight: bold;
      width: 35%;
    }}

    .badge {{
      display: inline-block;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 13px;
      font-weight: bold;
      color: white;
    }}

    .green {{
      background: var(--green);
    }}

    .yellow {{
      background: var(--yellow);
    }}

    .blue {{
      background: var(--blue);
    }}

    .gray {{
      background: var(--gray);
    }}

    .muted {{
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
      color: #111827;
    }}

    pre {{
      white-space: pre-wrap;
      word-wrap: break-word;
      background: #111827;
      color: #f9fafb;
      border-radius: 10px;
      padding: 14px;
      overflow-x: auto;
      font-size: 13px;
    }}

    .footer {{
      text-align: center;
      color: var(--muted);
      font-size: 12px;
      margin-top: 24px;
    }}

    @media print {{
      body {{
        background: white;
      }}

      .page {{
        padding: 0;
        max-width: none;
      }}

      .hero,
      .card,
      .metric {{
        box-shadow: none;
      }}

      details {{
        page-break-inside: avoid;
      }}
    }}

    @media (max-width: 800px) {{
      .grid {{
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
      <h1>AI Coding Audit Report</h1>
      <p><strong>Generated:</strong> {html_escape(generated)}</p>
      <p><strong>Source Report:</strong> {html_escape(str(report_path))}</p>
    </header>

    <section class="grid">
      <div class="metric">
        <div class="label">Recommended E/M</div>
        <div class="value"><span class="{badge_class(recommended_em)}">{html_escape(recommended_em)}</span></div>
      </div>
      <div class="metric">
        <div class="label">Documented CPT Codes</div>
        <div class="value">{html_escape(documented_cpt)}</div>
      </div>
      <div class="metric">
        <div class="label">Documented ICD Codes</div>
        <div class="value">{html_escape(documented_icd)}</div>
      </div>
    </section>

    {render_bullet_section("Problems Addressed", problems)}
    {render_bullet_section("Procedure Documentation", procedures)}
    {render_bullet_section("Data Reviewed", data)}
    {render_bullet_section("Risk", risk)}
    {render_mdm_card(mdm)}
    {render_evidence(sections.get("CPT Guideline Evidence", []))}
    {render_justification(sections.get("Coder-Facing Justification", []))}

    <div class="footer">
      Generated by AI_PDF_Analyzer local coding audit pipeline.
    </div>
  </div>
</body>
</html>
"""

    return html_doc


def save_html(html_doc: str, report_path: Path) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = report_path.stem.replace("_encounter_justification", "_html_audit")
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

    print("HTML Audit Report Generated")
    print("=" * 80)
    print(f"Input report: {report_path}")
    print(f"HTML report:  {out_path}")
    print("")
    print("Open it with:")
    print(f"start {out_path}")


if __name__ == "__main__":
    main()