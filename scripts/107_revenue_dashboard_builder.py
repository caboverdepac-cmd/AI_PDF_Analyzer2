#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
107_revenue_dashboard_builder.py

Purpose:
    Build a local HTML dashboard from Script 106 revenue opportunity outputs.

Input:
    output/revenue_opportunities/
        revenue_opportunity_summary.json
        revenue_opportunities_by_encounter.json

Output:
    output/revenue_dashboards/
        revenue_dashboard.html

Guardrail:
    This dashboard displays local audit findings only.
    It does not use PubMed/literature to make CPT, ICD, E/M, modifier,
    or billing decisions.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[1]

REVENUE_OUTPUT_DIR = PROJECT_ROOT / "output" / "revenue_opportunities"
DASHBOARD_OUTPUT_DIR = PROJECT_ROOT / "output" / "revenue_dashboards"

SUMMARY_JSON = REVENUE_OUTPUT_DIR / "revenue_opportunity_summary.json"
ENCOUNTERS_JSON = REVENUE_OUTPUT_DIR / "revenue_opportunities_by_encounter.json"

DASHBOARD_HTML = DASHBOARD_OUTPUT_DIR / "revenue_dashboard.html"


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return None


def esc(value: Any) -> str:
    if value is None:
        return ""
    return html.escape(str(value))


def badge(text: str, css_class: str) -> str:
    return f'<span class="badge {css_class}">{esc(text)}</span>'


def priority_badge(priority: str) -> str:
    priority = str(priority or "NONE").upper()

    if priority == "HIGH":
        return badge("HIGH", "badge-high")
    if priority == "MEDIUM":
        return badge("MEDIUM", "badge-medium")
    if priority == "REVIEW":
        return badge("REVIEW", "badge-review")
    if priority == "COMPLIANCE_REVIEW":
        return badge("COMPLIANCE REVIEW", "badge-compliance")

    return badge(priority, "badge-none")


def risk_badge(risk: str) -> str:
    risk = str(risk or "NONE").upper()

    if risk == "HIGH":
        return badge("HIGH", "badge-high")
    if risk == "MODERATE":
        return badge("MODERATE", "badge-medium")
    if risk == "LOW":
        return badge("LOW", "badge-low")

    return badge("NONE", "badge-none")


def yes_no(value: bool) -> str:
    return "Yes" if value else "No"


def build_metric_card(title: str, value: Any, subtitle: str = "") -> str:
    return f"""
    <div class="metric-card">
        <div class="metric-title">{esc(title)}</div>
        <div class="metric-value">{esc(value)}</div>
        <div class="metric-subtitle">{esc(subtitle)}</div>
    </div>
    """


def build_summary_cards(summary: Dict[str, Any]) -> str:
    return f"""
    <section class="metrics-grid">
        {build_metric_card("Total Encounters", summary.get("total_encounters", 0), "Deduplicated encounters")}
        {build_metric_card("Actionable Revenue", summary.get("actionable_revenue_encounters", 0), "Missing E/M or missing service")}
        {build_metric_card("Review Only", summary.get("review_only_encounters", 0), "Mostly Modifier 25 review")}
        {build_metric_card("Missing E/M", summary.get("missing_em_count", 0), "Potentially documented but not billed")}
        {build_metric_card("Modifier 25 Review", summary.get("modifier_25_review_count", 0), "Verify separate E/M documentation")}
        {build_metric_card("Undercoded E/M", summary.get("undercoded_em_count", 0), "Flagged undercoding")}
    </section>
    """


def build_counter_table(title: str, data: Dict[str, Any]) -> str:
    rows = []

    for key, value in data.items():
        rows.append(f"""
        <tr>
            <td>{esc(key)}</td>
            <td class="number">{esc(value)}</td>
        </tr>
        """)

    if not rows:
        rows.append("""
        <tr>
            <td colspan="2">No data</td>
        </tr>
        """)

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


def build_opportunity_rows(records: List[Dict[str, Any]]) -> str:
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
        missing_proc = record.get("missing_procedure_cpts") or []
        missing_proc_text = ", ".join(missing_proc)

        rows.append(f"""
        <tr>
            <td class="encounter-id">{esc(record.get("encounter_id"))}</td>
            <td>{priority_badge(record.get("priority"))}</td>
            <td>{esc(record.get("action_label"))}</td>
            <td>{esc(record.get("recommended_em"))}</td>
            <td>{esc(record.get("missing_em_cpt"))}</td>
            <td>{esc(missing_proc_text)}</td>
            <td>{risk_badge(record.get("documentation_risk"))}</td>
            <td class="number">{esc(record.get("actionable_revenue_opportunity_count"))}</td>
            <td class="number">{esc(record.get("review_opportunity_count"))}</td>
        </tr>
        <tr class="note-row">
            <td colspan="9">{esc(record.get("provider_note"))}</td>
        </tr>
        """)

    if not rows:
        rows.append("""
        <tr>
            <td colspan="9">No encounter records found.</td>
        </tr>
        """)

    return "".join(rows)


def build_dashboard_html(summary: Dict[str, Any], records: List[Dict[str, Any]]) -> str:
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    priority_counts = summary.get("priority_counts") or {}
    action_counts = summary.get("action_label_counts") or {}
    em_counts = summary.get("recommended_em_counts") or {}
    risk_counts = summary.get("documentation_risk_counts") or {}

    guardrail = summary.get(
        "guardrail",
        "Local audit findings only. PubMed/literature is not used for billing decisions.",
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Revenue Opportunity Dashboard</title>
<style>
    body {{
        margin: 0;
        padding: 0;
        font-family: Arial, Helvetica, sans-serif;
        background: #f4f6f8;
        color: #1f2937;
    }}

    header {{
        background: #111827;
        color: white;
        padding: 24px 32px;
    }}

    header h1 {{
        margin: 0;
        font-size: 28px;
    }}

    header p {{
        margin: 8px 0 0;
        color: #d1d5db;
    }}

    main {{
        padding: 24px 32px 40px;
    }}

    .guardrail {{
        background: #fff7ed;
        border-left: 5px solid #f97316;
        padding: 14px 18px;
        margin-bottom: 22px;
        border-radius: 8px;
        font-size: 14px;
    }}

    .metrics-grid {{
        display: grid;
        grid-template-columns: repeat(6, minmax(130px, 1fr));
        gap: 14px;
        margin-bottom: 24px;
    }}

    .metric-card {{
        background: white;
        border-radius: 12px;
        padding: 16px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}

    .metric-title {{
        font-size: 13px;
        color: #6b7280;
        margin-bottom: 8px;
    }}

    .metric-value {{
        font-size: 30px;
        font-weight: bold;
        margin-bottom: 5px;
    }}

    .metric-subtitle {{
        font-size: 12px;
        color: #6b7280;
    }}

    .panel-grid {{
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 16px;
        margin-bottom: 24px;
    }}

    .panel {{
        background: white;
        border-radius: 12px;
        padding: 18px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}

    .panel h2 {{
        margin-top: 0;
        font-size: 18px;
    }}

    table {{
        width: 100%;
        border-collapse: collapse;
        background: white;
    }}

    th {{
        text-align: left;
        background: #e5e7eb;
        color: #111827;
        font-size: 13px;
        padding: 10px;
        border-bottom: 1px solid #d1d5db;
    }}

    td {{
        padding: 10px;
        border-bottom: 1px solid #e5e7eb;
        vertical-align: top;
        font-size: 13px;
    }}

    .main-table-wrapper {{
        background: white;
        border-radius: 12px;
        overflow: hidden;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}

    .main-table-title {{
        padding: 18px;
        border-bottom: 1px solid #e5e7eb;
    }}

    .main-table-title h2 {{
        margin: 0;
        font-size: 20px;
    }}

    .number {{
        text-align: right;
    }}

    .encounter-id {{
        font-family: Consolas, monospace;
        font-size: 12px;
        max-width: 280px;
        word-break: break-word;
    }}

    .note-row td {{
        background: #f9fafb;
        color: #374151;
        font-size: 12px;
        padding-left: 18px;
    }}

    .badge {{
        display: inline-block;
        padding: 4px 8px;
        border-radius: 999px;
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

    .badge-low {{
        background: #dcfce7;
        color: #166534;
    }}

    .badge-review {{
        background: #dbeafe;
        color: #1e40af;
    }}

    .badge-compliance {{
        background: #ede9fe;
        color: #5b21b6;
    }}

    .badge-none {{
        background: #e5e7eb;
        color: #374151;
    }}

    footer {{
        margin-top: 28px;
        font-size: 12px;
        color: #6b7280;
    }}

    @media print {{
        body {{
            background: white;
        }}

        .metric-card,
        .panel,
        .main-table-wrapper {{
            box-shadow: none;
            border: 1px solid #e5e7eb;
        }}
    }}
</style>
</head>
<body>
<header>
    <h1>Revenue Opportunity Dashboard</h1>
    <p>Generated locally from Script 106 output at {esc(generated_at)}</p>
</header>

<main>
    <div class="guardrail">
        <strong>Guardrail:</strong> {esc(guardrail)}
    </div>

    {build_summary_cards(summary)}

    <section class="panel-grid">
        {build_counter_table("Priority Counts", priority_counts)}
        {build_counter_table("Action Types", action_counts)}
        {build_counter_table("Recommended E/M", em_counts)}
        {build_counter_table("Documentation Risk", risk_counts)}
    </section>

    <section class="main-table-wrapper">
        <div class="main-table-title">
            <h2>Encounter-Level Opportunities</h2>
        </div>

        <table>
            <thead>
                <tr>
                    <th>Encounter</th>
                    <th>Priority</th>
                    <th>Action</th>
                    <th>Recommended E/M</th>
                    <th>Missing E/M CPT</th>
                    <th>Missing Procedure CPTs</th>
                    <th>Doc Risk</th>
                    <th class="number">Actionable</th>
                    <th class="number">Review</th>
                </tr>
            </thead>
            <tbody>
                {build_opportunity_rows(records)}
            </tbody>
        </table>
    </section>

    <footer>
        Project Root: {esc(PROJECT_ROOT)}<br>
        Source: {esc(REVENUE_OUTPUT_DIR)}
    </footer>
</main>
</body>
</html>
"""


def main() -> None:
    DASHBOARD_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    summary = read_json(SUMMARY_JSON)
    records = read_json(ENCOUNTERS_JSON)

    if not summary or not isinstance(summary, dict):
        print()
        print("Revenue Dashboard Builder")
        print("=" * 100)
        print("Missing or invalid revenue opportunity summary.")
        print()
        print("Run this first:")
        print("  python scripts\\106_revenue_opportunity_engine.py")
        return

    if not records or not isinstance(records, list):
        records = []

    html_text = build_dashboard_html(summary, records)
    DASHBOARD_HTML.write_text(html_text, encoding="utf-8")

    print()
    print("Revenue Dashboard Builder")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Dashboard:    {DASHBOARD_HTML}")
    print()
    print("Open with:")
    print(f"  start {DASHBOARD_HTML}")


if __name__ == "__main__":
    main()