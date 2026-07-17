from pathlib import Path
from datetime import datetime
import sys
import re
import textwrap

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFENSE_PACKET_DIR = PROJECT_ROOT / "output" / "defense_packets"
PDF_OUTPUT_DIR = PROJECT_ROOT / "output" / "defense_packets_pdf"


def ensure_dirs():
    PDF_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def normalize_note_name(value):
    if not value:
        return "test_note_001"
    return Path(str(value).strip()).stem


def find_latest_defense_packet(note_name):
    candidates = list(DEFENSE_PACKET_DIR.glob(f"{note_name}_defense_packet*.txt"))

    if not candidates:
        candidates = list(DEFENSE_PACKET_DIR.glob("*defense_packet*.txt"))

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


def export_with_reportlab(input_path, output_path):
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
        from reportlab.platypus import Preformatted
        from reportlab.lib.enums import TA_LEFT
    except ImportError:
        return False, "ReportLab is not installed. Install with: pip install reportlab"

    raw_text = safe_read_text(input_path)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=input_path.stem,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "DefenseTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        alignment=TA_LEFT,
        spaceAfter=12,
    )

    section_style = ParagraphStyle(
        "DefenseSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        spaceBefore=12,
        spaceAfter=6,
    )

    body_style = ParagraphStyle(
        "DefenseBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        spaceAfter=4,
    )

    mono_style = ParagraphStyle(
        "DefenseMono",
        parent=styles["Code"],
        fontName="Courier",
        fontSize=7.5,
        leading=9,
        leftIndent=0,
        rightIndent=0,
        spaceAfter=4,
    )

    story = []

    story.append(Paragraph("Defense Packet", title_style))
    story.append(Paragraph(f"Source file: {input_path}", body_style))
    story.append(Paragraph(f"Generated PDF: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", body_style))
    story.append(Spacer(1, 8))

    lines = raw_text.splitlines()

    buffer = []

    def flush_buffer():
        if not buffer:
            return

        text = "\n".join(buffer).strip("\n")
        buffer.clear()

        if not text.strip():
            story.append(Spacer(1, 4))
            return

        wrapped_lines = []
        for item in text.splitlines():
            item = clean_line(item)
            if len(item) > 105:
                wrapped_lines.extend(textwrap.wrap(item, width=105, replace_whitespace=False))
            else:
                wrapped_lines.append(item)

        story.append(Preformatted("\n".join(wrapped_lines), mono_style))

    for line in lines:
        clean = clean_line(line)

        is_section = bool(re.match(r"^\d+\.\s+[A-Z0-9 /()-]+$", clean))
        is_title = clean.strip() in {"DEFENSE PACKET", "END OF DEFENSE PACKET"}

        if is_title:
            flush_buffer()
            story.append(Spacer(1, 8))
            story.append(Paragraph(clean.title(), title_style))
            continue

        if is_section:
            flush_buffer()
            story.append(Paragraph(clean, section_style))
            continue

        if clean.startswith("=" * 20):
            flush_buffer()
            story.append(Spacer(1, 6))
            continue

        if clean.startswith("-" * 20):
            flush_buffer()
            story.append(Spacer(1, 4))
            continue

        buffer.append(clean)

    flush_buffer()

    def add_page_number(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(7.85 * inch, 0.4 * inch, f"Page {doc_obj.page}")
        canvas.drawString(0.65 * inch, 0.4 * inch, "AI_PDF_Analyzer Defense Packet")
        canvas.restoreState()

    doc.build(story, onFirstPage=add_page_number, onLaterPages=add_page_number)

    return True, "PDF created successfully."


def build_pdf(note_name):
    ensure_dirs()

    input_path = find_latest_defense_packet(note_name)

    if not input_path:
        raise FileNotFoundError(
            f"No defense packet found in {DEFENSE_PACKET_DIR}. Run script 92 first."
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = PDF_OUTPUT_DIR / f"{note_name}_defense_packet_{timestamp}.pdf"

    ok, message = export_with_reportlab(input_path, output_path)

    if not ok:
        raise RuntimeError(message)

    return input_path, output_path


def main():
    raw_note = sys.argv[1] if len(sys.argv) > 1 else "test_note_001"
    note_name = normalize_note_name(raw_note)

    print()
    print("Defense Packet PDF Export")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Note:         {note_name}")
    print()

    try:
        input_path, output_path = build_pdf(note_name)
    except Exception as exc:
        print("ERROR")
        print("-" * 100)
        print(str(exc))
        print()
        sys.exit(1)

    print("PDF Export Complete")
    print("=" * 100)
    print(f"Input:  {input_path}")
    print(f"Output: {output_path}")
    print()


if __name__ == "__main__":
    main()