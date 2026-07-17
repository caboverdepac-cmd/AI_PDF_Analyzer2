from pathlib import Path
import subprocess
import sys
import json
import re
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[1]

SCRIPTS_DIR = PROJECT_ROOT / "scripts"
OUTPUT_DIR = PROJECT_ROOT / "output"

MANIFEST_DIR = OUTPUT_DIR / "manifests"
RUN_LOG_DIR = OUTPUT_DIR / "run_logs"

DEFAULT_CPT_CODES = ["99214", "31231", "96127"]


def print_header(title):
    print(title)
    print("=" * 100)


def print_section(title):
    print(title)
    print("-" * 100)


def timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def normalize_note_path(arg):
    p = Path(arg)

    if p.suffix.lower() == ".txt":
        if p.is_absolute():
            return p
        return PROJECT_ROOT / p

    return PROJECT_ROOT / "input" / "notes" / f"{arg}.txt"


def note_id_from_path(note_path):
    return note_path.stem


def latest_file(folder, pattern):
    if not folder.exists():
        return None

    files = sorted(
        folder.glob(pattern),
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )

    if not files:
        return None

    return files[0]


def run_script(label, script_name, args, required=True):
    script_path = SCRIPTS_DIR / script_name

    print(f"Running: {label}")

    if not script_path.exists():
        print(f"  {'FAIL' if required else 'SKIP'}")
        print(f"Missing script: {script_path}")
        return {
            "label": label,
            "script": str(script_path),
            "status": "FAIL" if required else "SKIP",
            "returncode": None,
            "stdout": "",
            "stderr": f"Missing script: {script_path}",
        }

    cmd = [sys.executable, str(script_path)] + [str(a) for a in args]

    result = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        text=True,
        capture_output=True,
    )

    if result.returncode == 0:
        print("  PASS")
        status = "PASS"
    else:
        print(f"  {'FAIL' if required else 'WARN'}")
        status = "FAIL" if required else "WARN"

    if result.stdout:
        print(result.stdout.strip())

    if result.stderr:
        print(result.stderr.strip())

    return {
        "label": label,
        "script": str(script_path),
        "args": [str(a) for a in args],
        "status": status,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def read_text_safe(path):
    if not path or not Path(path).exists():
        return ""
    try:
        return Path(path).read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""


def normalize_mdm_level(value):
    if value is None:
        return ""

    text = str(value).strip().upper()

    if "STRAIGHTFORWARD" in text:
        return "STRAIGHTFORWARD"
    if "MINIMAL" in text:
        return "MINIMAL"
    if "LOW" in text:
        return "LOW"
    if "MODERATE" in text:
        return "MODERATE"
    if "HIGH" in text:
        return "HIGH"

    return ""


def extract_recommended_em(text):
    em_codes = [
        "99215", "99214", "99213", "99212", "99211",
        "99205", "99204", "99203", "99202",
    ]

    for line in text.splitlines():
        low = line.lower()
        if "recommended e/m" in low or "recommended em" in low or "recommended cpt" in low:
            for code in em_codes:
                if code in line:
                    return code

    for code in em_codes:
        if code in text:
            return code

    return "99214"


def extract_mdm_overall(text):
    """
    Extract the actual structured MDM Overall from the encounter justification.

    Important:
    Do NOT infer MDM by scanning for any occurrence of HIGH, MODERATE, or LOW.
    Older logic inflated MDM because those words can appear in explanations,
    comparison sections, risk examples, or historical output text.

    Preferred source:
    The structured MDM block produced by 79_encounter_justification_builder.py:
        Problems ...
        Data ...
        Risk ...
        Overall ...
    """

    if not text:
        return "Not found"

    compact = re.sub(r"\s+", " ", text).strip()

    structured_patterns = [
        r"Problems\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Data\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Risk\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)\s+Overall\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Problems\s+(Straightforward|Minimal|Low|Moderate|High).*?Data\s+(Straightforward|Minimal|Low|Moderate|High).*?Risk\s+(Straightforward|Minimal|Low|Moderate|High).*?Overall\s+(Straightforward|Minimal|Low|Moderate|High)",
        r"MDM\s+Breakdown.*?Problems\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High).*?Data\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High).*?Risk\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High).*?Overall\s*[:\-]?\s*(Straightforward|Minimal|Low|Moderate|High)",
    ]

    for pattern in structured_patterns:
        match = re.search(pattern, compact, flags=re.IGNORECASE | re.DOTALL)
        if match:
            level = normalize_mdm_level(match.group(4))
            if level:
                return level

    direct_overall_patterns = [
        r"MDM\s+Overall\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Overall\s+MDM\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"Final\s+MDM\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"MDM\s+Level\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
        r"\bOverall\s*[:\-]\s*(Straightforward|Minimal|Low|Moderate|High)",
    ]

    for pattern in direct_overall_patterns:
        match = re.search(pattern, compact, flags=re.IGNORECASE | re.DOTALL)
        if match:
            level = normalize_mdm_level(match.group(1))
            if level:
                return level

    return "Not found"


def extract_modifier_25_status(text):
    upper = text.upper()

    if "NOT SUPPORTED" in upper or "UNSUPPORTED" in upper:
        return "NOT SUPPORTED"
    if "SUPPORTED" in upper:
        return "SUPPORTED"
    if "REVIEW" in upper:
        return "REVIEW"

    return "Not found"


def build_manifest(note_id, note_path, run_ts, outputs, summary, step_results):
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    manifest_path = MANIFEST_DIR / f"{note_id}_manifest.json"

    manifest = {
        "note_id": note_id,
        "note_path": str(note_path),
        "project_root": str(PROJECT_ROOT),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "run_timestamp": run_ts,
        "guardrail": {
            "pubmed_allowed": [
                "clinical evidence support",
                "medical necessity support",
                "documentation coaching",
            ],
            "pubmed_not_allowed": [
                "CPT coding determination",
                "ICD coding determination",
                "E/M level selection",
                "Modifier 25 decision",
                "billing decision",
            ],
        },
        "summary": summary,
        "outputs": outputs,
        "steps": step_results,
    }

    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest_path


def save_run_log(note_id, run_ts, step_results, manifest_path):
    RUN_LOG_DIR.mkdir(parents=True, exist_ok=True)

    log_path = RUN_LOG_DIR / f"{note_id}_unified_audit_{run_ts}.txt"

    lines = []
    lines.append("Unified Audit Engine Run Log")
    lines.append("=" * 100)
    lines.append(f"Project Root: {PROJECT_ROOT}")
    lines.append(f"Note ID: {note_id}")
    lines.append(f"Manifest: {manifest_path}")
    lines.append("")

    for result in step_results:
        lines.append(result.get("label", "Unknown Step"))
        lines.append("-" * 100)
        lines.append(f"Status: {result.get('status')}")
        lines.append(f"Return Code: {result.get('returncode')}")
        lines.append(f"Script: {result.get('script')}")
        if result.get("args"):
            lines.append(f"Args: {' '.join(result.get('args'))}")
        lines.append("")
        if result.get("stdout"):
            lines.append("STDOUT:")
            lines.append(result.get("stdout"))
        if result.get("stderr"):
            lines.append("STDERR:")
            lines.append(result.get("stderr"))
        lines.append("")

    log_path.write_text("\n".join(lines), encoding="utf-8")
    return log_path


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python scripts\\87_unified_audit_engine.py input\\notes\\test_note_001.txt")
        print("  python scripts\\87_unified_audit_engine.py test_note_001")
        sys.exit(1)

    note_path = normalize_note_path(sys.argv[1])
    note_id = note_id_from_path(note_path)
    run_ts = timestamp()

    print_header("Unified Audit Engine")

    if not note_path.exists():
        print(f"FAIL: Note not found: {note_path}")
        sys.exit(1)

    step_results = []

    step_results.append(
        run_script(
            "Encounter Justification",
            "79_encounter_justification_builder.py",
            [str(note_path)],
            required=True,
        )
    )

    step_results.append(
        run_script(
            "HTML Audit Report",
            "80_html_audit_report.py",
            [str(note_path)],
            required=False,
        )
    )

    step_results.append(
        run_script(
            "HTML Dashboard v2",
            "81_html_audit_dashboard_v2.py",
            [str(note_path)],
            required=False,
        )
    )

    step_results.append(
        run_script(
            "Evidence Quality Scorer",
            "82_evidence_quality_scorer.py",
            DEFAULT_CPT_CODES,
            required=False,
        )
    )

    step_results.append(
        run_script(
            "Modifier 25 Engine",
            "83_modifier_25_engine.py",
            [str(note_path)],
            required=True,
        )
    )

    step_results.append(
        run_script(
            "PDF Report Export",
            "84_pdf_report_export.py",
            [str(note_path)],
            required=False,
        )
    )

    step_results.append(
        run_script(
            "Report Index Builder",
            "85_report_index_builder.py",
            [str(note_path)],
            required=False,
        )
    )

    encounter_file = latest_file(
        OUTPUT_DIR / "encounter_justifications",
        f"{note_id}_encounter_justification_*.txt",
    )

    modifier_file = latest_file(
        OUTPUT_DIR / "modifier_25",
        f"{note_id}_modifier_25_*.txt",
    )

    evidence_quality_file = latest_file(
        OUTPUT_DIR / "evidence_quality",
        "evidence_quality_*.txt",
    )

    html_report_file = latest_file(
        OUTPUT_DIR / "html_audit_reports",
        f"{note_id}_html_audit_*.html",
    )

    dashboard_file = latest_file(
        OUTPUT_DIR / "html_audit_reports",
        f"{note_id}_dashboard_v2_*.html",
    )

    pdf_report_file = latest_file(
        OUTPUT_DIR / "pdf_reports",
        f"{note_id}_*.pdf",
    )

    encounter_text = read_text_safe(encounter_file)
    modifier_text = read_text_safe(modifier_file)

    recommended_em = extract_recommended_em(encounter_text)
    mdm_overall = extract_mdm_overall(encounter_text)
    modifier_25 = extract_modifier_25_status(modifier_text)

    outputs = {
        "encounter_justification": str(encounter_file) if encounter_file else None,
        "modifier_25": str(modifier_file) if modifier_file else None,
        "evidence_quality": str(evidence_quality_file) if evidence_quality_file else None,
        "html_report": str(html_report_file) if html_report_file else None,
        "dashboard": str(dashboard_file) if dashboard_file else None,
        "pdf_report": str(pdf_report_file) if pdf_report_file else None,
    }

    summary = {
        "recommended_em": recommended_em,
        "mdm_overall": mdm_overall,
        "modifier_25": modifier_25,
    }

    manifest_path = build_manifest(
        note_id=note_id,
        note_path=note_path,
        run_ts=run_ts,
        outputs=outputs,
        summary=summary,
        step_results=step_results,
    )

    run_log_path = save_run_log(
        note_id=note_id,
        run_ts=run_ts,
        step_results=step_results,
        manifest_path=manifest_path,
    )

    required_failed = [
        r for r in step_results
        if r.get("status") == "FAIL"
    ]

    print()
    print_header("Unified Audit Complete")
    print(f"Note:             {note_path}")
    print(f"Recommended E/M:  {recommended_em}")
    print(f"MDM Overall:      {mdm_overall}")
    print(f"Modifier 25:      {modifier_25}")

    print()
    print_section("Outputs")
    print(f"manifest: {manifest_path}")

    for key, value in outputs.items():
        if value:
            print(f"{key}: {value}")

    print()
    print(f"Run log: {run_log_path}")

    if required_failed:
        print()
        print("Required failures found:")
        for item in required_failed:
            print(f"- {item.get('label')}")
        sys.exit(1)

    print()
    print("Status: PASS")


if __name__ == "__main__":
    main()