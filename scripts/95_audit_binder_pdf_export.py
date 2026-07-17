from pathlib import Path
from datetime import datetime
import sys
import re
import textwrap

PROJECT_ROOT = Path(__file__).resolve().parent.parent

BINDER_DIR = PROJECT_ROOT / "output" / "audit_binders"
PDF_OUTPUT_DIR = PROJECT_ROOT / "output" / "audit_binders_pdf"


def ensure_dirs():
    PDF_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def normalize_note_name(value):
    if not value:
        return "test_note_001"

    return Path(str(value).strip()).stem


def find_latest_binder(note_name):
    candidates = list(BINDER_DIR.glob(f"{note_name}_audit_binder*.txt"))

    if not candidates:
        candidates = list(BINDER_DIR.glob("*audit_binder*.txt"))

    if not candidates:
        return None

    return max(candidates, key=lambda p: p.stat().st_mtime)


def safe_read_text(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def clean_line(line):
    line = line.replace("\t", "    ")
    line = re.sub(r"[^\x09\x0A\x0D\x20-\x7E]", "", line)
    return line.rstrip()


def export_pdf(input_path, output_path):
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib.enums import TA_LEFT
        from reportlab.platypus import (
            SimpleDocTemplate,
            Paragraph,
            Spacer,
            PageBreak,
            Preformatted,
        )
    except ImportError:
        return False, "ReportLab is not installed. Install with: pip install reportlab"

    text = safe_read_text(input_path)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.60 * inch,
        rightMargin=0.60 * inch,
        topMargin=0.60 * inch,
        bottomMargin=0.60 * inch,
        title=input_path.stem,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "BinderTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        alignment=TA_LEFT,
        spaceAfter=10,
    )

    heading_style = ParagraphStyle(
        "BinderHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        spaceBefore=10,
        spaceAfter=6,
    )

    body_style = ParagraphStyle(
        "BinderBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
    )

    mono_style = ParagraphStyle(
        "BinderMono",
        parent=styles["Code"],
        fontName="Courier",
        fontSize=7.5,
        leading=9,
    )

    story = []

    story.append(Paragraph("AI_PDF_Analyzer Audit Binder", title_style))
    story.append(
        Paragraph(
            f"Source File: {input_path}",
            body_style,
        )
    )
    story.append(
        Paragraph(
            f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            body_style,
        )
    )
    story.append(Spacer(1, 10))

    lines = text.splitlines()

    buffer = []

    def flush_buffer():
        if not buffer:
            return

        content = "\n".join(buffer).strip()
        buffer.clear()

        if not content:
            return

        wrapped = []

        for line in content.splitlines():
            line = clean_line(line)

            if len(line) > 110:
                wrapped.extend(
                    textwrap.wrap(
                        line,
                        width=110,
                        replace_whitespace=False,
                    )
                )
            else:
                wrapped.append(line)

        story.append(
            Preformatted(
                "\n".join(wrapped),
                mono_style,
            )
        )

    for line in lines:
        clean = clean_line(line)

        is_major_heading = bool(
            re.match(
                r"^\d+\.\s+[A-Z0-9 /()\-]+$",
                clean,
            )
        )

        if clean == "AI_PDF_ANALYZER AUDIT BINDER":
            flush_buffer()
            story.append(Paragraph(clean.title(), title_style))
            continue

        if is_major_heading:
            flush_buffer()
            story.append(Paragraph(clean, heading_style))
            continue

        if clean.startswith("=" * 20):
            flush_buffer()
            story.append(Spacer(1, 5))
            continue

        if clean.startswith("-" * 20):
            flush_buffer()
            story.append(Spacer(1, 3))
            continue

        buffer.append(clean)

    flush_buffer()

    def add_page_number(canvas, doc_obj):
        canvas.saveState()

        canvas.setFont("Helvetica", 8)

        canvas.drawString(
            0.60 * inch,
            0.35 * inch,
            "AI_PDF_Analyzer Audit Binder",
        )

        canvas.drawRightString(
            7.9 * inch,
            0.35 * inch,
            f"Page {doc_obj.page}",
        )

        canvas.restoreState()

    doc.build(
        story,
        onFirstPage=add_page_number,
        onLaterPages=add_page_number,
    )

    return True, "Success"


def build_pdf(note_name):
    ensure_dirs()

    binder_path = find_latest_binder(note_name)

    if not binder_path:
        raise FileNotFoundError(
            f"No audit binder found in {BINDER_DIR}. Run Script 94 first."
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_path = (
        PDF_OUTPUT_DIR
        / f"{note_name}_audit_binder_{timestamp}.pdf"
    )

    ok, message = export_pdf(
        binder_path,
        output_path,
    )

    if not ok:
        raise RuntimeError(message)

    return binder_path, output_path


def main():
    raw_note = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "test_note_001"
    )

    note_name = normalize_note_name(raw_note)

    print()
    print("Audit Binder PDF Export")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Note:         {note_name}")
    print()

    try:
        binder_path, output_path = build_pdf(note_name)

    except Exception as exc:
        print("ERROR")
        print("-" * 100)
        print(str(exc))
        print()
        sys.exit(1)

    print("PDF Export Complete")
    print("=" * 100)
    print(f"Input:  {binder_path}")
    print(f"Output: {output_path}")
    print()


if __name__ == "__main__":
    main()