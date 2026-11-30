"""
Check the Retraction Checker.
Run from backend/:
  python -m citecheck.check_retraction        offline checks with saved REAL Crossref answers
  python -m citecheck.check_retraction live   also a live check (at most 20 papers) that
                                              saves the samples the offline checks use
"""
import json
import logging
import sys
from pathlib import Path

import requests

from citecheck import budget, matcher, retraction_checker
from citecheck.record import CitationRecord, MatchedPaper

SAMPLES = Path(__file__).resolve().parent / "samples"
# A real retracted paper, found through Crossref's own data: the notice
# 10.1177/17588359211061903 has update-to 10.1177/1758835919874651 with type
# "retraction" (sources: retraction-watch and publisher), from the query
# https://api.crossref.org/works?filter=update-type:retraction&rows=5
RETRACTED_DOI = "10.1177/1758835919874651"
NORMAL_DOI = "10.1109/cvpr.2016.90"          # Deep Residual Learning (matched in step 8)
ARXIV_DOI = "10.48550/arxiv.1706.03762"      # an arXiv (DataCite) DOI
SAMPLE_NAMES = {RETRACTED_DOI: "retracted", NORMAL_DOI: "normal", ARXIV_DOI: "arxiv_doi"}
LIVE_LIMIT = 20


def record_with(doi):
    paper = MatchedPaper(title="TEST paper", doi=doi)
    return CitationRecord(sentence="TEST [1].", reference_text="[1] TEST.", matched_paper=paper,
                          status="judged", verdict="supported")


def saved_lookup() -> dict:
    """Fake lookup functions that answer from the saved REAL Crossref answers."""
    answers = {}
    for path in SAMPLES.glob("crossref_retraction_*.json"):
        sample = json.loads(path.read_text(encoding="utf-8"))
        answers[sample["doi"]] = sample
    assert answers, "no saved Crossref samples: run the live check first"
    return {"work": lambda doi: answers[doi]["work"], "updates": lambda doi: answers[doi]["updates"]}


def check_retracted() -> None:
    record = retraction_checker.check_record(record_with(RETRACTED_DOI), saved_lookup())
    assert record.retracted is True and record.verdict == "supported"   # the verdict stays
    assert "RETRACTED: retraction notice 10.1177/17588359211061903" in record.notes[0]
    assert "retraction-watch" in record.notes[0]


def check_normal() -> None:
    record = retraction_checker.check_record(record_with(NORMAL_DOI), saved_lookup())
    assert record.retracted is False and record.notes == []


def check_not_in_crossref() -> None:
    record = retraction_checker.check_record(record_with(ARXIV_DOI), saved_lookup())
    assert record.retracted is None and "not registered with Crossref" in record.notes[0]


def check_no_doi() -> None:
    record = retraction_checker.check_record(record_with(None), {"work": None, "updates": None})
    assert record.retracted is None and "no DOI" in record.notes[0]
    nothing = CitationRecord(sentence="s", reference_text="r", verdict="could not verify")
    assert retraction_checker.check_record(nothing).retracted is None


def check_unmatched_reference_doi() -> None:
    """Section 12: not matched, but the reference has a DOI -> that DOI is checked.
    Retracted: flag + notice + "belongs to a retracted paper" note. Not retracted or
    unknown DOI: retracted stays None (the cited paper was not verified). The verdict
    stays "could not verify". Saved REAL Crossref answers, no network."""
    def unmatched(doi):
        return CitationRecord(sentence="TEST [1].", verdict="could not verify",
                              reference_text=f"[1] A. Test. A TEST title. Venue, 2020. doi: {doi}")
    record = retraction_checker.check_record(unmatched(RETRACTED_DOI), saved_lookup())
    assert record.retracted is True and record.verdict == "could not verify"
    assert any(n.startswith("RETRACTED: retraction notice 10.1177/17588359211061903")
               for n in record.notes), record.notes
    assert any(n.startswith("the DOI in your reference belongs to a retracted paper '")
               for n in record.notes), record.notes
    normal = retraction_checker.check_record(unmatched(NORMAL_DOI), saved_lookup())
    assert normal.retracted is None and normal.verdict == "could not verify"
    note = next(n for n in normal.notes if "the DOI in your reference belongs to" in n)
    assert "Deep Residual Learning" in note and "lists no retraction" in note, note
    unknown = retraction_checker.check_record(unmatched(ARXIV_DOI), saved_lookup())
    assert unknown.retracted is None
    assert any("not registered with Crossref" in n for n in unknown.notes), unknown.notes


def check_network_error() -> None:
    def broken(doi):
        raise requests.ConnectionError("TEST")
    for error_lookup in ({"work": broken, "updates": broken},
                         {"work": lambda d: {"message": {}}, "updates": budget_used_up}):
        record = retraction_checker.check_record(record_with(NORMAL_DOI), error_lookup)
        assert record.retracted is None and "retraction not checked" in record.notes[0]


def budget_used_up(doi):
    raise budget.BudgetUsedUp("TEST")


def check_correction_note() -> None:
    answer = {"message": {"items": [{"DOI": "10.0000/notice", "update-to": [
        {"DOI": "10.0000/paper", "type": "correction", "source": "publisher"}]}]}}
    lookup = {"work": lambda d: {"message": {}}, "updates": lambda d: answer}
    record = retraction_checker.check_record(record_with("10.0000/paper"), lookup)
    assert record.retracted is False and "correction notice: 10.0000/notice" in record.notes[0]


def check_published_version() -> None:
    paper = MatchedPaper(title="A TEST method for checking citations", authors=["Anna Example"],
                         year=2020, doi="10.48550/arxiv.0000.00000")
    published = {"display_name": "A TEST method for checking citations", "doi": "10.0000/pub",
                 "publication_year": 2021,
                 "authorships": [{"author": {"display_name": "Anna Example"}}]}
    other = {**published, "authorships": [{"author": {"display_name": "Zed Other"}}],
             "doi": "10.0000/other"}
    normal = json.loads((SAMPLES / "crossref_retraction_normal.json").read_text(encoding="utf-8"))
    lookup = {"work": lambda doi: normal["work"] if doi == "10.0000/pub" else None,
              "updates": lambda doi: {"message": {"items": []}},
              "title": lambda title: [other, published]}
    record = CitationRecord(sentence="s", reference_text="r", matched_paper=paper)
    record = retraction_checker.check_record(record, lookup)
    assert record.retracted is False and "published version's DOI 10.0000/pub" in record.notes[0]
    # No good published version: still "not checked", never False.
    lookup["title"] = lambda title: [other]
    record = CitationRecord(sentence="s", reference_text="r", matched_paper=paper)
    record = retraction_checker.check_record(record, lookup)
    assert record.retracted is None and "not registered with Crossref" in record.notes[0]


CHECKS = [
    ("retracted paper: flag, notice DOI, verdict kept", check_retracted),
    ("normal paper: retracted is False", check_normal),
    ("DOI not in Crossref: not checked (None), never False", check_not_in_crossref),
    ("no DOI or no matched paper: not checked (None)", check_no_doi),
    ("network error or budget: not checked (None)", check_network_error),
    ("a correction gives a note, not a retraction", check_correction_note),
    ("arXiv DOI: the published version's DOI is used", check_published_version),
    ("section 12: not matched, the reference DOI is still checked", check_unmatched_reference_doi),
]


def run_checks() -> int:
    log = logging.getLogger("citecheck")
    old = log.level
    log.setLevel("CRITICAL")
    failed = 0
    for name, check in CHECKS:
        try:
            check()
            print(f"PASS {name}")
        except Exception as error:
            failed += 1
            print(f"FAIL {name}: {type(error).__name__} {error}")
    log.setLevel(old)
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


def live_check() -> None:
    from citecheck.check_matcher import entries_of
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    logging.getLogger("citecheck").setLevel("WARNING")
    if "crossref" in budget.summary()["stopped"]:
        print("live check NOT RUN (rate limited)")
        return
    before = budget.summary()["external"]
    # 1. Save the three sample answers (real Crossref data, CC0 metadata).
    SAMPLES.mkdir(exist_ok=True)
    for doi, name in SAMPLE_NAMES.items():
        sample = {"note": "REAL Crossref answers saved from the live check", "doi": doi,
                  "work": retraction_checker.crossref_work(doi),
                  "updates": retraction_checker.crossref_updates(doi)
                  if doi != ARXIV_DOI else {"message": {"items": []}}}
        (SAMPLES / f"crossref_retraction_{name}.json").write_text(
            json.dumps(sample, ensure_ascii=False, indent=1), encoding="utf-8")
        work = (sample["work"] or {}).get("message", {})
        print(f"{name}: in Crossref: {sample['work'] is not None}; "
              f"'updated-by' on the work itself: {[(u.get('type'), u.get('source')) for u in work.get('updated-by', [])]}")
    # 2. The matched papers of one cached paper, plus the two known examples.
    records = [record_with(RETRACTED_DOI), record_with(NORMAL_DOI)]
    for found in entries_of("1409.1556", LIVE_LIMIT):
        if len(records) >= LIVE_LIMIT:
            break
        matcher.match_record(found)       # from the cache
        if found.matched_paper:
            records.append(found)
    for record in records:
        retraction_checker.check_record(record)
    counts = {value: sum(r.retracted is value for r in records) for value in (True, False, None)}
    print(f"\n=== live check: {len(records)} papers -> retracted {counts[True]}, "
          f"not retracted {counts[False]}, not checked {counts[None]}")
    for record in records:
        paper = record.matched_paper
        print(f"- {paper.title[:70]} | DOI {paper.doi} | retracted={record.retracted}")
        for note in record.notes:
            if "retract" in note.lower() or "notice" in note:
                print(f"    note: {note}")
    print(f"\nexternal requests in this check: {budget.summary()['external'] - before}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "live":
        live_check()
    return 1 if run_checks() else 0


if __name__ == "__main__":
    sys.exit(main())
