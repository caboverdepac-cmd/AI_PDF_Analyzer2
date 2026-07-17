import json
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "analytics" / "provider_feedback"
OUTPUT_DIR = PROJECT_ROOT / "analytics" / "provider_feedback"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def find_latest_import_json():
    candidates = list(INPUT_DIR.glob("provider_feedback_import_*.json"))
    if not candidates:
        raise FileNotFoundError("No provider feedback import JSON found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def classify_finding(finding: str):
    lower = finding.lower()

    if "undercoding" in lower:
        return "UNDERCODING"

    if "overcoding" in lower or "compliance" in lower:
        return "OVERCODING_COMPLIANCE"

    if "modifier" in lower:
        return "MODIFIER_REVIEW"

    return "OTHER"


def em_change_type(documented: str, recommended: str):
    if not documented or not recommended:
        return "UNKNOWN"

    if documented == recommended:
        return "NO_EM_CHANGE"

    try:
        doc_level = int(documented[-1])
        rec_level = int(recommended[-1])
    except Exception:
        return "UNKNOWN"

    if rec_level > doc_level:
        return "EM_INCREASE"

    if rec_level < doc_level:
        return "EM_DECREASE"

    return "EM_CHANGE_OTHER"


def blank_metrics():
    return {
        "total": 0,
        "reviewed": 0,
        "pending": 0,
        "agree": 0,
        "disagree": 0,
        "needs_review": 0,
        "agreement_rate_percent": None,
        "disagreement_rate_percent": None,
        "needs_review_rate_percent": None,
    }


def update_metrics(metrics, response):
    metrics["total"] += 1

    if response == "AGREE":
        metrics["reviewed"] += 1
        metrics["agree"] += 1
    elif response == "DISAGREE":
        metrics["reviewed"] += 1
        metrics["disagree"] += 1
    elif response == "NEEDS_REVIEW":
        metrics["reviewed"] += 1
        metrics["needs_review"] += 1
    else:
        metrics["pending"] += 1


def finalize_metrics(metrics):
    reviewed = metrics["reviewed"]

    if reviewed:
        metrics["agreement_rate_percent"] = round((metrics["agree"] / reviewed) * 100, 1)
        metrics["disagreement_rate_percent"] = round((metrics["disagree"] / reviewed) * 100, 1)
        metrics["needs_review_rate_percent"] = round((metrics["needs_review"] / reviewed) * 100, 1)

    return metrics


def analytics_by_group(records, group_func):
    groups = {}

    for record in records:
        key = group_func(record)

        if key not in groups:
            groups[key] = blank_metrics()

        update_metrics(groups[key], record.get("provider_response", ""))

    for key in groups:
        finalize_metrics(groups[key])

    return groups


def build_analytics(payload):
    records = payload.get("records", [])

    overall = blank_metrics()

    for record in records:
        update_metrics(overall, record.get("provider_response", ""))

    finalize_metrics(overall)

    by_finding_type = analytics_by_group(
        records,
        lambda r: classify_finding(r.get("finding", "")),
    )

    by_em_change_type = analytics_by_group(
        records,
        lambda r: em_change_type(
            r.get("documented_em", ""),
            r.get("recommended_em", ""),
        ),
    )

    by_reviewer = analytics_by_group(
        records,
        lambda r: r.get("reviewer", "") or "UNASSIGNED",
    )

    return {
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source_import": payload.get("source_workbook", ""),
        "overall": overall,
        "by_finding_type": by_finding_type,
        "by_em_change_type": by_em_change_type,
        "by_reviewer": by_reviewer,
    }


def metric_line(label, metrics):
    return (
        f"{label:<32} "
        f"Total: {metrics['total']:<3} "
        f"Reviewed: {metrics['reviewed']:<3} "
        f"Pending: {metrics['pending']:<3} "
        f"Agree: {metrics['agree']:<3} "
        f"Disagree: {metrics['disagree']:<3} "
        f"Needs Review: {metrics['needs_review']:<3} "
        f"Agreement: {metrics['agreement_rate_percent']}"
    )


def build_report(import_json_path: Path, analytics):
    lines = []

    lines.append("Provider Agreement Analytics")
    lines.append("=" * 100)
    lines.append(f"Generated:       {analytics['generated']}")
    lines.append(f"Source Import:   {import_json_path}")
    lines.append("")
    lines.append("Overall")
    lines.append("-" * 100)
    lines.append(metric_line("All Recommendations", analytics["overall"]))
    lines.append("")
    lines.append("By Finding Type")
    lines.append("-" * 100)

    for key, metrics in analytics["by_finding_type"].items():
        lines.append(metric_line(key, metrics))

    lines.append("")
    lines.append("By E/M Change Type")
    lines.append("-" * 100)

    for key, metrics in analytics["by_em_change_type"].items():
        lines.append(metric_line(key, metrics))

    lines.append("")
    lines.append("By Reviewer")
    lines.append("-" * 100)

    for key, metrics in analytics["by_reviewer"].items():
        lines.append(metric_line(key, metrics))

    lines.append("")
    lines.append("Interpretation")
    lines.append("-" * 100)

    if analytics["overall"]["reviewed"] == 0:
        lines.append(
            "No completed provider reviews are available yet. "
            "Agreement rates will populate after Provider Response values are entered and re-imported."
        )
    else:
        lines.append(
            "Agreement metrics are calculated only from completed reviews "
            "with AGREE, DISAGREE, or NEEDS_REVIEW responses."
        )

    return "\n".join(lines) + "\n"


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        import_json_path = Path(sys.argv[1])
    else:
        import_json_path = find_latest_import_json()

    if not import_json_path.exists():
        print(f"ERROR: Provider feedback import JSON not found: {import_json_path}")
        sys.exit(1)

    payload = read_json(import_json_path)
    analytics = build_analytics(payload)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    analytics_json_path = OUTPUT_DIR / f"provider_agreement_analytics_{timestamp}.json"
    report_path = OUTPUT_DIR / f"provider_agreement_analytics_report_{timestamp}.txt"

    analytics_json_path.write_text(json.dumps(analytics, indent=2), encoding="utf-8")
    report_path.write_text(build_report(import_json_path, analytics), encoding="utf-8")

    print("Provider Agreement Analytics")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:     {import_json_path}")
    print(f"Analytics: {analytics_json_path}")
    print(f"Report:    {report_path}")
    print("")
    print(f"Total:     {analytics['overall']['total']}")
    print(f"Reviewed:  {analytics['overall']['reviewed']}")
    print(f"Pending:   {analytics['overall']['pending']}")
    print(f"Agreement: {analytics['overall']['agreement_rate_percent']}")
    print("")
    print("Open report with:")
    print(f'notepad "{report_path}"')


if __name__ == "__main__":
    main()
