import re
import sys
from pathlib import Path
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    PageBreak,
    Table,
    TableStyle,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews"
OUTPUT_DIR = PROJECT_ROOT / "output" / "executive_provider_reviews_pdf"


def ensure_dirs():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def find_latest_sentence_engine_report():
    candidates = list(INPUT_DIR.glob("executive_provider_review_sentence_engine_*.txt"))
    if not candidates:
        raise FileNotFoundError("No sentence-engine executive provider review found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def extract_header_value(text: str, label: str):
    pattern = rf"^{re.escape(label)}:\s*(.+)$"
    match = re.search(pattern, text, flags=re.MULTILINE)
    return match.group(1).strip() if match else ""


def extract_section(block: str, heading: str):
    pattern = rf"{re.escape(heading)}\n(?P<body>.*?)(?=\n[A-Z][A-Z /-]+\n|\nEVIDENCE SOURCES\n|\Z)"
    match = re.search(pattern, block, flags=re.DOTALL)
    return match.group("body").strip() if match else ""


def parse_items(report_text: str):
    parts = re.split(r"\nReview Item\s+\d+\n", report_text)
    items = []

    for part in parts[1:]:
        patient_match = re.search(r"^Patient:\s*(.+)$", part, flags=re.MULTILINE)
        if not patient_match:
            continue

        items.append({
            "patient": patient_match.group(1).strip(),
            "dob": extract_header_value(part, "DOB"),
            "dos": extract_header_value(part, "DOS"),
            "encounter_id": extract_header_value(part, "Encounter ID"),
            "note_id": extract_header_value(part, "Note ID"),
            "audit_finding": extract_section(part, "AUDIT FINDING"),
            "current_coding": extract_section(part, "CURRENT CODING"),
            "recommended_coding": extract_section(part, "RECOMMENDED CODING"),
            "clinical_summary": extract_section(part, "CLINICAL SUMMARY"),
            "supporting_evidence": extract_section(part, "SUPPORTING EVIDENCE"),
            "coding_interpretation": extract_section(part, "CODING INTERPRETATION"),
            "defensibility": extract_section(part, "DEFENSIBILITY DISCUSSION"),
            "provider_recommendation": extract_section(part, "PROVIDER RECOMMENDATION"),
            "evidence_sources": extract_section(part, "EVIDENCE SOURCES"),
        })

    return items


def xml_escape(text: str):
    if text is None:
        return ""
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def section_lines(text: str):
    return [line.strip() for line in text.splitlines() if line.strip()]


def clean_bullet(line: str):
    line = line.strip()
    line = line.lstrip("•").strip()
    line = line.lstrip("-").strip()
    return line


def get_em_code(coding_text: str):
    match = re.search(r"E/M:\s*(\d{5})", coding_text or "")
    return match.group(1) if match else ""


def classify_finding(finding: str):
    lower = finding.lower()

    if "overcoding" in lower or "compliance" in lower:
        return "Overcoding / Compliance Review", colors.HexColor("#dc2626"), colors.HexColor("#fee2e2")

    if "undercoding" in lower:
        return "Potential Undercoding", colors.HexColor("#ea580c"), colors.HexColor("#ffedd5")

    if "modifier" in lower:
        return "Modifier Review", colors.HexColor("#ca8a04"), colors.HexColor("#fef3c7")

    return "No E/M Change", colors.HexColor("#16a34a"), colors.HexColor("#dcfce7")


def action_phrase(item):
    label, _, _ = classify_finding(item["audit_finding"])
    current_em = get_em_code(item["current_coding"])
    recommended_em = get_em_code(item["recommended_coding"])

    if "Undercoding" in label:
        return f"Review increase {current_em} -> {recommended_em}"
    if "Overcoding" in label:
        return f"Compliance review {current_em} -> {recommended_em}"
    if "Modifier" in label:
        return "Review modifier -25 support"
    return "No E/M change recommended"


def make_styles():
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="TitleMain",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=26,
        spaceAfter=14,
        alignment=TA_LEFT,
    ))

    styles.add(ParagraphStyle(
        name="Subtitle",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#4b5563"),
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        name="PatientHeader",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        spaceAfter=8,
        textColor=colors.HexColor("#111827"),
    ))

    styles.add(ParagraphStyle(
        name="SectionHeader",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        spaceBefore=6,
        spaceAfter=4,
        textColor=colors.HexColor("#111827"),
    ))

    styles.add(ParagraphStyle(
        name="Body",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=12.5,
        spaceAfter=4,
    ))

    styles.add(ParagraphStyle(
        name="SmallBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=10.5,
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="CustomBullet",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=12.5,
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=2,
    ))

    styles.add(ParagraphStyle(
        name="Mono",
        parent=styles["BodyText"],
        fontName="Courier",
        fontSize=7.7,
        leading=9.5,
        textColor=colors.HexColor("#374151"),
        spaceAfter=1,
    ))

    styles.add(ParagraphStyle(
        name="Footer",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#6b7280"),
    ))

    return styles


def build_summary_counts(items):
    counts = {
        "Potential Undercoding": 0,
        "Overcoding / Compliance Review": 0,
        "Modifier Review": 0,
        "No E/M Change": 0,
    }

    for item in items:
        label, _, _ = classify_finding(item["audit_finding"])
        counts[label] = counts.get(label, 0) + 1

    return counts


def add_summary_table(story, styles, items):
    counts = build_summary_counts(items)

    data = [
        ["Metric", "Count"],
        ["Review Items", str(len(items))],
        ["Potential Undercoding", str(counts["Potential Undercoding"])],
        ["Overcoding / Compliance", str(counts["Overcoding / Compliance Review"])],
        ["Modifier Review", str(counts["Modifier Review"])],
        ["No E/M Change", str(counts["No E/M Change"])],
    ]

    table = Table(data, colWidths=[3.2 * inch, 1.2 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f9fafb")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(table)
    story.append(Spacer(1, 0.25 * inch))


def add_action_summary_table(story, styles, items):
    story.append(Paragraph("Provider Action Summary", styles["SectionHeader"]))
    story.append(Spacer(1, 0.06 * inch))

    data = [[
        Paragraph("Patient", styles["SmallBody"]),
        Paragraph("Finding", styles["SmallBody"]),
        Paragraph("E/M", styles["SmallBody"]),
        Paragraph("Action", styles["SmallBody"]),
    ]]

    row_backgrounds = []

    for item in items:
        label, fg, bg = classify_finding(item["audit_finding"])
        current_em = get_em_code(item["current_coding"])
        recommended_em = get_em_code(item["recommended_coding"])
        em_change = f"{current_em} -> {recommended_em}" if current_em or recommended_em else ""

        data.append([
            Paragraph(xml_escape(item["patient"]), styles["SmallBody"]),
            Paragraph(xml_escape(label), styles["SmallBody"]),
            Paragraph(xml_escape(em_change), styles["SmallBody"]),
            Paragraph(xml_escape(action_phrase(item)), styles["SmallBody"]),
        ])
        row_backgrounds.append(bg)

    table = Table(data, colWidths=[1.55 * inch, 1.8 * inch, 1.0 * inch, 2.25 * inch], repeatRows=1)

    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]

    for idx, bg in enumerate(row_backgrounds, start=1):
        style_cmds.append(("BACKGROUND", (0, idx), (-1, idx), bg))

    table.setStyle(TableStyle(style_cmds))
    story.append(table)
    story.append(Spacer(1, 0.25 * inch))


def add_section(story, styles, title, body):
    story.append(Paragraph(xml_escape(title), styles["SectionHeader"]))
    story.append(Spacer(1, 0.04 * inch))

    lines = section_lines(body)
    if not lines:
        story.append(Paragraph("Not available.", styles["Body"]))
    else:
        for line in lines:
            story.append(Paragraph(xml_escape(line), styles["Body"]))

    story.append(Spacer(1, 0.12 * inch))


def add_bullet_section(story, styles, title, body):
    story.append(Paragraph(xml_escape(title), styles["SectionHeader"]))
    story.append(Spacer(1, 0.04 * inch))

    lines = [clean_bullet(line) for line in section_lines(body)]
    lines = [line for line in lines if line]

    if not lines:
        story.append(Paragraph("No discrete supporting evidence extracted.", styles["Body"]))
    else:
        for line in lines:
            story.append(Paragraph(f"- {xml_escape(line)}", styles["CustomBullet"]))

    story.append(Spacer(1, 0.12 * inch))


def add_code_section(story, styles, title, body):
    story.append(Paragraph(xml_escape(title), styles["SectionHeader"]))
    story.append(Spacer(1, 0.04 * inch))

    lines = section_lines(body)
    if not lines:
        story.append(Paragraph("Not available.", styles["Mono"]))
    else:
        for line in lines:
            story.append(Paragraph(xml_escape(line), styles["Mono"]))

    story.append(Spacer(1, 0.12 * inch))


def add_cover_page(story, styles, report_path: Path, report_text: str, items):
    run_id = extract_header_value(report_text, "Run ID")
    batch_id = extract_header_value(report_text, "Batch ID")
    source_file = extract_header_value(report_text, "Source File")
    created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    story.append(Paragraph("Executive Provider Coding Review", styles["TitleMain"]))
    story.append(Paragraph(f"Created: {xml_escape(created)}", styles["Subtitle"]))
    story.append(Paragraph(f"Run ID: {xml_escape(run_id)}", styles["Subtitle"]))
    story.append(Paragraph(f"Batch ID: {xml_escape(batch_id)}", styles["Subtitle"]))
    story.append(Paragraph(f"Source File: {xml_escape(source_file)}", styles["Subtitle"]))
    story.append(Paragraph(f"Source Review: {xml_escape(str(report_path))}", styles["Subtitle"]))
    story.append(Spacer(1, 0.25 * inch))

    story.append(Paragraph("Batch Summary", styles["SectionHeader"]))
    add_summary_table(story, styles, items)

    story.append(Paragraph("Purpose", styles["SectionHeader"]))
    story.append(Paragraph(
        "This PDF presents provider-facing coding findings generated from the executive provider review sentence engine. "
        "It is intended for provider review, coding quality improvement, and internal audit discussion. "
        "Final coding decisions require human review and payer-specific validation.",
        styles["Body"],
    ))

    story.append(Spacer(1, 0.25 * inch))
    story.append(Paragraph("Review Structure", styles["SectionHeader"]))

    for line in [
        "Audit Finding",
        "Clinical Summary",
        "Supporting Evidence",
        "Current and Recommended Coding",
        "Provider Recommendation",
        "Coding Interpretation",
        "Defensibility Discussion",
        "Technical Evidence Sources",
    ]:
        story.append(Paragraph(f"- {xml_escape(line)}", styles["CustomBullet"]))

    story.append(PageBreak())


def coding_table(item, styles):
    data = [
        [
            Paragraph("Current Coding", styles["SectionHeader"]),
            Paragraph("Recommended Coding", styles["SectionHeader"]),
        ],
        [
            Paragraph(xml_escape(item["current_coding"]).replace("\n", "<br/>"), styles["Mono"]),
            Paragraph(xml_escape(item["recommended_coding"]).replace("\n", "<br/>"), styles["Mono"]),
        ],
    ]

    table = Table(data, colWidths=[3.25 * inch, 3.25 * inch])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3f4f6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    return table


def add_patient_review(story, styles, item, index):
    label, fg, bg = classify_finding(item["audit_finding"])

    story.append(Paragraph(
        f"Review Item {index}: {xml_escape(item['patient'])}",
        styles["PatientHeader"],
    ))

    meta = (
        f"DOB: {item['dob']} | DOS: {item['dos']} | "
        f"Encounter ID: {item['encounter_id']} | Note ID: {item['note_id']}"
    )
    story.append(Paragraph(xml_escape(meta), styles["Subtitle"]))
    story.append(Spacer(1, 0.06 * inch))

    finding_table = Table(
        [[Paragraph("Audit Finding", styles["SectionHeader"]),
          Paragraph(xml_escape(label), styles["Body"])]],
        colWidths=[1.5 * inch, 5.0 * inch],
    )
    finding_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#f3f4f6")),
        ("BACKGROUND", (1, 0), (1, 0), bg),
        ("TEXTCOLOR", (1, 0), (1, 0), fg),
        ("FONTNAME", (1, 0), (1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(finding_table)
    story.append(Spacer(1, 0.15 * inch))

    add_section(story, styles, "Clinical Summary", item["clinical_summary"])
    add_bullet_section(story, styles, "Supporting Evidence", item["supporting_evidence"])

    story.append(coding_table(item, styles))
    story.append(Spacer(1, 0.15 * inch))

    add_section(story, styles, "Provider Recommendation", item["provider_recommendation"])
    add_section(story, styles, "Coding Interpretation", item["coding_interpretation"])
    add_section(story, styles, "Defensibility Discussion", item["defensibility"])
    add_code_section(story, styles, "Technical Evidence Sources", item["evidence_sources"])

    story.append(PageBreak())


def add_page_number(canvas, doc):
    page_num = canvas.getPageNumber()
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#6b7280"))
    canvas.drawRightString(
        letter[0] - 0.5 * inch,
        0.35 * inch,
        f"AI_PDF_Analyzer Executive Provider Review | Page {page_num}",
    )
    canvas.restoreState()


def build_pdf(report_path: Path, output_path: Path):
    report_text = read_text(report_path)
    items = parse_items(report_text)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        rightMargin=0.5 * inch,
        leftMargin=0.5 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title="Executive Provider Coding Review",
        author="AI_PDF_Analyzer",
    )

    styles = make_styles()
    story = []

    add_cover_page(story, styles, report_path, report_text, items)
    add_action_summary_table(story, styles, items)
    story.append(PageBreak())

    for index, item in enumerate(items, start=1):
        add_patient_review(story, styles, item, index)

    story.append(Paragraph("End of Executive Provider Coding Review", styles["SectionHeader"]))
    story.append(Paragraph(
        "This document is intended for provider review and coding quality improvement. "
        "Final coding decisions require human review and payer-specific validation.",
        styles["Footer"],
    ))

    doc.build(story, onFirstPage=add_page_number, onLaterPages=add_page_number)


def main():
    ensure_dirs()

    if len(sys.argv) >= 2:
        report_path = Path(sys.argv[1])
    else:
        report_path = find_latest_sentence_engine_report()

    if not report_path.exists():
        print(f"ERROR: Input report not found: {report_path}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"executive_provider_review_polished_{timestamp}.pdf"

    build_pdf(report_path, output_path)

    print("Executive Provider PDF Export - Polished")
    print("=" * 100)
    print("Status: PASSED")
    print(f"Input:  {report_path}")
    print(f"Output: {output_path}")
    print("")
    print("Open PDF with:")
    print(f'explorer "{OUTPUT_DIR}"')


if __name__ == "__main__":
    main()
