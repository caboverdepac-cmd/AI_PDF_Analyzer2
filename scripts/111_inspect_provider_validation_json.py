from pathlib import Path
import json


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_FILE = PROJECT_ROOT / "analytics" / "provider_accuracy_validation.json"
OUTPUT_FILE = PROJECT_ROOT / "analytics" / "provider_accuracy_validation_structure.txt"


def load_json(path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def describe_value(value):
    if isinstance(value, dict):
        return f"dict with {len(value)} keys"
    if isinstance(value, list):
        return f"list with {len(value)} items"
    return repr(value)[:200]


def walk(obj, lines, path="root", depth=0, max_depth=5):
    indent = "  " * depth

    if depth > max_depth:
        lines.append(f"{indent}{path}: ... max depth reached")
        return

    if isinstance(obj, dict):
        lines.append(f"{indent}{path}: dict with {len(obj)} keys")
        for key, value in obj.items():
            child_path = f"{path}.{key}"
            lines.append(f"{indent}  {key}: {describe_value(value)}")
            if isinstance(value, (dict, list)):
                walk(value, lines, child_path, depth + 1, max_depth)

    elif isinstance(obj, list):
        lines.append(f"{indent}{path}: list with {len(obj)} items")
        if obj:
            sample_count = min(3, len(obj))
            for i in range(sample_count):
                walk(obj[i], lines, f"{path}[{i}]", depth + 1, max_depth)
        else:
            lines.append(f"{indent}  empty list")

    else:
        lines.append(f"{indent}{path}: {repr(obj)}")


def find_encounter_like_records(obj, records=None):
    if records is None:
        records = []

    if isinstance(obj, dict):
        keys = {str(k).lower() for k in obj.keys()}

        important_terms = [
            "patient",
            "encounter",
            "provider",
            "engine",
            "recommended",
            "documented",
            "concordance",
            "accuracy",
            "modifier",
            "mdm",
            "rationale",
            "reasoning",
        ]

        if any(any(term in key for term in important_terms) for key in keys):
            records.append(obj)

        for value in obj.values():
            find_encounter_like_records(value, records)

    elif isinstance(obj, list):
        for item in obj:
            find_encounter_like_records(item, records)

    return records


def main():
    print()
    print("Provider Validation JSON Inspector")
    print("=" * 100)
    print(f"Input:  {INPUT_FILE}")
    print(f"Output: {OUTPUT_FILE}")
    print()

    data = load_json(INPUT_FILE)

    lines = []
    lines.append("PROVIDER VALIDATION JSON STRUCTURE")
    lines.append("=" * 100)
    lines.append(f"Input: {INPUT_FILE}")
    lines.append("")

    lines.append("TOP-LEVEL STRUCTURE")
    lines.append("-" * 100)
    walk(data, lines, max_depth=4)
    lines.append("")

    records = find_encounter_like_records(data)

    lines.append("ENCOUNTER-LIKE RECORD SAMPLES")
    lines.append("-" * 100)
    lines.append(f"Encounter-like records found: {len(records)}")
    lines.append("")

    for idx, record in enumerate(records[:5], start=1):
        lines.append(f"SAMPLE RECORD {idx}")
        lines.append("-" * 100)

        for key in sorted(record.keys()):
            value = record.get(key)
            preview = describe_value(value)
            lines.append(f"{key}: {preview}")

        lines.append("")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text("\n".join(lines), encoding="utf-8")

    print("Inspection complete.")
    print(f"Encounter-like records found: {len(records)}")
    print(f"Saved: {OUTPUT_FILE}")
    print()
    print("Next command:")
    print(f"notepad {OUTPUT_FILE}")


if __name__ == "__main__":
    main()