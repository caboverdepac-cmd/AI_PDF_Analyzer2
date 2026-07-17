from pathlib import Path

PDF_DIR = Path(__file__).resolve().parent.parent / "pdfs"
CLEAN_DIR = Path(__file__).resolve().parent.parent / "output" / "extracted_text" / "clean_pages"

print("\nPDF FILES")
print("=" * 100)

for pdf in sorted(PDF_DIR.glob("*.pdf")):
    print(pdf)

print("\nCLEAN PAGE FILES")
print("=" * 100)

files = sorted(CLEAN_DIR.glob("*.txt"))

print(f"Total clean page files: {len(files)}")

for file in files:
    print(file.name)

print("\nPAGE NUMBER RANGE")
print("=" * 100)

page_numbers = []

for file in files:
    name = file.stem
    parts = name.split("_page_")
    if len(parts) == 2:
        page_part = parts[1].replace("_clean", "")
        try:
            page_numbers.append(int(page_part))
        except:
            pass

if page_numbers:
    print(f"First page: {min(page_numbers)}")
    print(f"Last page:  {max(page_numbers)}")
else:
    print("No page numbers found.")