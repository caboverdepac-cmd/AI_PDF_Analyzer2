\# Code Map



\## Purpose



This file maps the major source files in AI\_PDF\_Analyzer and explains what each file appears to do.



\## Main Entry Points



\### app.py



Primary Streamlit provider-facing interface.



Purpose:



\* Batch PDF upload

\* Provider-facing action summary

\* Executive dashboard access

\* Downloadable results

\* Single encounter testing mode



Key workflow:



app.py

\-> 105\_batch\_pipeline\_with\_provider\_summary.py

\-> 100\_batch\_audit\_pipeline.py

\-> 101\_batch\_executive\_dashboard\_builder.py

\-> 104\_provider\_action\_summary\_builder.py



\### desktop\_gui.py



PySide6 desktop interface.



Purpose:



\* Single note audit

\* Batch audit launcher

\* Analytics display



Key dependencies:



\* core/audit\_api.py

\* core/analytics\_api.py

\* scripts/70\_batch\_unified\_audit.py



\## Core Modules



\### core/audit\_api.py



Desktop GUI audit orchestrator.



Behavior:



\* Accepts pasted clinical note text

\* Temporarily writes note to input/notes/test\_note\_001.txt

\* Runs selected audit scripts through subprocess

\* Parses results into a unified dictionary



Engines called:



\* 57\_mdm\_scoring\_engine.py

\* 58\_cpt\_recommendation\_engine.py

\* 66\_enhanced\_coding\_audit\_engine.py

\* 67\_procedure\_validation\_engine.py

\* 68\_modifier\_validation\_engine.py



\### core/analytics\_api.py



Not yet reviewed.



\### core/note\_loader.py



Not yet reviewed.



\## Provider Workflow Scripts



\### scripts/105\_batch\_pipeline\_with\_provider\_summary.py



Top-level provider workflow orchestrator.



Runs:



\* 100\_batch\_audit\_pipeline.py

\* 101\_batch\_executive\_dashboard\_builder.py

\* 104\_provider\_action\_summary\_builder.py



Input:



\* Batch PDF path



Outputs:



\* Batch manifest

\* Executive dashboard

\* Provider action summary



\### scripts/100\_batch\_audit\_pipeline.py



Batch encounter processing orchestrator.



Behavior:



\* Runs 99\_encounter\_splitter.py

\* Finds split manifest

\* Copies each encounter into input/notes

\* Creates note IDs

\* Runs 96\_unified\_audit\_defense\_pipeline.py for each encounter

\* Runs 98\_executive\_summary\_generator.py

\* Saves batch\_audit\_manifest.json



\### scripts/99\_encounter\_splitter.py



Not yet reviewed.



Likely splits uploaded batch PDFs into individual encounter note files.



\### scripts/96\_unified\_audit\_defense\_pipeline.py



Encounter-level defense pipeline orchestrator.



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



\## Encounter-Level Audit Scripts



\### scripts/87\_unified\_audit\_engine.py



Encounter-level audit orchestrator.



Runs:



\* 79\_encounter\_justification\_builder.py

\* 80\_html\_audit\_report.py

\* 81\_html\_dashboard\_v2.py

\* 82\_evidence\_quality\_scorer.py

\* 83\_modifier\_25\_engine.py

\* 84\_pdf\_report\_export.py

\* 85\_report\_index\_builder.py



Outputs:



\* Manifest JSON

\* Run log

\* Recommended E/M

\* MDM overall

\* Modifier 25 status



\### scripts/79\_encounter\_justification\_builder.py



Core rule-based encounter justification engine.



Purpose:



\* Extract ICD codes

\* Extract CPT codes

\* Detect problems addressed

\* Filter negated problems

\* Detect procedures

\* Detect data reviewed

\* Detect risk

\* Classify MDM

\* Recommend E/M CPT

\* Pull CPT guideline evidence from database

\* Build coder-facing justification report



Important logic:



\* Moderate MDM -> 99214

\* Low MDM -> 99213

\* Minimal MDM -> 99212

\* Prescription medication management supports moderate risk



\### scripts/83\_modifier\_25\_engine.py



Rule-based Modifier 25 scoring engine.



Purpose:



\* Detect same-day E/M + procedure combinations

\* Identify E/M codes

\* Identify procedure codes requiring review, currently including 31231

\* Score whether Modifier 25 is supported

\* Produce SUPPORTED, REVIEW, or NOT SUPPORTED recommendation



Score logic:



\* 85+ = SUPPORTED

\* 60-84 = REVIEW

\* Below 60 = NOT SUPPORTED



\### scripts/88\_audit\_result\_manifest.py



Structured audit manifest builder.



Purpose:



\* Collect outputs from prior reports

\* Extract recommended E/M

\* Extract MDM overall

\* Extract Modifier 25 status

\* Extract documented CPTs

\* Extract recommended CPTs

\* Extract documented ICDs

\* Extract recommended ICDs

\* Save structured JSON manifest



Output:



\* output/manifests/<note\_id>\_manifest.json



\### scripts/91\_documentation\_improvement\_engine.py



Provider documentation coaching engine.



Purpose:



\* Uses audit manifest data

\* Uses evidence packet data

\* Generates provider-facing documentation improvement suggestions



Important guardrail:



PubMed literature may support clinical evidence, medical necessity, and documentation coaching, but must not determine CPT coding, ICD coding, E/M level selection, Modifier 25 decisions, or billing decisions.



\## Provider Summary and Dashboard Scripts



\### scripts/104\_provider\_action\_summary\_builder.py



Provider-facing action summary builder.



Purpose:



\* Reads batch manifest

\* Reads encounter manifests

\* Reads documentation improvement reports

\* Builds clean provider action summary



Outputs:



\* provider\_action\_summary.json

\* provider\_action\_summary.txt

\* provider\_action\_summary.csv



\### scripts/101\_batch\_executive\_dashboard\_builder.py



Not yet reviewed.



Likely builds executive dashboard output from batch audit results.



\### scripts/98\_executive\_summary\_generator.py



Not yet reviewed.



Likely generates encounter-level executive summaries.



\## Legacy or Alternate Audit Engines



\### scripts/57\_mdm\_scoring\_engine.py



Not yet reviewed.



\### scripts/58\_cpt\_recommendation\_engine.py



Rule-based CPT recommendation engine.



Behavior:



\* Detects problem complexity

\* Detects data complexity

\* Detects risk complexity

\* Maps MDM level to office/outpatient E/M CPT codes



\### scripts/66\_enhanced\_coding\_audit\_engine.py



Not yet reviewed.



\### scripts/67\_procedure\_validation\_engine.py



Not yet reviewed.



\### scripts/68\_modifier\_validation\_engine.py



Not yet reviewed.



\### scripts/70\_batch\_unified\_audit.py



Not yet reviewed.



\## Database



\### database/coding\_knowledge\_base.sqlite



Local coding knowledge base.



Used by at least:



\* 79\_encounter\_justification\_builder.py



Potential contents:



\* guideline\_chunks

\* CPT guideline evidence

\* coding reference material



\## Next Mapping Targets



1\. scripts/99\_encounter\_splitter.py

2\. scripts/101\_batch\_executive\_dashboard\_builder.py

3\. scripts/98\_executive\_summary\_generator.py

4\. core/analytics\_api.py

5\. core/note\_loader.py



