from pathlib import Path
import subprocess
import sys
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
PDF_DIR = OUTPUT_DIR / "pdf_reports"

HTML_FOLDERS = [
    OUTPUT_DIR / "html_dashboards",
    OUTPUT_DIR / "html_reports",
    OUTPUT_DIR,
]


def find_latest_html():
    candidates = []

    for folder in HTML_FOLDERS:
        if folder.exists():
            candidates.extend(folder.rglob("*.html"))

    if not candidates:
        return None

    dashboard_candidates = [
        p for p in candidates
        if "dashboard" in p.name.lower() or "audit" in p.name.lower()
    ]

    if dashboard_candidates:
        candidates = dashboard_candidates

    return max(candidates, key=lambda p: p.stat().st_mtime)


def run_command(cmd):
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False
        )
        return result.returncode, result.stdout, result.stderr
    except FileNotFoundError:
        return 999, "", f"Command not found: {cmd[0]}"


def export_with_playwright(html_path, pdf_path):
    code = f"""
from pathlib import Path
from playwright.sync_api import sync_playwright

html_path = Path(r'''{html_path}''')
pdf_path = Path(r'''{pdf_path}''')

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(html_path.as_uri(), wait_until="networkidle")
    page.pdf(
        path=str(pdf_path),
        format="Letter",
        print_background=True,
        margin={{
            "top": "0.35in",
            "right": "0.35in",
            "bottom": "0.35in",
            "left": "0.35in"
        }}
    )
    browser.close()
"""
    return run_command([sys.executable, "-c", code])


def export_with_weasyprint(html_path, pdf_path):
    code = f"""
from weasyprint import HTML
HTML(r'''{html_path}''').write_pdf(r'''{pdf_path}''')
"""
    return run_command([sys.executable, "-c", code])


def main():
    print()
    print("PDF Report Export")
    print("=" * 100)

    PDF_DIR.mkdir(parents=True, exist_ok=True)

    html_path = find_latest_html()

    if not html_path:
        print("No HTML report/dashboard found.")
        print()
        print("Expected one of these folders to contain an HTML file:")
        for folder in HTML_FOLDERS:
            print(f"- {folder}")
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    pdf_name = html_path.stem + f"_{timestamp}.pdf"
    pdf_path = PDF_DIR / pdf_name

    print(f"Selected HTML:")
    print(f"  {html_path}")
    print()
    print(f"Output PDF:")
    print(f"  {pdf_path}")
    print()

    engines = [
        ("playwright", export_with_playwright),
        ("weasyprint", export_with_weasyprint),
    ]

    errors = []

    for engine_name, engine_func in engines:
        print(f"Trying PDF engine: {engine_name}")
        code, stdout, stderr = engine_func(html_path, pdf_path)

        if code == 0 and pdf_path.exists() and pdf_path.stat().st_size > 0:
            print()
            print("PDF export complete.")
            print(f"Saved PDF: {pdf_path}")
            return

        errors.append((engine_name, stdout, stderr))
        print(f"{engine_name} failed or is not installed.")
        print()

    print("PDF export failed.")
    print()
    print("Install one local PDF engine, then run this script again.")
    print()
    print("Recommended option:")
    print("  pip install playwright")
    print("  python -m playwright install chromium")
    print()
    print("Alternative option:")
    print("  pip install weasyprint")
    print()
    print("Error details:")
    print("-" * 100)

    for engine_name, stdout, stderr in errors:
        print(f"[{engine_name}]")
        if stdout.strip():
            print(stdout.strip())
        if stderr.strip():
            print(stderr.strip())
        print("-" * 100)


if __name__ == "__main__":
    main()