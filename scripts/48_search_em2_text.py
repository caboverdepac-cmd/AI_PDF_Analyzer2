from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "output" / "extracted_text" / "clean_pages"

SEARCH_TERMS = [
    "prescription",
    "drug management",
    "historian",
    "exacerbation",
    "moderate",
    "risk",
    "morbidity",
    "mortality",
]

files = sorted(ROOT.glob("em2_page_*_clean.txt"))

print(f"Files found: {len(files)}")

for term in SEARCH_TERMS:

    print("\n")
    print("=" * 100)
    print("SEARCH:", term)
    print("=" * 100)

    found = False

    for file in files:

        try:
            text = file.read_text(
                encoding="utf-8",
                errors="ignore"
            )
        except:
            continue

        lower = text.lower()

        if term.lower() not in lower:
            continue

        found = True

        pos = lower.find(term.lower())

        start = max(0, pos - 500)
        end = min(len(text), pos + 1500)

        print("\n")
        print(file.name)
        print("-" * 100)
        print(text[start:end])

    if not found:
        print("No matches.")