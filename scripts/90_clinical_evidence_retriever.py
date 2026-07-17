from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "output"
PUBMED_PROFILE_DIR = OUTPUT_DIR / "pubmed_profiles"
EVIDENCE_PACKET_DIR = OUTPUT_DIR / "evidence_packets"

EVIDENCE_PACKET_DIR.mkdir(parents=True, exist_ok=True)

CHROMA_PATH = Path(
    r"D:\AIChartAudit\pubmed\chroma"
)

CHROMA_COLLECTION = "pubmed_ent"

RESULTS_PER_QUERY = 25
FINAL_ARTICLES_PER_TOPIC = 25


REVIEW_KEYWORDS = [
    "review",
    "systematic review",
    "meta-analysis",
    "meta analysis",
    "guideline",
    "clinical practice guideline",
    "consensus",
    "position statement",
    "evidence-based",
    "evidence based",
]


LOW_VALUE_TITLE_KEYWORDS = [
    "case report",
    "letter",
    "comment",
    "editorial",
]


def now_timestamp() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def load_json(path: Path) -> dict:
    return json.loads(
        path.read_text(
            encoding="utf-8"
        )
    )


def save_json(path: Path, payload: dict) -> None:
    path.write_text(
        json.dumps(
            payload,
            indent=4
        ),
        encoding="utf-8"
    )


def newest_profile(note_name: str | None = None) -> Path | None:
    profiles = list(
        PUBMED_PROFILE_DIR.glob(
            "*_pubmed_profile.json"
        )
    )

    if note_name:
        note_name = Path(
            note_name
        ).stem.lower()

        filtered = [
            p
            for p in profiles
            if note_name in p.name.lower()
        ]

        if filtered:
            profiles = filtered

    if not profiles:
        return None

    return max(
        profiles,
        key=lambda p: p.stat().st_mtime
    )


def resolve_profile(value: str) -> Path:
    path = Path(value)

    if path.exists():
        return path.resolve()

    profile = newest_profile(value)

    if not profile:
        raise FileNotFoundError(
            f"No profile found for {value}"
        )

    return profile


def normalize_text(value) -> str:
    if value is None:
        return ""

    value = str(value)
    value = value.replace("\n", " ")
    value = value.replace("\r", " ")
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def parse_year(value) -> int | None:
    if value is None:
        return None

    text = str(value)

    match = re.search(
        r"\b(19\d{2}|20\d{2})\b",
        text
    )

    if not match:
        return None

    try:
        return int(match.group(1))
    except Exception:
        return None


def year_boost(year: int | None) -> int:
    if not year:
        return 0

    if year >= 2020:
        return 10

    if year >= 2015:
        return 7

    if year >= 2010:
        return 5

    if year >= 2000:
        return 2

    return 0


def review_boost(title: str, publication_type: str | None = None) -> tuple[int, str | None]:
    combined = (
        f"{title or ''} {publication_type or ''}"
    ).lower()

    for keyword in REVIEW_KEYWORDS:
        if keyword in combined:
            return 18, keyword

    return 0, None


def low_value_penalty(title: str) -> tuple[int, str | None]:
    title_l = (
        title or ""
    ).lower()

    for keyword in LOW_VALUE_TITLE_KEYWORDS:
        if keyword in title_l:
            return -8, keyword

    return 0, None


def distance_to_similarity(distance) -> float | None:
    if distance is None:
        return None

    try:
        distance = float(distance)
    except Exception:
        return None

    return round(
        1.0 / (1.0 + distance),
        6
    )


def article_identity(
    pmid: str | None,
    title: str | None,
    doc_id: str | None,
) -> str:
    if pmid:
        return f"pmid:{pmid}"

    if title:
        return f"title:{title.lower()}"

    return f"id:{doc_id}"


def extract_abstract_from_document(document: str) -> str | None:
    if not document:
        return None

    match = re.search(
        r"Abstract:\s*(.*)",
        document,
        flags=re.I | re.S
    )

    if match:
        return normalize_text(
            match.group(1)
        )

    return normalize_text(document)


def build_query_text(label: str, search_terms: list[str]) -> str:
    clean_terms = [
        normalize_text(term)
        for term in search_terms
        if normalize_text(term)
    ]

    if clean_terms:
        return ". ".join(
            [label] + clean_terms
        )

    return label


def connect_collection():
    try:
        import chromadb
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "chromadb is not installed in this environment. "
            "Run: pip install chromadb"
        ) from exc

    if not CHROMA_PATH.exists():
        raise FileNotFoundError(
            f"Chroma path not found: {CHROMA_PATH}"
        )

    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH)
    )

    collection = client.get_collection(
        CHROMA_COLLECTION
    )

    return collection


def query_collection(
    collection,
    query_text: str,
    n_results: int,
):
    return collection.query(
        query_texts=[
            query_text
        ],
        n_results=n_results,
        include=[
            "documents",
            "metadatas",
            "distances",
        ],
    )


def normalize_chroma_results(raw_results: dict) -> list[dict]:
    ids = (
        raw_results.get("ids")
        or [[]]
    )[0]

    documents = (
        raw_results.get("documents")
        or [[]]
    )[0]

    metadatas = (
        raw_results.get("metadatas")
        or [[]]
    )[0]

    distances = (
        raw_results.get("distances")
        or [[]]
    )[0]

    rows = []

    for index, doc_id in enumerate(ids):
        metadata = {}

        if index < len(metadatas) and metadatas[index]:
            metadata = metadatas[index]

        document = ""

        if index < len(documents) and documents[index]:
            document = documents[index]

        distance = None

        if index < len(distances):
            distance = distances[index]

        title = normalize_text(
            metadata.get("title")
        )

        pmid = normalize_text(
            metadata.get("pmid")
        )

        journal = normalize_text(
            metadata.get("journal")
        )

        raw_year = metadata.get("year")

        year = parse_year(
            raw_year
        )

        abstract = extract_abstract_from_document(
            document
        )

        rows.append(
            {
                "id": doc_id,
                "pmid": pmid or None,
                "year": year,
                "journal": journal or None,
                "title": title or None,
                "abstract": abstract or None,
                "document": document,
                "distance": distance,
                "semantic_similarity": distance_to_similarity(
                    distance
                ),
                "metadata": metadata,
            }
        )

    return rows


def rerank_article(
    article: dict,
) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []

    similarity = article.get(
        "semantic_similarity"
    )

    if similarity is not None:
        semantic_score = similarity * 100
        score += semantic_score
        reasons.append(
            f"semantic similarity: {similarity}"
        )

    year = article.get("year")
    yb = year_boost(year)

    if yb:
        score += yb
        reasons.append(
            f"year boost: {year}"
        )

    rb, rb_reason = review_boost(
        article.get("title") or "",
        str(
            article.get("metadata", {}).get(
                "publication_type",
                ""
            )
        ),
    )

    if rb:
        score += rb
        reasons.append(
            f"evidence-type boost: {rb_reason}"
        )

    penalty, penalty_reason = low_value_penalty(
        article.get("title") or ""
    )

    if penalty:
        score += penalty
        reasons.append(
            f"low-value title penalty: {penalty_reason}"
        )

    return round(score, 4), reasons


def search_topic_semantic(
    collection,
    label: str,
    search_terms: list[str],
) -> dict:
    query_text = build_query_text(
        label,
        search_terms,
    )

    raw_results = query_collection(
        collection=collection,
        query_text=query_text,
        n_results=RESULTS_PER_QUERY,
    )

    articles = normalize_chroma_results(
        raw_results
    )

    seen = set()
    final_articles = []

    for article in articles:
        identity = article_identity(
            article.get("pmid"),
            article.get("title"),
            article.get("id"),
        )

        if identity in seen:
            continue

        seen.add(identity)

        final_score, reasons = rerank_article(
            article
        )

        final_articles.append(
            {
                "score": final_score,
                "semantic_similarity": article.get(
                    "semantic_similarity"
                ),
                "distance": article.get("distance"),
                "pmid": article.get("pmid"),
                "year": article.get("year"),
                "journal": article.get("journal"),
                "title": article.get("title"),
                "abstract": article.get("abstract"),
                "ranking_reasons": reasons,
            }
        )

    final_articles.sort(
        key=lambda x: (
            x.get("score") or 0,
            x.get("year") or 0,
        ),
        reverse=True,
    )

    return {
        "topic": label,
        "query_text": query_text,
        "search_terms": search_terms,
        "articles_found": len(final_articles),
        "top_articles": final_articles[
            :FINAL_ARTICLES_PER_TOPIC
        ],
    }


def should_skip_procedure_topic(procedure: dict) -> bool:
    cpt = str(
        procedure.get("cpt") or ""
    ).strip()

    try:
        cpt_int = int(cpt)
    except Exception:
        return False

    return 99202 <= cpt_int <= 99499


def build_evidence_packet(profile: dict):
    collection = connect_collection()

    packet = {
        "note_name":
            profile.get("note_name"),

        "source_profile":
            profile.get("source_manifest"),

        "retrieval_method":
            "local_pubmed_chroma_semantic_retrieval",

        "chroma_path":
            str(CHROMA_PATH),

        "chroma_collection":
            CHROMA_COLLECTION,

        "coding_summary":
            profile.get(
                "coding_summary",
                {}
            ),

        "evidence_topics":
            [],

        "guardrails":
            profile.get(
                "guardrails",
                {}
            ),

        "timestamp":
            now_timestamp(),
    }

    conditions = (
        profile
        .get(
            "clinical_profile",
            {}
        )
        .get(
            "conditions",
            []
        )
    )

    procedures = (
        profile
        .get(
            "clinical_profile",
            {}
        )
        .get(
            "procedures",
            []
        )
    )

    for condition in conditions:
        label = (
            condition.get("condition")
            or condition.get("icd")
        )

        evidence = search_topic_semantic(
            collection=collection,
            label=label,
            search_terms=condition.get(
                "search_terms",
                []
            ),
        )

        packet[
            "evidence_topics"
        ].append(
            evidence
        )

    for procedure in procedures:
        if should_skip_procedure_topic(
            procedure
        ):
            continue

        label = (
            procedure.get("procedure")
            or procedure.get("service")
            or procedure.get("cpt")
        )

        evidence = search_topic_semantic(
            collection=collection,
            label=label,
            search_terms=procedure.get(
                "search_terms",
                []
            ),
        )

        packet[
            "evidence_topics"
        ].append(
            evidence
        )

    return packet


def print_summary(
    packet: dict,
    output_file: Path,
):

    print()
    print(
        "Clinical Evidence Retriever"
    )
    print(
        "=" * 100
    )

    print(
        f"Output: {output_file}"
    )

    print()
    print(
        f"Retrieval Method: "
        f"{packet.get('retrieval_method')}"
    )

    print(
        f"Chroma Collection: "
        f"{packet.get('chroma_collection')}"
    )

    print()

    for topic in packet[
        "evidence_topics"
    ]:
        print(
            topic["topic"]
        )

        print(
            f"Articles Retrieved: "
            f"{topic['articles_found']}"
        )

        top_articles = (
            topic.get("top_articles")
            or []
        )

        if top_articles:
            top = top_articles[0]

            print(
                f"Top Article: "
                f"{top.get('title')}"
            )

            print(
                f"Top Score: "
                f"{top.get('score')}"
            )

            if top.get("year"):
                print(
                    f"Year: "
                    f"{top.get('year')}"
                )

            if top.get("pmid"):
                print(
                    f"PMID: "
                    f"{top.get('pmid')}"
                )

        print("-" * 50)


def parse_args():

    parser = argparse.ArgumentParser(
        description=
        "Retrieve semantic clinical evidence from local PubMed Chroma repository."
    )

    parser.add_argument(
        "profile",
        nargs="?",
        default="test_note_001",
    )

    return parser.parse_args()


def main():

    args = parse_args()

    profile_path = resolve_profile(
        args.profile
    )

    profile = load_json(
        profile_path
    )

    packet = build_evidence_packet(
        profile
    )

    output_file = (
        EVIDENCE_PACKET_DIR
        /
        f"{packet['note_name']}"
        f"_evidence_packet.json"
    )

    save_json(
        output_file,
        packet
    )

    print_summary(
        packet,
        output_file,
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(
        main()
    )