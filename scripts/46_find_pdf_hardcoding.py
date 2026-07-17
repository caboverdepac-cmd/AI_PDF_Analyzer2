from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

SEARCH_TERMS = [
    "em.pdf",
    "pdfs\\em",
    "pdf_base = 'em'",
    "pdf_base='em'",
    "clean_pages",
    "extracted_text"
]

for script in sorted(SCRIPTS.glob("*.py")):

    try:
        text = script.read_text(
            encoding="utf-8",
            errors="ignore"
        )
    except:
        continue

    matches = []

    for term in SEARCH_TERMS:
        if term.lower() in text.lower():
            matches.append(term)

    if matches:
        print("\n" + "=" * 100)
        print(script.name)
        print("Matches:", ", ".join(matches))