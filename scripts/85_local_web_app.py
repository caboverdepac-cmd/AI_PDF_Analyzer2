from pathlib import Path
from datetime import datetime
import subprocess
import sys
import html
import re

try:
    from flask import Flask, request, redirect, url_for, send_file
except ImportError:
    print("Flask is not installed.")
    print()
    print("Install it with:")
    print("  pip install flask")
    sys.exit(1)


ROOT = Path(__file__).resolve().parent.parent

INPUT_NOTES = ROOT / "input" / "notes"
OUTPUT = ROOT / "output"

HTML_REPORTS = OUTPUT / "html_audit_reports"
PDF_REPORTS = OUTPUT / "pdf_reports"
RUN_LOGS = OUTPUT / "web_app_runs"

ENCOUNTER_JUSTIFICATIONS = OUTPUT / "encounter_justifications"
EVIDENCE_QUALITY = OUTPUT / "evidence_quality"
MODIFIER_25 = OUTPUT / "modifier_25"

SCRIPTS = ROOT / "scripts"

PIPELINE_STEPS = [
    SCRIPTS / "79_encounter_justification_builder.py",
    SCRIPTS / "80_html_audit_report.py",
    SCRIPTS / "81_html_audit_dashboard_v2.py",
    SCRIPTS / "82_evidence_quality_scorer.py",
    SCRIPTS / "83_modifier_25_engine.py",
    SCRIPTS / "84_pdf_report_export.py",
]


app = Flask(__name__)


def ensure_dirs():
    INPUT_NOTES.mkdir(parents=True, exist_ok=True)
    HTML_REPORTS.mkdir(parents=True, exist_ok=True)
    PDF_REPORTS.mkdir(parents=True, exist_ok=True)
    RUN_LOGS.mkdir(parents=True, exist_ok=True)


def safe_filename(name):
    keep = []
    for ch in name:
        if ch.isalnum() or ch in ("-", "_", "."):
            keep.append(ch)
        else:
            keep.append("_")
    cleaned = "".join(keep).strip("_")
    return cleaned or "uploaded_note.txt"


def latest_file(folder, pattern):
    if not folder.exists():
        return None

    files = list(folder.glob(pattern))
    if not files:
        return None

    return max(files, key=lambda p: p.stat().st_mtime)


def read_text_file(path):
    if not path or not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def extract_first(pattern, text, default="Not found"):
    match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    if match:
        return match.group(1).strip()
    return default


def parse_audit_summary():
    justification = latest_file(ENCOUNTER_JUSTIFICATIONS, "*.txt")
    quality = latest_file(EVIDENCE_QUALITY, "*.txt")
    modifier = latest_file(MODIFIER_25, "*.txt")

    justification_text = read_text_file(justification)
    quality_text = read_text_file(quality)
    modifier_text = read_text_file(modifier)

    recommended_em = extract_first(
        r"Recommended E/M CPT:\s*([0-9]{5})",
        justification_text,
        "Not found",
    )

    mdm_overall = extract_first(
        r"Overall\s+([A-Z]+)",
        justification_text,
        "Not found",
    )

    if mdm_overall == "Not found":
        mdm_overall = extract_first(
            r"Overall MDM.*?:\s*([A-Za-z]+)",
            justification_text,
            "Not found",
        )

    documented_cpts = extract_first(
        r"Documented CPT Codes:\s*(.+)",
        justification_text,
        "Not found",
    )

    documented_icds = extract_first(
        r"Documented ICD Codes:\s*(.+)",
        justification_text,
        "Not found",
    )

    modifier_recommendation = extract_first(
        r"Recommendation:\s*(.+)",
        modifier_text,
        "Review",
    )

    modifier_confidence = extract_first(
        r"Confidence Score:\s*(.+)",
        modifier_text,
        "Not found",
    )

    evidence_scores = []
    for match in re.finditer(
        r"\b([0-9]{5})\b.*?([0-9]{1,3})%\s+(Strong|Moderate|Weak|Poor)",
        quality_text,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        cpt = match.group(1)
        score = match.group(2)
        tier = match.group(3)
        evidence_scores.append((cpt, score, tier))

    return {
        "recommended_em": recommended_em,
        "mdm_overall": mdm_overall,
        "documented_cpts": documented_cpts,
        "documented_icds": documented_icds,
        "modifier_recommendation": modifier_recommendation,
        "modifier_confidence": modifier_confidence,
        "evidence_scores": evidence_scores,
        "justification_file": justification,
        "quality_file": quality,
        "modifier_file": modifier,
    }


def run_pipeline(note_path):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = RUN_LOGS / f"web_app_run_{timestamp}.txt"

    lines = []
    lines.append("AI_PDF_Analyzer Web App Run")
    lines.append("=" * 100)
    lines.append(f"Started: {datetime.now()}")
    lines.append(f"Note: {note_path}")
    lines.append("")

    for script in PIPELINE_STEPS:
        lines.append("-" * 100)
        lines.append(f"Running: {script.name}")
        lines.append("-" * 100)

        if not script.exists():
            lines.append(f"SKIPPED - missing script: {script}")
            lines.append("")
            continue

        if script.name in [
            "79_encounter_justification_builder.py",
            "80_html_audit_report.py",
            "81_html_audit_dashboard_v2.py",
            "82_evidence_quality_scorer.py",
            "83_modifier_25_engine.py",
        ]:
            cmd = [sys.executable, str(script), str(note_path)]
        else:
            cmd = [sys.executable, str(script)]

        result = subprocess.run(
            cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )

        lines.append(result.stdout or "")

        if result.stderr:
            lines.append("")
            lines.append("STDERR:")
            lines.append(result.stderr)

        lines.append(f"Exit code: {result.returncode}")
        lines.append("")

    lines.append("=" * 100)
    lines.append(f"Finished: {datetime.now()}")

    log_path.write_text("\n".join(lines), encoding="utf-8", errors="replace")

    return log_path


def badge_class(value):
    v = str(value).lower()

    if "strong" in v or "supported" in v or "moderate" in v or "pass" in v:
        return "good"

    if "review" in v or "warning" in v or "limited" in v:
        return "warn"

    if "poor" in v or "failed" in v or "error" in v:
        return "bad"

    return "neutral"


def page(title, body):
    return f"""
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <title>{html.escape(title)}</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            background: #f5f7fb;
            color: #1f2937;
            margin: 0;
            padding: 0;
        }}

        .container {{
            max-width: 1180px;
            margin: 36px auto;
            background: white;
            border-radius: 20px;
            padding: 32px;
            box-shadow: 0 8px 30px rgba(0,0,0,0.08);
        }}

        h1 {{
            margin-top: 0;
            font-size: 30px;
        }}

        h2 {{
            margin-bottom: 8px;
        }}

        .subtle {{
            color: #6b7280;
            font-size: 14px;
        }}

        .card {{
            border: 1px solid #e5e7eb;
            border-radius: 16px;
            padding: 20px;
            margin: 18px 0;
            background: #ffffff;
        }}

        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
            gap: 16px;
            margin-top: 18px;
        }}

        .metric {{
            border: 1px solid #e5e7eb;
            border-radius: 16px;
            padding: 20px;
            background: #f9fafb;
        }}

        .metric-label {{
            color: #6b7280;
            font-size: 13px;
            margin-bottom: 8px;
        }}

        .metric-value {{
            font-size: 28px;
            font-weight: bold;
        }}

        .button {{
            display: inline-block;
            padding: 10px 16px;
            border-radius: 10px;
            background: #2563eb;
            color: white;
            text-decoration: none;
            border: none;
            cursor: pointer;
            font-size: 14px;
            margin-right: 8px;
            margin-top: 8px;
        }}

        .button.secondary {{
            background: #374151;
        }}

        .button.green {{
            background: #047857;
        }}

        .button.orange {{
            background: #b45309;
        }}

        input[type=file] {{
            padding: 12px;
            border: 1px solid #d1d5db;
            border-radius: 10px;
            width: 100%;
            box-sizing: border-box;
        }}

        pre {{
            background: #111827;
            color: #e5e7eb;
            padding: 18px;
            border-radius: 14px;
            overflow-x: auto;
            white-space: pre-wrap;
        }}

        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 12px;
        }}

        th, td {{
            border-bottom: 1px solid #e5e7eb;
            padding: 10px;
            text-align: left;
        }}

        th {{
            background: #f9fafb;
        }}

        .badge {{
            display: inline-block;
            padding: 5px 10px;
            border-radius: 999px;
            font-size: 13px;
            font-weight: bold;
        }}

        .good {{
            background: #dcfce7;
            color: #166534;
        }}

        .warn {{
            background: #fef3c7;
            color: #92400e;
        }}

        .bad {{
            background: #fee2e2;
            color: #991b1b;
        }}

        .neutral {{
            background: #e5e7eb;
            color: #374151;
        }}

        .footer {{
            margin-top: 26px;
            color: #6b7280;
            font-size: 12px;
        }}
    </style>
</head>
<body>
    <div class="container">
        {body}
    </div>
</body>
</html>
"""


def summary_cards():
    summary = parse_audit_summary()

    evidence_rows = ""

    if summary["evidence_scores"]:
        for cpt, score, tier in summary["evidence_scores"]:
            evidence_rows += f"""
            <tr>
                <td>{html.escape(cpt)}</td>
                <td>{html.escape(score)}%</td>
                <td><span class="badge {badge_class(tier)}">{html.escape(tier)}</span></td>
            </tr>
            """
    else:
        evidence_rows = """
        <tr>
            <td colspan="3">No evidence quality scores found yet.</td>
        </tr>
        """

    return f"""
    <div class="grid">
        <div class="metric">
            <div class="metric-label">Recommended E/M</div>
            <div class="metric-value">{html.escape(summary["recommended_em"])}</div>
        </div>

        <div class="metric">
            <div class="metric-label">MDM Overall</div>
            <div class="metric-value">{html.escape(summary["mdm_overall"])}</div>
        </div>

        <div class="metric">
            <div class="metric-label">Modifier 25</div>
            <div class="metric-value">
                <span class="badge {badge_class(summary["modifier_recommendation"])}">
                    {html.escape(summary["modifier_recommendation"])}
                </span>
            </div>
            <p class="subtle">Confidence: {html.escape(summary["modifier_confidence"])}</p>
        </div>
    </div>

    <div class="card">
        <h2>Recommended / Documented Codes</h2>
        <p><strong>CPT:</strong> {html.escape(summary["documented_cpts"])}</p>
        <p><strong>ICD:</strong> {html.escape(summary["documented_icds"])}</p>
    </div>

    <div class="card">
        <h2>Evidence Quality Scores</h2>
        <table>
            <tr>
                <th>CPT</th>
                <th>Score</th>
                <th>Tier</th>
            </tr>
            {evidence_rows}
        </table>
    </div>
    """


@app.route("/")
def index():
    latest_html = latest_file(HTML_REPORTS, "*.html")
    latest_pdf = latest_file(PDF_REPORTS, "*.pdf")
    latest_log = latest_file(RUN_LOGS, "*.txt")

    body = """
    <h1>AI_PDF_Analyzer Local Web App</h1>
    <p class="subtle">Local-only ENT coding audit interface.</p>

    <div class="card">
        <h2>Upload Encounter Note</h2>
        <form action="/upload" method="post" enctype="multipart/form-data">
            <p><input type="file" name="note" accept=".txt,.md"></p>
            <p><button class="button" type="submit">Upload and Run Audit</button></p>
        </form>
    </div>

    <h2>Latest Audit Summary</h2>
    """

    body += summary_cards()

    body += """
    <div class="card">
        <h2>Reports</h2>
    """

    if latest_html:
        body += f"""
        <p>
            <a class="button green" href="/view/html">Open Dashboard</a>
            <span class="subtle">{html.escape(latest_html.name)}</span>
        </p>
        """

    if latest_pdf:
        body += f"""
        <p>
            <a class="button green" href="/download/pdf">Download PDF</a>
            <span class="subtle">{html.escape(latest_pdf.name)}</span>
        </p>
        """

    if latest_log:
        body += f"""
        <p>
            <a class="button secondary" href="/log">View Run Log</a>
            <span class="subtle">{html.escape(latest_log.name)}</span>
        </p>
        """

    body += """
    </div>

    <div class="footer">
        Generated locally from AI_PDF_Analyzer. No cloud processing is used by this app.
    </div>
    """

    return page("AI_PDF_Analyzer", body)


@app.route("/upload", methods=["POST"])
def upload():
    ensure_dirs()

    uploaded = request.files.get("note")

    if not uploaded or uploaded.filename == "":
        return page(
            "No File Uploaded",
            """
            <h1>No file uploaded</h1>
            <p>Please upload a .txt encounter note.</p>
            <p><a class="button" href="/">Back</a></p>
            """
        )

    filename = safe_filename(uploaded.filename)

    if not filename.lower().endswith((".txt", ".md")):
        return page(
            "Unsupported File",
            """
            <h1>Unsupported file type</h1>
            <p>Please upload a .txt or .md file.</p>
            <p><a class="button" href="/">Back</a></p>
            """
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    saved_name = f"{Path(filename).stem}_{timestamp}{Path(filename).suffix}"
    note_path = INPUT_NOTES / saved_name

    uploaded.save(str(note_path))

    log_path = run_pipeline(note_path)

    return redirect(url_for("results", log_name=log_path.name))


@app.route("/results")
def results():
    log_name = request.args.get("log_name", "")

    body = """
    <h1>Audit Complete</h1>
    <p class="subtle">The local audit pipeline finished.</p>
    """

    body += summary_cards()

    body += f"""
    <div class="card">
        <h2>Reports</h2>
        <p>
            <a class="button green" href="/view/html">Open Dashboard</a>
            <a class="button green" href="/download/pdf">Download PDF</a>
            <a class="button secondary" href="/log">View Log</a>
            <a class="button" href="/">Run Another Audit</a>
        </p>
        <p class="subtle">Run log: {html.escape(log_name)}</p>
    </div>
    """

    return page("Audit Complete", body)


@app.route("/view/html")
def view_html():
    latest_html = latest_file(HTML_REPORTS, "*.html")

    if not latest_html:
        return page(
            "No HTML Dashboard",
            """
            <h1>No HTML dashboard found</h1>
            <p>Run an audit first.</p>
            <p><a class="button" href="/">Back</a></p>
            """
        )

    return send_file(str(latest_html))


@app.route("/download/pdf")
def download_pdf():
    latest_pdf = latest_file(PDF_REPORTS, "*.pdf")

    if not latest_pdf:
        return page(
            "No PDF Report",
            """
            <h1>No PDF report found</h1>
            <p>Run PDF export first.</p>
            <p><a class="button" href="/">Back</a></p>
            """
        )

    return send_file(str(latest_pdf), as_attachment=True)


@app.route("/log")
def log():
    latest_log = latest_file(RUN_LOGS, "*.txt")

    if not latest_log:
        return page(
            "No Run Log",
            """
            <h1>No run log found</h1>
            <p>Run an audit first.</p>
            <p><a class="button" href="/">Back</a></p>
            """
        )

    text = latest_log.read_text(encoding="utf-8", errors="replace")

    body = f"""
    <h1>Latest Run Log</h1>
    <p><a class="button" href="/">Back</a></p>
    <pre>{html.escape(text)}</pre>
    """

    return page("Run Log", body)


def main():
    ensure_dirs()

    print()
    print("AI_PDF_Analyzer Local Web App v2")
    print("=" * 100)
    print("Open this address in your browser:")
    print()
    print("  http://127.0.0.1:5000")
    print()
    print("Press CTRL+C to stop the server.")
    print()

    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()