# CURRENT ALPHA ARCHITECTURE

The official Alpha workflow is:

app.py
↓
105_batch_pipeline_with_provider_summary.py
↓
100_batch_audit_pipeline.py
↓
99_encounter_splitter.py
↓
96_unified_audit_defense_pipeline.py
↓
87_unified_audit_engine.py
↓
79_encounter_justification_builder.py
83_modifier_25_engine.py
91_documentation_improvement_engine.py
↓
92_defense_packet_builder.py
93_defense_packet_pdf_export.py
94_audit_binder_builder.py
95_audit_binder_pdf_export.py
↓
98_executive_summary_generator.py
101_batch_executive_dashboard_builder.py
104_provider_action_summary_builder.py

All other scripts are considered legacy, validation, experimental, or maintenance unless explicitly listed in SCRIPT_STATUS.md.