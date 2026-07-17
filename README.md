# AI PDF Analyzer

AI PDF Analyzer is a local-first clinical documentation and medical coding audit platform built in Python.

The project processes clinical notes and PDF-derived content, evaluates documentation against coding rules, produces structured audit findings, and generates provider-facing reports and review materials.

## Current Status

The project has reached a controlled alpha stage.

Core workflows include:

* Clinical note parsing
* ICD-10 identification and recommendation support
* CPT and E/M evaluation
* Medical decision-making analysis
* Modifier validation
* Documentation opportunity detection
* Provider accuracy analytics
* Human-review workflows
* Benchmark and regression testing
* PDF, HTML, JSON, CSV, and spreadsheet reporting
* Streamlit-based provider interface

The repository has been sanitized for public development. Patient documents, generated reports, databases, proprietary reference material, and local working files are intentionally excluded.

## Primary Interface

The main provider-facing interface is the Streamlit application:

```powershell
streamlit run app.py
```

Windows users may also launch the application with:

```powershell
.\run_alpha_app.bat
```

The launcher automatically uses the repository directory and activates either `.venv` or `venv` when available.

## Project Structure

```text
AI_PDF_Analyzer/
├── app.py
├── core/
│   ├── audit_api.py
│   ├── analytics_api.py
│   └── note_loader.py
├── scripts/
│   ├── ingestion and OCR utilities
│   ├── coding and audit engines
│   ├── reporting tools
│   ├── benchmark utilities
│   └── validation workflows
├── docs/
├── input/
│   └── icd10/
├── run_alpha_app.bat
├── PROJECT_MEMORY.md
├── PROJECT_JOURNAL.md
├── TODO.md
└── LICENSE
```

## Core Capabilities

### Document Processing

* PDF inventory and page extraction
* OCR fallback processing
* Clean-text generation
* Document chunking
* SQLite knowledge-base construction
* Semantic and hybrid retrieval

### Coding Audit

* ICD-10 extraction and recommendation
* CPT recommendation support
* E/M family and level evaluation
* Medical decision-making scoring
* Procedure documentation validation
* Modifier validation
* Unified encounter auditing

### Reporting

* Provider action summaries
* Executive dashboards
* Documentation improvement summaries
* Defense packets
* Audit binders
* PDF and HTML reports
* CSV and spreadsheet feedback workflows
* Agreement and accuracy analytics

### Validation

* Benchmark case generation
* Precision measurement
* Regression testing
* Failure-pattern analysis
* Clinical drift detection
* Human-review import and export
* Controlled-alpha readiness checks

## Installation

### 1. Clone the repository

```powershell
git clone https://github.com/caboverdepac-cmd/AI_PDF_Analyzer2.git
cd AI_PDF_Analyzer2
```

### 2. Create a virtual environment

```powershell
python -m venv .venv
```

### 3. Activate the environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

Install the project dependencies from the requirements file when available:

```powershell
pip install -r requirements.txt
```

During the current alpha stage, some optional workflows may require additional local packages or external command-line tools.

### 5. Launch the interface

```powershell
streamlit run app.py
```

or:

```powershell
.\run_alpha_app.bat
```

## Data and Knowledge Sources

Large, licensed, proprietary, generated, or sensitive data files are not included in this public repository.

Users must provide and manage their own authorized reference material, including applicable coding resources and clinical documents.

Do not commit:

* Protected health information
* Patient notes
* Production audit reports
* Licensed CPT content
* Proprietary clinical references
* Local SQLite databases
* Embedding databases
* Generated review packets
* API credentials or secrets

Review `.gitignore` before adding new files.

## Privacy and Security

This project is designed for local development and testing.

Before processing clinical information:

* Verify organizational authorization
* Follow HIPAA and applicable privacy requirements
* Keep protected information out of source control
* Use encrypted, access-controlled storage
* Review generated reports before distribution
* Validate all coding recommendations manually

The public repository contains no intended patient dataset.

## Clinical and Coding Disclaimer

This software is an experimental decision-support and documentation-review tool.

It is not:

* A certified medical device
* A substitute for professional coding review
* A substitute for clinical judgment
* A billing guarantee
* Legal or compliance advice
* An authoritative replacement for current payer, AMA, CMS, or ICD guidance

All recommendations must be reviewed by qualified professionals using current official guidance and payer-specific requirements.

## Development Notes

The repository contains both current production-oriented modules and historical development scripts. Numbered scripts document the progression of the ingestion, audit, benchmarking, reporting, and validation pipelines.

The primary active entry points are:

* `app.py`
* `run_alpha_app.bat`
* `core/audit_api.py`
* `core/analytics_api.py`
* Selected audit and reporting scripts under `scripts/`

Historical scripts are retained for transparency, reproducibility, and development reference.

## Roadmap

Planned improvements include:

* Dependency consolidation
* Automated test execution
* Configuration-file support
* Improved installation documentation
* Cleaner separation of active and archived scripts
* Example synthetic audit cases
* Expanded provider-review workflows
* Additional regression benchmarks
* Packaging and release automation

## License

This project is released under the MIT License. See `LICENSE` for details.

## Author

Developed by Marcos Caboverde, PA-C, as an independent clinical documentation, medical coding, and software engineering project.
