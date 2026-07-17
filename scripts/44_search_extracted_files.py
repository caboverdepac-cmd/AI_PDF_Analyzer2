from pathlib import Path

SEARCH_TERMS = [
    "prescription drug management",
    "independent historian",
    "chronic illness with exacerbation",
    "moderate",
    "straightforward"
]

ROOT = Path(__file__).resolve().parent.parent / "output" / "extracted_text" / "clean_pages"

for txt_file in sorted(ROOT.glob("*.txt")):

    try:
        text = txt_file.read_text(
            encoding="utf-8",
            errors="ignore"
        )
    except:
        continue

    lower_text = text.lower()

    for term in SEARCH_TERMS:

        if term.lower() in lower_text:

            print("\n")
            print("=" * 100)
            print(txt_file.name)
            print("FOUND:", term)
            print("=" * 100)

            position = lower_text.find(term.lower())

            start = max(0, position - 500)
            end = min(len(text), position + 1500)

            print(text[start:end])

            break