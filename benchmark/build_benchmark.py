"""
Build the benchmark files (step 13). Run from the project root with the
backend venv:
  backend\\venv\\Scripts\\python.exe benchmark\\build_benchmark.py papers   choose the source papers
  backend\\venv\\Scripts\\python.exe benchmark\\build_benchmark.py a        Set A: auto pairs
  backend\\venv\\Scripts\\python.exe benchmark\\build_benchmark.py b        Set B: rows for hand labels
  backend\\venv\\Scripts\\python.exe benchmark\\build_benchmark.py c        Set C: retraction test
Everything uses a fixed random seed, so the same inputs give the same files.
PDFs are downloaded once into backend/data/cache (Git-ignored), never committed.
Every external request is counted in the run budget (backend/data/run_budget.json).
"""
import csv
import json
import logging
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend"))

from citecheck import finder, judge, matcher, retriever, sources, webcache  # noqa: E402

SEED = 42
PILOT_IDS = ROOT / "pilot" / "arxiv_ids.txt"
PILOT_PDFS = ROOT / "pilot" / "cache"
PAPERS_FILE = HERE / "papers.json"
SET_A = HERE / "set_a_auto_pairs.csv"
SET_B = HERE / "to_label.csv"
SET_C = HERE / "set_c_retraction.csv"

# Extra open-access papers: a FIXED arXiv query (cs.CL, first half of 2023,
# oldest first), then a fixed-seed sample from its answer.
EXTRA_QUERY = "cat:cs.CL AND submittedDate:[202301010000 TO 202306302359]"
EXTRA_PAPERS = 8
MAX_SENTENCES_PER_PAPER = 20      # so that one long survey does not dominate
TARGET_PAIRS = 200                # Set A target (100 sentences x 2)
SET_B_SIZE = 60
SET_C_SIZE = 30                   # retracted, and the same number not retracted

SET_A_COLUMNS = ["id", "paper_id", "sentence_number", "sentence", "cited_reference",
                 "abstract_paper_title", "abstract_paper_doi", "abstract_paper_arxiv_id",
                 "abstract_paper_pdf_url", "abstract", "label", "label_source", "how_made"]
LABEL_VALUES = "supported / contradicted / cannot tell / paper not found"
SET_B_COLUMNS = ["id", "paper_id", "sentence_number", "sentence", "claim_checked",
                 "cited_reference", "matched_title", "matched_year", "matched_doi",
                 "evidence_passages", "label_person_1", "label_person_2", "notes"]
SET_C_COLUMNS = ["doi", "expected", "label_source", "found_through"]

logging.getLogger("pypdf").setLevel(logging.ERROR)


# ---------------------------------------------------------------------------
# Source papers
# ---------------------------------------------------------------------------

def choose_papers() -> list[dict]:
    """The pilot papers plus a fixed-seed sample of extra cs.CL papers."""
    papers = [{"arxiv_id": line.strip(), "why": "pilot/arxiv_ids.txt"}
              for line in PILOT_IDS.read_text(encoding="utf-8").splitlines()
              if line.strip() and not line.startswith("#")]
    xml = webcache.get_text("arxiv", sources.ARXIV, {
        "search_query": EXTRA_QUERY, "max_results": 100,
        "sortBy": "submittedDate", "sortOrder": "ascending"})
    found = [sources.from_arxiv(e) for e in
             sources.ET.fromstring(xml or "<feed/>").findall("a:entry", sources.ATOM)]
    known = {p["arxiv_id"] for p in papers}
    pool = [w["arxiv_id"] for w in found if w["arxiv_id"] not in known]
    for arxiv_id in random.Random(SEED).sample(pool, min(EXTRA_PAPERS, len(pool))):
        papers.append({"arxiv_id": arxiv_id, "why": f"fixed-seed sample of: {EXTRA_QUERY}"})
    PAPERS_FILE.write_text(json.dumps(papers, indent=1), encoding="utf-8")
    print(f"{len(papers)} papers ({len(pool)} in the extra pool) -> {PAPERS_FILE.name}")
    return papers


def paper_text(arxiv_id: str) -> str:
    """The full text of one paper ("" if it cannot be read). Pilot PDFs are reused."""
    local = PILOT_PDFS / f"{arxiv_id}.pdf"
    path = local if local.exists() else webcache.get_pdf("arxiv", f"https://arxiv.org/pdf/{arxiv_id}")
    if path is None:
        return ""
    reader = retriever.PdfReader(path)
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    for single, letters in {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}.items():
        text = text.replace(single, letters)
    return text


def single_citation_records(arxiv_id: str) -> list:
    """Citing sentences that cite exactly ONE work, with a reference entry."""
    records = finder.find_citations(paper_text(arxiv_id))
    per_sentence = {}
    for record in records:
        per_sentence.setdefault(record.sentence, []).append(record)
    chosen = []
    for number, (sentence, group) in enumerate(per_sentence.items(), start=1):
        record = group[0]
        if (len(group) == 1 and record.reference_text and len(sentence) <= 400
                and finder.LONG_SENTENCE_NOTE not in record.notes):
            chosen.append((number, record))
    return chosen


def matched_with_abstract(record):
    """Match the record; return its MatchedPaper if it has an abstract, else None."""
    matcher.match_record(record)
    paper = record.matched_paper
    if paper is None:
        return None
    abstract = retriever.get_abstract(paper, sources.openalex.work_by_id)
    if not abstract:
        return None
    paper.abstract = abstract
    return paper


# ---------------------------------------------------------------------------
# Set A: auto pairs
# ---------------------------------------------------------------------------

def make_pairs(items: list[dict], rng: random.Random) -> list[dict]:
    """For each item (sentence + its own paper): one "supported (assumed)"
    row, and one row with the abstract of a DIFFERENT paper from the pool."""
    rows = []
    for index, item in enumerate(items):
        others = [o for o in items if o["paper_key"] != item["paper_key"]]
        if not others:
            continue
        other = rng.choice(others)
        for label, source in (("supported (assumed)", item), ("wrong (by construction)", other)):
            how = ("the sentence with the abstract of the paper it cites" if source is item else
                   "the same sentence with the abstract of a random OTHER cited paper (fixed seed)")
            rows.append({
                "id": f"A{len(rows) + 1:04d}", "paper_id": item["paper_id"],
                "sentence_number": item["sentence_number"], "sentence": item["sentence"],
                "cited_reference": item["reference"],
                "abstract_paper_title": source["title"], "abstract_paper_doi": source["doi"],
                "abstract_paper_arxiv_id": source["arxiv_id"],
                "abstract_paper_pdf_url": source["pdf_url"], "abstract": source["abstract"],
                "label": label, "label_source": "auto, not checked by a human", "how_made": how})
    return rows


def paper_key(paper) -> str:
    return (paper.doi or paper.source_id or paper.title).lower()


def build_set_a(papers: list[dict]) -> None:
    rng = random.Random(SEED)
    items = []
    for paper in papers:
        if len(items) * 2 >= TARGET_PAIRS:
            break
        candidates = single_citation_records(paper["arxiv_id"])
        rng.shuffle(candidates)
        added = 0
        for number, record in candidates:
            if added >= MAX_SENTENCES_PER_PAPER or len(items) * 2 >= TARGET_PAIRS:
                break
            found = matched_with_abstract(record)
            if found is None:
                continue
            items.append({"paper_id": paper["arxiv_id"], "sentence_number": number,
                          "sentence": record.sentence, "reference": record.reference_text,
                          "title": found.title, "doi": found.doi or "",
                          "arxiv_id": found.arxiv_id or "", "pdf_url": found.pdf_url or "",
                          "abstract": found.abstract, "paper_key": paper_key(found)})
            added += 1
        print(f"  {paper['arxiv_id']}: {len(candidates)} candidates, {added} used")
    rows = make_pairs(items, rng)
    write_csv(SET_A, SET_A_COLUMNS, rows)
    print(f"Set A: {len(rows)} rows from {len(items)} sentences (target {TARGET_PAIRS})")


# ---------------------------------------------------------------------------
# Set B: natural cases for hand labelling (NO model output in the file)
# ---------------------------------------------------------------------------

def build_set_b(papers: list[dict]) -> None:
    rng = random.Random(SEED + 1)
    pool = []
    for paper in papers:
        records = finder.find_citations(paper_text(paper["arxiv_id"]))
        sentences = {}
        for record in records:
            sentences.setdefault(record.sentence, len(sentences) + 1)
        for record in records:
            if record.reference_text:
                pool.append((paper["arxiv_id"], sentences[record.sentence], record))
    rng.shuffle(pool)
    rows = []
    for paper_id, number, record in pool:
        if len(rows) >= SET_B_SIZE:
            break
        matcher.match_record(record)
        if record.matched_paper is None:
            continue
        retriever.retrieve(record)
        if not record.passages:
            continue
        paper = record.matched_paper
        rows.append({"id": f"B{len(rows) + 1:03d}", "paper_id": paper_id,
                     "sentence_number": number, "sentence": record.sentence,
                     "claim_checked": judge.claim_for(record),
                     "cited_reference": record.reference_text, "matched_title": paper.title,
                     "matched_year": paper.year or "", "matched_doi": paper.doi or "",
                     "evidence_passages": " || ".join(record.passages),
                     "label_person_1": "", "label_person_2": "", "notes": ""})
    write_csv(SET_B, SET_B_COLUMNS, rows)
    print(f"Set B: {len(rows)} rows (target {SET_B_SIZE}) -> {SET_B.name} (labels EMPTY)")


# ---------------------------------------------------------------------------
# Set C: retraction test, taken from Crossref itself
# ---------------------------------------------------------------------------

def build_set_c() -> None:
    rng = random.Random(SEED + 2)
    notices = webcache.get_json("crossref", sources.CROSSREF,
                                {"filter": "update-type:retraction", "rows": 100},
                                extra=sources.crossref_extra())
    retracted = []
    for item in (notices or {}).get("message", {}).get("items", []):
        for update in item.get("update-to") or []:
            if update.get("type") == "retraction" and update.get("DOI"):
                retracted.append(update["DOI"].lower())
    retracted = sorted(set(retracted))
    rng.shuffle(retracted)
    sample = webcache.get_json("crossref", sources.CROSSREF,
                               {"sample": 100, "filter": "type:journal-article"},
                               extra=sources.crossref_extra())
    normal = sorted({item["DOI"].lower() for item in (sample or {}).get("message", {}).get("items", [])
                     if item.get("DOI") and not item.get("updated-by") and not item.get("update-to")})
    rng.shuffle(normal)
    rows = ([{"doi": doi, "expected": "retracted",
              "label_source": "Crossref data (the same data the checker uses)",
              "found_through": "api.crossref.org/works?filter=update-type:retraction&rows=100"}
             for doi in retracted[:SET_C_SIZE]]
            + [{"doi": doi, "expected": "not retracted",
                "label_source": "Crossref data: no 'updated-by' or 'update-to' in the record",
                "found_through": "api.crossref.org/works?sample=100&filter=type:journal-article"}
               for doi in normal[:SET_C_SIZE]])
    write_csv(SET_C, SET_C_COLUMNS, rows)
    print(f"Set C: {len(retracted[:SET_C_SIZE])} retracted, {len(normal[:SET_C_SIZE])} not retracted "
          f"(target {SET_C_SIZE} + {SET_C_SIZE})")


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def load_papers() -> list[dict]:
    return json.loads(PAPERS_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("WARNING")
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "papers":
        choose_papers()
    elif action == "a":
        build_set_a(load_papers())
    elif action == "b":
        build_set_b(load_papers())
    elif action == "c":
        build_set_c()
    else:
        print(__doc__)
