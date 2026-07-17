import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_FILE = PROJECT_ROOT / "analytics" / "training_dataset" / "rebuilt_training_examples.json"


def describe_value(value):
    if isinstance(value, dict):
        return f"dict with keys: {list(value.keys())}"
    if isinstance(value, list):
        return f"list with {len(value)} items"
    return f"{type(value).__name__}: {repr(value)[:120]}"


def walk(value, path="root", depth=0, max_depth=4):
    indent = "  " * depth
    print(f"{indent}{path}: {describe_value(value)}")

    if depth >= max_depth:
        return

    if isinstance(value, dict):
        for key, child in value.items():
            walk(child, f"{path}.{key}", depth + 1, max_depth)

    elif isinstance(value, list):
        for index, child in enumerate(value[:3]):
            walk(child, f"{path}[{index}]", depth + 1, max_depth)


def main():
    with INPUT_FILE.open("r", encoding="utf-8") as f:
        data = json.load(f)

    print("")
    print("125D JSON Structure Inspector")
    print("=" * 100)
    print(f"Input: {INPUT_FILE}")
    print("")
    walk(data)


if __name__ == "__main__":
    main()
