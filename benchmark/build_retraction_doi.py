"""
Build benchmark/retraction_doi.csv: the fresh test of UPGRADE_PLAN.md section 12
(DOI-first retraction check). No model calls, no new PubMed request.
  RETRACTED  qualifying papers 31-45 of the same seed-34 PubMed list (after the 30
             used in sections 10 and 11). ALL with a DOI in the reference, and the
             year = PubMed pubdate for all (the hard case). Same builder rules as
             section 11 (labels removed, "Jr" kept as a suffix).
  NORMAL     15 Set B2 papers with a non-arXiv DOI, seed 35. The reference as
             written, plus "doi: <matched DOI>" when the text has no DOI.
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\build_retraction_doi.py
"""
import csv
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))

import build_retraction_fresh as fresh  # noqa: E402  (same list, name and label rules)
import build_retraction_real as old  # noqa: E402
from citecheck import matcher, retraction_checker  # noqa: E402

OUT = HERE / "retraction_doi.csv"
# Two more PubMed title forms (seen in this list, fixed before the run): a draft
# cites the ORIGINAL title, so 'Retraction: X' and 'Retraction of "X"' become X.
NOTICE_COLON = re.compile(r"^Retraction\s*:\s*", re.IGNORECASE)
NOTICE_OF = re.compile(r'^Retraction of\s*["“](.+?)["”]\.?$', re.IGNORECASE)


def original_title(title: str) -> str:
    of = NOTICE_OF.match(title.strip())
    return of.group(1) if of else NOTICE_COLON.sub("", title.strip())
NORMAL_SEED = 35
FIRST, LAST = 30, 45    # positions 31-45 (0-based slice 30:45)


def b2_normal() -> list[dict]:
    with open(HERE / "to_label_b2_labelled.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    unique = {}
    for row in rows:   # one row per paper
        unique.setdefault(" ".join(matcher.words(row["matched_title"])), row)
    chosen = [r for r in unique.values()
              if r["matched_doi"] and not retraction_checker.is_arxiv_doi(r["matched_doi"])]
    random.Random(NORMAL_SEED).shuffle(chosen)
    return chosen[:old.COUNT]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    papers = fresh.qualifying()
    used = {p["pmid"] for p in papers[:FIRST]}
    new = papers[FIRST:LAST]
    assert len(new) == old.COUNT and not used & {p["pmid"] for p in new}
    out = []
    for position, paper in enumerate(new, start=1):
        out.append({"id": f"D{position:02d}", "kind": "RETRACTED", "source": "PubMed",
                    "source_id": f"PMID {paper['pmid']}", "title": paper["title"],
                    "authors": "; ".join(paper["authors"]), "year": paper["pubdate"],
                    "journal": paper["journal"], "doi": paper["doi"],
                    "reference_text": fresh.reference({**paper, "title": original_title(paper["title"])},
                                                      paper["pubdate"], with_doi=True)})
    for n, row in enumerate(b2_normal(), start=1):
        text = row["cited_reference"]
        if not matcher.find_doi(text):
            text = f"{text} doi: {row['matched_doi']}"
        out.append({"id": f"E{n:02d}", "kind": "NORMAL", "source": "Set B2",
                    "source_id": row["id"], "title": row["matched_title"], "authors": "",
                    "year": row["matched_year"], "journal": "", "doi": row["matched_doi"],
                    "reference_text": text})
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=old.COLUMNS)
        writer.writeheader()
        writer.writerows(out)
    print(f"{len(out)} rows -> {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
