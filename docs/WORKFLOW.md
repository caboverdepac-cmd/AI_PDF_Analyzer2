\# Workflow



\## Current Project Workflow Overview



AI\_PDF\_Analyzer has two user interfaces:



1\. Streamlit provider-facing interface: app.py

2\. PySide6 desktop interface: desktop\_gui.py



The Streamlit app appears to be the primary provider workflow.



\## Primary Provider Workflow



User opens app.py through Streamlit.



Process:



Provider uploads batch PDF

\-> app.py saves uploaded PDF

\-> 105\_batch\_pipeline\_with\_provider\_summary.py runs

\-> 100\_batch\_audit\_pipeline.py runs

\-> 99\_encounter\_splitter.py splits the PDF

\-> Individual encounters are copied into input/notes

\-> 96\_unified\_audit\_defense\_pipeline.py runs for each encounter

\-> 87\_unified\_audit\_engine.py runs encounter-level audit scripts

\-> 88\_audit\_result\_manifest.py builds structured manifest

\-> 91\_documentation\_improvement\_engine.py builds provider coaching

\-> 101\_batch\_executive\_dashboard\_builder.py builds dashboard

\-> 104\_provider\_action\_summary\_builder.py builds provider summary

\-> app.py displays provider-facing results and downloads



\## Primary Batch Pipeline



\### 105\_batch\_pipeline\_with\_provider\_summary.py



Runs the complete provider workflow:



\* 100\_batch\_audit\_pipeline.py

\* 101\_batch\_executive\_dashboard\_builder.py

\* 104\_provider\_action\_summary\_builder.py



Input:



\* Batch PDF path



Outputs:



\* Batch manifest

\* Executive dashboard

\* Provider action summary



\## Batch Encounter Processing



\### 100\_batch\_audit\_pipeline.py



Process:



Batch PDF

\-> 99\_encounter\_splitter.py

\-> Split manifest

\-> Individual encounter files

\-> input/notes/<note\_id>.txt

\-> 96\_unified\_audit\_defense\_pipeline.py

\-> 98\_executive\_summary\_generator.py

\-> batch\_audit\_manifest.json



The batch manifest tracks:



\* run\_id

\* source file

\* encounter count

\* passed encounters

\* failed encounters

\* note IDs

\* patient metadata

\* output files



\## Encounter-Level Defense Pipeline



\### 96\_unified\_audit\_defense\_pipeline.py



Runs:



\* 87\_unified\_audit\_engine.py

\* 88\_audit\_result\_manifest.py

\* 89\_pubmed\_connector\_foundation.py

\* 90\_clinical\_evidence\_retriever.py

\* 91\_documentation\_improvement\_engine.py

\* 92\_defense\_packet\_builder.py

\* 93\_defense\_packet\_pdf\_export.py

\* 94\_audit\_binder\_builder.py

\* 95\_audit\_binder\_pdf\_export.py



Expected outputs:



\* Defense packet TXT

\* Defense packet PDF

\* Audit binder TXT

\* Audit binder PDF

\* Manifest JSON

\* PubMed profile

\* Evidence packet



\## Unified Audit Engine Workflow



\### 87\_unified\_audit\_engine.py



Runs:



\* 79\_encounter\_justification\_builder.py

\* 80\_html\_audit\_report.py

\* 81\_html\_dashboard\_v2.py

\* 82\_evidence\_quality\_scorer.py

\* 83\_modifier\_25\_engine.py

\* 84\_pdf\_report\_export.py

\* 85\_report\_index\_builder.py



Then extracts:



\* Recommended E/M

\* MDM overall

\* Modifier 25 status



Then creates:



\* Manifest

\* Run log

\* Summary output



\## Core Encounter Justification Workflow



\### 79\_encounter\_justification\_builder.py



Process:



Clinical note

\-> Extract ICD codes

\-> Extract CPT codes

\-> Detect known problems

\-> Filter negated problems

\-> Detect procedures

\-> Detect data reviewed

\-> Detect risk

\-> Classify MDM

\-> Recommend E/M CPT

\-> Retrieve CPT guideline evidence

\-> Build coder-facing justification report



Important current MDM mapping:



\* Moderate -> 99214

\* Low -> 99213

\* Minimal -> 99212



\## Modifier 25 Workflow



\### 83\_modifier\_25\_engine.py



Process:



Clinical note

\-> Detect CPT codes

\-> Detect E/M codes

\-> Detect procedure codes requiring review

\-> Detect separate problems

\-> Detect E/M work

\-> Detect procedure documentation

\-> Score Modifier 25 support

\-> Generate recommendation



Recommendation thresholds:



\* 85+ = SUPPORTED

\* 60-84 = REVIEW

\* Below 60 = NOT SUPPORTED



\## Audit Manifest Workflow



\### 88\_audit\_result\_manifest.py



Process:



Prior output reports

\-> Extract recommended E/M

\-> Extract MDM overall

\-> Extract Modifier 25 status

\-> Extract documented CPTs

\-> Extract recommended CPTs

\-> Extract documented ICDs

\-> Extract recommended ICDs

\-> Save structured JSON manifest



Manifest output:



output/manifests/<note\_id>\_manifest.json



Manifest fields:



\* note\_name

\* recommended\_em

\* mdm\_overall

\* modifier\_25

\* documented\_cpts

\* recommended\_cpts

\* documented\_icds

\* recommended\_icds

\* evidence\_sources

\* timestamp



\## Documentation Improvement Workflow



\### 91\_documentation\_improvement\_engine.py



Process:



Audit manifest



\* Evidence packet

&#x20; -> Coding summary

&#x20; -> MDM documentation support summary

&#x20; -> Modifier 25 documentation support summary

&#x20; -> Procedure medical necessity guidance

&#x20; -> Topic-based documentation opportunities

&#x20; -> Provider documentation coaching report



Important guardrail:



PubMed literature may support clinical evidence, medical necessity, documentation coaching, and literature summaries.



PubMed literature must not determine:



\* CPT coding

\* ICD coding

\* E/M level selection

\* Modifier 25 decisions

\* Billing decisions



\## Provider Action Summary Workflow



\### 104\_provider\_action\_summary\_builder.py



Process:



Batch manifest



\* Encounter manifests

\* Documentation improvement reports

&#x20; -> Provider action rows

&#x20; -> Risk/priority categorization

&#x20; -> Provider-facing summary JSON/TXT/CSV



Outputs:



\* output/provider\_action\_summaries/<run\_id>/provider\_action\_summary.json

\* output/provider\_action\_summaries/<run\_id>/provider\_action\_summary.txt

\* output/provider\_action\_summaries/<run\_id>/provider\_action\_summary.csv



\## Desktop GUI Workflow



\### desktop\_gui.py



Tabs:



\* Single Note Audit

\* Batch Audit

\* Analytics



Single note process:



Clinical note pasted into GUI

\-> core/audit\_api.py

\-> selected audit engines

\-> displayed summary



Batch audit process:



Notes folder selected

\-> scripts/70\_batch\_unified\_audit.py

\-> output shown in GUI



Analytics process:



Refresh Analytics clicked

\-> core/analytics\_api.py

\-> provider statistics displayed



\## Current Architecture Assessment



The project is evolving into a clinical documentation improvement and coding audit platform.



Current architecture layers:



1\. User interfaces



&#x20;  \* app.py

&#x20;  \* desktop\_gui.py



2\. Batch orchestration



&#x20;  \* 105\_batch\_pipeline\_with\_provider\_summary.py

&#x20;  \* 100\_batch\_audit\_pipeline.py



3\. Encounter-level orchestration



&#x20;  \* 96\_unified\_audit\_defense\_pipeline.py

&#x20;  \* 87\_unified\_audit\_engine.py



4\. Rule-based audit engines



&#x20;  \* 79\_encounter\_justification\_builder.py

&#x20;  \* 83\_modifier\_25\_engine.py

&#x20;  \* 58\_cpt\_recommendation\_engine.py



5\. Structured output builders



&#x20;  \* 88\_audit\_result\_manifest.py

&#x20;  \* 91\_documentation\_improvement\_engine.py

&#x20;  \* 104\_provider\_action\_summary\_builder.py



6\. Provider-facing outputs



&#x20;  \* Provider action summaries

&#x20;  \* Executive dashboards

&#x20;  \* Defense packets

&#x20;  \* Audit binders



