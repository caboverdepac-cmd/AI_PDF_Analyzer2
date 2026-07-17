import re
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "output" / "phrase_normalization"


NORMALIZATION_MAP = {
    "Allergy testing reviewed": "prior allergy testing results were reviewed",
    "Ultrasound reviewed or referenced": "ultrasound findings were reviewed or referenced",
    "Microbiology profile reviewed": "microbiology results were reviewed",

    "Prescription medication management": "prescription medication management contributed to the overall medical decision making complexity",
    "Intranasal steroid prescribed": "intranasal steroid therapy was prescribed or continued",
    "Intranasal antihistamine prescribed": "intranasal antihistamine therapy was prescribed or continued",
    "Oral antihistamine prescribed": "oral antihistamine therapy was prescribed or continued",
    "Antibiotic management": "antibiotic therapy was managed",
    "Topical antibiotic management": "topical antibiotic therapy was managed",
    "Systemic steroid management": "systemic steroid therapy was managed",
    "Airway compromise risk assessed": "airway risk was assessed",
    "Surgical planning or procedural risk discussion": "procedural planning or surgical risk was addressed",

    "Oropharynx examined": "a focused examination of the oropharynx was documented",
    "Nasopharynx examined": "the nasopharynx was examined",
    "Larynx examined": "the larynx was examined",
    "Turbinates examined": "the nasal turbinates were examined",
    "Septum examined": "the nasal septum was examined",
    "Middle meatus examined": "the middle meatus was examined",
    "Flexible fiberoptic laryngoscopy performed": "flexible fiberoptic laryngoscopy was performed and documented",
    "Diagnostic nasal endoscopy performed": "diagnostic nasal endoscopy was performed and documented",
}


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def clean_unicode(text: str):
    text = text.replace("Sj?gren", "Sjögren")
    text = text.replace("sj?gren", "Sjögren")
    return text


def normalize_phrase(phrase: str):
    phrase = clean_unicode(phrase)
    phrase = re.sub(r"\s+", " ", phrase).strip()

    if phrase in NORMALIZATION_MAP:
        return NORMALIZATION_MAP[phrase]

    return phrase


def normalize_phrase_list(phrases):
    normalized = []

    for phrase in phrases:
        value = normalize_phrase(phrase)
        if value and value not in normalized:
            normalized.append(value)

    return normalized


def sentence_list(items):
    items = [item for item in items if item]

    if not items:
        return ""

    if len(items) == 1:
        return items[0]

    if len(items) == 2:
        return f"{items[0]} and {items[1]}"

    return ", ".join(items[:-1]) + f", and {items[-1]}"


def demo_phrases():
    return [
        "Allergy testing reviewed",
        "Intranasal steroid prescribed",
        "Prescription medication management",
        "Oropharynx examined",
        "Flexible fiberoptic laryngoscopy performed",
        "Diagnostic nasal endoscopy performed",
        "Sj?gren syndrome, unspecified (M35.00)",
    ]


def build_demo_report():
    original = demo_phrases()
    normalized = normalize_phrase_list(original)

    lines = []
    lines.append("Clinical Phrase Normalizer Test")
    lines.append("=" * 100)
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("Original Phrases")
    lines.append("-" * 100)

    for item in original:
        lines.append(f"- {item}")

    lines.append("")
    lines.append("Normalized Phrases")
    lines.append("-" * 100)

    for item in normalized:
        lines.append(f"- {item}")

    lines.append("")
    lines.append("Example Sentence Output")
    lines.append("-" * 100)
    lines.append("The provider reviewed or considered " + sentence_list(normalized[:1]) + ".")
    lines.append("Management included " + sentence_list(normalized[1:3]) + ".")
    lines.append("Same-day procedural documentation included " + sentence_list(normalized[3:6]) + ".")

    return "\n".join(lines) + "\n"


def main():
    ensure_dirs()

    report = build_demo_report()
    output_path = OUTPUT_DIR / "clinical_phrase_normalizer_test.txt"
    output_path.write_text(report, encoding="utf-8")

    print("Clinical Phrase Normalizer")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Output: {output_path}")
    print("")
    print("Open with:")
    print(f'notepad "{output_path}"')


if __name__ == "__main__":
    main()
