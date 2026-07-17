import json
import sys
from pathlib import Path
from datetime import datetime


PROJECT_ROOT = Path(__file__).resolve().parents[1]

MANIFEST_DIR = PROJECT_ROOT / "output" / "manifests"
EVIDENCE_PACKET_DIR = PROJECT_ROOT / "output" / "evidence_packets"
OUTPUT_DIR = PROJECT_ROOT / "output" / "documentation_improvements"


PUBMED_GUARDRAIL = """
PubMed literature may support clinical evidence, medical necessity, documentation coaching, and literature summaries.

PubMed literature must NOT determine:
- CPT coding
- ICD coding
- E/M level selection
- Modifier 25 decisions
- Billing decisions
""".strip()


def load_json(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def safe_value(value, default="Not found"):
    if value in [None, "", [], {}]:
        return default
    return value


def format_list(items, empty_text="None found"):
    if not items:
        return f"- {empty_text}"

    return "\n".join(f"- {item}" for item in items)


def truncate_text(text, max_chars=700):
    if not text:
        return "Not found"

    text = " ".join(str(text).split())

    if len(text) <= max_chars:
        return text

    return text[:max_chars].rstrip() + "..."


def resolve_note_name() -> str:
    if len(sys.argv) >= 2:
        arg = sys.argv[1].strip()
        return Path(arg).stem

    manifests = sorted(
        MANIFEST_DIR.glob("*_manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )

    if not manifests:
        raise FileNotFoundError(f"No manifest files found in: {MANIFEST_DIR}")

    return manifests[0].name.replace("_manifest.json", "")


def get_evidence_topics(evidence_packet: dict):
    topics = evidence_packet.get("evidence_topics", [])

    if isinstance(topics, list):
        return topics

    return []


def get_top_articles(topic: dict, limit=5):
    articles = topic.get("top_articles", [])

    if not isinstance(articles, list):
        return []

    return articles[:limit]


def article_line(article: dict, index: int):
    title = safe_value(article.get("title"))
    year = safe_value(article.get("year"))
    journal = safe_value(article.get("journal"))
    pmid = safe_value(article.get("pmid"))
    score = safe_value(article.get("score"))
    semantic_similarity = safe_value(article.get("semantic_similarity"))

    return (
        f"{index}. {title}\n"
        f"   Year: {year}\n"
        f"   Journal: {journal}\n"
        f"   PMID: {pmid}\n"
        f"   Score: {score}\n"
        f"   Semantic Similarity: {semantic_similarity}"
    )


def build_coding_summary(manifest: dict):
    return f"""
Recommended E/M: {safe_value(manifest.get("recommended_em"))}
MDM Overall:     {safe_value(manifest.get("mdm_overall"))}
Modifier 25:     {safe_value(manifest.get("modifier_25"))}
""".strip()


def build_coding_documentation_strengths(manifest: dict):
    documented_cpts = manifest.get("documented_cpts", [])
    recommended_cpts = manifest.get("recommended_cpts", [])
    documented_icds = manifest.get("documented_icds", [])
    recommended_icds = manifest.get("recommended_icds", [])

    strengths = []

    if manifest.get("recommended_em"):
        strengths.append(
            f"Recommended E/M level was successfully identified as {manifest.get('recommended_em')}."
        )

    if manifest.get("mdm_overall"):
        strengths.append(
            f"MDM level was successfully identified as {manifest.get('mdm_overall')}."
        )

    if manifest.get("modifier_25"):
        strengths.append(
            f"Modifier 25 status was successfully identified as {manifest.get('modifier_25')}."
        )

    if documented_cpts:
        strengths.append("Documented CPT codes were identified in the note.")

    if recommended_cpts:
        strengths.append("The local audit engine generated CPT recommendations.")

    if documented_icds:
        strengths.append("Documented ICD codes were identified in the note.")

    if recommended_icds:
        strengths.append("The local audit engine generated additional ICD recommendations.")
    else:
        strengths.append("No additional ICD recommendations were listed in the manifest.")

    return format_list(strengths)


def build_mdm_support_summary(manifest: dict):
    mdm_overall = safe_value(manifest.get("mdm_overall"))
    recommended_em = safe_value(manifest.get("recommended_em"))

    lines = [
        f"The local audit manifest reports MDM Overall as {mdm_overall}.",
        f"The local audit manifest reports Recommended E/M as {recommended_em}.",
        "The note should clearly support the selected level through problems addressed, data reviewed or ordered, treatment decisions, prescription management when present, and risk discussion.",
        "For physician-facing documentation improvement, the key goal is to make the clinical reasoning visible rather than merely listing diagnoses and plans.",
    ]

    return format_list(lines)


def build_modifier_25_summary(manifest: dict):
    modifier_25 = safe_value(manifest.get("modifier_25"))
    documented_cpts = manifest.get("documented_cpts", [])

    lines = [
        f"The local audit manifest reports Modifier 25 status as {modifier_25}.",
    ]

    if "31231" in documented_cpts:
        lines.append(
            "Diagnostic nasal endoscopy CPT 31231 appears in the documented CPT codes."
        )
        lines.append(
            "The E/M portion should remain clearly separate from the procedure portion, including separate assessment, clinical decision-making, and plan."
        )

    lines.append(
        "The note should support that the office visit was significant and separately identifiable from the procedure performed on the same date."
    )

    return format_list(lines)


def build_procedure_medical_necessity(manifest: dict):
    documented_cpts = manifest.get("documented_cpts", [])
    recommended_cpts = manifest.get("recommended_cpts", [])
    all_cpts = set(documented_cpts) | set(recommended_cpts)

    lines = []

    if "31231" in all_cpts:
        lines.append(
            "CPT 31231 appears in the documented or recommended CPT codes."
        )
        lines.append(
            "For nasal endoscopy, documentation should include the indication, relevant symptoms, exam limitations or concerns, anatomic areas examined, findings, tolerance, and complications."
        )
        lines.append(
            "Medical necessity is stronger when the indication is connected to the assessment and treatment plan."
        )

    if "96127" in all_cpts:
        lines.append(
            "CPT 96127 appears in the documented or recommended CPT codes."
        )
        lines.append(
            "For brief emotional or behavioral assessment, documentation should identify the tool used, result or score, interpretation, and follow-up plan when clinically relevant."
        )

    if not lines:
        lines.append("No procedure-focused CPT code was identified for this note.")

    return format_list(lines)


def build_clinical_literature_support(evidence_packet: dict):
    topics = get_evidence_topics(evidence_packet)

    if not topics:
        return "- No evidence topics were found in the evidence packet."

    sections = []

    for topic in topics:
        topic_name = safe_value(topic.get("topic"), "Unlabeled topic")
        query_text = safe_value(topic.get("query_text"))
        search_terms = topic.get("search_terms", [])
        articles_found = safe_value(topic.get("articles_found"))
        top_articles = get_top_articles(topic, limit=5)

        section = []
        section.append(f"Topic: {topic_name}")
        section.append(f"Query Text: {query_text}")
        section.append(f"Search Terms: {', '.join(search_terms) if search_terms else 'None found'}")
        section.append(f"Articles Retrieved: {articles_found}")

        if top_articles:
            section.append("Top Articles:")
            for index, article in enumerate(top_articles, start=1):
                section.append(article_line(article, index))

                abstract = truncate_text(article.get("abstract"), max_chars=450)
                if abstract != "Not found":
                    section.append(f"   Abstract Summary: {abstract}")

                ranking_reasons = article.get("ranking_reasons", [])
                if ranking_reasons:
                    section.append("   Ranking Reasons:")
                    for reason in ranking_reasons:
                        section.append(f"   - {reason}")
        else:
            section.append("Top Articles: None found")

        sections.append("\n".join(section))

    return "\n\n".join(sections)


def build_topic_based_documentation_opportunities(evidence_packet: dict):
    topics = get_evidence_topics(evidence_packet)
    opportunities = []

    topic_names = [safe_value(topic.get("topic"), "") for topic in topics]

    for topic_name in topic_names:
        lower_topic = topic_name.lower()

        if "eustachian" in lower_topic:
            opportunities.append(
                "For Eustachian tube dysfunction, consider documenting laterality, aural fullness, pressure symptoms, hearing change, otalgia, tympanogram findings if available, Valsalva ability, otoscopy findings, and response to allergy or nasal therapy."
            )

        elif "allergic rhinitis" in lower_topic:
            opportunities.append(
                "For allergic rhinitis, consider documenting seasonality, trigger exposure, nasal congestion, rhinorrhea, sneezing, itching, turbinate appearance, prior medication response, and current medication plan."
            )

        elif "nasal congestion" in lower_topic:
            opportunities.append(
                "For nasal congestion or obstruction, consider documenting severity, laterality, duration, sleep impact, mouth breathing, turbinate hypertrophy, septal deviation, nasal valve findings, polyps, purulence, and response to medical therapy."
            )

        elif "postnasal" in lower_topic or "post nasal" in lower_topic:
            opportunities.append(
                "For postnasal drip, consider documenting throat clearing, cough if present, mucus quality, reflux overlap, rhinitis or sinusitis features, endoscopic findings, and treatment rationale."
            )

        elif "dysphonia" in lower_topic or "hoarseness" in lower_topic:
            opportunities.append(
                "For dysphonia, consider documenting duration, voice quality, vocal strain, professional voice use, reflux symptoms, smoking history, red flags, laryngeal visualization if performed, and follow-up plan."
            )

        elif "nasal endoscopy" in lower_topic:
            opportunities.append(
                "For diagnostic nasal endoscopy, consider documenting the clinical indication, whether topical anesthetic or decongestant was used, scope type if desired, structures examined, positive and negative findings, tolerance, and complications."
            )

        elif "behavioral" in lower_topic or "emotional" in lower_topic:
            opportunities.append(
                "For brief emotional or behavioral assessment, consider documenting the instrument used, score/result, interpretation, and any counseling or follow-up plan."
            )

    if not opportunities:
        opportunities.append(
            "Use the evidence packet topics to guide condition-specific documentation, but do not use PubMed literature to determine billing codes."
        )

    return format_list(opportunities)


def build_general_documentation_improvements(manifest: dict):
    documented_cpts = manifest.get("documented_cpts", [])
    documented_icds = manifest.get("documented_icds", [])
    mdm_overall = safe_value(manifest.get("mdm_overall"))
    modifier_25 = safe_value(manifest.get("modifier_25"))

    improvements = [
        f"Ensure the note explicitly supports the reported MDM level: {mdm_overall}.",
        "Tie each diagnosis to symptoms, exam findings, assessment, and treatment plan.",
        "Document why the management plan was selected, especially when prescriptions, procedures, imaging, follow-up, or escalation decisions are involved.",
    ]

    if modifier_25 == "SUPPORTED":
        improvements.append(
            "Maintain clear separation between E/M work and procedure work to preserve Modifier 25 support."
        )

    if "31231" in documented_cpts:
        improvements.append(
            "For CPT 31231, strengthen the indication and connect endoscopic findings to the diagnosis and plan."
        )

    if "96127" in documented_cpts:
        improvements.append(
            "For CPT 96127, document the screening tool, result, interpretation, and follow-up plan."
        )

    if documented_icds:
        improvements.append(
            "Confirm that each documented ICD code has direct support in the HPI, exam, assessment, or plan."
        )

    return format_list(improvements)


def build_suggested_note_improvements(manifest: dict, evidence_packet: dict):
    suggestions = [
        "Add a concise assessment sentence explaining why each active diagnosis is being treated or monitored today.",
        "Add clinical reasoning that connects symptoms and exam findings to the treatment plan.",
        "Document risk discussion, return precautions, and follow-up timing when clinically appropriate.",
        "If a procedure is performed, keep the procedure note separate from the office visit assessment and plan.",
    ]

    topics = get_evidence_topics(evidence_packet)
    topic_names = " ".join(str(topic.get("topic", "")).lower() for topic in topics)

    if "eustachian" in topic_names:
        suggestions.append(
            "Consider adding ETD-specific details such as ear pressure, aural fullness, muffled hearing, tympanogram findings if available, Valsalva ability, and otoscopy findings."
        )

    if "allergic rhinitis" in topic_names:
        suggestions.append(
            "Consider adding allergic rhinitis-specific details such as seasonality, pollen trigger, turbinate appearance, medication response, and avoidance or medication plan."
        )

    if "nasal congestion" in topic_names:
        suggestions.append(
            "Consider adding nasal obstruction details such as laterality, severity, duration, turbinate hypertrophy, septal deviation, polyps, drainage, and response to therapy."
        )

    if "postnasal" in topic_names:
        suggestions.append(
            "Consider adding postnasal drip details such as throat clearing, cough status, mucus character, reflux overlap, and sinonasal source."
        )

    if "dysphonia" in topic_names:
        suggestions.append(
            "Consider adding dysphonia details such as duration, vocal strain, reflux symptoms, smoking status, red flags, and laryngeal exam or referral plan."
        )

    return format_list(suggestions)


def build_evidence_quality_commentary(evidence_packet: dict):
    retrieval_method = safe_value(evidence_packet.get("retrieval_method"))
    chroma_collection = safe_value(evidence_packet.get("chroma_collection"))
    chroma_path = safe_value(evidence_packet.get("chroma_path"))
    topics = get_evidence_topics(evidence_packet)

    total_topics = len(topics)
    total_articles = 0

    for topic in topics:
        top_articles = topic.get("top_articles", [])
        if isinstance(top_articles, list):
            total_articles += len(top_articles)

    lines = [
        f"Retrieval Method: {retrieval_method}",
        f"Chroma Collection: {chroma_collection}",
        f"Chroma Path: {chroma_path}",
        f"Evidence Topics: {total_topics}",
        f"Top Articles Available Across Topics: {total_articles}",
        "The evidence packet supports clinical context and documentation coaching, but coding decisions remain controlled by the local coding audit engine and applicable coding rules.",
    ]

    return format_list(lines)


def build_evidence_source_file_section(manifest: dict):
    sources = manifest.get("evidence_sources", {})

    if not isinstance(sources, dict) or not sources:
        return "- None found"

    lines = []

    for key, value in sources.items():
        lines.append(f"- {key}: {value}")

    return "\n".join(lines)


def build_report(note_name: str, manifest: dict, evidence_packet: dict):
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    report = f"""
DOCUMENTATION IMPROVEMENT REPORT
================================================================================
Generated: {generated_at}
Note:      {note_name}

Coding Summary
--------------------------------------------------------------------------------
{build_coding_summary(manifest)}

Documented CPT Codes
--------------------------------------------------------------------------------
{format_list(manifest.get("documented_cpts", []))}

Recommended CPT Codes
--------------------------------------------------------------------------------
{format_list(manifest.get("recommended_cpts", []))}

Documented ICD Codes
--------------------------------------------------------------------------------
{format_list(manifest.get("documented_icds", []))}

Recommended ICD Codes
--------------------------------------------------------------------------------
{format_list(manifest.get("recommended_icds", []))}

Coding Documentation Strengths
--------------------------------------------------------------------------------
{build_coding_documentation_strengths(manifest)}

MDM Support Summary
--------------------------------------------------------------------------------
{build_mdm_support_summary(manifest)}

Modifier 25 Support Summary
--------------------------------------------------------------------------------
{build_modifier_25_summary(manifest)}

Procedure Medical Necessity Support
--------------------------------------------------------------------------------
{build_procedure_medical_necessity(manifest)}

Evidence Retrieval Summary
--------------------------------------------------------------------------------
{build_evidence_quality_commentary(evidence_packet)}

Clinical Literature Support by Topic
--------------------------------------------------------------------------------
{build_clinical_literature_support(evidence_packet)}

Topic-Based Documentation Opportunities
--------------------------------------------------------------------------------
{build_topic_based_documentation_opportunities(evidence_packet)}

General Documentation Improvement Opportunities
--------------------------------------------------------------------------------
{build_general_documentation_improvements(manifest)}

Suggested Note Improvements
--------------------------------------------------------------------------------
{build_suggested_note_improvements(manifest, evidence_packet)}

Evidence Source Files From Manifest
--------------------------------------------------------------------------------
{build_evidence_source_file_section(manifest)}

Guardrail Statement
--------------------------------------------------------------------------------
{PUBMED_GUARDRAIL}
""".strip()

    return report


def main():
    print()
    print("Documentation Improvement Engine")
    print("=" * 100)

    note_name = resolve_note_name()

    manifest_path = MANIFEST_DIR / f"{note_name}_manifest.json"
    evidence_packet_path = EVIDENCE_PACKET_DIR / f"{note_name}_evidence_packet.json"

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_path = OUTPUT_DIR / f"{note_name}_documentation_improvement.txt"

    print(f"Note:            {note_name}")
    print(f"Manifest:        {manifest_path}")
    print(f"Evidence Packet: {evidence_packet_path}")
    print(f"Output:          {output_path}")
    print()

    manifest = load_json(manifest_path)
    evidence_packet = load_json(evidence_packet_path)

    report = build_report(note_name, manifest, evidence_packet)

    with output_path.open("w", encoding="utf-8") as f:
        f.write(report + "\n")

    print("Documentation Improvement Report Created")
    print("=" * 100)
    print(output_path)


if __name__ == "__main__":
    main()