"""
Build benchmark/retraction_real.csv (UPGRADE_PLAN.md section 10). No model calls.
  RETRACTED  15 papers that PubMed marks as "Retracted Publication" (NCBI
             E-utilities; NOT the Crossref / Retraction Watch data the checker
             uses). Fixed query, first 100 PMIDs, seed 34, the first 15 with a
             DOI, a title and an author. Every field is copied from PubMed.
  NORMAL     15 unique Set B references with a non-arXiv DOI (seed 34), as written.
PubMed is not a service of the app's webcache, so this script asks PubMed itself:
each request is counted in the budget first (service "pubmed"), sent with the
app's plain user agent, and the raw answers are saved in
benchmark/retraction_real_pubmed.json (used again if present, and for checking).
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\build_retraction_real.py
"""
import csv
import json
import random
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from citecheck import budget, matcher, retraction_checker, webcache  # noqa: E402

RAW = HERE / "retraction_real_pubmed.json"
# "RETRACTED ARTICLE: ", "RETRACTED: ", "Retracted: ", "WITHDRAWN: " at the start.
RETRACTION_LABEL = re.compile(r"^(?:RETRACTED ARTICLE|RETRACTED|Retracted|WITHDRAWN)\s*:\s*")


def pubmed_get(name: str, url: str, params: dict, saved: dict) -> dict:
    """One PubMed request (counted, plain user agent), or the saved answer."""
    if name not in saved:
        budget.spend("external", "pubmed")
        response = requests.get(url, params=params, timeout=30,
                                headers={"User-Agent": webcache.USER_AGENT})
        response.raise_for_status()
        saved[name] = response.json()
        time.sleep(1)   # NCBI asks for at most 3 requests per second without a key
    return saved[name]

SEED = 34
QUERY = '"Retracted Publication"[pt] AND 2016:2019[dp]'
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
COUNT = 15
OUT = HERE / "retraction_real.csv"
COLUMNS = ["id", "kind", "source", "source_id", "title", "authors", "year", "journal",
           "doi", "reference_text"]


def pubmed_retracted() -> list[dict]:
    """15 retracted papers from PubMed, every field as PubMed gives it."""
    saved = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    found = pubmed_get("esearch", f"{EUTILS}/esearch.fcgi",
                       {"db": "pubmed", "term": QUERY, "retmax": 100,
                        "sort": "pub_date", "retmode": "json"}, saved)
    pmids = list(found["esearchresult"]["idlist"])
    summary = pubmed_get("esummary", f"{EUTILS}/esummary.fcgi",
                         {"db": "pubmed", "id": ",".join(sorted(pmids)), "retmode": "json"}, saved)
    RAW.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    random.Random(SEED).shuffle(pmids)
    papers = []
    for pmid in pmids:
        item = summary["result"].get(pmid, {})
        doi = next((a["value"] for a in item.get("articleids", []) if a["idtype"] == "doi"), "")
        authors = [a["name"] for a in item.get("authors", []) if a.get("authtype") == "Author"]
        title = (item.get("title") or "").strip()
        if doi and title and authors:
            papers.append({"pmid": pmid, "title": title, "authors": authors,
                           "year": (item.get("pubdate") or "")[:4],
                           "journal": item.get("source", ""), "doi": doi})
        if len(papers) == COUNT:
            break
    return papers


def reference(paper: dict, with_doi: bool) -> str:
    """Normal style "A. Surname, B. Surname, and C. Surname. Title. Journal, Year."
    PubMed names are "Surname AB": written here as "A. B. Surname"."""
    def name(pubmed_name: str) -> str:
        parts = pubmed_name.split()
        if len(parts) < 2:
            return pubmed_name
        initials = " ".join(f"{c}." for c in parts[-1])
        return f"{initials} {' '.join(parts[:-1])}"
    names = [name(n) for n in paper["authors"][:6]]
    if len(paper["authors"]) > 6:
        authors = ", ".join(names) + ", et al."
    else:
        authors = names[0] if len(names) == 1 else ", ".join(names[:-1]) + ", and " + names[-1]
    # PubMed adds a label to the title of some retracted papers; a draft cites the
    # ORIGINAL title, so the label is left out here (the title column keeps it).
    title = RETRACTION_LABEL.sub("", paper["title"]).rstrip(".")
    text = f"{authors.rstrip('.')}. {title}. {paper['journal']}, {paper['year']}."
    return text + (f" doi: {paper['doi']}" if with_doi else "")


def set_b_normal() -> list[dict]:
    """All Set B references with a non-arXiv DOI (only 8 exist), then more Set B
    references (seed 34) up to 15 (plan amendment, UPGRADE_PLAN.md section 10)."""
    with open(HERE / "to_label_labelled.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    unique = {}
    for row in rows:   # one row per PAPER (two references can cite the same paper)
        unique.setdefault(" ".join(matcher.words(row["matched_title"])), row)
    with_doi = [r for r in unique.values()
                if r["matched_doi"] and not retraction_checker.is_arxiv_doi(r["matched_doi"])]
    others = [r for r in unique.values() if r not in with_doi]
    random.Random(SEED).shuffle(with_doi)
    random.Random(SEED).shuffle(others)
    return (with_doi + others)[:COUNT]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    out = []
    for n, paper in enumerate(pubmed_retracted()):
        out.append({"id": f"R{n + 1:02d}", "kind": "RETRACTED", "source": "PubMed",
                    "source_id": f"PMID {paper['pmid']}", "title": paper["title"],
                    "authors": "; ".join(paper["authors"]), "year": paper["year"],
                    "journal": paper["journal"], "doi": paper["doi"],
                    "reference_text": reference(paper, with_doi=(n % 2 == 0))})
    for n, row in enumerate(set_b_normal()):
        out.append({"id": f"N{n + 1:02d}", "kind": "NORMAL", "source": "Set B",
                    "source_id": row["id"], "title": row["matched_title"], "authors": "",
                    "year": row["matched_year"], "journal": "", "doi": row["matched_doi"],
                    "reference_text": row["cited_reference"]})
    assert sum(r["kind"] == "RETRACTED" for r in out) == COUNT, "not enough PubMed papers"
    assert sum(r["kind"] == "NORMAL" for r in out) == COUNT, "not enough Set B papers"
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(out)
    print(f"{len(out)} rows -> {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
