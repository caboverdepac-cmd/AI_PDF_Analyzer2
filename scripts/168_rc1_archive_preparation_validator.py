# 168_rc1_archive_preparation_validator.py
# AI_PDF_Analyzer RC1 Archive Preparation Validator
# READ-ONLY FINAL RC1 GATE

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


SCRIPT_NAME = "168_rc1_archive_preparation_validator.py"
RELEASE_NAME = "AI_PDF_Analyzer RC1"
MODE = "READ_ONLY_RC1_ARCHIVE_PREPARATION_VALIDATION"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BENCHMARK_DIR = PROJECT_ROOT / "analytics" / "benchmark_execution"

OUTPUT_JSON = BENCHMARK_DIR / "rc1_archive_validation_168.json"
OUTPUT_JSONL = BENCHMARK_DIR / "rc1_archive_validation_168.jsonl"
OUTPUT_REPORT = BENCHMARK_DIR / "168_rc1_archive_preparation_validator_report.txt"

REQUIRED_INPUTS = {
    "164_release_validation": BENCHMARK_DIR / "benchmark_release_validation_164.json",
    "165_freeze_manifest": BENCHMARK_DIR / "rc1_freeze_manifest_165.json",
    "166_final_package_audit": BENCHMARK_DIR / "rc1_final_package_audit_166.json",
    "167_release_summary": BENCHMARK_DIR / "rc1_release_summary_167.json",
}

EXPECTED_VALUES = {
    "164_status": "PASSED",
    "165_status": "PASSED",
    "165_freeze_recommendation": "APPROVE_RC1_FREEZE",
    "166_status": "PASSED",
    "166_final_package_recommendation": "RC1_FINAL_PACKAGE_COMPLETE",
    "167_status": "PASSED",
    "167_release_recommendation": "APPROVE_RC1_RELEASE",
}


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None

    try:
        with path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
        return payload if isinstance(payload, dict) else None
    except Exception:
        return None


def build_validation() -> Dict[str, Any]:
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    payloads = {
        key: read_json(path)
        for key, path in REQUIRED_INPUTS.items()
    }

    input_inventory = {
        key: {
            "path": str(path),
            "exists": path.exists(),
            "loaded": payloads[key] is not None,
            "size_bytes": path.stat().st_size if path.exists() else None,
            "last_modified": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
            if path.exists()
            else None,
        }
        for key, path in REQUIRED_INPUTS.items()
    }

    release_164 = payloads["164_release_validation"]
    freeze_165 = payloads["165_freeze_manifest"]
    package_166 = payloads["166_final_package_audit"]
    summary_167 = payloads["167_release_summary"]

    detected_values = {
        "164_status": release_164.get("status") if release_164 else None,
        "165_status": freeze_165.get("status") if freeze_165 else None,
        "165_freeze_recommendation": freeze_165.get("freeze_recommendation") if freeze_165 else None,
        "166_status": package_166.get("status") if package_166 else None,
        "166_final_package_recommendation": package_166.get("final_package_recommendation") if package_166 else None,
        "167_status": summary_167.get("status") if summary_167 else None,
        "167_release_recommendation": summary_167.get("release_recommendation") if summary_167 else None,
    }

    checks = {
        "all_required_inputs_exist": all(item["exists"] for item in input_inventory.values()),
        "all_required_inputs_loaded": all(item["loaded"] for item in input_inventory.values()),
        "script_164_passed": detected_values["164_status"] == EXPECTED_VALUES["164_status"],
        "script_165_passed": detected_values["165_status"] == EXPECTED_VALUES["165_status"],
        "freeze_approved": detected_values["165_freeze_recommendation"] == EXPECTED_VALUES["165_freeze_recommendation"],
        "script_166_passed": detected_values["166_status"] == EXPECTED_VALUES["166_status"],
        "final_package_complete": detected_values["166_final_package_recommendation"] == EXPECTED_VALUES["166_final_package_recommendation"],
        "script_167_passed": detected_values["167_status"] == EXPECTED_VALUES["167_status"],
        "release_approved": detected_values["167_release_recommendation"] == EXPECTED_VALUES["167_release_recommendation"],
    }

    passed = all(checks.values())

    return {
        "generated": now_iso(),
        "script": SCRIPT_NAME,
        "release": RELEASE_NAME,
        "mode": MODE,
        "status": "PASSED" if passed else "REVIEW_REQUIRED",
        "safety": {
            "read_only": True,
            "benchmark_modified": False,
            "schema_modified": False,
            "scoring_modified": False,
            "production_scripts_modified": False,
            "script_132_modified": False,
        },
        "input_inventory": input_inventory,
        "expected_values": EXPECTED_VALUES,
        "detected_values": detected_values,
        "checks": checks,
        "archive_recommendation": (
            "RC1_READY_FOR_ARCHIVE"
            if passed
            else "RC1_ARCHIVE_REVIEW_REQUIRED"
        ),
    }


def write_outputs(validation: Dict[str, Any]) -> None:
    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(validation, file, indent=2)

    with OUTPUT_JSONL.open("w", encoding="utf-8") as file:
        file.write(json.dumps(validation) + "\n")

    lines = []
    lines.append("RC1 Archive Preparation Validator 168")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated: {validation['generated']}")
    lines.append(f"Script:    {validation['script']}")
    lines.append(f"Release:   {validation['release']}")
    lines.append(f"Mode:      {validation['mode']}")
    lines.append(f"Status:    {validation['status']}")
    lines.append("")

    lines.append("Safety")
    lines.append("-" * 100)
    for key, value in validation["safety"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {value}")

    lines.append("")
    lines.append("Input Inventory")
    lines.append("-" * 100)
    for key, item in validation["input_inventory"].items():
        state = "PRESENT_AND_LOADED" if item["exists"] and item["loaded"] else "REVIEW_REQUIRED"
        lines.append(f"{key:45} {state}")

    lines.append("")
    lines.append("Detected Values")
    lines.append("-" * 100)
    for key, value in validation["detected_values"].items():
        lines.append(f"{key:45} {value}")

    lines.append("")
    lines.append("Archive Checks")
    lines.append("-" * 100)
    for key, value in validation["checks"].items():
        lines.append(f"{key.replace('_', ' ').title():45} {'PASSED' if value else 'REVIEW_REQUIRED'}")

    lines.append("")
    lines.append("Archive Recommendation")
    lines.append("-" * 100)
    lines.append(validation["archive_recommendation"])
    lines.append("")

    lines.append("Output Files")
    lines.append("-" * 100)
    lines.append(str(OUTPUT_JSON))
    lines.append(str(OUTPUT_JSONL))
    lines.append(str(OUTPUT_REPORT))
    lines.append("")

    with OUTPUT_REPORT.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines))


def main() -> int:
    validation = build_validation()
    write_outputs(validation)

    print("")
    print("RC1 Archive Preparation Validator 168")
    print("=" * 80)
    print(f"Status: {validation['status']}")
    print(f"Archive recommendation: {validation['archive_recommendation']}")
    print("")
    print("Generated artifacts:")
    print(f"- {OUTPUT_JSON}")
    print(f"- {OUTPUT_JSONL}")
    print(f"- {OUTPUT_REPORT}")
    print("")
    print("Open report with:")
    print(f'notepad "{OUTPUT_REPORT}"')
    print("")

    return 0 if validation["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
