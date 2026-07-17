from pathlib import Path
import json
import re
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent

JSON_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json"
TXT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.txt"

REPORT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "125C_125B_evidence_evaluation_report.txt"

FAILURE_LABELS = {
    "CONFIRMED_TRUE_FAILURfrom pathlib import Path
import json
import re
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent

JSON_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json"
TXT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.txt"

REPORT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "125C_125B_evidence_evaluation_report.txt"

FAILURE_LABELS = {
    "CONFIRMED_TRUE_FAILURE",
    "LIKELY_TRUE_FAILURE",
    "POSSIBLE_TRUE_FAILURE",
    "FALSE_FAILURE",
    "UNKNOWN_FAILURE",
    "NO_EVIDENCE_FOUND",
    "NOT_FOUND",
    "UNKNOWN",
    "N/A",
    "NA",
    "NONE",
    "",
}

CLINICAL_HINTS = [
    "patient",
    "denies",
    "reports",
    "complains",
    "history",
    "exam",
    "assessment",
    "plan",
    "diagnosis",
    "symptoms",
    "pain",
    "fever",
    "cough",
    "nasal",
    "sinus",
    "ear",
    "hearing",
    "throat",
    "voice",
    "dysphagia",
    "dizziness",
    "vertigo",
    "infection",
    "swelling",
    "drainage",
    "bleeding",
    "tenderness",
    "mass",
    "lesion",
    "normal",
    "abnormal",
    "improved",
    "worsened",
    "treated",
    "prescribed",
    "follow up",
    "follow-up",
]


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def looks_like_failure_label(text):
    cleaned = normalize_text(text).strip()
    upper = cleaned.upper()
    if upper in FAILURE_LABELS:
        return True
    if re.fullmatch(r"[A-Z_]{8,}", upper):
        return True
    if "TRUE_FAILURE" in upper:
        return True
    return False


def looks_like_clinical_phrase(text):
    cleaned = normalize_text(text)
    lower = cleaned.lower()

    if looks_like_failure_label(cleaned):
        return False

    if len(cleaned) < 20:
        return False

    if len(cleaned.split()) < 4:
        return False

    if any(hint in lower for hint in CLINICAL_HINTS):
        return True

    if re.search(r"\b\d+\s*(day|days|week|weeks|month|months|year|years)\b", lower):
        return True

    if re.search(r"\b(left|right|bilateral|acute|chronic|mild|moderate|severe)\b", lower):
        return True

    return False


def collect_candidate_evidence_values(obj, path="root"):
    candidates = []

    evidence_key_patterns = [
        "evidence",
        "clinical_evidence",
        "source_text",
        "source_phrase",
        "matched_text",
        "recovered_text",
        "rebuilt_evidence",
        "supporting_text",
        "quote",
        "snippet",
        "phrase",
    ]

    if isinstance(obj, dict):
        for key, value in obj.items():
            key_lower = str(key).lower()
            new_path = f"{path}.{key}"

            if any(pattern in key_lower for pattern in evidence_key_patterns):
                candidates.append((new_path, normalize_text(value)))

            candidates.extend(collect_candidate_evidence_values(value, new_path))

    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            candidates.extend(collect_candidate_evidence_values(item, f"{path}[{index}]"))

    return candidates


def load_json_records(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing JSON file: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for possible_key in ["examples", "records", "data", "training_examples"]:
            if possible_key in data and isinstance(data[possible_key], list):
                return data[possible_key]
        return [data]

    raise ValueError("JSON root must be a list or dictionary.")


def evaluate_json(records):
    total_records = len(records)
    total_candidates = 0
    clinical_candidates = 0
    failure_candidates = 0
    empty_candidates = 0

    records_with_clinical = 0
    records_with_only_failure_or_empty = 0

    examples_clinical = []
    examples_failure = []
    key_counter = Counter()

    for idx, record in enumerate(records):
        candidates = collect_candidate_evidence_values(record, f"record[{idx}]")
        total_candidates += len(candidates)

        record_has_clinical = False
        record_has_nonempty_candidate = False
        record_all_bad = True if candidates else False

        for path, text in candidates:
            key_counter[path.split(".")[-1]] += 1
            cleaned = normalize_text(text)

            if cleaned:
                record_has_nonempty_candidate = True
            else:
                empty_candidates += 1

            if looks_like_failure_label(cleaned):
                failure_candidates += 1
                if len(examples_failure) < 10:
                    examples_failure.append((idx, path, cleaned))
                continue

            if looks_like_clinical_phrase(cleaned):
                clinical_candidates += 1
                record_has_clinical = True
                record_all_bad = False
                if len(examples_clinical) < 15:
                    examples_clinical.append((idx, path, cleaned))
            else:
                if cleaned:
                    record_all_bad = False

        if record_has_clinical:
            records_with_clinical += 1

        if candidates and record_all_bad:
            records_with_only_failure_or_empty += 1

    return {
        "total_records": total_records,
        "total_candidates": total_candidates,
        "clinical_candidates": clinical_candidates,
        "failure_candidates": failure_candidates,
        "empty_candidates": empty_candidates,
        "records_with_clinical": records_with_clinical,
        "records_with_only_failure_or_empty": records_with_only_failure_or_empty,
        "examples_clinical": examples_clinical,
        "examples_failure": examples_failure,
        "key_counter": key_counter,
    }


def evaluate_txt(path):
    if not path.exists():
        return {
            "exists": False,
            "line_count": 0,
            "failure_label_lines": 0,
            "clinical_phrase_lines": 0,
            "sample_clinical_lines": [],
            "sample_failure_lines": [],
        }

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    failure_label_lines = 0
    clinical_phrase_lines = 0
    sample_clinical_lines = []
    sample_failure_lines = []

    for line in lines:
        stripped = line.strip()
        if looks_like_failure_label(stripped):
            failure_label_lines += 1
            if len(sample_failure_lines) < 10:
                sample_failure_lines.append(stripped)

        if looks_like_clinical_phrase(stripped):
            clinical_phrase_lines += 1
            if len(sample_clinical_lines) < 15:
                sample_clinical_lines.append(stripped)

    return {
        "exists": True,
        "line_count": len(lines),
        "failure_label_lines": failure_label_lines,
        "clinical_phrase_lines": clinical_phrase_lines,
        "sample_clinical_lines": sample_clinical_lines,
        "sample_failure_lines": sample_failure_lines,
    }


def make_pass_fail_decision(json_eval, txt_eval):
    total_records = json_eval["total_records"]
    records_with_clinical = json_eval["records_with_clinical"]
    failure_candidates = json_eval["failure_candidates"]
    clinical_candidates = json_eval["clinical_candidates"]

    clinical_record_rate = records_with_clinical / total_records if total_records else 0
    candidate_clinical_rate = clinical_candidates / json_eval["total_candidates"] if json_eval["total_candidates"] else 0

    if total_records == 0:
        return "FAIL", "No records were found in rebuilt_training_examples.json."

    if clinical_candidates == 0:
        return "FAIL", "No evidence candidates look like actual clinical phrases."

    if records_with_clinical < 5 and clinical_record_rate < 0.10:
        return "FAIL", "Too few records contain recovered clinical evidence phrases."

    if failure_candidates > clinical_candidates:
        return "FAIL", "Failure labels outnumber recovered clinical evidence phrases."

    if candidate_clinical_rate < 0.25:
        return "BORDERLINE", "Some clinical phrases were recovered, but the clinical evidence rate is low."

    return "PASS", "125B appears to have recovered actual clinical evidence phrases."


def write_report(json_eval, txt_eval, decision, reason):
    lines = []

    lines.append("125C Evaluation Report for Script 125B Clinical Evidence Rebuilder")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"JSON file evaluated: {JSON_PATH}")
    lines.append(f"TXT file evaluated:  {TXT_PATH}")
    lines.append("")
    lines.append(f"DECISION: {decision}")
    lines.append(f"REASON: {reason}")
    lines.append("")
    lines.append("JSON Evaluation")
    lines.append("-" * 72)
    lines.append(f"Total records: {json_eval['total_records']}")
    lines.append(f"Total evidence-like candidate fields: {json_eval['total_candidates']}")
    lines.append(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    lines.append(f"Failure label candidates: {json_eval['failure_candidates']}")
    lines.append(f"Empty evidence candidates: {json_eval['empty_candidates']}")
    lines.append(f"Records with clinical evidence phrases: {json_eval['records_with_clinical']}")
    lines.append(f"Records with only failure/empty evidence: {json_eval['records_with_only_failure_or_empty']}")
    lines.append("")
    lines.append("Most common evidence-like keys")
    lines.append("-" * 72)
    for key, count in json_eval["key_counter"].most_common(25):
        lines.append(f"{key}: {count}")

    lines.append("")
    lines.append("Sample recovered clinical evidence phrases")
    lines.append("-" * 72)
    if json_eval["examples_clinical"]:
        for idx, path, text in json_eval["examples_clinical"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text[:500]}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure labels still present")
    lines.append("-" * 72)
    if json_eval["examples_failure"]:
        for idx, path, text in json_eval["examples_failure"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("TXT Evaluation")
    lines.append("-" * 72)
    lines.append(f"TXT exists: {txt_eval['exists']}")
    lines.append(f"TXT line count: {txt_eval['line_count']}")
    lines.append(f"TXT clinical phrase lines: {txt_eval['clinical_phrase_lines']}")
    lines.append(f"TXT failure-label lines: {txt_eval['failure_label_lines']}")
    lines.append("")

    lines.append("Sample clinical-looking TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_clinical_lines"]:
        for line in txt_eval["sample_clinical_lines"]:
            lines.append(line[:500])
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure-label TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_failure_lines"]:
        for line in txt_eval["sample_failure_lines"]:
            lines.append(line)
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Recommended Next Action")
    lines.append("-" * 72)
    if decision == "PASS":
        lines.append("Proceed to Script 126 Evidence Extraction Benchmark.")
    elif decision == "BORDERLINE":
        lines.append("Review samples manually before deciding whether to proceed to Script 126.")
    else:
        lines.append("Do not proceed to Script 126. Revise or rerun 125B evidence rebuilding logic.")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return REPORT_PATH


def main():
    print("Evaluating Script 125B rebuilt clinical evidence outputs...")
    print(f"JSON: {JSON_PATH}")
    print(f"TXT:  {TXT_PATH}")

    records = load_json_records(JSON_PATH)
    json_eval = evaluate_json(records)
    txt_eval = evaluate_txt(TXT_PATH)

    decision, reason = make_pass_fail_decision(json_eval, txt_eval)
    report_path = write_report(json_eval, txt_eval, decision, reason)

    print("")
    print("=" * 72)
    print(f"DECISION: {decision}")
    print(f"REASON: {reason}")
    print("=" * 72)
    print("")
    print(f"Records evaluated: {json_eval['total_records']}")
    print(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    print(f"Failure label candidates: {json_eval['failure_candidates']}")
    print(f"Records with clinical evidence: {json_eval['records_with_clinical']}")
    print("")
    print(f"Report written to:")
    print(report_path)

    if decision == "PASS":
        raise SystemExit(0)
    if decision == "BORDERLINE":
        raise SystemExit(2)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
",
    "LIKELY_TRUE_FAILURE",
    "POSSIBLE_TRUE_FAILURE",
    "FALSE_FAILURE",
    "UNKNOWN_FAILURE",
    "NO_EVIDENCE_FOUND",
    "NOT_FOUND",
    "UNKNOWN",
    "N/A",
    "NA",
    "NONE",
    "",
}

CLINICAL_HINTS = [
    "patient",
    "denies",
    "reports",
    "complains",
    "history",
    "exam",
    "assessment",
    "plan",
    "diagnosis",
    "symptoms",
    "pain",
    "fever",
    "cough",
    "nasal",
    "sinus",
    "ear",
    "hearing",
    "throat",
    "voice",
    "dysphagia",
    "dizziness",
    "vertigo",
    "infection",
    "swelling",
    "drainage",
    "bleeding",
    "tenderness",
    "mass",
    "lesion",
    "normal",
    "abnormal",
    "improved",
    "worsened",
    "treated",
    "prescribed",
    "follow up",
    "follow-up",
]


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def looks_like_failure_label(text):
    cleaned = normalize_text(text).strip()
    upper = cleaned.upper()
    if upper in FAILURE_LABELS:
        return True
    if re.fullmatch(r"[A-Z_]{8,}", upper):
        return True
    if "TRUE_FAILURE" in upper:
        return True
    return False


def looks_like_clinical_phrase(text):
    cleaned = normalize_text(text)
    lower = cleaned.lower()

    if looks_like_failure_label(cleaned):
        return False

    if len(cleaned) < 20:
        return False

    if len(cleaned.split()) < 4:
        return False

    if any(hint in lower for hint in CLINICAL_HINTS):
        return True

    if re.search(r"\b\d+\s*(day|days|week|weeks|month|months|year|years)\b", lower):
        return True

    if re.search(r"\b(left|right|bilateral|acute|chronic|mild|moderate|severe)\b", lower):
        return True

    return False


def collect_candidate_evidence_values(obj, path="root"):
    candidates = []

    evidence_key_patterns = [
        "evidence",
        "clinical_evidence",
        "source_text",
        "source_phrase",
        "matched_text",
        "recovered_text",
        "rebuilt_evidence",
        "supporting_text",
        "quote",
        "snippet",
        "phrase",
    ]

    if isinstance(obj, dict):
        for key, value in obj.items():
            key_lower = str(key).lower()
            new_path = f"{path}.{key}"

            if any(pattern in key_lower for pattern in evidence_key_patterns):
                candidates.append((new_path, normalize_text(value)))

            candidates.extend(collect_candidate_evidence_values(value, new_path))

    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            candidates.extend(collect_candidate_evidence_values(item, f"{path}[{index}]"))

    return candidates


def load_json_records(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing JSON file: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for possible_key in ["examples", "records", "data", "training_examples"]:
            if possible_key in data and isinstance(data[possible_key], list):
                return data[possible_key]
        return [data]

    raise ValueError("JSON root must be a list or dictionary.")


def evaluate_json(records):
    total_records = len(records)
    total_candidates = 0
    clinical_candidates = 0
    failure_candidates = 0
    empty_candidates = 0

    records_with_clinical = 0
    records_with_only_failure_or_empty = 0

    examples_clinical = []
    examples_failure = []
    key_counter = Counter()

    for idx, record in enumerate(records):
        candidates = collect_candidate_evidence_values(record, f"record[{idx}]")
        total_candidates += len(candidates)

        record_has_clinical = False
        record_has_nonempty_candidate = False
        record_all_bad = True if candidates else False

        for path, text in candidates:
            key_counter[path.split(".")[-1]] += 1
            cleaned = normalize_text(text)

            if cleaned:
                record_has_nonempty_candidate = True
            else:
                empty_candidates += 1

            if looks_like_failure_label(cleaned):
                failure_candidates += 1
                if len(examples_failure) < 10:
                    examples_failure.append((idx, path, cleaned))
                continue

            if looks_like_clinical_phrase(cleaned):
                clinical_candidates += 1
                record_has_clinical = True
                record_all_bad = False
                if len(examples_clinical) < 15:
                    examples_clinical.append((idx, path, cleaned))
            else:
                if cleaned:
                    record_all_bad = False

        if record_has_clinical:
            records_with_clinical += 1

        if candidates and record_all_bad:
            records_with_only_failure_or_empty += 1

    return {
        "total_records": total_records,
        "total_candidates": total_candidates,
        "clinical_candidates": clinical_candidates,
        "failure_candidates": failure_candidates,
        "empty_candidates": empty_candidates,
        "records_with_clinical": records_with_clinical,
        "records_with_only_failure_or_empty": records_with_only_failure_or_empty,
        "examples_clinical": examples_clinical,
        "examples_failure": examples_failure,
        "key_counter": key_counter,
    }


def evaluate_txt(path):
    if not path.exists():
        return {
            "exists": False,
            "line_count": 0,
            "failure_label_lines": 0,
            "clinical_phrase_lines": 0,
            "sample_clinical_lines": [],
            "sample_failure_lines": [],
        }

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    failure_label_lines = 0
    clinical_phrase_lines = 0
    sample_clinical_lines = []
    sample_failure_lines = []

    for line in lines:
        stripped = line.strip()
        if looks_like_failure_label(stripped):
            failure_label_lines += 1
            if len(sample_failure_lines) < 10:
                sample_failure_lines.append(stripped)

        if looks_like_clinical_phrase(stripped):
            clinical_phrase_lines += 1
            if len(sample_clinical_lines) < 15:
                sample_clinical_lines.append(stripped)

    return {
        "exists": True,
        "line_count": len(lines),
        "failure_label_lines": failure_label_lines,
        "clinical_phrase_lines": clinical_phrase_lines,
        "sample_clinical_lines": sample_clinical_lines,
        "sample_failure_lines": sample_failure_lines,
    }


def make_pass_fail_decision(json_eval, txt_eval):
    total_records = json_eval["total_records"]
    records_with_clinical = json_eval["records_with_clinical"]
    failure_candidates = json_eval["failure_candidates"]
    clinical_candidates = json_eval["clinical_candidates"]

    clinical_record_rate = records_with_clinical / total_records if total_records else 0
    candidate_clinical_rate = clinical_candidates / json_eval["total_candidates"] if json_eval["total_candidates"] else 0

    if total_records == 0:
        return "FAIL", "No records were found in rebuilt_training_examples.json."

    if clinical_candidates == 0:
        return "FAIL", "No evidence candidates look like actual clinical phrases."

    if records_with_clinical < 5 and clinical_record_rate < 0.10:
        return "FAIL", "Too few records contain recovered clinical evidence phrases."

    if failure_candidates > clinical_candidates:
        return "FAIL", "Failure labels outnumber recovered clinical evidence phrases."

    if candidate_clinical_rate < 0.25:
        return "BORDERLINE", "Some clinical phrases were recovered, but the clinical evidence rate is low."

    return "PASS", "125B appears to have recovered actual clinical evidence phrases."


def write_report(json_eval, txt_eval, decision, reason):
    lines = []

    lines.append("125C Evaluation Report for Script 125B Clinical Evidence Rebuilder")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"JSON file evaluated: {JSON_PATH}")
    lines.append(f"TXT file evaluated:  {TXT_PATH}")
    lines.append("")
    lines.append(f"DECISION: {decision}")
    lines.append(f"REASON: {reason}")
    lines.append("")
    lines.append("JSON Evaluation")
    lines.append("-" * 72)
    lines.append(f"Total records: {json_eval['total_records']}")
    lines.append(f"Total evidence-like candidate fields: {json_eval['total_candidates']}")
    lines.append(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    lines.append(f"Failure label candidates: {json_eval['failure_candidates']}")
    lines.append(f"Empty evidence candidates: {json_eval['empty_candidates']}")
    lines.append(f"Records with clinical evidence phrases: {json_eval['records_with_clinical']}")
    lines.append(f"Records with only failure/empty evidence: {json_eval['records_with_only_failure_or_empty']}")
    lines.append("")
    lines.append("Most common evidence-like keys")
    lines.append("-" * 72)
    for key, count in json_eval["key_counter"].most_common(25):
        lines.append(f"{key}: {count}")

    lines.append("")
    lines.append("Sample recovered clinical evidence phrases")
    lines.append("-" * 72)
    if json_eval["examples_clinical"]:
        for idx, path, text in json_eval["examples_clinical"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text[:500]}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure labels still present")
    lines.append("-" * 72)
    if json_eval["examples_failure"]:
        for idx, path, text in json_eval["examples_failure"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("TXT Evaluation")
    lines.append("-" * 72)
    lines.append(f"TXT exists: {txt_eval['exists']}")
    lines.append(f"TXT line count: {txt_eval['line_count']}")
    lines.append(f"TXT clinical phrase lines: {txt_eval['clinical_phrase_lines']}")
    lines.append(f"TXT failure-label lines: {txt_eval['failure_label_lines']}")
    lines.append("")

    lines.append("Sample clinical-looking TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_clinical_lines"]:
        for line in txt_eval["sample_clinical_lines"]:
            lines.append(line[:500])
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure-label TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_failure_lines"]:
        for line in txt_eval["sample_failure_lines"]:
            lines.append(line)
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Recommended Next Action")
    lines.append("-" * 72)
    if decision == "PASS":
        lines.append("Proceed to Script 126 Evidence Extraction Benchmark.")
    elif decision == "BORDERLINE":
        lines.append("Review samples manually before deciding whether to proceed to Script 126.")
    else:
        lines.append("Do not proceed to Script 126. Revise or rerun 125B evidence rebuilding logic.")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return REPORT_PATH


def main():
    print("Evaluating Script 125B rebuilt clinical evidence outputs...")
    print(f"JSON: {JSON_PATH}")
    print(f"TXT:  {TXT_PATH}")

    records = load_json_records(JSON_PATH)
    json_eval = evaluate_json(records)
    txt_eval = evaluate_txt(TXT_PATH)

    decision, reason = make_pass_fail_decision(json_eval, txt_eval)
    report_path = write_report(json_eval, txt_eval, decision, reason)

    print("")
    print("=" * 72)
    print(f"DECISION: {decision}")
    print(f"REASON: {reason}")
    print("=" * 72)
    print("")
    print(f"Records evaluated: {json_eval['total_records']}")
    print(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    print(f"Failure label candidates: {json_eval['failure_candidates']}")
    print(f"Records with clinical evidence: {json_eval['records_with_clinical']}")
    print("")
    print(f"Report written to:")
    print(report_path)

    if decision == "PASS":
        raise SystemExit(0)
    if decision == "BORDERLINE":
        raise SystemExit(2)from pathlib import Path
import json
import re
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent

JSON_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json"
TXT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.txt"

REPORT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "125C_125B_evidence_evaluation_report.txt"

FAILURE_LABELS = {
    "CONFIRMED_TRUE_FAILURE",
    "LIKELY_TRUE_FAILURE",
    "POSSIBLE_TRUE_FAILURE",
    "FALSE_FAILURE",
    "UNKNOWN_FAILURE",
    "NO_EVIDENCE_FOUND",
    "NOT_FOUND",
    "UNKNOWN",
    "N/A",
    "NA",
    "NONE",
    "",
}

CLINICAL_HINTS = [
    "patient",
    "denies",
    "reports",
    "complains",
    "history",
    "exam",
    "assessment",
    "plan",
    "diagnosis",
    "symptoms",
    "pain",
    "fever",
    "cough",
    "nasal",
    "sinus",
    "ear",
    "hearing",
    "throat",
    "voice",
    "dysphagia",
    "dizziness",
    "vertigo",
    "infection",
    "swelling",
    "drainage",
    "bleeding",
    "tenderness",
    "mass",
    "lesion",
    "normal",
    "abnormal",
    "improved",
    "worsened",
    "treated",
    "prescribed",
    "follow up",
    "follow-up",
]


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def looks_like_failure_label(text):
    cleaned = normalize_text(text).strip()
    upper = cleaned.upper()
    if upper in FAILURE_LABELS:
        return True
    if re.fullmatch(r"[A-Z_]{8,}", upper):
        return True
    if "TRUE_FAILURE" in upper:
        return True
    return False


def looks_like_clinical_phrase(text):
    cleaned = normalize_text(text)
    lower = cleaned.lower()

    if looks_like_failure_label(cleaned):
        return False

    if len(cleaned) < 20:
        return False

    if len(cleaned.split()) < 4:
        return False

    if any(hint in lower for hint in CLINICAL_HINTS):
        return True

    if re.search(r"\b\d+\s*(day|days|week|weeks|month|months|year|years)\b", lower):
        return True

    if re.search(r"\b(left|right|bilateral|acute|chronic|mild|moderate|severe)\b", lower):
        return True

    return False


def collect_candidate_evidence_values(obj, path="root"):
    candidates = []

    evidence_key_patterns = [
        "evidence",
        "clinical_evidence",
        "source_text",
        "source_phrase",
        "matched_text",
        "recovered_text",
        "rebuilt_evidence",
        "supporting_text",
        "quote",
        "snippet",
        "phrase",
    ]

    if isinstance(obj, dict):
        for key, value in obj.items():
            key_lower = str(key).lower()
            new_path = f"{path}.{key}"

            if any(pattern in key_lower for pattern in evidence_key_patterns):
                candidates.append((new_path, normalize_text(value)))

            candidates.extend(collect_candidate_evidence_values(value, new_path))

    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            candidates.extend(collect_candidate_evidence_values(item, f"{path}[{index}]"))

    return candidates


def load_json_records(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing JSON file: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for possible_key in ["examples", "records", "data", "training_examples"]:
            if possible_key in data and isinstance(data[possible_key], list):
                return data[possible_key]
        return [data]

    raise ValueError("JSON root must be a list or dictionary.")


def evaluate_json(records):
    total_records = len(records)
    total_candidates = 0
    clinical_candidates = 0
    failure_candidates = 0
    empty_candidates = 0

    records_with_clinical = 0
    records_with_only_failure_or_empty = 0

    examples_clinical = []
    examples_failure = []
    key_counter = Counter()

    for idx, record in enumerate(records):
        candidates = collect_candidate_evidence_values(record, f"record[{idx}]")
        total_candidates += len(candidates)

        record_has_clinical = False
        record_has_nonempty_candidate = False
        record_all_bad = True if candidates else False

        for path, text in candidates:
            key_counter[path.split(".")[-1]] += 1
            cleaned = normalize_text(text)

            if cleaned:
                record_has_nonempty_candidate = True
            else:
                empty_candidates += 1

            if looks_like_failure_label(cleaned):
                failure_candidates += 1
                if len(examples_failure) < 10:
                    examples_failure.append((idx, path, cleaned))
                continue

            if looks_like_clinical_phrase(cleaned):
                clinical_candidates += 1
                record_has_clinical = True
                record_all_bad = False
                if len(examples_clinical) < 15:
                    examples_clinical.append((idx, path, cleaned))
            else:
                if cleaned:
                    record_all_bad = False

        if record_has_clinical:
            records_with_clinical += 1

        if candidates and record_all_bad:
            records_with_only_failure_or_empty += 1

    return {
        "total_records": total_records,
        "total_candidates": total_candidates,
        "clinical_candidates": clinical_candidates,
        "failure_candidates": failure_candidates,
        "empty_candidates": empty_candidates,
        "records_with_clinical": records_with_clinical,
        "records_with_only_failure_or_empty": records_with_only_failure_or_empty,
        "examples_clinical": examples_clinical,
        "examples_failure": examples_failure,
        "key_counter": key_counter,
    }


def evaluate_txt(path):
    if not path.exists():
        return {
            "exists": False,
            "line_count": 0,
            "failure_label_lines": 0,
            "clinical_phrase_lines": 0,
            "sample_clinical_lines": [],
            "sample_failure_lines": [],
        }

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    failure_label_lines = 0
    clinical_phrase_lines = 0
    sample_clinical_lines = []
    sample_failure_lines = []

    for line in lines:
        stripped = line.strip()
        if looks_like_failure_label(stripped):
            failure_label_lines += 1
            if len(sample_failure_lines) < 10:
                sample_failure_lines.append(stripped)

        if looks_like_clinical_phrase(stripped):
            clinical_phrase_lines += 1
            if len(sample_clinical_lines) < 15:
                sample_clinical_lines.append(stripped)

    return {
        "exists": True,
        "line_count": len(lines),
        "failure_label_lines": failure_label_lines,
        "clinical_phrase_lines": clinical_phrase_lines,
        "sample_clinical_lines": sample_clinical_lines,
        "sample_failure_lines": sample_failure_lines,
    }


def make_pass_fail_decision(json_eval, txt_eval):
    total_records = json_eval["total_records"]
    records_with_clinical = json_eval["records_with_clinical"]
    failure_candidates = json_eval["failure_candidates"]
    clinical_candidates = json_eval["clinical_candidates"]

    clinical_record_rate = records_with_clinical / total_records if total_records else 0
    candidate_clinical_rate = clinical_candidates / json_eval["total_candidates"] if json_eval["total_candidates"] else 0

    if total_records == 0:
        return "FAIL", "No records were found in rebuilt_training_examples.json."

    if clinical_candidates == 0:
        return "FAIL", "No evidence candidates look like actual clinical phrases."

    if records_with_clinical < 5 and clinical_record_rate < 0.10:
        return "FAIL", "Too few records contain recovered clinical evidence phrases."

    if failure_candidates > clinical_candidates:
        return "FAIL", "Failure labels outnumber recovered clinical evidence phrases."

    if candidate_clinical_rate < 0.25:
        return "BORDERLINE", "Some clinical phrases were recovered, but the clinical evidence rate is low."

    return "PASS", "125B appears to have recovered actual clinical evidence phrases."


def write_report(json_eval, txt_eval, decision, reason):
    lines = []

    lines.append("125C Evaluation Report for Script 125B Clinical Evidence Rebuilder")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"JSON file evaluated: {JSON_PATH}")
    lines.append(f"TXT file evaluated:  {TXT_PATH}")
    lines.append("")
    lines.append(f"DECISION: {decision}")
    lines.append(f"REASON: {reason}")
    lines.append("")
    lines.append("JSON Evaluation")
    lines.append("-" * 72)
    lines.append(f"Total records: {json_eval['total_records']}")
    lines.append(f"Total evidence-like candidate fields: {json_eval['total_candidates']}")
    lines.append(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    lines.append(f"Failure label candidates: {json_eval['failure_candidates']}")
    lines.append(f"Empty evidence candidates: {json_eval['empty_candidates']}")
    lines.append(f"Records with clinical evidence phrases: {json_eval['records_with_clinical']}")
    lines.append(f"Records with only failure/empty evidence: {json_eval['records_with_only_failure_or_empty']}")
    lines.append("")
    lines.append("Most common evidence-like keys")
    lines.append("-" * 72)
    for key, count in json_eval["key_counter"].most_common(25):
        lines.append(f"{key}: {count}")

    lines.append("")
    lines.append("Sample recovered clinical evidence phrases")
    lines.append("-" * 72)
    if json_eval["examples_clinical"]:
        for idx, path, text in json_eval["examples_clinical"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text[:500]}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure labels still present")
    lines.append("-" * 72)
    if json_eval["examples_failure"]:
        for idx, path, text in json_eval["examples_failure"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("TXT Evaluation")
    lines.append("-" * 72)
    lines.append(f"TXT exists: {txt_eval['exists']}")
    lines.append(f"TXT line count: {txt_eval['line_count']}")
    lines.append(f"TXT clinical phrase lines: {txt_eval['clinical_phrase_lines']}")
    lines.append(f"TXT failure-label lines: {txt_eval['failure_label_lines']}")
    lines.append("")

    lines.append("Sample clinical-looking TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_clinical_lines"]:
        for line in txt_eval["sample_clinical_lines"]:
            lines.append(line[:500])
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure-label TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_failure_lines"]:
        for line in txt_eval["sample_failure_lines"]:
            lines.append(line)
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Recommended Next Action")
    lines.append("-" * 72)
    if decision == "PASS":
        lines.append("Proceed to Script 126 Evidence Extraction Benchmark.")
    elif decision == "BORDERLINE":
        lines.append("Review samples manually before deciding whether to proceed to Script 126.")
    else:
        lines.append("Do not proceed to Script 126. Revise or rerun 125B evidence rebuilding logic.")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return REPORT_PATH


def main():
    print("Evaluating Script 125B rebuilt clinical evidence outputs...")
    print(f"JSON: {JSON_PATH}")
    print(f"TXT:  {TXT_PATH}")

    records = load_json_records(JSON_PATH)
    json_eval = evaluate_json(records)
    txt_eval = evaluate_txt(TXT_PATH)

    decision, reason = make_pass_fail_decision(json_eval, txt_eval)
    report_path = write_report(json_eval, txt_eval, decision, reason)

    print("")
    print("=" * 72)
    print(f"DECISION: {decision}")
    print(f"REASON: {reason}")
    print("=" * 72)
    print("")
    print(f"Records evaluated: {json_eval['total_records']}")
    print(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    print(f"Failure label candidates: {json_eval['failure_candidates']}")
    print(f"Records with clinical evidence: {json_eval['records_with_clinical']}")
    print("")
    print(f"Report written to:")
    print(report_path)

    if decision == "PASS":
        raise SystemExit(0)
    if decision == "BORDERLINE":
        raise SystemExit(2)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
from pathlib import Path
import json
import re
from collections import Counter

PROJECT_ROOT = Path(__file__).resolve().parent.parent

JSON_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json"
TXT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.txt"

REPORT_PATH = PROJECT_ROOT / "analytics" / "training_dataset" / "125C_125B_evidence_evaluation_report.txt"

FAILURE_LABELS = {
    "CONFIRMED_TRUE_FAILURE",
    "LIKELY_TRUE_FAILURE",
    "POSSIBLE_TRUE_FAILURE",
    "FALSE_FAILURE",
    "UNKNOWN_FAILURE",
    "NO_EVIDENCE_FOUND",
    "NOT_FOUND",
    "UNKNOWN",
    "N/A",
    "NA",
    "NONE",
    "",
}

CLINICAL_HINTS = [
    "patient",
    "denies",
    "reports",
    "complains",
    "history",
    "exam",
    "assessment",
    "plan",
    "diagnosis",
    "symptoms",
    "pain",
    "fever",
    "cough",
    "nasal",
    "sinus",
    "ear",
    "hearing",
    "throat",
    "voice",
    "dysphagia",
    "dizziness",
    "vertigo",
    "infection",
    "swelling",
    "drainage",
    "bleeding",
    "tenderness",
    "mass",
    "lesion",
    "normal",
    "abnormal",
    "improved",
    "worsened",
    "treated",
    "prescribed",
    "follow up",
    "follow-up",
]


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def looks_like_failure_label(text):
    cleaned = normalize_text(text).strip()
    upper = cleaned.upper()
    if upper in FAILURE_LABELS:
        return True
    if re.fullmatch(r"[A-Z_]{8,}", upper):
        return True
    if "TRUE_FAILURE" in upper:
        return True
    return False


def looks_like_clinical_phrase(text):
    cleaned = normalize_text(text)
    lower = cleaned.lower()

    if looks_like_failure_label(cleaned):
        return False

    if len(cleaned) < 20:
        return False

    if len(cleaned.split()) < 4:
        return False

    if any(hint in lower for hint in CLINICAL_HINTS):
        return True

    if re.search(r"\b\d+\s*(day|days|week|weeks|month|months|year|years)\b", lower):
        return True

    if re.search(r"\b(left|right|bilateral|acute|chronic|mild|moderate|severe)\b", lower):
        return True

    return False


def collect_candidate_evidence_values(obj, path="root"):
    candidates = []

    evidence_key_patterns = [
        "evidence",
        "clinical_evidence",
        "source_text",
        "source_phrase",
        "matched_text",
        "recovered_text",
        "rebuilt_evidence",
        "supporting_text",
        "quote",
        "snippet",
        "phrase",
    ]

    if isinstance(obj, dict):
        for key, value in obj.items():
            key_lower = str(key).lower()
            new_path = f"{path}.{key}"

            if any(pattern in key_lower for pattern in evidence_key_patterns):
                candidates.append((new_path, normalize_text(value)))

            candidates.extend(collect_candidate_evidence_values(value, new_path))

    elif isinstance(obj, list):
        for index, item in enumerate(obj):
            candidates.extend(collect_candidate_evidence_values(item, f"{path}[{index}]"))

    return candidates


def load_json_records(path):
    if not path.exists():
        raise FileNotFoundError(f"Missing JSON file: {path}")

    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for possible_key in ["examples", "records", "data", "training_examples"]:
            if possible_key in data and isinstance(data[possible_key], list):
                return data[possible_key]
        return [data]

    raise ValueError("JSON root must be a list or dictionary.")


def evaluate_json(records):
    total_records = len(records)
    total_candidates = 0
    clinical_candidates = 0
    failure_candidates = 0
    empty_candidates = 0

    records_with_clinical = 0
    records_with_only_failure_or_empty = 0

    examples_clinical = []
    examples_failure = []
    key_counter = Counter()

    for idx, record in enumerate(records):
        candidates = collect_candidate_evidence_values(record, f"record[{idx}]")
        total_candidates += len(candidates)

        record_has_clinical = False
        record_has_nonempty_candidate = False
        record_all_bad = True if candidates else False

        for path, text in candidates:
            key_counter[path.split(".")[-1]] += 1
            cleaned = normalize_text(text)

            if cleaned:
                record_has_nonempty_candidate = True
            else:
                empty_candidates += 1

            if looks_like_failure_label(cleaned):
                failure_candidates += 1
                if len(examples_failure) < 10:
                    examples_failure.append((idx, path, cleaned))
                continue

            if looks_like_clinical_phrase(cleaned):
                clinical_candidates += 1
                record_has_clinical = True
                record_all_bad = False
                if len(examples_clinical) < 15:
                    examples_clinical.append((idx, path, cleaned))
            else:
                if cleaned:
                    record_all_bad = False

        if record_has_clinical:
            records_with_clinical += 1

        if candidates and record_all_bad:
            records_with_only_failure_or_empty += 1

    return {
        "total_records": total_records,
        "total_candidates": total_candidates,
        "clinical_candidates": clinical_candidates,
        "failure_candidates": failure_candidates,
        "empty_candidates": empty_candidates,
        "records_with_clinical": records_with_clinical,
        "records_with_only_failure_or_empty": records_with_only_failure_or_empty,
        "examples_clinical": examples_clinical,
        "examples_failure": examples_failure,
        "key_counter": key_counter,
    }


def evaluate_txt(path):
    if not path.exists():
        return {
            "exists": False,
            "line_count": 0,
            "failure_label_lines": 0,
            "clinical_phrase_lines": 0,
            "sample_clinical_lines": [],
            "sample_failure_lines": [],
        }

    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()

    failure_label_lines = 0
    clinical_phrase_lines = 0
    sample_clinical_lines = []
    sample_failure_lines = []

    for line in lines:
        stripped = line.strip()
        if looks_like_failure_label(stripped):
            failure_label_lines += 1
            if len(sample_failure_lines) < 10:
                sample_failure_lines.append(stripped)

        if looks_like_clinical_phrase(stripped):
            clinical_phrase_lines += 1
            if len(sample_clinical_lines) < 15:
                sample_clinical_lines.append(stripped)

    return {
        "exists": True,
        "line_count": len(lines),
        "failure_label_lines": failure_label_lines,
        "clinical_phrase_lines": clinical_phrase_lines,
        "sample_clinical_lines": sample_clinical_lines,
        "sample_failure_lines": sample_failure_lines,
    }


def make_pass_fail_decision(json_eval, txt_eval):
    total_records = json_eval["total_records"]
    records_with_clinical = json_eval["records_with_clinical"]
    failure_candidates = json_eval["failure_candidates"]
    clinical_candidates = json_eval["clinical_candidates"]

    clinical_record_rate = records_with_clinical / total_records if total_records else 0
    candidate_clinical_rate = clinical_candidates / json_eval["total_candidates"] if json_eval["total_candidates"] else 0

    if total_records == 0:
        return "FAIL", "No records were found in rebuilt_training_examples.json."

    if clinical_candidates == 0:
        return "FAIL", "No evidence candidates look like actual clinical phrases."

    if records_with_clinical < 5 and clinical_record_rate < 0.10:
        return "FAIL", "Too few records contain recovered clinical evidence phrases."

    if failure_candidates > clinical_candidates:
        return "FAIL", "Failure labels outnumber recovered clinical evidence phrases."

    if candidate_clinical_rate < 0.25:
        return "BORDERLINE", "Some clinical phrases were recovered, but the clinical evidence rate is low."

    return "PASS", "125B appears to have recovered actual clinical evidence phrases."


def write_report(json_eval, txt_eval, decision, reason):
    lines = []

    lines.append("125C Evaluation Report for Script 125B Clinical Evidence Rebuilder")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"JSON file evaluated: {JSON_PATH}")
    lines.append(f"TXT file evaluated:  {TXT_PATH}")
    lines.append("")
    lines.append(f"DECISION: {decision}")
    lines.append(f"REASON: {reason}")
    lines.append("")
    lines.append("JSON Evaluation")
    lines.append("-" * 72)
    lines.append(f"Total records: {json_eval['total_records']}")
    lines.append(f"Total evidence-like candidate fields: {json_eval['total_candidates']}")
    lines.append(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    lines.append(f"Failure label candidates: {json_eval['failure_candidates']}")
    lines.append(f"Empty evidence candidates: {json_eval['empty_candidates']}")
    lines.append(f"Records with clinical evidence phrases: {json_eval['records_with_clinical']}")
    lines.append(f"Records with only failure/empty evidence: {json_eval['records_with_only_failure_or_empty']}")
    lines.append("")
    lines.append("Most common evidence-like keys")
    lines.append("-" * 72)
    for key, count in json_eval["key_counter"].most_common(25):
        lines.append(f"{key}: {count}")

    lines.append("")
    lines.append("Sample recovered clinical evidence phrases")
    lines.append("-" * 72)
    if json_eval["examples_clinical"]:
        for idx, path, text in json_eval["examples_clinical"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text[:500]}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure labels still present")
    lines.append("-" * 72)
    if json_eval["examples_failure"]:
        for idx, path, text in json_eval["examples_failure"]:
            lines.append(f"[record {idx}] {path}")
            lines.append(f"  {text}")
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("TXT Evaluation")
    lines.append("-" * 72)
    lines.append(f"TXT exists: {txt_eval['exists']}")
    lines.append(f"TXT line count: {txt_eval['line_count']}")
    lines.append(f"TXT clinical phrase lines: {txt_eval['clinical_phrase_lines']}")
    lines.append(f"TXT failure-label lines: {txt_eval['failure_label_lines']}")
    lines.append("")

    lines.append("Sample clinical-looking TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_clinical_lines"]:
        for line in txt_eval["sample_clinical_lines"]:
            lines.append(line[:500])
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Sample failure-label TXT lines")
    lines.append("-" * 72)
    if txt_eval["sample_failure_lines"]:
        for line in txt_eval["sample_failure_lines"]:
            lines.append(line)
            lines.append("")
    else:
        lines.append("None found.")
        lines.append("")

    lines.append("Recommended Next Action")
    lines.append("-" * 72)
    if decision == "PASS":
        lines.append("Proceed to Script 126 Evidence Extraction Benchmark.")
    elif decision == "BORDERLINE":
        lines.append("Review samples manually before deciding whether to proceed to Script 126.")
    else:
        lines.append("Do not proceed to Script 126. Revise or rerun 125B evidence rebuilding logic.")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    return REPORT_PATH


def main():
    print("Evaluating Script 125B rebuilt clinical evidence outputs...")
    print(f"JSON: {JSON_PATH}")
    print(f"TXT:  {TXT_PATH}")

    records = load_json_records(JSON_PATH)
    json_eval = evaluate_json(records)
    txt_eval = evaluate_txt(TXT_PATH)

    decision, reason = make_pass_fail_decision(json_eval, txt_eval)
    report_path = write_report(json_eval, txt_eval, decision, reason)

    print("")
    print("=" * 72)
    print(f"DECISION: {decision}")
    print(f"REASON: {reason}")
    print("=" * 72)
    print("")
    print(f"Records evaluated: {json_eval['total_records']}")
    print(f"Clinical evidence phrase candidates: {json_eval['clinical_candidates']}")
    print(f"Failure label candidates: {json_eval['failure_candidates']}")
    print(f"Records with clinical evidence: {json_eval['records_with_clinical']}")
    print("")
    print(f"Report written to:")
    print(report_path)

    if decision == "PASS":
        raise SystemExit(0)
    if decision == "BORDERLINE":
        raise SystemExit(2)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
    raise SystemExit(1)


if __name__ == "__main__":
    main()
