import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
import xml.etree.ElementTree as ET


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "output" / "pubmed_literature"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

NCBI_EMAIL = os.getenv("NCBI_EMAIL", "your_email@example.com")
NCBI_API_KEY = os.getenv("NCBI_API_KEY", "")

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


DEFAULT_QUERIES = {
    "chronic_rhinosinusitis": "chronic rhinosinusitis diagnosis treatment guidelines",
    "allergic_rhinitis": "allergic rhinitis diagnosis treatment guideline",
    "otitis_media": "otitis media adult diagnosis treatment guideline",
    "laryngopharyngeal_reflux": "laryngopharyngeal reflux diagnosis treatment systematic review",
    "eustachian_tube_dysfunction": "eustachian tube dysfunction diagnosis treatment review",
    "epistaxis": "epistaxis management adult guideline",
    "dysphonia": "dysphonia hoarseness guideline evaluation",
}


def ncbi_get(url, params):
    params = dict(params)
    params["tool"] = "AI_PDF_Analyzer"
    params["email"] = NCBI_EMAIL

    if NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY

    full_url = url + "?" + urllib.parse.urlencode(params)

    with urllib.request.urlopen(full_url, timeout=30) as response:
        return response.read()


def search_pubmed(query, max_results=5):
    params = {
        "db": "pubmed",
        "term": query,
        "retmode": "json",
        "retmax": str(max_results),
        "sort": "relevance",
    }

    raw = ncbi_get(ESEARCH_URL, params)
    data = json.loads(raw.decode("utf-8"))
    return data.get("esearchresult", {}).get("idlist", [])


def fetch_pubmed_details(pmids):
    if not pmids:
        return []

    params = {
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
    }

    raw = ncbi_get(EFETCH_URL, params)
    root = ET.fromstring(raw)

    articles = []

    for article in root.findall(".//PubmedArticle"):
        pmid = article.findtext(".//PMID", default="")

        title = article.findtext(".//ArticleTitle", default="")
        journal = article.findtext(".//Journal/Title", default="")

        year = article.findtext(".//PubDate/Year", default="")
        if not year:
            year = article.findtext(".//PubDate/MedlineDate", default="")

        abstract_parts = []
        for abstract_text in article.findall(".//Abstract/AbstractText"):
            if abstract_text.text:
                label = abstract_text.attrib.get("Label")
                if label:
                    abstract_parts.append(f"{label}: {abstract_text.text}")
                else:
                    abstract_parts.append(abstract_text.text)

        authors = []
        for author in article.findall(".//Author"):
            last = author.findtext("LastName", default="")
            initials = author.findtext("Initials", default="")
            if last:
                authors.append(f"{last} {initials}".strip())

        articles.append({
            "pmid": pmid,
            "title": title,
            "journal": journal,
            "year": year,
            "authors": authors[:6],
            "abstract": " ".join(abstract_parts),
            "pubmed_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
        })

    return articles


def run_literature_search(queries=None, max_results=5):
    if queries is None:
        queries = DEFAULT_QUERIES

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    results = {
        "generated": datetime.now().isoformat(),
        "script": "106_pubmed_literature_search.py",
        "mode": "PUBMED_LITERATURE_SEARCH",
        "status": "PASSED",
        "queries": {},
    }

    for topic, query in queries.items():
        print(f"Searching PubMed: {topic}")
        pmids = search_pubmed(query, max_results=max_results)
        time.sleep(0.4)

        articles = fetch_pubmed_details(pmids)
        time.sleep(0.4)

        results["queries"][topic] = {
            "query": query,
            "pmids": pmids,
            "articles": articles,
        }

    json_path = OUTPUT_DIR / f"pubmed_literature_results_{timestamp}.json"
    report_path = OUTPUT_DIR / f"pubmed_literature_report_{timestamp}.txt"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    with open(report_path, "w", encoding="utf-8") as f:
        f.write("PubMed Literature Search Report\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"Generated: {results['generated']}\n")
        f.write(f"Status: {results['status']}\n\n")

        for topic, payload in results["queries"].items():
            f.write(topic.upper().replace("_", " ") + "\n")
            f.write("-" * 80 + "\n")
            f.write(f"Query: {payload['query']}\n\n")

            for idx, article in enumerate(payload["articles"], start=1):
                f.write(f"{idx}. {article['title']}\n")
                f.write(f"   PMID: {article['pmid']}\n")
                f.write(f"   Journal: {article['journal']}\n")
                f.write(f"   Year: {article['year']}\n")
                f.write(f"   URL: {article['pubmed_url']}\n")
                if article["abstract"]:
                    f.write(f"   Abstract: {article['abstract'][:800]}...\n")
                f.write("\n")

            f.write("\n")

    print("\nPubMed literature search complete.")
    print(f"JSON:   {json_path}")
    print(f"Report: {report_path}")
    print(f"\nOpen report with:\nnotepad \"{report_path}\"")

    return results


if __name__ == "__main__":
    run_literature_search()