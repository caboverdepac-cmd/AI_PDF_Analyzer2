import subprocess
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

PROJECT_ROOT = Path(__file__).resolve().parent
CORE_DIR = PROJECT_ROOT / "core"
DEFAULT_NOTES_FOLDER = PROJECT_ROOT / "input" / "notes"

sys.path.insert(0, str(CORE_DIR))

from audit_api import run_unified_audit
from analytics_api import get_provider_statistics


class AuditTab(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        self.note_box = QTextEdit()
        self.note_box.setPlaceholderText("Paste clinical note here...")

        self.run_button = QPushButton("Run Audit")

        self.result_box = QTextEdit()
        self.result_box.setReadOnly(True)

        layout.addWidget(QLabel("Clinical Note"))
        layout.addWidget(self.note_box)
        layout.addWidget(self.run_button)
        layout.addWidget(QLabel("Audit Results"))
        layout.addWidget(self.result_box)

        self.setLayout(layout)

        self.run_button.clicked.connect(self.run_audit)

    def run_audit(self):
        note_text = self.note_box.toPlainText().strip()

        if not note_text:
            self.result_box.setPlainText("Please paste a clinical note first.")
            return

        self.result_box.setPlainText("Running audit...")
        QApplication.processEvents()

        result = run_unified_audit(note_text)
        summary = result.get("summary", {})

        lines = []
        lines.append("Unified Encounter Audit")
        lines.append("=" * 80)
        lines.append(f"Final Status: {result.get('status', '')}")
        lines.append("")
        lines.append("Summary")
        lines.append("-" * 80)
        lines.append(f"MDM Level:        {summary.get('mdm_level', '')}")
        lines.append(f"Recommended CPT:  {summary.get('recommended_cpt', '')}")
        lines.append(f"ICD Status:       {summary.get('icd_status', '')}")
        lines.append(f"Procedure Status: {summary.get('procedure_status', '')}")
        lines.append(f"Modifier Status:  {summary.get('modifier_status', '')}")
        lines.append("")
        lines.append("Engine Status")
        lines.append("-" * 80)

        for key, engine in result.get("engines", {}).items():
            lines.append(f"{key:<12} {engine.get('status', '')}")

        self.result_box.setPlainText("\n".join(lines))


class AnalyticsTab(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        self.refresh_button = QPushButton("Refresh Analytics")

        self.analytics_box = QTextEdit()
        self.analytics_box.setReadOnly(True)

        layout.addWidget(self.refresh_button)
        layout.addWidget(self.analytics_box)

        self.setLayout(layout)

        self.refresh_button.clicked.connect(self.load_analytics)
        self.load_analytics()

    def load_analytics(self):
        try:
            stats = get_provider_statistics()

            lines = []
            lines.append("Provider Analytics")
            lines.append("=" * 80)
            lines.append(f"Total Notes: {stats.get('total_notes', 0)}")

            review = stats.get("review_rate", {})
            lines.append(f"Review Count: {review.get('review_count', 0)}")
            lines.append(f"Review Rate:  {review.get('review_rate', 0)}%")

            sections = [
                ("Final Status Distribution", "final_status_distribution"),
                ("MDM Distribution", "mdm_distribution"),
                ("Recommended CPT Distribution", "recommended_cpt_distribution"),
                ("ICD Status Distribution", "icd_status_distribution"),
                ("Procedure Status Distribution", "procedure_status_distribution"),
                ("Modifier Status Distribution", "modifier_status_distribution"),
                ("CPT Code Distribution", "cpt_code_distribution"),
                ("ICD Code Distribution", "icd_code_distribution"),
            ]

            for title, key in sections:
                lines.append("")
                lines.append(title)
                lines.append("-" * 80)

                data = stats.get(key, {})
                if not data:
                    lines.append("No data.")
                else:
                    for item, value in data.items():
                        lines.append(f"{item}: {value}")

            self.analytics_box.setPlainText("\n".join(lines))

        except Exception as exc:
            self.analytics_box.setPlainText(f"Analytics error:\n\n{exc}")


class BatchAuditTab(QWidget):

    def __init__(self):
        super().__init__()

        layout = QVBoxLayout()

        folder_row = QHBoxLayout()

        self.folder_box = QLineEdit()
        self.folder_box.setText(str(DEFAULT_NOTES_FOLDER))

        self.browse_button = QPushButton("Browse")
        self.run_button = QPushButton("Run Batch Audit")

        folder_row.addWidget(QLabel("Notes Folder:"))
        folder_row.addWidget(self.folder_box)
        folder_row.addWidget(self.browse_button)
        folder_row.addWidget(self.run_button)

        self.output_box = QTextEdit()
        self.output_box.setReadOnly(True)

        layout.addLayout(folder_row)
        layout.addWidget(QLabel("Batch Audit Output"))
        layout.addWidget(self.output_box)

        self.setLayout(layout)

        self.browse_button.clicked.connect(self.browse_folder)
        self.run_button.clicked.connect(self.run_batch_audit)

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Notes Folder",
            self.folder_box.text(),
        )

        if folder:
            self.folder_box.setText(folder)

    def run_batch_audit(self):
        selected_folder = Path(self.folder_box.text().strip())

        if not selected_folder.exists():
            self.output_box.setPlainText(f"Folder not found:\n{selected_folder}")
            return

        if selected_folder != DEFAULT_NOTES_FOLDER:
            self.output_box.setPlainText(
                "For this version, batch audit uses:\n\n"
                f"{DEFAULT_NOTES_FOLDER}\n\n"
                "Copy notes into that folder, then run again."
            )
            return

        script_path = PROJECT_ROOT / "scripts" / "105_batch_pipeline_with_provider_summary.py"

        if not script_path.exists():
            self.output_box.setPlainText(f"Script not found:\n{script_path}")
            return

        self.output_box.setPlainText("Running corrected batch audit pipeline...")
        QApplication.processEvents()

        try:
            completed = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                errors="replace",
            )

            output = []

            output.append("Batch Audit Complete")
            output.append("=" * 80)
            output.append("")
            output.append("Pipeline")
            output.append("-" * 80)
            output.append(str(script_path))
            output.append("")
            output.append("STDOUT")
            output.append("-" * 80)
            output.append(completed.stdout or "(No stdout)")
            output.append("")
            output.append("STDERR")
            output.append("-" * 80)
            output.append(completed.stderr or "(No stderr)")
            output.append("")
            output.append(f"Return code: {completed.returncode}")

            self.output_box.setPlainText("\n".join(output))

        except Exception as exc:
            self.output_box.setPlainText(f"Batch audit error:\n\n{exc}")


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("AI PDF Analyzer")
        self.resize(1500, 950)

        tabs = QTabWidget()

        tabs.addTab(AuditTab(), "Single Note Audit")
        tabs.addTab(BatchAuditTab(), "Batch Audit")
        tabs.addTab(AnalyticsTab(), "Analytics")

        self.setCentralWidget(tabs)


def main():
    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()