#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
108_executive_dashboard_builder.py

Purpose:
    Build an executive-level local HTML dashboard from Script 105 and Script 106.

Inputs:
    output/audit_findings/audit_findings_summary.json
    output/revenue_opportunities/revenue_opportunity_summary.json
    output/revenue_opportunities/revenue_opportunities_by_encounter.json

Output:
    output/executive_dashboards/executive_dashboard.html

Guardrail:
    This dashboard displays local audit/revenue findings only.
    PubMed/literature is not used to determine CPT, ICD, E/M, Modifier 25,
    or billing decisions.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[1]

AUDIT_FINDINGS_SUMMARY = PROJECT_ROOT / "output" / "audit_findings" / "audit_findings_summary.json"
REVENUE_SUMMARY = PROJECT_ROOT / "output" / "revenue_opportunities" / "revenue_opportunity_summary.json"
REVENUE_BY_ENCOUNTER = PROJECT_ROOT / "output" / "revenue_opportunities" / "revenue_opportunities_by_encounter.json"

EXECUTIVE_OUTPUT_DIR = PROJECT_ROOT / "output" / "executive_dashboards"
EXECUTIVE_HTML = EXECUTIVE_OUTPUT_DIR / "executive_dashboard.html"


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return None


def esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value))


def pct(numerator: int, denominator: int) -> str:
    if denominator <= 0:
        return "0%"
    return f"{round((numerator / denominator) * 100, 1)}%"


def metric_card(title: str, value: Any, subtitle: str = "") -> str:
    return f"""
    <div class="metric-card">
        <div class="metric-title">{esc(title)}</div>
        <div class="metric-value">{esc(value)}</div>
        <div class="metric-subtitle">{esc(subtitle)}</div>
    </div>
    """


def badge(value: str) -> str:
    text = str(value or "NONE").upper()

    css = "badge-none"
    if text == "HIGH":
        css = "badge-high"
    elif text == "MEDIUM":
        css = "badge-medium"
    elif text == "REVIEW":
        css = "badge-review"
    elif text == "MODERATE":
        css = "badge-medium"
    elif text == "LOW":
        css = "badge-low"

    return f'<span class="badge {css}">{esc(text)}</span>'


def counter_table(title: str, data: Dict[str, Any]) -> str:
    rows = []

    for key, value in data.items():
        rows.append(f"""
        <tr>
            <td>{esc(key)}</td>
            <td class="number">{esc(value)}</td>
        </tr>
        """)

    if not rows:
        rows.append("<tr><td colspan='2'>No data</td></tr>")

    return f"""
    <div class="panel">
        <h2>{esc(title)}</h2>
        <table>
            <thead>
                <tr>
                    <th>Category</th>
                    <th class="number">Count</th>
                </tr>
            </thead>
            <tbody>
                {''.join(rows)}
            </tbody>
        </table>
    </div>
    """


def build_top_action_rows(records: List[Dict[str, Any]]) -> str:
    priority_order = {
        "HIGH": 1,
        "MEDIUM": 2,
        "COMPLIANCE_REVIEW": 3,
        "REVIEW": 4,
        "NONE": 5,
    }

    sorted_records = sorted(
        records,
        key=lambda r: (
            priority_order.get(str(r.get("priority", "NONE")).upper(), 99),
            str(r.get("encounter_id", "")),
        ),
    )

    rows = []

    for record in sorted_records:
        if record.get("priority") == "REVIEW":
            continue

        rows.append(f"""
        <tr>
            <td class="encounter">{esc(record.get("encounter_id"))}</td>
            <td>{badge(record.get("priority"))}</td>
            <td>{esc(record.get("action_label"))}</td>
            <td>{esc(record.get("recommended_em"))}</td>
            <td>{esc(record.get("missing_em_cpt"))}</td>
            <td>{badge(record.get("documentation_risk"))}</td>
            <td>{esc(record.get("provider_note"))}</td>
        </tr>
        """)

    if not rows:
        rows.append("<tr><td colspan='7'>No actionable revenue opportunities found.</td></tr>")

    return "".join(rows)


def build_review_rows(records: List[Dict[str, Any]]) -> str:
    rows = []

    for record in records:
        if record.get("priority") != "REVIEW":
            continue

        rows.append(f"""
        <tr>
            <td class="encounter">{esc(record.get("encounter_id"))}</td>
            <td>{esc(record.get("recommended_em"))}</td>
            <td>{badge(record.get("documentation_risk"))}</td>
            <td>{esc(record.get("provider_note"))}</td>
        </tr>
        """)

    if not rows:
        rows.append("<tr><td colspan='4'>No review-only encounters found.</td></tr>")

    return "".join(rows)


def build_html(
    audit_summary: Dict[str, Any],
    revenue_summary: Dict[str, Any],
    records: List[Dict[str, Any]],
) -> str:
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    total = int(revenue_summary.get("total_encounters", 0) or 0)
    actionable = int(revenue_summary.get("actionable_revenue_encounters", 0) or 0)
    review_only = int(revenue_summary.get("review_only_encounters", 0) or 0)
    missing_em = int(revenue_summary.get("missing_em_count", 0) or 0)
    mod25 = int(revenue_summary.get("modifier_25_review_count", 0) or 0)

    priority_counts = revenue_summary.get("priority_counts") or {}
    action_label_counts = revenue_summary.get("action_label_counts") or {}
    recommended_em_counts = revenue_summary.get("recommended_em_counts") or {}
    documentation_risk_counts = revenue_summary.get("documentation_risk_counts") or {}

    audit_guardrail = audit_summary.get("guardrail", "")
    revenue_guardrail = revenue_summary.get("guardrail", "")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Executive Audit Dashboard</title>
<style>
    body {{
        margin: 0;
        font-family: Arial, Helvetica, sans-serif;
        background: #f3f4f6;
        color: #111827;
    }}

    header {{
        background: #0f172a;
        color: white;
        padding: 28px 36px;
    }}

    header h1 {{
        margin: 0;
        font-size: 30px;
    }}

    header p {{
        margin: 8px 0 0;
        color: #cbd5e1;
    }}

    main {{
        padding: 28px 36px 44px;
    }}

    .guardrail {{
        background: #fff7ed;
        border-left: 6px solid #f97316;
        padding: 14px 18px;
        border-radius: 8px;
        margin-bottom: 24px;
        font-size: 14px;
    }}

    .metrics {{
        display: grid;
        grid-template-columns: repeat(5, minmax(140px, 1fr));
        gap: 16px;
        margin-bottom: 24px;
    }}

    .metric-card {{
        background: white;
        border-radius: 14px;
        padding: 18px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}

    .metric-title {{
        font-size: 13px;
        color: #64748b;
        margin-bottom: 8px;
    }}

    .metric-value {{
        font-size: 34px;
        font-weight: bold;
        margin-bottom: 6px;
    }}

    .metric-subtitle {{
        font-size: 12px;
        color: #64748b;
    }}

    .panel-grid {{
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 16px;
        margin-bottom: 24px;
    }}

    .panel {{
        background: white;
        border-radius: 14px;
        padding: 18px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}

    h2 {{
        margin-top: 0;
        font-size: 20px;
    }}

    table {{
        width: 100%;
        border-collapse: collapse;
        background: white;
    }}

    th {{
        background: #e5e7eb;
        padding: 10px;
        text-align: left;
        font-size: 13px;
        border-bottom: 1px solid #d1d5db;
    }}

    td {{
        padding: 10px;
        border-bottom: 1px solid #e5e7eb;
        font-size: 13px;
        vertical-align: top;
    }}

    .wide-panel {{
        background: white;
        border-radius: 14px;
        padding: 18px;
        margin-bottom: 24px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}

    .encounter {{
        font-family: Consolas, monospace;
        font-size: 12px;
        max-width: 260px;
        word-break: break-word;
    }}

    .number {{
        text-align: right;
    }}

    .badge {{
        display: inline-block;
        border-radius: 999px;
        padding: 4px 8px;
        font-size: 11px;
        font-weight: bold;
        white-space: nowrap;
    }}

    .badge-high {{
        background: #fee2e2;
        color: #991b1b;
    }}

    .badge-medium {{
        background: #fef3c7;
        color: #92400e;
    }}

    .badge-review {{
        background: #dbeafe;
        color: #1e40af;
    }}

    .badge-low {{
        background: #dcfce7;
        color: #166534;
    }}

    .badge-none {{
        background: #e5e7eb;
        color: #374151;
    }}

    footer {{
        margin-top: 24px;
        color: #6b7280;
        font-size: 12px;
    }}

    @media print {{
        body {{
            background: white;
        }}

        .metric-card,
        .panel,
        .wide-panel {{
            box-shadow: none;
            border: 1px solid #e5e7eb;
        }}
    }}
</style>
</head>
<body>
<header>
    <h1>Executive Audit Dashboard</h1>
    <p>Generated locally at {esc(generated_at)}</p>
</header>

<main>
    <div class="guardrail">
        <strong>Guardrail:</strong>
        This dashboard summarizes local audit outputs only. PubMed/literature is not used to determine CPT, ICD, E/M, Modifier 25, or billing decisions.
    </div>

    <section class="metrics">
        {metric_card("Total Encounters", total, "Deduplicated audit encounters")}
        {metric_card("Actionable Revenue", actionable, f"{pct(actionable, total)} of encounters")}
        {metric_card("Review Only", review_only, f"{pct(review_only, total)} of encounters")}
        {metric_card("Missing E/M", missing_em, "Documented but possibly not billed")}
        {metric_card("Modifier 25 Review", mod25, "Verify separate E/M support")}
    </section>

    <section class="panel-grid">
        {counter_table("Priority Mix", priority_counts)}
        {counter_table("Action Types", action_label_counts)}
        {counter_table("Recommended E/M", recommended_em_counts)}
        {counter_table("Documentation Risk", documentation_risk_counts)}
    </section>

    <section class="wide-panel">
        <h2>Actionable Revenue Opportunities</h2>
        <table>
            <thead>
                <tr>
                    <th>Encounter</th>
                    <th>Priority</th>
                    <th>Action</th>
                    <th>Recommended E/M</th>
                    <th>Missing E/M CPT</th>
                    <th>Doc Risk</th>
                    <th>Provider Note</th>
                </tr>
            </thead>
            <tbody>
                {build_top_action_rows(records)}
            </tbody>
        </table>
    </section>

    <section class="wide-panel">
        <h2>Review-Only Encounters</h2>
        <table>
            <thead>
                <tr>
                    <th>Encounter</th>
                    <th>Recommended E/M</th>
                    <th>Doc Risk</th>
                    <th>Review Note</th>
                </tr>
            </thead>
            <tbody>
                {build_review_rows(records)}
            </tbody>
        </table>
    </section>

    <footer>
        Project Root: {esc(PROJECT_ROOT)}<br>
        Audit guardrail: {esc(audit_guardrail)}<br>
        Revenue guardrail: {esc(revenue_guardrail)}
    </footer>
</main>
</body>
</html>
"""


def main() -> None:
    EXECUTIVE_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    audit_summary = read_json(AUDIT_FINDINGS_SUMMARY)
    revenue_summary = read_json(REVENUE_SUMMARY)
    records = read_json(REVENUE_BY_ENCOUNTER)

    if not audit_summary or not isinstance(audit_summary, dict):
        print()
        print("Executive Dashboard Builder")
        print("=" * 100)
        print("Missing audit findings summary.")
        print()
        print("Run:")
        print("  python scripts\\105_audit_findings_extractor.py")
        return

    if not revenue_summary or not isinstance(revenue_summary, dict):
        print()
        print("Executive Dashboard Builder")
        print("=" * 100)
        print("Missing revenue opportunity summary.")
        print()
        print("Run:")
        print("  python scripts\\106_revenue_opportunity_engine.py")
        return

    if not records or not isinstance(records, list):
        records = []

    html_text = build_html(audit_summary, revenue_summary, records)
    EXECUTIVE_HTML.write_text(html_text, encoding="utf-8")

    print()
    print("Executive Dashboard Builder")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Dashboard:    {EXECUTIVE_HTML}")
    print()
    print("Open with:")
    print(f"  start {EXECUTIVE_HTML}")


if __name__ == "__main__":
    main()