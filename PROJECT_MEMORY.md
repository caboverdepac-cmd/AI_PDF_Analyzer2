# Project Memory

## Project Goal

Build an AI-powered PDF/chart auditing tool for analyzing clinical notes, splitting encounters, generating audit findings, producing encounter justifications, and creating audit/defense packets.

## Current Status

* Local Git repository exists at C:\AI_PDF_Analyzer.
* Repository has been published to GitHub.
* Large generated PubMed CSV was removed from Git tracking.
* README.md, PROJECT_MEMORY.md, TODO.md, PROJECT_JOURNAL.md, docs/ARCHITECTURE.md, docs/CODE_MAP.md, and docs/WORKFLOW.md are being used to preserve project context.
* The project has moved from setup mode into architecture discovery and workflow mapping.

## Main Entry Points

* app.py
* desktop_gui.py

## Front End Architecture

### app.py

Streamlit provider-facing interface.

Primary purpose:

* Batch PDF upload
* Provider-facing action summary
* Executive dashboard downloads
* Provider workflow support

### desktop_gui.py

PySide6 desktop interface.

Primary purpose:

* Single note audit
* Batch audit launcher
* Analytics display

Current assessment:

* app.py appears to be the more complete provider-facing workflow.
* desktop_gui.py appears useful for local testing, quick audits, and analytics.

## Production Pipeline Architecture

Primary provider workflow:

```text
app.py
-> 105_batch_pipeline_with_provider_summary.py
-> 100_batch_audit_pipeline.py
-> 99_encounter_splitter.py
-> 96_unified_audit_defense_pipeline.py
```

The 105 script orchestrates the complete provider workflow:

* 100_batch_audit_pipeline.py
* 101_batch_executive_dashboard_builder.py
* 104_provider_action_summary_builder.py

The 100 script orchestrates batch encounter processing:

* Runs 99_encounter_splitter.py.
* Creates note IDs.
* Copies split encounter notes into input/notes.
* Runs 96_unified_audit_defense_pipeline.py for each encounter.
* Runs 98_executive_summary_generator.py for each encounter.
* Saves a batch audit manifest.

The 96 script orchestrates encounter-level audit and defense packet generation.

It runs:

* 87_unified_audit_engine.py
* 88_audit_result_manifest.py
* 89_pubmed_connector_foundation.py
* 90_clinical_evidence_retriever.py
* 91_documentation_improvement_engine.py
* 92_defense_packet_builder.py
* 93_defense_packet_pdf_export.py
* 94_audit_binder_builder.py
* 95_audit_binder_pdf_export.py

## Unified Audit Engine

87_unified_audit_engine.py is an encounter-level orchestrator.

It runs:

* 79_encounter_justification_builder.py
* 80_html_audit_report.py
* 81_html_dashboard_v2.py
* 82_evidence_quality_scorer.py
* 83_modifier_25_engine.py
* 84_pdf_report_export.py
* 85_report_index_builder.py

It collects outputs, extracts recommended E/M, MDM overall level, Modifier 25 status, then creates:

* Manifest JSON
* Run log
* Summary fields

## Encounter Justification Engine

79_encounter_justification_builder.py appears to be one of the most important reasoning files in the project.

It performs:

* ICD code extraction
* CPT code extraction
* Problem detection
* Negation filtering
* Procedure documentation detection
* Data reviewed detection
* Risk detection
* MDM classification
* Recommended E/M CPT selection
* Coder-facing justification generation
* CPT guideline evidence lookup from database/coding_knowledge_base.sqlite

Important current logic:

* Moderate MDM maps to 99214.
* Low MDM maps to 99213.
* Minimal MDM maps to 99212.
* Prescription medication management supports moderate risk.
* Plan/narrative language is intentionally filtered out of Problems Addressed.
* Negated problems such as denied epistaxis are filtered out.

## CPT Recommendation Engine Findings

The CPT recommendation logic is currently rule-based.

The engine evaluates:

* Problem complexity
* Data complexity
* Risk complexity

using pattern matching and structured logic.

Current architecture favors deterministic and explainable audit decisions over LLM-based recommendations.

Potential future enhancement:

* Preserve rule-based recommendations.
* Add an AI explanation layer that explains why a CPT recommendation was selected.
* Provide audit-defense reasoning for coding recommendations.

## Important Local Data

* database/coding_knowledge_base.sqlite
* input/icd10/icd10_2026.txt
* input/reference_data/cpt.zip

## Generated/Local-Only Data

These should generally not be pushed to GitHub:

* output/
* data/pubmed/
* database/backups/
* input/split_encounters/
* project_tree.txt
* .idea/
* **pycache**/

## Important Decisions

* GitHub is the source of truth for code and documentation.
* Large/generated datasets stay local.
* Patient-specific or generated audit files should not be uploaded unless intentionally de-identified and needed.
* PROJECT_MEMORY.md should be updated at the end of each major work session.
* PROJECT_JOURNAL.md should track chronological development progress.
* Documentation files should be updated using full-file replacement whenever practical.

## Current Known Issues

* Need to confirm whether generated input/output folders are already tracked by Git.
* Need to inspect 83_modifier_25_engine.py.
* Need to inspect 88_audit_result_manifest.py.
* Need to determine whether app.py should be treated as the primary production interface.
* Need to document how to run the Streamlit provider UI.
* Need to document how to run the PySide6 desktop GUI.
* Need to confirm whether PHI/patient-specific test data is excluded from GitHub.

## Next Development Goal

Review 83_modifier_25_engine.py and 88_audit_result_manifest.py to understand how Modifier 25 support and structured audit manifests are generated.
