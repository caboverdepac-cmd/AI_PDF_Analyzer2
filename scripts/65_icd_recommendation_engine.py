import json
import re
import sqlite3
import urllib.request
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "database" / "coding_knowledge_base.sqlite"
INPUT_NOTE = PROJECT_ROOT / "input" / "notes" / "test_note_001.txt"
OUTPUT_DIR = PROJECT_ROOT / "output" / "icd_recommendations"

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3.1:8b"

TOP_CANDIDATES = 15

SECTION_HEADER_STOPWORDS = {
    "treatment",
    "plan",
    "orders",
    "follow up",
    "follow-up",
    "procedure",
    "procedures",
    "medications",
    "recommendations",
    "return",
    "instructions",
    "diagnostic tests",
    "assessment",
    "impression",
}

COMMON_DIAGNOSIS_ALIASES = {
    "nasal congestion": ["nasal congestion", "r09.81"],
    "nasal obstruction": ["nasal obstruction", "other specified disorders of nose and nasal sinuses", "j34.89"],
    "postnasal drip": ["postnasal drip", "r09.82"],
    "dysphonia": ["dysphonia", "r49.0"],
    "hoarseness": ["hoarseness", "dysphonia", "r49.0"],
    "allergic rhinitis due to pollen": ["allergic rhinitis due to pollen", "j30.1"],
    "allergic rhinitis": ["allergic rhinitis, unspecified", "j30.9"],
    "chronic rhinitis": ["chronic rhinitis", "j31.0"],
    "deviated septum": ["deviated nasal septum", "j34.2"],
    "chronic sinusitis": ["chronic sinusitis"],
    "nasal polyps": ["nasal polyps"],
    "eustachian tube dysfunction": ["eustachian tube", "h69"],
    "epistaxis": ["epistaxis", "r04.0"],
}


def normalize_text(text):
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s\.]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def normalize_icd_code(code):
    code = code.strip().upper().replace(".", "")

    if len(code) > 3:
        return code[:3] + "." + code[3:]

    return code


def extract_icd_code_from_text(text):
    match = re.search(r"\b([A-TV-Z][0-9][0-9A-Z](?:\.?[0-9A-Z]{1,4})?)\b", text.upper())
    if not match:
        return None

    return normalize_icd_code(match.group(1))


def clean_diagnosis_text(text):
    text = text.strip()
    text = re.sub(r"\s*-\s*[A-TV-Z][0-9][0-9A-Z](?:\.?[0-9A-Z]{1,4})?\s*", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\([Pp]rimary\)", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" -:;,")


def is_section_header_or_noise(text):
    clean = normalize_text(text).strip(". ")

    if not clean:
        return True

    if clean in SECTION_HEADER_STOPWORDS:
        return True

    if len(clean.split()) == 1 and clean in SECTION_HEADER_STOPWORDS:
        return True

    if len(clean) < 3:
        return True

    return False


def extract_assessment_diagnoses(note_text):
    diagnoses = []

    patterns = [
        r"assessment\s*(?:and\s*plan)?\s*[:\-]?(.*?)(?:\n\s*\n|^\s*plan\s*:|^\s*procedure\s*:|^\s*orders\s*:|$)",
        r"diagnoses\s*[:\-]?(.*?)(?:\n\s*\n|^\s*plan\s*:|^\s*procedure\s*:|^\s*orders\s*:|$)",
        r"impression\s*[:\-]?(.*?)(?:\n\s*\n|^\s*plan\s*:|^\s*procedure\s*:|^\s*orders\s*:|$)",
    ]

    for pattern in patterns:
        match = re.search(pattern, note_text, re.IGNORECASE | re.DOTALL | re.MULTILINE)

        if match:
            block = match.group(1)
            lines = block.splitlines()

            for line in lines:
                clean_line = line.strip()
                clean_line = re.sub(r"^\d+[\.\)]\s*", "", clean_line)
                clean_line = re.sub(r"^[-*]\s*", "", clean_line)
                clean_line = clean_line.strip(" -:;")

                if is_section_header_or_noise(clean_line):
                    continue

                documented_code = extract_icd_code_from_text(clean_line)
                diagnosis_text = clean_diagnosis_text(clean_line)

                if is_section_header_or_noise(diagnosis_text):
                    continue

                diagnoses.append({
                    "raw": clean_line,
                    "diagnosis": diagnosis_text,
                    "documented_code": documented_code,
                    "source": "assessment"
                })

            if diagnoses:
                break

    if not diagnoses:
        fallback_terms = [
            "allergic rhinitis due to pollen",
            "chronic rhinitis",
            "allergic rhinitis",
            "nasal obstruction",
            "nasal congestion",
            "deviated septum",
            "chronic sinusitis",
            "acute sinusitis",
            "nasal polyps",
            "postnasal drip",
            "dysphagia",
            "dysphonia",
            "hoarseness",
            "hearing loss",
            "tinnitus",
            "otitis media",
            "otitis externa",
            "cerumen impaction",
            "epistaxis",
            "tonsillitis",
            "sleep apnea",
            "eustachian tube dysfunction",
        ]

        note_norm = normalize_text(note_text)

        for term in fallback_terms:
            if term in note_norm:
                diagnoses.append({
                    "raw": term,
                    "diagnosis": term,
                    "documented_code": None,
                    "source": "fallback_term"
                })

    diagnoses = suppress_broader_duplicate_diagnoses(diagnoses)

    seen = set()
    unique = []

    for item in diagnoses:
        key = normalize_text(item["diagnosis"])
        code_key = item["documented_code"] or ""

        combined = f"{key}|{code_key}"

        if key and combined not in seen:
            seen.add(combined)
            unique.append(item)

    return unique


def suppress_broader_duplicate_diagnoses(diagnoses):
    normalized_items = [
        {
            **item,
            "norm": normalize_text(item["diagnosis"])
        }
        for item in diagnoses
    ]

    suppress = set()

    for i, item in enumerate(normalized_items):
        for j, other in enumerate(normalized_items):
            if i == j:
                continue

            item_norm = item["norm"]
            other_norm = other["norm"]

            if not item_norm or not other_norm:
                continue

            if item_norm == other_norm:
                continue

            if item_norm in other_norm and len(other_norm) > len(item_norm):
                suppress.add(i)

            if item_norm == "hoarseness" and other_norm == "dysphonia":
                suppress.add(i)

            if item_norm == "allergic rhinitis" and "allergic rhinitis due to pollen" in other_norm:
                suppress.add(i)

    return [
        item
        for index, item in enumerate(diagnoses)
        if index not in suppress
    ]


def diagnosis_keywords(diagnosis):
    stopwords = {
        "the", "and", "or", "of", "with", "without", "to", "for", "in",
        "on", "by", "a", "an", "unspecified", "other", "history",
        "follow", "up", "status", "post", "primary", "due"
    }

    words = normalize_text(diagnosis).split()
    words = [w for w in words if len(w) >= 3 and w not in stopwords]
    return words


def get_code_record(conn, code):
    cur = conn.cursor()

    cur.execute("""
        SELECT code, description, chapter
        FROM icd10_codes
        WHERE code = ?
        LIMIT 1
    """, (code,))

    row = cur.fetchone()

    if row:
        return {
            "code": row[0],
            "description": row[1],
            "chapter": row[2],
            "score": 250,
            "reason": "Direct/documented ICD code match"
        }

    return None


def add_candidate(candidates, candidate):
    code = candidate["code"]

    if code not in candidates or candidate["score"] > candidates[code]["score"]:
        candidates[code] = candidate


def search_icd_candidates(conn, diagnosis, documented_code=None, limit=TOP_CANDIDATES):
    candidates = {}

    if documented_code:
        documented = get_code_record(conn, documented_code)
        if documented:
            documented["reason"] = "Documented ICD code found in note"
            add_candidate(candidates, documented)

    cur = conn.cursor()
    diagnosis_norm = normalize_text(diagnosis)

    alias_terms = [diagnosis]

    for alias_key, aliases in COMMON_DIAGNOSIS_ALIASES.items():
        if alias_key in diagnosis_norm:
            alias_terms.extend(aliases)

    for term in alias_terms:
        term = term.strip()

        if not term:
            continue

        possible_code = extract_icd_code_from_text(term)

        if possible_code:
            code_record = get_code_record(conn, possible_code)

            if code_record:
                code_record["score"] = max(code_record["score"], 240)
                code_record["reason"] = "Alias/direct ICD match"
                add_candidate(candidates, code_record)

            continue

        like_phrase = f"%{term}%"

        cur.execute("""
            SELECT code, description, chapter
            FROM icd10_codes
            WHERE description LIKE ?
            LIMIT 75
        """, (like_phrase,))

        for code, description, chapter in cur.fetchall():
            score = 100
            desc_norm = normalize_text(description)

            if diagnosis_norm == desc_norm:
                score += 100

            if term.lower() == description.lower():
                score += 90

            if "unspecified" in desc_norm:
                score -= 5

            if "other specified" in desc_norm:
                score -= 3

            if code.startswith(("J", "H", "R")):
                score += 5

            add_candidate(candidates, {
                "code": code,
                "description": description,
                "chapter": chapter,
                "score": score,
                "reason": "Phrase or alias match"
            })

    keywords = diagnosis_keywords(diagnosis)

    for keyword in keywords:
        like_keyword = f"%{keyword}%"

        cur.execute("""
            SELECT code, description, chapter
            FROM icd10_codes
            WHERE description LIKE ?
            LIMIT 100
        """, (like_keyword,))

        for code, description, chapter in cur.fetchall():
            desc_norm = normalize_text(description)
            score = 0

            for kw in keywords:
                if kw in desc_norm:
                    score += 15

            if "unspecified" in desc_norm:
                score -= 5

            if "other specified" in desc_norm:
                score -= 3

            if code.startswith(("J", "H", "R")):
                score += 5

            add_candidate(candidates, {
                "code": code,
                "description": description,
                "chapter": chapter,
                "score": score,
                "reason": "Keyword match"
            })

    ranked = sorted(
        candidates.values(),
        key=lambda x: x["score"],
        reverse=True
    )

    return ranked[:limit]


def ollama_choose_best(diagnosis, documented_code, candidates):
    if not candidates:
        return None

    if documented_code:
        return {
            "recommended_code": documented_code,
            "confidence": 1.0,
            "reason": "ICD code was already documented next to the diagnosis in the note."
        }

    top = candidates[0]

    if top["score"] >= 220:
        return {
            "recommended_code": top["code"],
            "confidence": 1.0,
            "reason": top["reason"]
        }

    candidate_text = "\n".join(
        [
            f"{idx + 1}. {c['code']} - {c['description']}"
            for idx, c in enumerate(candidates)
        ]
    )

    prompt = f"""
You are a medical coding assistant.

Choose the best ICD-10-CM code for the documented diagnosis.

Diagnosis:
{diagnosis}

Candidate ICD-10-CM codes:
{candidate_text}

Return only JSON in this exact format:
{{
  "recommended_code": "CODE",
  "confidence": 0.0,
  "reason": "brief explanation"
}}

Rules:
- Choose only from the candidate list.
- Prefer the most specific code that matches the diagnosis.
- Do not invent codes.
- If the diagnosis already clearly matches a symptom code, choose that symptom code.
- If no candidate is a good match, choose the closest code and lower the confidence.
"""

    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False
    }

    data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(
        OLLAMA_URL,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))

        text = result.get("response", "").strip()
        json_match = re.search(r"\{.*\}", text, re.DOTALL)

        if not json_match:
            return None

        return json.loads(json_match.group(0))

    except Exception:
        return None


def recommend_for_diagnosis(conn, diagnosis_item):
    diagnosis = diagnosis_item["diagnosis"]
    documented_code = diagnosis_item.get("documented_code")

    candidates = search_icd_candidates(conn, diagnosis, documented_code=documented_code)
    ollama_result = ollama_choose_best(diagnosis, documented_code, candidates)

    if ollama_result:
        selected_code = normalize_icd_code(ollama_result.get("recommended_code", ""))

        for candidate in candidates:
            if candidate["code"] == selected_code:
                return {
                    "raw": diagnosis_item["raw"],
                    "diagnosis": diagnosis,
                    "documented_code": documented_code,
                    "recommended_code": selected_code,
                    "description": candidate["description"],
                    "chapter": candidate["chapter"],
                    "confidence": ollama_result.get("confidence", 0.0),
                    "reason": ollama_result.get("reason", ""),
                    "method": "documented_code_or_ollama_selection",
                    "candidates": candidates
                }

    if candidates:
        top = candidates[0]
        confidence = min(max(top["score"] / 250, 0.25), 0.95)

        return {
            "raw": diagnosis_item["raw"],
            "diagnosis": diagnosis,
            "documented_code": documented_code,
            "recommended_code": top["code"],
            "description": top["description"],
            "chapter": top["chapter"],
            "confidence": confidence,
            "reason": top["reason"],
            "method": "sqlite_ranked_fallback",
            "candidates": candidates
        }

    return {
        "raw": diagnosis_item["raw"],
        "diagnosis": diagnosis,
        "documented_code": documented_code,
        "recommended_code": None,
        "description": None,
        "chapter": None,
        "confidence": 0.0,
        "reason": "No ICD candidates found",
        "method": "no_match",
        "candidates": []
    }


def deduplicate_recommendations(recommendations):
    best_by_code = {}

    for rec in recommendations:
        code = rec.get("recommended_code")

        if not code:
            continue

        if code not in best_by_code:
            best_by_code[code] = rec
            continue

        existing = best_by_code[code]

        if rec.get("documented_code") and not existing.get("documented_code"):
            best_by_code[code] = rec
            continue

        if len(rec.get("diagnosis", "")) > len(existing.get("diagnosis", "")):
            best_by_code[code] = rec

    return list(best_by_code.values())


def write_report(note_path, diagnoses, recommendations):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = OUTPUT_DIR / f"icd_recommendations_{timestamp}.txt"

    with report_path.open("w", encoding="utf-8") as f:
        f.write("ICD-10-CM Recommendation Report\n")
        f.write("=" * 100 + "\n\n")
        f.write(f"Note file: {note_path}\n")
        f.write(f"Database:  {DB_PATH}\n")
        f.write(f"Model:     {OLLAMA_MODEL}\n")
        f.write(f"Created:   {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        f.write("Extracted Diagnoses\n")
        f.write("-" * 100 + "\n")

        if diagnoses:
            for item in diagnoses:
                if item.get("documented_code"):
                    f.write(f"- {item['diagnosis']} [{item['documented_code']}]\n")
                else:
                    f.write(f"- {item['diagnosis']}\n")
        else:
            f.write("No diagnoses extracted.\n")

        f.write("\nFinal Recommendations\n")
        f.write("-" * 100 + "\n\n")

        for rec in recommendations:
            f.write(f"Raw line:         {rec['raw']}\n")
            f.write(f"Diagnosis:        {rec['diagnosis']}\n")
            f.write(f"Documented ICD:   {rec['documented_code']}\n")
            f.write(f"Recommended ICD:  {rec['recommended_code']}\n")
            f.write(f"Description:      {rec['description']}\n")
            f.write(f"Confidence:       {rec['confidence']}\n")
            f.write(f"Method:           {rec['method']}\n")
            f.write(f"Reason:           {rec['reason']}\n")
            f.write("\nTop Candidates:\n")

            for candidate in rec["candidates"][:10]:
                f.write(
                    f"  {candidate['code']:<10} "
                    f"{candidate['description']} "
                    f"(score {candidate['score']})\n"
                )

            f.write("\n" + "-" * 100 + "\n\n")

    return report_path


def main():
    print()
    print("ICD-10-CM Recommendation Engine")
    print("=" * 100)
    print(f"Database: {DB_PATH}")
    print(f"Input:    {INPUT_NOTE}")
    print()

    if not DB_PATH.exists():
        print("ERROR: Database not found.")
        print(DB_PATH)
        return

    if not INPUT_NOTE.exists():
        print("ERROR: Input note not found.")
        print(INPUT_NOTE)
        return

    note_text = INPUT_NOTE.read_text(encoding="utf-8", errors="replace")
    diagnoses = extract_assessment_diagnoses(note_text)

    print("Extracted diagnoses:")
    print("-" * 100)

    if diagnoses:
        for item in diagnoses:
            if item.get("documented_code"):
                print(f"- {item['diagnosis']} [{item['documented_code']}]")
            else:
                print(f"- {item['diagnosis']}")
    else:
        print("No diagnoses found.")

    print()

    conn = sqlite3.connect(DB_PATH)

    try:
        recommendations = []

        for diagnosis_item in diagnoses:
            print(f"Recommending ICD for: {diagnosis_item['diagnosis']}")
            rec = recommend_for_diagnosis(conn, diagnosis_item)
            recommendations.append(rec)

            print(
                f"  {rec['recommended_code']} | "
                f"{rec['description']} | "
                f"confidence {rec['confidence']}"
            )

        final_recommendations = deduplicate_recommendations(recommendations)

    finally:
        conn.close()

    print()
    print("Final deduplicated ICD recommendations:")
    print("-" * 100)

    for rec in final_recommendations:
        print(f"{rec['recommended_code']:<10} {rec['description']}")

    report_path = write_report(INPUT_NOTE, diagnoses, final_recommendations)

    print()
    print("ICD recommendation complete.")
    print("=" * 100)
    print("Report saved:")
    print(report_path)
    print()


if __name__ == "__main__":
    main()