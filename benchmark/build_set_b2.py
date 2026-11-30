"""
Build Set B2, the TEST set (see UPGRADE_PLAN.md). No Groq calls, no system run.

Same method as Set B in build_benchmark.py (its functions are imported, not
copied): the Finder finds citing sentences, the Matcher matches each reference,
the Retriever picks the evidence passages; labels stay EMPTY.
Rules fixed BEFORE any B2 row was seen (written in UPGRADE_PLAN.md):
  - 5 NEW papers: a fixed arXiv query on a date window that does not overlap
    Set B's, shuffled with a fixed seed; papers in papers.json are skipped.
  - every arXiv id is checked with the arXiv API (id_list) before it is used.
  - a paper is used only if the Finder reads it as "numbered" style.
  - natural sentences: at most 400 characters and no long-sentence note
    (the same two rules as build_benchmark.single_citation_records).
  - at most 10 rows per paper (Set B had 47 of 60 rows from one survey).
  - a paper that gives fewer than 8 rows is skipped and the next one is used
    (added after run 1, a count rule only; the reason is kept in papers_b2.json).
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\build_set_b2.py
Writes benchmark/papers_b2.json and benchmark/to_label_b2.csv.
"""
import json
import logging
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import build_benchmark as bb  # noqa: E402  (also puts backend/ on sys.path)
from citecheck import finder, judge, matcher, retriever, sources, webcache  # noqa: E402

SEED = bb.SEED + 10
QUERY = "cat:cs.CL AND submittedDate:[202307010000 TO 202312312359]"   # Set B used Jan-Jun 2023
PAPERS = 5
ROWS_PER_PAPER = 10
MIN_CANDIDATES = 15            # a paper needs at least this many usable sentences
MIN_ROWS_PER_PAPER = 8         # added after run 1: 2307.00610 gave 1 row (count rule only)
OUT_PAPERS = HERE / "papers_b2.json"
OUT_ROWS = HERE / "to_label_b2.csv"


def verified(arxiv_id: str) -> dict | None:
    """Ask the arXiv API for exactly this id; return its entry, or None."""
    xml = webcache.get_text("arxiv", sources.ARXIV, {"id_list": arxiv_id, "max_results": 1})
    entries = sources.ET.fromstring(xml or "<feed/>").findall("a:entry", sources.ATOM)
    found = [sources.from_arxiv(e) for e in entries]
    found = [w for w in found if w["arxiv_id"] == arxiv_id and w["display_name"]]
    return found[0] if found else None


def candidates(arxiv_id: str) -> list:
    """(sentence number, record) for natural, numbered citing sentences."""
    text = bb.paper_text(arxiv_id)
    if not text:
        return []
    body, _ = finder.split_draft(text.replace("\r\n", "\n"))
    if finder.detect_style(body) != "numbered":
        return []
    records = finder.find_citations(text)
    numbers = {}
    for record in records:
        numbers.setdefault(record.sentence, len(numbers) + 1)
    return [(numbers[r.sentence], r) for r in records
            if r.reference_text and re.match(r"\s*\[\d+\]", r.reference_text)
            and len(r.sentence) <= 400 and finder.LONG_SENTENCE_NOTE not in r.notes]


def rows_for(arxiv_id: str, found: list) -> list[dict]:
    """Up to ROWS_PER_PAPER rows for one paper (fixed-seed order), the same way
    as build_benchmark.build_set_b: matched, with passages, labels empty."""
    found = list(found)
    random.Random(f"{SEED}-{arxiv_id}").shuffle(found)
    rows = []
    for number, record in found:
        if len(rows) >= ROWS_PER_PAPER:
            break
        matcher.match_record(record)
        if record.matched_paper is None:
            continue
        retriever.retrieve(record)
        if not record.passages:
            continue
        m = record.matched_paper
        rows.append({"id": "", "paper_id": arxiv_id,
                     "sentence_number": number, "sentence": record.sentence,
                     "claim_checked": judge.claim_for(record),
                     "cited_reference": record.reference_text, "matched_title": m.title,
                     "matched_year": m.year or "", "matched_doi": m.doi or "",
                     "evidence_passages": " || ".join(record.passages),
                     "label_person_1": "", "label_person_2": "", "notes": ""})
    return rows


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("WARNING")
    known = {p["arxiv_id"] for p in bb.load_papers()}
    xml = webcache.get_text("arxiv", sources.ARXIV, {
        "search_query": QUERY, "max_results": 100,
        "sortBy": "submittedDate", "sortOrder": "ascending"})
    pool = [sources.from_arxiv(e)["arxiv_id"] for e in
            sources.ET.fromstring(xml or "<feed/>").findall("a:entry", sources.ATOM)]
    pool = [i for i in pool if i not in known]
    random.Random(SEED).shuffle(pool)
    print(f"query pool: {len(pool)} papers not in papers.json")

    chosen, skipped, rows = [], [], []
    for arxiv_id in pool:
        if len(chosen) >= PAPERS:
            break
        entry = verified(arxiv_id)
        if entry is None:
            skipped.append({"arxiv_id": arxiv_id, "why": "not confirmed by the arXiv API"})
            continue
        found = candidates(arxiv_id)
        if len(found) < MIN_CANDIDATES:
            skipped.append({"arxiv_id": arxiv_id, "why": f"{len(found)} usable numbered sentences"})
            continue
        paper_rows = rows_for(arxiv_id, found)
        if len(paper_rows) < MIN_ROWS_PER_PAPER:
            # Count only (row content is not looked at): too few references matched.
            skipped.append({"arxiv_id": arxiv_id, "why": f"only {len(paper_rows)} rows built "
                            f"(fewer than {MIN_ROWS_PER_PAPER}: references not matched)"})
            print(f"  skip {arxiv_id}: only {len(paper_rows)} rows built")
            continue
        chosen.append({"arxiv_id": arxiv_id, "title": entry["display_name"],
                       "why": f"fixed-seed ({SEED}) shuffle of: {QUERY}; arXiv API id check passed",
                       "rows": len(paper_rows)})
        rows.extend(paper_rows)
        print(f"  use {arxiv_id}: {entry['display_name']} ({len(found)} candidates, "
              f"{len(paper_rows)} rows)")
    for number, row in enumerate(rows, start=1):
        row["id"] = f"B2-{number:03d}"
    OUT_PAPERS.write_text(json.dumps({"query": QUERY, "seed": SEED, "papers": chosen,
                                      "skipped": skipped}, indent=1), encoding="utf-8")
    bb.write_csv(OUT_ROWS, bb.SET_B_COLUMNS, rows)
    print(f"Set B2: {len(rows)} rows from {len(chosen)} papers -> {OUT_ROWS.name} (labels EMPTY)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
