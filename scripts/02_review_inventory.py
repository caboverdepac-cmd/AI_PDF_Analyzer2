from pathlib import Path
import pandas as pd
import glob

files = glob.glob(str(Path(__file__).resolve().parent.parent / "output" / "reports" / "*_page_inventory_*.csv"))
latest = max(files, key=lambda x: x)

df = pd.read_csv(latest)

print("Using:", latest)
print()
print("Classification counts:")
print(df["classification"].value_counts())
print()
print("Top pages with CPT codes:")
print(
    df.sort_values("cpt_count", ascending=False)[
        ["page_number", "classification", "cpt_count", "table_count", "table_rows", "text_preview"]
    ].head(20).to_string(index=False)
)
print()
print("OCR-needed pages:")
print(
    df[df["classification"] == "ocr_needed"][
        ["page_number", "text_length", "text_preview"]
    ].head(30).to_string(index=False)
)