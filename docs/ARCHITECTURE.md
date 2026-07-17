\# Architecture



\## Project Overview



AI\_PDF\_Analyzer is a local Python application for PDF/chart auditing, encounter splitting, audit finding generation, defense packet generation, and audit binder creation.



\## Main Entry Points



\- app.py

\- desktop\_gui.py



\## Core Modules



\- core/analytics\_api.py

\- core/audit\_api.py

\- core/note\_loader.py



\## Current Workflow



Provider PDF or note input

↓

Input files placed in input/provider\_ui\_notes or input/notes

↓

Encounter splitting

↓

Individual encounter analysis

↓

Audit findings generated

↓

Encounter justification generated

↓

Defense packet generated

↓

Audit binder generated

↓

PDF/text output created in output folder



\## Important Folders



\- core/ - main application logic

\- input/ - local working input files

\- database/ - local coding knowledge base

\- output/ - generated reports and PDFs

\- docs/ - project documentation



\## GitHub Rules



GitHub should store source code and documentation.



GitHub should not store:

\- generated output files

\- large generated datasets

\- database backups

\- patient-specific notes

\- split encounter output

