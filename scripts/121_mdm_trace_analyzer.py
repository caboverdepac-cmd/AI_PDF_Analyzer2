from pathlib import Path
import json
import csv
import re
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

CONSISTENCY_JSON = PROJECT_ROOT / "analytics" / "mdm_consistency_report.json"
CONSISTENCY_TXT = PROJECT_ROOT / "analytics" / "mdm_consistency_report.txt"

OUTPUT_DIR = PROJECT_ROOT / "analytics" / "mdm_trace_analysis"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")

JSON_OUT = OUTPUT_DIR / f"mdm_targeted_trace_{RUN_ID}.json"
CSV_OUT = OUTPUT_DIR / f"mdm_targeted_trace_{RUN_ID}.csv"
TXT_OUT = OUTPUT_DIR / f"mdm_targeted_trace_{RUN_ID}.txt"

SEARCH_ROOTS = [
    PROJECT_ROOT / "output",
    PROJECT_ROOT / "analytics",
]

SCRIPT_DIR = PROJECT_ROOT / "scripts"

MDM_ORDER = {
    "MINIMAL": 1,
    "STRAIGHTFORWARD": 1,
    "LOW": 2,
    "MODERATE": 3,
    "HIGH": 4,
}


def normalize_mdm(value):
    if value is None:
        return ""

    text = str(value).strip().upper()

    if not text:
        return ""

    if "STRAIGHTFORWARD" in text:
        return "MINIMAL"
    if "MINIMAL" in text:
        return "MINIMAL"
    if "LOW" in text:
        return "LOW"
    if "MODERATE" in text:
        return "MODERATE"
    if "HIGH" in text:
        return "HIGH"

    return text


def safe_read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def safe_read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"__read_error__": str(exc)}


def flatten_json(obj, prefix=""):
    rows = []

    if isinstance(obj, dict):
        for key, value in obj.items():
            new_prefix = f"{prefix}.{key}" if prefix else str(key)
            rows.extend(flatten_json(value, new_prefix))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            new_prefix = f"{prefix}[{index}]"
            rows.extend(flatten_json(value, new_prefix))
    else:
        rows.append((prefix, obj))

    return rows


def load_consistency_records():
    data = safe_read_json(CONSISTENCY_JSON)

    if "__read_error__" in data:
        return []

    if isinstance(data, list):
        return data

    possible_keys = [
        "records",
        "results",
        "patient_results",
        "mismatch_records",
        "cases",
        "encounters",
    ]

    for key in possible_keys:
        value = data.get(key)
        if isinstance(value, list):
            return value

    records = []

    for path, value in flatten_json(data):
        if isinstance(value, str):
            continue

    return records


def extract_target_terms(record):
    flattened = flatten_json(record)

    terms = set()

    for path, value in flattened:
        if value is None:
            continue

        value_text = str(value).strip()

        if not value_text:
            continue

        lower_path = path.lower()

        if any(k in lower_path for k in ["patient", "name", "account", "encounter", "file", "manifest"]):
            clean = re.sub(r"[^A-Za-z0-9_ -]", " ", value_text).strip()
            if clean and len(clean) >= 3:
                terms.add(clean)

    return sorted(terms)


def find_record_identity(record):
    identity = {
        "patient_name": "",
        "account_number": "",
        "encounter_id": "",
        "manifest_file": "",
        "classification": "",
        "manifest_overall": "",
        "problems": "",
        "data": "",
        "risk": "",
        "justification_overall": "",
        "computed_overall": "",
    }

    for path, value in flatten_json(record):
        lower = path.lower()
        text = "" if value is None else str(value).strip()

        if not text:
            continue

        normalized = normalize_mdm(text)

        if not identity["patient_name"] and "patient" in lower and "name" in lower:
            identity["patient_name"] = text

        if not identity["account_number"] and "account" in lower:
            identity["account_number"] = text

        if not identity["encounter_id"] and "encounter" in lower and ("id" in lower or "number" in lower):
            identity["encounter_id"] = text

        if not identity["manifest_file"] and "manifest" in lower and ("file" in lower or "path" in lower):
            identity["manifest_file"] = text

        if not identity["classification"] and ("classification" in lower or "status" in lower or "result" in lower):
            identity["classification"] = text

        if not identity["manifest_overall"] and "manifest" in lower and "overall" in lower:
            identity["manifest_overall"] = normalized

        if not identity["problems"] and "problem" in lower:
            identity["problems"] = normalized

        if not identity["data"] and re.search(r"(^|\.|\])data($|\.|\[|_)", lower):
            identity["data"] = normalized

        if not identity["risk"] and "risk" in lower:
            identity["risk"] = normalized

        if not identity["justification_overall"] and "justification" in lower and "overall" in lower:
            identity["justification_overall"] = normalized

        if not identity["computed_overall"] and "computed" in lower and "overall" in lower:
            identity["computed_overall"] = normalized

    if not identity["patient_name"]:
        for path, value in flatten_json(record):
            text = "" if value is None else str(value).strip()
            if re.search(r"^[A-Z][A-Z]+,\s*[A-Z]", text):
                identity["patient_name"] = text
                break

    return identity


def is_mismatch_record(identity, record):
    combined = json.dumps(record, default=str).upper()

    mismatch_terms = [
        "MANIFEST_OVERALL_SUSPECT",
        "MISMATCH",
        "SUSPECT",
        "INCONSISTENT",
    ]

    if any(term in combined for term in mismatch_terms):
        return True

    manifest = identity["manifest_overall"]
    computed = identity["computed_overall"]
    justification = identity["justification_overall"]

    if manifest and computed and manifest != computed:
        return True

    if manifest and justification and manifest != justification:
        return True

    return False


def discover_json_files():
    files = []

    for root in SEARCH_ROOTS:
        if not root.exists():
            continue

        for path in root.rglob("*.json"):
            if any(skip in str(path).lower() for skip in [".venv", "__pycache__", "node_modules"]):
                continue
            files.append(path)

    return sorted(files)


def search_json_files_for_terms(terms):
    hits = []

    if not terms:
        return hits

    json_files = discover_json_files()

    for path in json_files:
        text = safe_read_text(path)
        if not text:
            continue

        lower_text = text.lower()

        matched_terms = []

        for term in terms:
            term_clean = term.strip()
            if not term_clean:
                continue

            if term_clean.lower() in lower_text:
                matched_terms.append(term_clean)

        if matched_terms:
            data = safe_read_json(path)

            mdm_fields = []

            if "__read_error__" not in data:
                for field_path, value in flatten_json(data):
                    lower_path = field_path.lower()
                    if any(k in lower_path for k in ["mdm", "overall", "problem", "data", "risk", "justification"]):
                        mdm_fields.append(
                            {
                                "path": field_path,
                                "value": value,
                                "normalized": normalize_mdm(value),
                            }
                        )

            hits.append(
                {
                    "file": str(path.relative_to(PROJECT_ROOT)),
                    "matched_terms": matched_terms,
                    "mdm_fields": mdm_fields,
                }
            )

    return hits


def scan_scripts_for_writers():
    findings = []

    patterns = [
        "mdm_overall",
        "overall_mdm",
        "mdm_level",
        "medical_decision_making",
        "medical decision making",
        "\"MODERATE\"",
        "'MODERATE'",
    ]

    for path in sorted(SCRIPT_DIR.glob("*.py")):
        lines = safe_read_text(path).splitlines()

        for index, line in enumerate(lines, start=1):
            lower = line.lower()

            if any(pattern.lower() in lower for pattern in patterns):
                classification = "REFERENCE"

                if re.search(r"['\"]mdm_overall['\"]\s*:", line):
                    classification = "DICT_WRITE_OR_LITERAL"
                elif re.search(r"mdm_overall\s*=", line):
                    classification = "VARIABLE_ASSIGNMENT"
                elif ".get(" in line and "mdm_overall" in lower:
                    classification = "READ_FROM_DICT"
                elif "moderate" in lower and "mdm" in lower:
                    classification = "POSSIBLE_MODERATE_RULE"

                findings.append(
                    {
                        "script": str(path.relative_to(PROJECT_ROOT)),
                        "line": index,
                        "classification": classification,
                        "text": line.strip(),
                    }
                )

    return findings


def write_csv(results):
    fieldnames = [
        "patient_name",
        "account_number",
        "encounter_id",
        "classification",
        "manifest_overall",
        "problems",
        "data",
        "risk",
        "justification_overall",
        "computed_overall",
        "matched_file_count",
    ]

    with CSV_OUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for result in results:
            identity = result["identity"]
            writer.writerow(
                {
                    "patient_name": identity["patient_name"],
                    "account_number": identity["account_number"],
                    "encounter_id": identity["encounter_id"],
                    "classification": identity["classification"],
                    "manifest_overall": identity["manifest_overall"],
                    "problems": identity["problems"],
                    "data": identity["data"],
                    "risk": identity["risk"],
                    "justification_overall": identity["justification_overall"],
                    "computed_overall": identity["computed_overall"],
                    "matched_file_count": len(result["file_hits"]),
                }
            )


def write_txt(results, script_findings):
    lines = []

    lines.append("Targeted MDM Trace Analyzer")
    lines.append("=" * 100)
    lines.append(f"Project Root: {PROJECT_ROOT}")
    lines.append("")
    lines.append("Inputs")
    lines.append("-" * 100)
    lines.append(f"Consistency JSON: {CONSISTENCY_JSON}")
    lines.append(f"Consistency TXT:  {CONSISTENCY_TXT}")
    lines.append("")
    lines.append("Summary")
    lines.append("-" * 100)
    lines.append(f"Target mismatch records traced: {len(results)}")
    lines.append(f"Script writer/reference findings: {len(script_findings)}")
    lines.append("")

    lines.append("Target Records")
    lines.append("-" * 100)

    for result in results:
        identity = result["identity"]

        lines.append("")
        lines.append(f"Patient: {identity['patient_name']}")
        lines.append(f"Account: {identity['account_number']}")
        lines.append(f"Encounter: {identity['encounter_id']}")
        lines.append(f"Classification: {identity['classification']}")
        lines.append(f"Manifest Overall:      {identity['manifest_overall']}")
        lines.append(f"Problems:              {identity['problems']}")
        lines.append(f"Data:                  {identity['data']}")
        lines.append(f"Risk:                  {identity['risk']}")
        lines.append(f"Justification Overall: {identity['justification_overall']}")
        lines.append(f"Computed Overall:      {identity['computed_overall']}")
        lines.append(f"Search Terms: {', '.join(result['terms'])}")
        lines.append("")

        lines.append("Matched JSON Files")
        lines.append("~" * 100)

        if not result["file_hits"]:
            lines.append("No matching project JSON files found for this record.")
        else:
            for hit in result["file_hits"]:
                lines.append(f"- {hit['file']}")
                lines.append(f"  matched terms: {', '.join(hit['matched_terms'])}")

                important_fields = [
                    f for f in hit["mdm_fields"]
                    if f["normalized"] in MDM_ORDER or "mdm_overall" in f["path"].lower()
                ]

                for field in important_fields[:25]:
                    lines.append(f"  {field['path']} = {field['value']}")

    lines.append("")
    lines.append("Likely MDM Writers / Readers")
    lines.append("-" * 100)

    priority_order = [
        "DICT_WRITE_OR_LITERAL",
        "VARIABLE_ASSIGNMENT",
        "POSSIBLE_MODERATE_RULE",
        "READ_FROM_DICT",
        "REFERENCE",
    ]

    for priority in priority_order:
        subset = [f for f in script_findings if f["classification"] == priority]

        if not subset:
            continue

        lines.append("")
        lines.append(priority)
        lines.append("~" * len(priority))

        for finding in subset:
            lines.append(
                f"{finding['script']}:{finding['line']} | {finding['text']}"
            )

    lines.append("")
    lines.append("Outputs")
    lines.append("-" * 100)
    lines.append(f"JSON: {JSON_OUT}")
    lines.append(f"CSV:  {CSV_OUT}")
    lines.append(f"TXT:  {TXT_OUT}")

    TXT_OUT.write_text("\n".join(lines), encoding="utf-8")


def main():
    print("")
    print("Targeted MDM Trace Analyzer")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print("")

    if not CONSISTENCY_JSON.exists():
        print(f"ERROR: Missing consistency report JSON: {CONSISTENCY_JSON}")
        return

    consistency_records = load_consistency_records()

    target_records = []

    for record in consistency_records:
        identity = find_record_identity(record)

        if is_mismatch_record(identity, record):
            target_records.append(record)

    results = []

    for record in target_records:
        identity = find_record_identity(record)
        terms = extract_target_terms(record)
        file_hits = search_json_files_for_terms(terms)

        results.append(
            {
                "identity": identity,
                "terms": terms,
                "source_record": record,
                "file_hits": file_hits,
            }
        )

    script_findings = scan_scripts_for_writers()

    payload = {
        "project_root": str(PROJECT_ROOT),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "input_consistency_json": str(CONSISTENCY_JSON),
        "results": results,
        "script_findings": script_findings,
    }

    JSON_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_csv(results)
    write_txt(results, script_findings)

    print("Summary")
    print("-" * 100)
    print(f"Consistency records loaded: {len(consistency_records)}")
    print(f"Target mismatch records traced: {len(results)}")
    print(f"Script writer/reference findings: {len(script_findings)}")
    print("")
    print("Outputs")
    print("-" * 100)
    print(f"JSON: {JSON_OUT}")
    print(f"CSV:  {CSV_OUT}")
    print(f"TXT:  {TXT_OUT}")
    print("")


if __name__ == "__main__":
    main()