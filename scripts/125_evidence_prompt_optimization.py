import json
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "analytics" / "training_dataset"
OUTPUT_DIR = PROJECT_ROOT / "analytics" / "evidence_prompt_optimization"

OUTPUT_JSON = OUTPUT_DIR / "evidence_prompt_optimization_pack.json"
OUTPUT_TXT = OUTPUT_DIR / "evidence_prompt_optimization_pack.txt"


PREFERRED_INPUT_FILES = [
    TRAINING_DIR / "confirmed_training_examples.json",
    TRAINING_DIR / "review_queue.json",
    TRAINING_DIR / "review_decisions.json",
]


CATEGORY_KEYWORDS = {
    "FOLLOWUP_DECISION": [
        "follow up",
        "follow-up",
        "rtc",
        "return",
        "recheck",
        "see back",
        "weeks",
        "months",
        "after imaging",
        "after ct",
        "after audiogram",
        "after treatment",
    ],
    "DIAGNOSIS": [
        "diagnosis",
        "diagnoses",
        "assessment",
        "impression",
        "consistent with",
        "suggestive of",
        "likely",
        "chronic",
        "acute",
        "recurrent",
    ],
    "CHRONIC_ILLNESS": [
        "chronic",
        "stable",
        "worsening",
        "controlled",
        "uncontrolled",
        "continue",
        "monitor",
        "management",
        "history of",
    ],
    "MEDICATION_MANAGEMENT": [
        "start",
        "started",
        "continue",
        "continued",
        "refill",
        "prescribed",
        "rx",
        "increase",
        "decrease",
        "stop",
        "stopped",
        "dose",
        "medication",
    ],
    "TEST_ORDERING": [
        "ordered",
        "order",
        "ct",
        "mri",
        "ultrasound",
        "x-ray",
        "xray",
        "audiogram",
        "culture",
        "labs",
        "lab",
        "scan",
        "imaging",
    ],
    "IMAGING_REVIEW": [
        "reviewed",
        "ct reviewed",
        "mri reviewed",
        "imaging reviewed",
        "scan reviewed",
        "independently reviewed",
        "results reviewed",
    ],
    "DATA_REVIEW": [
        "reviewed",
        "records",
        "outside records",
        "labs reviewed",
        "results reviewed",
        "prior notes",
    ],
    "RISK_DISCUSSION": [
        "risk",
        "risks",
        "benefit",
        "benefits",
        "alternatives",
        "complications",
        "consent",
        "discussed",
        "counseled",
    ],
    "PROCEDURE_PLANNING": [
        "procedure",
        "surgery",
        "schedule",
        "planned",
        "scope",
        "endoscopy",
        "biopsy",
        "debridement",
        "injection",
        "cautery",
    ],
    "INDEPENDENT_HISTORIAN": [
        "mother",
        "father",
        "parent",
        "wife",
        "husband",
        "daughter",
        "son",
        "caregiver",
        "history obtained from",
        "provided history",
    ],
    "EXACERBATION": [
        "worsening",
        "flare",
        "exacerbation",
        "acute",
        "increased",
        "persistent",
        "recurrent",
        "not improving",
    ],
}


GLOBAL_EXTRACTION_PRINCIPLES = [
    "Extract evidence from the assessment, plan, medication instructions, orders, procedure planning, follow-up instructions, and diagnostic impression sections.",
    "Do not require exact keyword matches if the clinical meaning is clearly present.",
    "Treat short plan statements as valid evidence when they document management, follow-up, test ordering, medication decisions, or procedure planning.",
    "Distinguish negative findings from missed evidence. A normal or negative finding may still support medical decision making if it explains why a diagnosis was ruled out, monitored, or not treated.",
    "Preserve the exact source wording whenever possible.",
    "Prefer concise quoted evidence over long copied paragraphs.",
    "Do not infer unsupported diagnoses, orders, medication changes, or risks.",
    "When evidence is ambiguous, classify it as review-needed rather than captured.",
]


NEGATION_GUARDRAILS = [
    "Negative findings such as 'no drainage,' 'no mass,' or 'normal exam' should not be treated as positive disease evidence.",
    "Negative findings can support MDM only when tied to a decision, such as reassurance, monitoring, no antibiotics, no imaging, or follow-up.",
    "Do not convert patient-denied symptoms into active diagnoses.",
    "If a phrase contains 'denies,' 'no,' 'not,' 'without,' 'negative,' or 'normal,' preserve that context in the extracted evidence.",
]


def read_json(path):
    if not path.exists():
        return None

    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def flatten_records(obj):
    records = []

    if isinstance(obj, list):
        for item in obj:
            records.extend(flatten_records(item))

    elif isinstance(obj, dict):
        if looks_like_training_record(obj):
            records.append(obj)

        for value in obj.values():
            if isinstance(value, (list, dict)):
                records.extend(flatten_records(value))

    return records


def looks_like_training_record(obj):
    keys = {str(k).lower() for k in obj.keys()}

    signals = {
        "patient",
        "patient_name",
        "category",
        "gap_category",
        "training_category",
        "classification",
        "status",
        "source_text",
        "source_excerpt",
        "evidence",
        "missed_evidence",
        "expected_evidence",
        "failure_reason",
        "context",
        "recommendation",
    }

    return bool(keys.intersection(signals))


def stringify_record(record):
    parts = []

    for key, value in record.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            parts.append(f"{key}: {value}")
        elif isinstance(value, list):
            parts.append(f"{key}: " + " | ".join(str(x) for x in value[:20]))
        elif isinstance(value, dict):
            parts.append(f"{key}: " + json.dumps(value, ensure_ascii=False)[:2000])

    return "\n".join(parts)


def get_first(record, names, default=""):
    lower_map = {str(k).lower(): v for k, v in record.items()}

    for name in names:
        value = lower_map.get(name.lower())
        if value not in (None, ""):
            return str(value)

    return default


def normalize_category(value):
    value = str(value or "").strip().upper()
    value = value.replace(" ", "_").replace("-", "_")

    aliases = {
        "FOLLOWUP": "FOLLOWUP_DECISION",
        "FOLLOW_UP": "FOLLOWUP_DECISION",
        "FOLLOW_UP_DECISION": "FOLLOWUP_DECISION",
        "MEDICATION": "MEDICATION_MANAGEMENT",
        "MEDICATIONS": "MEDICATION_MANAGEMENT",
        "TEST": "TEST_ORDERING",
        "TESTS": "TEST_ORDERING",
        "ORDER": "TEST_ORDERING",
        "ORDERS": "TEST_ORDERING",
        "PROCEDURE": "PROCEDURE_PLANNING",
        "RISK": "RISK_DISCUSSION",
        "DATA": "DATA_REVIEW",
        "IMAGING": "IMAGING_REVIEW",
    }

    return aliases.get(value, value or "UNKNOWN")


def classify_dataset_status(record):
    text = stringify_record(record).upper()

    true_terms = [
        "CONFIRMED_TRUE_FAILURE",
        "LIKELY_TRUE_FAILURE",
        "TRUE_EXTRACTION_FAILURE",
        "TRAINING_READY",
    ]

    review_terms = [
        "REVIEW_REQUIRED",
        "REVIEW",
        "UNCERTAIN",
    ]

    noise_terms = [
        "LIKELY_NOISE",
        "NOISE",
        "NEGATIVE_FINDING",
        "WARNING_INSTRUCTION",
        "REJECTED",
    ]

    if any(term in text for term in true_terms):
        return "TRAINING_USABLE"

    if any(term in text for term in review_terms):
        return "REVIEW_QUEUE"

    if any(term in text for term in noise_terms):
        return "EXCLUDE_OR_GUARDRAIL"

    return "UNKNOWN"


def extract_relevant_phrases(text, category):
    text = text or ""
    phrases = []
    keywords = CATEGORY_KEYWORDS.get(category, [])

    sentences = split_sentences(text)

    for sentence in sentences:
        lower = sentence.lower()
        if any(keyword in lower for keyword in keywords):
            cleaned = clean_phrase(sentence)
            if cleaned:
                phrases.append(cleaned)

    return phrases[:10]


def split_sentences(text):
    text = text.replace("\r", "\n")
    chunks = re.split(r"[\n.;]+", text)
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def clean_phrase(text):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 3:
        return ""
    if len(text) > 240:
        text = text[:240].rsplit(" ", 1)[0] + "..."
    return text


def load_training_records():
    loaded = []

    for path in PREFERRED_INPUT_FILES:
        obj = read_json(path)
        if obj is None:
            continue

        records = flatten_records(obj)
        if not records:
            continue

        loaded.append({
            "path": path,
            "records": records,
        })

    if loaded:
        return loaded

    fallback = []

    for path in TRAINING_DIR.rglob("*.json"):
        obj = read_json(path)
        if obj is None:
            continue

        records = flatten_records(obj)
        if records:
            fallback.append({
                "path": path,
                "records": records,
            })

    return fallback


def build_optimization_pack(loaded_files):
    all_records = []

    for item in loaded_files:
        for record in item["records"]:
            enriched = dict(record)
            enriched["_source_file"] = str(item["path"])
            all_records.append(enriched)

    category_counts = Counter()
    status_counts = Counter()
    keyword_hits = defaultdict(Counter)
    example_phrases = defaultdict(list)
    source_files = Counter()

    usable_records = []
    review_records = []
    guardrail_records = []

    for record in all_records:
        raw_category = get_first(record, [
            "category",
            "gap_category",
            "training_category",
            "evidence_category",
            "failure_category",
        ], "UNKNOWN")

        category = normalize_category(raw_category)
        status = classify_dataset_status(record)
        text = stringify_record(record)

        category_counts[category] += 1
        status_counts[status] += 1
        source_files[record.get("_source_file", "UNKNOWN")] += 1

        if status == "TRAINING_USABLE":
            usable_records.append(record)
        elif status == "REVIEW_QUEUE":
            review_records.append(record)
        elif status == "EXCLUDE_OR_GUARDRAIL":
            guardrail_records.append(record)

        for keyword in CATEGORY_KEYWORDS.get(category, []):
            if keyword.lower() in text.lower():
                keyword_hits[category][keyword] += 1

        for phrase in extract_relevant_phrases(text, category):
            if phrase not in example_phrases[category]:
                example_phrases[category].append(phrase)

    optimized_rules = build_category_rules(category_counts, keyword_hits, example_phrases)

    pack = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "project_root": str(PROJECT_ROOT),
        "input_files": [
            {
                "path": str(item["path"]),
                "records": len(item["records"]),
            }
            for item in loaded_files
        ],
        "total_loaded_records": len(all_records),
        "status_counts": dict(status_counts),
        "category_counts": dict(category_counts),
        "source_files": dict(source_files),
        "global_extraction_principles": GLOBAL_EXTRACTION_PRINCIPLES,
        "negation_guardrails": NEGATION_GUARDRAILS,
        "category_rules": optimized_rules,
        "recommended_prompt_block": build_prompt_block(optimized_rules),
        "recommended_next_step": build_next_step(status_counts),
        "usable_training_record_count": len(usable_records),
        "review_record_count": len(review_records),
        "guardrail_record_count": len(guardrail_records),
    }

    return pack


def build_category_rules(category_counts, keyword_hits, example_phrases):
    rules = {}

    for category in sorted(category_counts.keys()):
        keywords = CATEGORY_KEYWORDS.get(category, [])
        top_hits = keyword_hits.get(category, Counter()).most_common(20)
        examples = example_phrases.get(category, [])[:12]

        rule = {
            "category": category,
            "record_count": category_counts[category],
            "primary_goal": category_goal(category),
            "optimized_instruction": optimized_instruction(category),
            "trigger_terms_to_prioritize": keywords,
            "observed_trigger_hits": dict(top_hits),
            "example_phrases_found_in_training_data": examples,
            "false_positive_guardrail": false_positive_guardrail(category),
        }

        rules[category] = rule

    return rules


def category_goal(category):
    goals = {
        "FOLLOWUP_DECISION": "Capture evidence that the provider made a follow-up or return-care decision.",
        "DIAGNOSIS": "Capture assessment/impression evidence supporting active diagnoses addressed today.",
        "CHRONIC_ILLNESS": "Capture evidence that chronic conditions were assessed, monitored, treated, or affected management.",
        "MEDICATION_MANAGEMENT": "Capture medication starts, stops, refills, dose changes, continuation, or medication risk decisions.",
        "TEST_ORDERING": "Capture diagnostic tests, imaging, labs, cultures, audiograms, or other studies ordered or planned.",
        "IMAGING_REVIEW": "Capture imaging or diagnostic result review, especially when it affects assessment or plan.",
        "DATA_REVIEW": "Capture review of external records, labs, notes, studies, or independent data interpretation.",
        "RISK_DISCUSSION": "Capture counseling, risks, benefits, alternatives, consent, or complication discussions.",
        "PROCEDURE_PLANNING": "Capture planned, recommended, scheduled, or discussed procedures.",
        "INDEPENDENT_HISTORIAN": "Capture evidence that history came from someone other than the patient.",
        "EXACERBATION": "Capture worsening, flare, progression, persistence, or failure to improve.",
    }

    return goals.get(category, "Capture concise source evidence supporting this MDM category.")


def optimized_instruction(category):
    instructions = {
        "FOLLOWUP_DECISION": (
            "Search beyond explicit 'follow up' wording. Capture return intervals, recheck plans, "
            "post-test follow-up, post-treatment follow-up, and phrases such as RTC, return PRN, "
            "see back, re-evaluate, or follow-up after imaging/procedure/medication trial."
        ),
        "DIAGNOSIS": (
            "Search the assessment, impression, diagnosis list, and plan. Capture diagnosis evidence "
            "when the condition is assessed, treated, monitored, ruled in, ruled out, or linked to a plan."
        ),
        "CHRONIC_ILLNESS": (
            "Capture chronic condition management even when the wording is brief. Evidence may include "
            "stable/worsening status, continuation of therapy, monitoring, surveillance, or management decisions."
        ),
        "MEDICATION_MANAGEMENT": (
            "Capture medication decisions including start, stop, continue, refill, dose adjustment, medication trial, "
            "antibiotics, steroids, sprays, drops, rinses, pain control, and medication counseling."
        ),
        "TEST_ORDERING": (
            "Capture tests ordered or planned, including imaging, cultures, audiograms, labs, pathology, or referrals "
            "for diagnostic testing. Include evidence when testing is deferred with a documented rationale."
        ),
        "IMAGING_REVIEW": (
            "Capture imaging review even if the phrase is short. Include CT/MRI/ultrasound/X-ray review, "
            "comparison with prior imaging, or imaging findings that affect the plan."
        ),
        "DATA_REVIEW": (
            "Capture review of outside records, prior notes, test results, labs, pathology, imaging reports, "
            "or independent interpretation of data."
        ),
        "RISK_DISCUSSION": (
            "Capture risk discussion when the note documents risks, benefits, alternatives, complications, "
            "consent, counseling, precautions, or shared decision-making."
        ),
        "PROCEDURE_PLANNING": (
            "Capture procedure planning when a procedure is recommended, discussed, scheduled, deferred, "
            "or considered. Include scope, biopsy, debridement, injection, cautery, surgery, or in-office procedures."
        ),
        "INDEPENDENT_HISTORIAN": (
            "Capture independent historian evidence when a family member, caregiver, spouse, parent, or other person "
            "provides or supplements the history."
        ),
        "EXACERBATION": (
            "Capture worsening, persistent, recurrent, acute flare, progression, or failure-to-improve language. "
            "Do not require the word exacerbation if the clinical meaning is present."
        ),
    }

    return instructions.get(
        category,
        "Search the full note for concise evidence supporting this category. Preserve exact wording and avoid unsupported inference."
    )


def false_positive_guardrail(category):
    guardrails = {
        "FOLLOWUP_DECISION": (
            "Do not count generic patient education alone as follow-up unless a return plan, interval, recheck, "
            "or contingency plan is documented."
        ),
        "DIAGNOSIS": (
            "Do not treat denied symptoms or normal findings as active diagnoses unless the note explicitly links them "
            "to assessment, monitoring, or rule-out reasoning."
        ),
        "CHRONIC_ILLNESS": (
            "Do not count past medical history alone unless the condition is addressed, monitored, treated, or affects today's plan."
        ),
        "MEDICATION_MANAGEMENT": (
            "Do not count a medication list alone unless the note documents a decision to start, stop, continue, refill, "
            "adjust, prescribe, or counsel about medication."
        ),
        "TEST_ORDERING": (
            "Do not count historical test results as new test ordering unless the note documents a new order, plan, "
            "or decision to defer testing."
        ),
        "IMAGING_REVIEW": (
            "Do not count an imaging order as imaging review unless the provider reviewed or interpreted imaging/results."
        ),
        "DATA_REVIEW": (
            "Do not count patient-reported history alone as data review unless external records, tests, notes, or results were reviewed."
        ),
        "RISK_DISCUSSION": (
            "Do not infer risk discussion from the existence of a procedure alone. Look for counseling, risks, benefits, alternatives, or consent."
        ),
        "PROCEDURE_PLANNING": (
            "Do not count completed physical exam maneuvers as procedure planning unless a procedure is planned, discussed, scheduled, or performed."
        ),
        "INDEPENDENT_HISTORIAN": (
            "Do not infer independent historian from patient age alone. Require wording showing another person provided history."
        ),
        "EXACERBATION": (
            "Do not count chronic disease history as exacerbation unless worsening, flare, acute change, recurrence, or persistence is documented."
        ),
    }

    return guardrails.get(
        category,
        "Do not infer evidence that is not explicitly supported by the note."
    )


def build_prompt_block(category_rules):
    lines = []

    lines.append("Evidence Extraction Optimization Prompt Block")
    lines.append("")
    lines.append("Use these rules when extracting evidence for MDM support:")
    lines.append("")

    lines.append("Global Rules:")
    for rule in GLOBAL_EXTRACTION_PRINCIPLES:
        lines.append(f"- {rule}")

    lines.append("")
    lines.append("Negation / Normal-Finding Guardrails:")
    for rule in NEGATION_GUARDRAILS:
        lines.append(f"- {rule}")

    lines.append("")
    lines.append("Category-Specific Rules:")

    for category, rule in category_rules.items():
        lines.append("")
        lines.append(f"{category}:")
        lines.append(f"- Goal: {rule['primary_goal']}")
        lines.append(f"- Extraction instruction: {rule['optimized_instruction']}")
        lines.append(f"- Guardrail: {rule['false_positive_guardrail']}")

        triggers = rule.get("trigger_terms_to_prioritize", [])
        if triggers:
            lines.append(f"- Prioritize trigger terms: {', '.join(triggers)}")

    return "\n".join(lines)


def build_next_step(status_counts):
    usable = status_counts.get("TRAINING_USABLE", 0)
    review = status_counts.get("REVIEW_QUEUE", 0)

    if usable >= 25:
        return (
            "Proceed to Script 126 evidence extraction benchmark after applying or testing these optimized rules. "
            "There are enough usable training examples to measure improvement."
        )

    if review >= 10:
        return (
            "Adjudicate review-queue examples before benchmarking. The confirmed training set may be too small "
            "unless likely true failures are included."
        )

    return (
        "Proceed cautiously. Use confirmed and likely true failures only, then benchmark immediately with Script 126."
    )


def write_text_report(pack):
    lines = []

    lines.append("Evidence Prompt Optimization Pack")
    lines.append("=" * 100)
    lines.append("")
    lines.append(f"Generated:              {pack['generated']}")
    lines.append(f"Project Root:           {pack['project_root']}")
    lines.append(f"Total Loaded Records:   {pack['total_loaded_records']}")
    lines.append(f"Usable Training Records:{pack['usable_training_record_count']}")
    lines.append(f"Review Records:         {pack['review_record_count']}")
    lines.append(f"Guardrail Records:      {pack['guardrail_record_count']}")
    lines.append("")

    lines.append("Input Files")
    lines.append("-" * 100)
    for item in pack["input_files"]:
        lines.append(f"{item['records']:>5} records  {item['path']}")
    lines.append("")

    lines.append("Status Counts")
    lines.append("-" * 100)
    for status, count in sorted(pack["status_counts"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"{status:<30} {count}")
    lines.append("")

    lines.append("Category Counts")
    lines.append("-" * 100)
    for category, count in sorted(pack["category_counts"].items(), key=lambda x: x[1], reverse=True):
        lines.append(f"{category:<30} {count}")
    lines.append("")

    lines.append("Global Extraction Principles")
    lines.append("-" * 100)
    for rule in pack["global_extraction_principles"]:
        lines.append(f"- {rule}")
    lines.append("")

    lines.append("Negation Guardrails")
    lines.append("-" * 100)
    for rule in pack["negation_guardrails"]:
        lines.append(f"- {rule}")
    lines.append("")

    lines.append("Category-Specific Optimized Rules")
    lines.append("-" * 100)

    for category, rule in pack["category_rules"].items():
        lines.append("")
        lines.append(category)
        lines.append("~" * len(category))
        lines.append(f"Record Count: {rule['record_count']}")
        lines.append("")
        lines.append(f"Goal: {rule['primary_goal']}")
        lines.append("")
        lines.append(f"Optimized Instruction: {rule['optimized_instruction']}")
        lines.append("")
        lines.append(f"Guardrail: {rule['false_positive_guardrail']}")
        lines.append("")

        lines.append("Trigger Terms To Prioritize:")
        for trigger in rule["trigger_terms_to_prioritize"]:
            lines.append(f"- {trigger}")

        lines.append("")
        lines.append("Observed Trigger Hits:")
        if rule["observed_trigger_hits"]:
            for trigger, count in rule["observed_trigger_hits"].items():
                lines.append(f"- {trigger}: {count}")
        else:
            lines.append("- None detected")

        lines.append("")
        lines.append("Example Phrases Found In Training Data:")
        if rule["example_phrases_found_in_training_data"]:
            for phrase in rule["example_phrases_found_in_training_data"]:
                lines.append(f"- {phrase}")
        else:
            lines.append("- None captured")

    lines.append("")
    lines.append("Recommended Prompt Block")
    lines.append("-" * 100)
    lines.append(pack["recommended_prompt_block"])
    lines.append("")

    lines.append("Recommended Next Step")
    lines.append("-" * 100)
    lines.append(pack["recommended_next_step"])
    lines.append("")

    OUTPUT_TXT.write_text("\n".join(lines), encoding="utf-8")


def main():
    print("")
    print("Evidence Prompt Optimization")
    print("=" * 100)
    print(f"Project Root: {PROJECT_ROOT}")
    print(f"Training Dir: {TRAINING_DIR}")
    print("")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    loaded_files = load_training_records()

    if not loaded_files:
        print("No training dataset JSON files were found.")
        print("")
        print("Expected folder:")
        print(f"  {TRAINING_DIR}")
        print("")
        return

    pack = build_optimization_pack(loaded_files)

    with OUTPUT_JSON.open("w", encoding="utf-8") as f:
        json.dump(pack, f, indent=2, ensure_ascii=False)

    write_text_report(pack)

    print("Input Files")
    print("-" * 100)
    for item in pack["input_files"]:
        print(f"{item['records']:>5} records  {item['path']}")

    print("")
    print("Status Counts")
    print("-" * 100)
    for status, count in sorted(pack["status_counts"].items(), key=lambda x: x[1], reverse=True):
        print(f"{status:<30} {count}")

    print("")
    print("Category Counts")
    print("-" * 100)
    for category, count in sorted(pack["category_counts"].items(), key=lambda x: x[1], reverse=True):
        print(f"{category:<30} {count}")

    print("")
    print("Saved:")
    print(f"  {OUTPUT_JSON}")
    print(f"  {OUTPUT_TXT}")
    print("")
    print("Open with:")
    print(f'notepad "{OUTPUT_TXT}"')
    print("")


if __name__ == "__main__":
    main()