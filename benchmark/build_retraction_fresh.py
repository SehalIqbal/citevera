"""
Build benchmark/retraction_fresh.csv: the FRESH retraction retest of
UPGRADE_PLAN.md section 11 (section 10 stays as it was). No model calls.
  RETRACTED  the NEXT 15 qualifying PubMed papers (a DOI, a title, an author) in the
             same seed-34 shuffle of the same saved PubMed list, after the 15 used
             in section 10. Year: epubdate for positions 1-8, pubdate for 9-15.
             DOI in the reference for odd positions (1, 3, ..., 15).
  NORMAL     15 Set B2 references with a non-arXiv DOI (seed 34), as written.
No new PubMed request: the list saved in benchmark/retraction_real_pubmed.json is used.
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\build_retraction_fresh.py
"""
import csv
import json
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))

import build_retraction_real as old  # noqa: E402  (same query, seed and saved answers)
from citecheck import matcher, retraction_checker  # noqa: E402

OUT = HERE / "retraction_fresh.csv"
EPUB_POSITIONS = range(1, 9)        # positions 1-8: epubdate; 9-15: pubdate
# PubMed's title labels in ANY letter case ("Retracted article:", "RETRACTED:",
# "WITHDRAWN:"); section 10's pattern missed "Retracted article:". A draft cites
# the original title, so the label is left out of the reference text.
LABEL = re.compile(r"^(?:retracted article|retracted|withdrawn)\s*:\s*", re.IGNORECASE)
SUFFIXES = {"Jr", "Sr", "II", "III", "IV", "2nd", "3rd"}


def qualifying() -> list[dict]:
    """Every qualifying paper of the saved list, in the seed-34 shuffle order."""
    saved = json.loads(old.RAW.read_text(encoding="utf-8"))
    pmids = list(saved["esearch"]["esearchresult"]["idlist"])
    random.Random(old.SEED).shuffle(pmids)
    papers = []
    for pmid in pmids:
        item = saved["esummary"]["result"].get(pmid, {})
        doi = next((a["value"] for a in item.get("articleids", []) if a["idtype"] == "doi"), "")
        authors = [a["name"] for a in item.get("authors", []) if a.get("authtype") == "Author"]
        title = (item.get("title") or "").strip()
        if doi and title and authors:
            papers.append({"pmid": pmid, "title": title, "authors": authors, "doi": doi,
                           "pubdate": (item.get("pubdate") or "")[:4],
                           "epubdate": (item.get("epubdate") or "")[:4],
                           "journal": item.get("source", "")})
    return papers


def name(pubmed_name: str) -> str:
    """PubMed "Surname AB" -> "A. B. Surname"; a suffix stays a suffix:
    "Kivlighan DM Jr" -> "D. M. Kivlighan Jr" (the bug fixed for section 11)."""
    parts = pubmed_name.split()
    suffix = parts.pop() if len(parts) >= 3 and parts[-1] in SUFFIXES else ""
    if len(parts) < 2:
        return pubmed_name
    initials = " ".join(f"{c}." for c in parts[-1])
    return " ".join([initials, " ".join(parts[:-1])] + ([suffix] if suffix else []))


def reference(paper: dict, year: str, with_doi: bool) -> str:
    names = [name(n) for n in paper["authors"][:6]]
    if len(paper["authors"]) > 6:
        authors = ", ".join(names) + ", et al"
    else:
        authors = names[0] if len(names) == 1 else ", ".join(names[:-1]) + ", and " + names[-1]
    title = LABEL.sub("", paper["title"]).rstrip(".")
    text = f"{authors}. {title}. {paper['journal']}, {year}."
    return text + (f" doi: {paper['doi']}" if with_doi else "")


def b2_normal() -> list[dict]:
    with open(HERE / "to_label_b2_labelled.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    unique = {}
    for row in rows:   # one row per paper
        unique.setdefault(" ".join(matcher.words(row["matched_title"])), row)
    chosen = [r for r in unique.values()
              if r["matched_doi"] and not retraction_checker.is_arxiv_doi(r["matched_doi"])]
    random.Random(old.SEED).shuffle(chosen)
    return chosen[:old.COUNT]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    papers = qualifying()
    used_before = {p["pmid"] for p in papers[:old.COUNT]}      # section 10's 15
    fresh = papers[old.COUNT:2 * old.COUNT]
    assert len(fresh) == old.COUNT and not used_before & {p["pmid"] for p in fresh}
    out, no_epub = [], []
    for position, paper in enumerate(fresh, start=1):
        year = paper["epubdate"] if position in EPUB_POSITIONS else paper["pubdate"]
        if position in EPUB_POSITIONS and not paper["epubdate"]:
            year = paper["pubdate"]
            no_epub.append(position)
        out.append({"id": f"F{position:02d}", "kind": "RETRACTED", "source": "PubMed",
                    "source_id": f"PMID {paper['pmid']}", "title": paper["title"],
                    "authors": "; ".join(paper["authors"]), "year": year,
                    "journal": paper["journal"], "doi": paper["doi"],
                    "reference_text": reference(paper, year, with_doi=(position % 2 == 1))})
    for n, row in enumerate(b2_normal(), start=1):
        out.append({"id": f"M{n:02d}", "kind": "NORMAL", "source": "Set B2",
                    "source_id": row["id"], "title": row["matched_title"], "authors": "",
                    "year": row["matched_year"], "journal": "", "doi": row["matched_doi"],
                    "reference_text": row["cited_reference"]})
    assert sum(r["kind"] == "NORMAL" for r in out) == old.COUNT
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=old.COLUMNS)
        writer.writeheader()
        writer.writerows(out)
    print(f"{len(out)} rows -> {OUT.name}; positions without epubdate (pubdate used): {no_epub}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
