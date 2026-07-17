from pathlib import Path
import re

TARGET = Path(__file__).resolve().parent / "scripts" / "101_batch_executive_dashboard_builder.py"
BACKUP = TARGET.with_suffix(".py.bak_opportunity_patch")

text = TARGET.read_text(encoding="utf-8")
BACKUP.write_text(text, encoding="utf-8")

new_block = r'''
ACTIONABLE_OPPORTUNITY_PHRASES = [
    "missing",
    "insufficient",
    "unclear",
    "clarify",
    "document",
    "documentation gap",
    "medical necessity",
    "modifier 25",
    "separate and significant",
    "separately identifiable",
    "history",
    "exam",
    "assessment",
    "plan",
    "severity",
    "duration",
    "laterality",
    "response to treatment",
    "failed conservative therapy",
    "risk",
    "time spent",
    "counseling",
    "follow-up",
    "follow up",
    "rationale",
    "support",
    "indication",
    "symptom",
    "diagnosis",
]

NON_ACTIONABLE_OPPORTUNITY_PHRASES = [
    "coding summary",
    "documented cpt codes",
    "recommended cpt codes",
    "documented icd codes",
    "recommended icd codes",
    "documented em code",
    "recommended em code",
    "documented e/m code",
    "recommended e/m code",
    "coding documentation strengths",
    "non found",
    "none found",
    "no found",
    "recommended cpt",
    "documented cpt",
    "recommended icd",
    "documented icd",
    "recommended e/m",
    "recommended em",
    "cpt codes",
    "icd codes",
    "em distribution",
    "audit risk distribution",
    "defense packet",
    "audit binder",
    "executive summary",
]


def looks_like_system_or_json_line(line: str) -> bool:
    stripped = line.strip()

    if not stripped:
        return True

    if stripped in {"{", "}", "[", "]", "},", "],"}:
        return True

    if re.fullmatch(r"[-_=*#\\s]{5,}", stripped):
        return True

    if re.match(r'^"?[A-Za-z0-9_ -]+"?\\s*:\\s*', stripped):
        return True

    lower = stripped.lower()

    bad_fragments = [
        "stderr",
        "stdout",
        "returncode",
        "success",
        "outputs",
        "summary_result",
        "command",
        "python.exe",
        "scripts\\\\",
        "scripts/",
        "output\\\\",
        "output/",
        "batch_audit_manifest",
        "batch_executive_dashboard",
        "run_logs",
        "created_at",
        "project_root",
        "source_manifest",
        ".json",
        ".txt",
        ".pdf",
        ".html",
    ]

    return any(fragment in lower for fragment in bad_fragments)


def is_actionable_opportunity(line: str) -> bool:
    clean = re.sub(r"\\s+", " ", line).strip()
    lower = clean.lower()

    if not clean:
        return False

    if len(clean) < 8 or len(clean) > 240:
        return False

    if looks_like_system_or_json_line(clean):
        return False

    if re.fullmatch(r"[-_=*#\\s]+", clean):
        return False

    if re.fullmatch(r"[A-Z0-9.]+", clean):
        return False

    if any(phrase in lower for phrase in NON_ACTIONABLE_OPPORTUNITY_PHRASES):
        return False

    return any(phrase in lower for phrase in ACTIONABLE_OPPORTUNITY_PHRASES)


def extract_opportunities(text_blob: str) -> List[str]:
    opportunities: List[str] = []
    lines = [line.strip(" -\\t") for line in text_blob.splitlines() if line.strip()]

    capture = False

    for line in lines:
        clean = re.sub(r"\\s+", " ", line).strip()
        lower = clean.lower()

        if looks_like_system_or_json_line(clean):
            continue

        if any(phrase in lower for phrase in [
            "documentation opportunities",
            "documentation improvement",
            "improvement opportunities",
            "opportunities",
            "documentation gaps",
            "audit findings",
            "provider action items",
            "action items",
            "recommendations",
        ]):
            capture = True
            continue

        if capture:
            if re.match(r"^[A-Z][A-Za-z ]{2,}:$", clean):
                capture = False
                continue

            if is_actionable_opportunity(clean):
                opportunities.append(clean)

        if is_actionable_opportunity(clean):
            opportunities.append(clean)

    cleaned: List[str] = []
    seen = set()

    for item in opportunities:
        item = re.sub(r"\\s+", " ", item).strip()
        key = item.lower()

        if key not in seen and is_actionable_opportunity(item):
            seen.add(key)
            cleaned.append(item)

    return cleaned[:10]
'''

pattern = re.compile(
    r'def looks_like_system_or_json_line\(line: str\) -> bool:.*?def build_text_blob\(record: Dict\[str, Any\], related: Dict\[str, List\[str\]\]\) -> str:',
    flags=re.DOTALL
)

replacement = new_block + '\n\ndef build_text_blob(record: Dict[str, Any], related: Dict[str, List[str]]) -> str:'

new_text, count = pattern.subn(replacement, text, count=1)

if count != 1:
    raise RuntimeError("Could not find the expected opportunity parsing block. No changes made.")

TARGET.write_text(new_text, encoding="utf-8")

print(f"Patched: {TARGET}")
print(f"Backup:  {BACKUP}")
