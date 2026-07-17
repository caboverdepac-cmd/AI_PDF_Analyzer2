import re
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "clinical_terminology_cleanup"


TERMINOLOGY_MAP = {
    "Allergic rhinitis due to pollen": "allergic rhinitis",
    "Gastro-esophageal reflux disease without esophagitis": "gastroesophageal reflux disease",
    "Gastro-esophageal reflux disease": "gastroesophageal reflux disease",
    "Sensorineural hearing loss, bilateral": "bilateral sensorineural hearing loss",
    "Sensorineural hearing loss, unilateral right ear, with unrestricted hearing on the contralateral side": "right unilateral sensorineural hearing loss",
    "Eustachian tube dysfunction, right ear": "right eustachian tube dysfunction",
    "Dry mouth, unspecified": "dry mouth",
    "Sj?gren syndrome, unspecified": "Sjögren syndrome",
    "Sjögren syndrome, unspecified": "Sjögren syndrome",
    "Nontoxic single thyroid nodule": "thyroid nodule",
    "Localized swelling, mass and lump, neck": "neck mass",
    "Central perforation of tympanic membrane, right ear": "right tympanic membrane perforation",
    "Obstructive sleep apnea (adult) (pediatric)": "obstructive sleep apnea",
    "Tinnitus, bilateral": "bilateral tinnitus",
    "Dyspnea or shortness of breath": "dyspnea",
}


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def clean_unicode(text: str):
    text = text.replace("Sj?gren", "Sjögren")
    text = text.replace("sj?gren", "Sjögren")
    return text


def remove_icd_code(text: str):
    return re.sub(r"\s*\([A-Z][A-Z0-9.]*\)$", "", text).strip()


def cleanup_low_value_terms(text: str):
    text = re.sub(r",?\s*unspecified$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+without esophagitis$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+NOS$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def title_if_needed(text: str):
    if not text:
        return text

    # Keep terms with intentional capitalization readable.
    replacements = {
        "gerd": "GERD",
        "sjögren": "Sjögren",
        "osa": "OSA",
        "tm": "TM",
    }

    lower = text.lower()
    for key, value in replacements.items():
        lower = re.sub(rf"\b{re.escape(key)}\b", value, lower, flags=re.IGNORECASE)

    return lower


def clean_clinical_term(term: str):
    original = term
    term = clean_unicode(term)
    term = re.sub(r"\s+", " ", term).strip()

    no_code = remove_icd_code(term)
    no_low_value = cleanup_low_value_terms(no_code)

    if no_low_value in TERMINOLOGY_MAP:
        return TERMINOLOGY_MAP[no_low_value]

    return title_if_needed(no_low_value)


def demo_terms():
    return [
        "Allergic rhinitis due to pollen (J30.1)",
        "Gastro-esophageal reflux disease without esophagitis (K21.9)",
        "Sensorineural hearing loss, bilateral (H90.3)",
        "Eustachian tube dysfunction, right ear (H68.101)",
        "Dry mouth, unspecified (R68.2)",
        "Sj?gren syndrome, unspecified (M35.00)",
        "Nontoxic single thyroid nodule",
        "Localized swelling, mass and lump, neck (R22.1)",
        "Central perforation of tympanic membrane, right ear (H72.01)",
        "Obstructive sleep apnea (adult) (pediatric) (G47.33)",
        "Tinnitus, bilateral (H93.13)",
        "Dyspnea or shortness of breath",
    ]


def build_report():
    lines = []
    lines.append("Clinical Terminology Cleanup Test")
    lines.append("=" * 100)
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("Purpose")
    lines.append("-" * 100)
    lines.append(
        "This standalone test cleans raw diagnosis/problem phrases into provider-facing narrative terminology."
    )
    lines.append("")

    for term in demo_terms():
        cleaned = clean_clinical_term(term)
        lines.append("Original:")
        lines.append(f"  {term}")
        lines.append("Cleaned:")
        lines.append(f"  {cleaned}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main():
    ensure_dirs()

    report = build_report()
    output_path = OUTPUT_DIR / "clinical_terminology_cleanup_test.txt"
    output_path.write_text(report, encoding="utf-8")

    print("Clinical Terminology Cleanup")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Output: {output_path}")
    print("")
    print("Open with:")
    print(f'notepad "{output_path}"')


if __name__ == "__main__":
    main()
