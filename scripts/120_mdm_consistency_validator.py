from pathlib import Path
import json
import re
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

MANIFEST_DIR = PROJECT_ROOT / "output" / "manifests"
ANALYTICS_DIR = PROJECT_ROOT / "analytics"
ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_JSON = ANALYTICS_DIR / "mdm_consistency_report.json"
OUTPUT_TXT = ANALYTICS_DIR / "mdm_consistency_report.txt"


LEVEL_NORMALIZATION = {
    "none": "NONE",
    "not found": "NOT_FOUND",
    "not identified": "NOT_FOUND",
    "minimal": "MINIMAL",
    "limited": "LIMITED",
    "low": "LOW",
    "moderate": "MODERATE",
    "high": "HIGH",
}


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


def normalize_level(value):
    text = str(value or "").strip()
    key = text.lower()
    return LEVEL_NORMALIZATION.get(key, text.upper() if text else "")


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


def find_encounter_justification(manifest):
    evidence_sources = manifest.get("evidence_sources", {})

    if isinstance(evidence_sources, dict):
        candidate = evidence_sources.get("encounter_justification")
        if candidate and Path(candidate).exists():
            return Path(candidate)

    note_name = manifest.get("note_name") or ""
    if note_name:
        root = PROJECT_ROOT / "output" / "encounter_justifications"
        if root.exists():
            matches = [
                p for p in root.rglob("*.txt")
                if note_name.lower() in p.name.lower()
            ]
            if matches:
                return max(matches, key=lambda p: p.stat().st_mtime)

    return None


def expected_overall_from_components(problems, data, risk):
    """
    This is a practical consistency check, not a final coding authority.

    Common outpatient MDM leveling logic:
    - Overall level usually requires 2 of 3 MDM elements.
    - We map component labels to numeric ranks and take the middle value.
    """

    rank_map = {
        "NONE": 0,
        "NOT_FOUND": 0,
        "MINIMAL": 1,
        "LIMITED": 2,
        "LOW": 2,
        "MODERATE": 3,
        "HIGH": 4,
    }

    label_map = {
        0: "NOT_FOUND",
        1: "MINIMAL",
        2: "LOW",
        3: "MODERATE",
        4: "HIGH",
    }

    ranks = [
        rank_map.get(normalize_level(problems), 0),
        rank_map.get(normalize_level(data), 0),
        rank_map.get(normalize_level(risk), 0),
    ]

    ranks.sort()
    middle_rank = ranks[1]

    return label_map.get(middle_rank, "NOT_FOUND")


def classify_status(manifest_overall, justification_overall, computed_overall):
    manifest_norm = normalize_level(manifest_overall)
    justification_norm = normalize_level(justification_overall)
    computed_norm = normalize_level(computed_overall)

    manifest_vs_justification = "MATCH" if manifest_norm == justification_norm else "MISMATCH"
    justification_vs_computed = "MATCH" if justification_norm == computed_norm else "MISMATCH"
    manifest_vs_computed = "MATCH" if manifest_norm == computed_norm else "MISMATCH"

    if manifest_vs_justification == "MATCH" and justification_vs_computed == "MATCH":
        overall_status = "CONSISTENT"
    elif manifest_vs_computed == "MATCH" and justification_vs_computed == "MISMATCH":
        overall_status = "JUSTIFICATION_OVERALL_SUSPECT"
    elif justification_vs_computed == "MATCH" and manifest_vs_justification == "MISMATCH":
        overall_status = "MANIFEST_OVERALL_SUSPECT"
    else:
        overall_status = "INCONSISTENT_REVIEW_NEEDED"

    return {
        "overall_status": overall_status,
        "manifest_vs_justification": manifest_vs_justification,
        "justification_vs_computed": justification_vs_computed,
        "manifest_vs_computed": manifest_vs_computed,
    }


def analyze_manifest(path):
    manifest = load_json(path)

    if not isinstance(manifest, dict):
        return {
            "manifest_path": str(path),
            "note_name": path.stem,
            "status": "ERROR",
            "error": "Could not load manifest JSON",
        }

    note_name = manifest.get("note_name") or path.stem.replace("_manifest", "")
    manifest_overall = manifest.get("mdm_overall") or ""

    justification_path = find_encounter_justification(manifest)

    if not justification_path:
        return {
            "manifest_path": str(path),
            "note_name": note_name,
            "manifest_overall": normalize_level(manifest_overall),
            "justification_path": "",
            "status": "ERROR",
            "error": "No encounter justification found",
        }

    text = read_text(justification_path)
    parsed = parse_mdm_from_justification(text)

    problems = parsed.get("problems") or ""
    data = parsed.get("data") or ""
    risk = parsed.get("risk") or ""
    justification_overall = parsed.get("overall") or ""

    computed_overall = expected_overall_from_components(
        problems=problems,
        data=data,
        risk=risk,
    )

    status_parts = classify_status(
        manifest_overall=manifest_overall,
        justification_overall=justification_overall,
        computed_overall=computed_overall,
    )

    return {
        "note_name": note_name,
        "manifest_path": str(path),
        "justification_path": str(justification_path),
        "manifest_overall": normalize_level(manifest_overall),
        "justification_problems": normalize_level(problems),
        "justification_data": normalize_level(data),
        "justification_risk": normalize_level(risk),
        "justification_overall": normalize_level(justification_overall),
        "computed_overall_from_components": computed_overall,
        **status_parts,
    }


def gather_latest_manifests():
    manifests = list(MANIFEST_DIR.rglob("*_manifest.json"))

    latest_by_note = {}

    for path in manifests:
        data = load_json(path)
        if isinstance(data, dict):
            note_name = data.get("note_name") or path.stem.replace("_manifest", "")
        else:
            note_name = path.stem.replace("_manifest", "")

        existing = latest_by_note.get(note_name)
        if existing is None or path.stat().st_mtime > existing.stat().st_mtime:
            latest_by_note[note_name] = path

    return sorted(latest_by_note.values(), key=lambda p: p.name.lower())


def write_outputs(results):
    generated_at = datetime.now().isoformat(timespec="seconds")

    counts = {}
    for item in results:
        status = item.get("overall_status") or item.get("status") or "UNKNOWN"
        counts[status] = counts.get(status, 0) + 1

    payload = {
        "generated_at": generated_at,
        "project_root": str(PROJECT_ROOT),
        "manifest_dir": str(MANIFEST_DIR),
        "total_manifests_evaluated": len(results),
        "status_counts": counts,
        "results": results,
    }

    OUTPUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = []
    lines.append("MDM Consistency Validator")
    lines.append("=" * 100)
    lines.append(f"Generated: {generated_at}")
    lines.append(f"Project Root: {PROJECT_ROOT}")
    lines.append(f"Manifest Dir: {MANIFEST_DIR}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Total manifests evaluated: {len(results)}")
    for status, count in sorted(counts.items()):
        lines.append(f"{status}: {count}")
    lines.append("")

    lines.append("Results")
    lines.append("-" * 100)

    for item in results:
        note_name = item.get("note_name", "")
        status = item.get("overall_status") or item.get("status") or "UNKNOWN"

        lines.append(f"{note_name}")
        lines.append(f"  Status:                  {status}")

        if item.get("error"):
            lines.append(f"  Error:                   {item.get('error')}")
        else:
            lines.append(f"  Manifest Overall:        {item.get('manifest_overall')}")
            lines.append(f"  Problems:                {item.get('justification_problems')}")
            lines.append(f"  Data:                    {item.get('justification_data')}")
            lines.append(f"  Risk:                    {item.get('justification_risk')}")
            lines.append(f"  Justification Overall:   {item.get('justification_overall')}")
            lines.append(f"  Computed Overall:        {item.get('computed_overall_from_components')}")
            lines.append(f"  Manifest vs Justification:{item.get('manifest_vs_justification')}")
            lines.append(f"  Justification vs Computed:{item.get('justification_vs_computed')}")
            lines.append(f"  Manifest vs Computed:    {item.get('manifest_vs_computed')}")

        lines.append(f"  Manifest:                {item.get('manifest_path')}")
        lines.append(f"  Justification:           {item.get('justification_path', '')}")
        lines.append("")

    OUTPUT_TXT.write_text("\n".join(lines), encoding="utf-8")


def main():
    print()
    print("MDM Consistency Validator")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Manifest Dir: {MANIFEST_DIR}")
    print()

    manifest_paths = gather_latest_manifests()

    results = [analyze_manifest(path) for path in manifest_paths]

    write_outputs(results)

    status_counts = {}
    for item in results:
        status = item.get("overall_status") or item.get("status") or "UNKNOWN"
        status_counts[status] = status_counts.get(status, 0) + 1

    print(f"Total manifests evaluated: {len(results)}")
    print()
    print("Status Counts")
    print("-" * 100)
    for status, count in sorted(status_counts.items()):
        print(f"{status}: {count}")

    print()
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_TXT}")
    print()
    print("Open with:")
    print(f'notepad "{OUTPUT_TXT}"')


if __name__ == "__main__":
    main()