"""
Check the Retriever.
Run from backend/:
  python -m citecheck.check_retriever        offline checks only (no network)
  python -m citecheck.check_retriever live   also a small live check (at most 15
                                             matched papers; answers are cached)
"""
import json
import logging
import sys
from pathlib import Path

import requests

from citecheck import budget, finder, matcher, openalex, retriever
from citecheck.record import CitationRecord, MatchedPaper

SAMPLES = Path(__file__).resolve().parent / "samples"
CACHE_DIR = Path(__file__).resolve().parents[2] / "pilot" / "cache"
LIVE_LIMIT = 15


def matched_record(sentence: str = "A TEST sentence about transfer learning [1].") -> CitationRecord:
    paper = MatchedPaper(title="TEST paper", openalex_id="https://openalex.org/W1")
    return CitationRecord(sentence=sentence, reference_text="[1] TEST.",
                          matched_paper=paper, status="matched")


def real_work() -> dict:
    """A REAL OpenAlex work saved earlier (samples/openalex_good_match.json)."""
    sample = json.loads((SAMPLES / "openalex_good_match.json").read_text(encoding="utf-8"))
    return sample["results"][0]


def check_abstract_rebuilt() -> None:
    work = {"abstract_inverted_index": {"world": [1], "Hello": [0], "again": [3], "hello": [2]}}
    assert openalex.abstract_text(work) == "Hello world hello again"
    assert openalex.abstract_text({}) == ""
    assert openalex.abstract_text({"abstract_inverted_index": None}) == ""


def check_cut_passages() -> None:
    text = "One two three. Four five six. " * 30   # made-up TEST text
    passages = retriever.cut_passages(text, max_words=10)
    assert all(len(p.split()) <= 10 for p in passages)
    assert " ".join(passages).split() == text.split()   # nothing lost, nothing added
    long_sentence = "word " * 100 + "end."
    assert len(retriever.cut_passages(long_sentence)[0].split()) == retriever.MAX_WORDS


def check_real_abstract() -> None:
    abstract = openalex.abstract_text(real_work())
    passages = retriever.cut_passages(abstract)
    assert abstract and passages
    assert all(len(p.split()) <= retriever.MAX_WORDS for p in passages)
    record = retriever.retrieve(matched_record(), get_work=lambda _: real_work())
    assert record.passages and all(p in abstract for p in record.passages)


def check_pick_passages() -> None:
    passages = ["TEST cats sleep a lot.", "TEST dogs bark loudly.", "TEST fish swim.",
                "TEST birds fly south.", "TEST horses run fast.", "TEST cows give milk."]
    picked = retriever.pick_passages(passages, "Dogs bark and horses run [1].", limit=2)
    assert picked == ["TEST dogs bark loudly.", "TEST horses run fast."], picked
    assert retriever.pick_passages(passages[:3], "anything") == passages[:3]


def check_missing_abstract() -> None:
    record = retriever.retrieve(matched_record(), get_work=lambda _: {"id": "W1"})
    assert record.passages == [] and record.notes == [retriever.NO_ABSTRACT_NOTE]


def check_no_matched_paper() -> None:
    record = CitationRecord(sentence="s", reference_text="r", verdict="could not verify")
    record = retriever.retrieve(record, get_work=lambda _: real_work())
    assert record.passages == [] and "no matched paper" in record.notes[0]


def check_errors_handled() -> None:
    for error in (requests.ConnectionError("TEST"), budget.BudgetUsedUp("TEST")):
        def broken(_):
            raise error
        record = retriever.retrieve(matched_record(), get_work=broken)
        assert record.status == "error" and record.notes, error


CHECKS = [
    ("abstract is rebuilt from the inverted index", check_abstract_rebuilt),
    ("passages are short and lose nothing", check_cut_passages),
    ("a real saved OpenAlex abstract gives passages", check_real_abstract),
    ("the passages closest to the sentence are kept", check_pick_passages),
    ("missing abstract gives the 'cannot tell' note", check_missing_abstract),
    ("no matched paper: retriever is skipped", check_no_matched_paper),
    ("network error and budget do not crash", check_errors_handled),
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
    """Retrieve passages for up to 15 papers matched in the Matcher's live check."""
    from citecheck.check_finder import read_pdf
    from citecheck.check_matcher import LIVE_LIMIT as MATCH_LIMIT, LIVE_PAPER
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    logging.getLogger("citecheck").setLevel("WARNING")
    if "openalex" in budget.summary()["stopped"]:
        print("live check NOT RUN (rate limited)")
        return
    before = budget.summary()["external"]
    records, seen = [], set()
    for found in finder.find_citations(read_pdf(CACHE_DIR / f"{LIVE_PAPER}.pdf")):
        if found.reference_text and found.reference_text not in seen:
            seen.add(found.reference_text)
            records.append(found)
    matched = [matcher.match_record(r) for r in records[:MATCH_LIMIT]]
    matched = [r for r in matched if r.status == "matched"][:LIVE_LIMIT]
    for record in matched:
        retriever.retrieve(record)
    with_abstract = [r for r in matched if r.passages]
    print(f"\n=== live check: {len(matched)} matched papers of {LIVE_PAPER}")
    print(f"with an abstract: {len(with_abstract)}, without: {len(matched) - len(with_abstract)}")
    words = [sum(len(p.split()) for p in r.passages) for r in with_abstract]
    if words:
        print(f"words of evidence per citation: min {min(words)}, max {max(words)}")
    for record in matched:
        print(f"- {record.matched_paper.title[:80]}: {len(record.passages)} passages")
        for note in record.notes:
            if "Judge should" not in note:
                print(f"    note: {note}")
    if with_abstract:
        print(f"\nexample passages for: {with_abstract[0].matched_paper.title}")
        for passage in with_abstract[0].passages:
            print(f"  | {passage}")
    print(f"\nnew external requests in this check: {budget.summary()['external'] - before}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failed = run_checks()
    if len(sys.argv) > 1 and sys.argv[1] == "live":
        live_check()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
