#!/usr/bin/env python3
"""
108_documentation_trend_analyzer.py

Converts Script 107 documentation opportunity counts into management-grade trend intelligence.

Input:
  analytics\\documentation_opportunities.json

Outputs:
  analytics\\documentation_trends.json
  analytics\\documentation_trends.txt
  analytics\\documentation_trends.csv
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parent.parent

INPUT_JSON = PROJECT_ROOT / "analytics" / "documentation_opportunities.json"

OUTPUT_JSON = PROJECT_ROOT / "analytics" / "documentation_trends.json"
OUTPUT_TXT = PROJECT_ROOT / "analytics" / "documentation_trends.txt"
OUTPUT_CSV = PROJECT_ROOT / "analytics" / "documentation_trends.csv"

CATEGORIES = [
    "E/M Documentation",
    "Modifier 25",
    "Medical Necessity",
    "Procedure Documentation",
    "Screening Documentation",
]


def now_stamp() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    return json.loads(path.read_text(encoding="utf-8", errors="ignore"))


def calculate_priority(percent: float, count: int) -> str:
    if percent >= 75 or count >= 10:
        return "High"

    if percent >= 40 or count >= 5:
        return "Moderate"

    if count > 0:
        return "Low"

    return "None"


def calculate_trend_label(percent: float, count: int) -> str:
    if count == 0:
        return "No current signal"

    if percent >= 75:
        return "High-frequency documentation opportunity"

    if percent >= 40:
        return "Moderate-frequency documentation opportunity"

    return "Low-frequency documentation opportunity"


def build_trends(payload: Dict[str, Any]) -> Dict[str, Any]:
    summary = payload.get("summary", {})
    records = payload.get("records", [])

    documentation_reports_used = int(summary.get("documentation_reports_used") or 0)
    total_opportunities = int(summary.get("total_opportunities") or 0)

    if documentation_reports_used <= 0:
        denominator = 1
    else:
        denominator = documentation_reports_used

    top_opportunities = summary.get("top_opportunities", [])
    category_counts = summary.get("category_counts", {})

    opportunity_trends = []

    for item in top_opportunities:
        opportunity = str(item.get("opportunity") or "").strip()
        count = int(item.get("count") or 0)

        if not opportunity:
            continue

        percent = round((count / denominator) * 100, 1)

        opportunity_trends.append(
            {
                "opportunity": opportunity,
                "count": count,
                "affected_reports": count,
                "reports_reviewed": documentation_reports_used,
                "percent_affected": percent,
                "priority": calculate_priority(percent, count),
                "trend": calculate_trend_label(percent, count),
            }
        )

    category_trends = []

    for category in CATEGORIES:
        count = int(category_counts.get(category) or 0)
        percent = round((count / max(total_opportunities, 1)) * 100, 1)

        category_trends.append(
            {
                "category": category,
                "count": count,
                "percent_of_opportunities": percent,
                "priority": calculate_priority(percent, count),
                "trend": calculate_trend_label(percent, count),
            }
        )

    high_priority = [
        item for item in opportunity_trends
        if item["priority"] == "High"
    ]

    management_summary = []

    if high_priority:
        management_summary.append(
            f"{len(high_priority)} high-priority documentation trends were identified."
        )
    else:
        management_summary.append(
            "No high-priority documentation trends were identified."
        )

    if documentation_reports_used:
        management_summary.append(
            f"Analysis is based on {documentation_reports_used} documentation reports and {total_opportunities} extracted opportunities."
        )

    if opportunity_trends:
        top = opportunity_trends[0]
        management_summary.append(
            f"The most frequent opportunity was: {top['opportunity']} ({top['percent_affected']}% of reviewed documentation reports)."
        )

    return {
        "generated_at": now_stamp(),
        "source_file": str(INPUT_JSON),
        "documentation_reports_used": documentation_reports_used,
        "total_opportunities": total_opportunities,
        "management_summary": management_summary,
        "category_trends": category_trends,
        "opportunity_trends": opportunity_trends,
        "records_analyzed": len(records),
    }


def write_json(trends: Dict[str, Any]) -> None:
    OUTPUT_JSON.write_text(json.dumps(trends, indent=2), encoding="utf-8")


def write_csv(trends: Dict[str, Any]) -> None:
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "opportunity",
                "count",
                "affected_reports",
                "reports_reviewed",
                "percent_affected",
                "priority",
                "trend",
            ],
        )
        writer.writeheader()
        writer.writerows(trends.get("opportunity_trends", []))


def write_txt(trends: Dict[str, Any]) -> None:
    lines = []

    lines.append("Documentation Trend Analytics")
    lines.append("=" * 60)
    lines.append("")
    lines.append(f"Generated: {trends['generated_at']}")
    lines.append(f"Source: {trends['source_file']}")
    lines.append(f"Documentation Reports Used: {trends['documentation_reports_used']}")
    lines.append(f"Total Opportunities: {trends['total_opportunities']}")
    lines.append("")

    lines.append("Management Summary")
    lines.append("-" * 60)
    for item in trends["management_summary"]:
        lines.append(f"- {item}")
    lines.append("")

    lines.append("Category Trends")
    lines.append("-" * 60)
    for item in trends["category_trends"]:
        lines.append(
            f"{item['category']:<30} "
            f"{item['count']:>4} "
            f"{item['percent_of_opportunities']:>6}% "
            f"{item['priority']:<8} "
            f"{item['trend']}"
        )
    lines.append("")

    lines.append("Top Documentation Opportunity Trends")
    lines.append("-" * 60)
    for idx, item in enumerate(trends["opportunity_trends"], start=1):
        lines.append(
            f"{idx}. {item['opportunity']}"
        )
        lines.append(
            f"   Affected reports: {item['affected_reports']}/{item['reports_reviewed']} "
            f"({item['percent_affected']}%)"
        )
        lines.append(f"   Priority: {item['priority']}")
        lines.append(f"   Trend: {item['trend']}")
        lines.append("")

    OUTPUT_TXT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    payload = safe_read_json(INPUT_JSON)
    trends = build_trends(payload)

    write_json(trends)
    write_csv(trends)
    write_txt(trends)

    print("")
    print("Documentation Trend Analyzer complete.")
    print(f"Documentation reports used: {trends['documentation_reports_used']}")
    print(f"Total opportunities: {trends['total_opportunities']}")
    print(f"Opportunity trends: {len(trends['opportunity_trends'])}")
    print("")
    print(f"JSON output: {OUTPUT_JSON}")
    print(f"TXT output:  {OUTPUT_TXT}")
    print(f"CSV output:  {OUTPUT_CSV}")
    print("")


if __name__ == "__main__":
    main()