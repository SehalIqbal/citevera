"""
Check the Matcher.
Run from backend/:
  python -m citecheck.check_matcher          offline checks only (no network)
  python -m citecheck.check_matcher live     also ONE small live check on OpenAlex
                                             (at most 25 reference entries, cached)
"""
import json
from collections import Counter
import logging
import sys
from pathlib import Path

import requests

from citecheck import budget, finder, matcher, webcache
from citecheck.rate_limit import RateLimitGiveUp
from citecheck.record import CitationRecord

SAMPLES = Path(__file__).resolve().parent / "samples"
CACHE_DIR = Path(__file__).resolve().parents[2] / "pilot" / "cache"
LIVE_PAPER = "2005.11401"
LIVE_LIMIT = 25


def work(title, authors, year, doi=None, wid="W0"):
    """A MADE-UP work in the same shape as an OpenAlex answer."""
    return {"id": f"https://openalex.org/{wid}", "display_name": title,
            "publication_year": year, "doi": doi,
            "authorships": [{"author": {"display_name": name}} for name in authors],
            "abstract_inverted_index": {"TEST": [0], "abstract": [1]}}


def fake_search(results=None, doi_result=None, error=None):
    """Fake OpenAlex functions that answer from memory."""
    def title_search(title):
        if error:
            raise error
        return results or []

    def doi_search(doi):
        if error:
            raise error
        return doi_result
    return {"title": title_search, "doi": doi_search}


def record(entry: str) -> CitationRecord:
    return CitationRecord(sentence="TEST sentence [1].", reference_text=entry)


ENTRY = "[1] Anna Example and Bob Test. A TEST method for checking citations. In Test Venue, 2020."


def check_guess_title() -> None:
    cases = {
        ENTRY: "A TEST method for checking citations",
        "Smith, A., & Jones, B. (2019). TEST title two. Test Journal.": "TEST title two",
        "Bell, S., Upchurch, P., and Bala, K. Material TEST in the wild. CoRR, 2014.":
            "Material TEST in the wild",
        "[3] A. Author, “A quoted TEST title,” in Proc. Test, 2001.": "A quoted TEST title",
        "Anna Smith (2020) TEST title one. Retrieved from https://example.org": "TEST title one",
        "[9] Tom Test, Kristina N. Example, and Slav Test. Natural TEST: a benchmark. "
        "Journal, 2019.": "Natural TEST: a benchmark",
    }
    for entry, expected in cases.items():
        assert matcher.guess_title(entry) == expected, (entry, matcher.guess_title(entry))
    assert matcher.first_author(ENTRY) == "example"
    assert matcher.entry_year(ENTRY) == 2020


def check_guess_title_without_quotes() -> None:
    """U5: Springer, APA with a long author list, CEUR "A. Name, Title, in:", and the
    unquoted "and" style still right. TEST TEXT, made up."""
    many = ", ".join(f"Test{n}, A." for n in range(40))          # a very long author list
    cases = {
        "Example, A., Test, B.: A TEST method for checking citations. In: Test Venue (2020)":
            "A TEST method for checking citations",
        "TESTorg: TEST report: a model card for nothing. In: arXiv (2023)":
            "TEST report: a model card for nothing",
        f"{many}, & Last, Z. (2021). A TEST title after many authors. Test Journal.":
            "A TEST title after many authors",
        "[4] A. Example, B. Q. Test, G. Da Test Name, The TEST lab: one, two, and three, in: "
        "C. Editor (Eds.), Test Notes, 2023.": "The TEST lab: one, two, and three",
        "[5] D. P. Test, J. Example, TEST: A method for stochastic testing, 2017. arXiv:0000.00000.":
            "TEST: A method for stochastic testing",
        "[6] N. Test, F. Example, Toward TEST checking: Detecting TEST claims, Proceedings of "
        "the Test Conference, 2017.": "Toward TEST checking: Detecting TEST claims",
        "[7] A. Test, B. Example, and C. Last. An unquoted TEST title. Test Venue, 2020.":
            "An unquoted TEST title",
        "[8] Z. Changed, Bob Example, Carl Test, and Dora Last. A TEST title. Venue, 2018.":
            "A TEST title",
    }
    for entry, expected in cases.items():
        assert matcher.guess_title(entry) == expected, (entry, matcher.guess_title(entry))


def check_vs_et_al_and_labels() -> None:
    """Section 11: no cut at "vs." / "v.", no title starting with "et al.", and title
    comparison ignores <i> tags and "RETRACTED:"-style labels. TEST TEXT, made up."""
    cases = {
        "A. Test. Cats vs. dogs in TEST image classification. Test Venue, 2020.":
            "Cats vs. dogs in TEST image classification",
        "B. Example. TEST v. TEST: a legal benchmark. Test Journal, 2019.":
            "TEST v. TEST: a legal benchmark",
        "C. One, D. Two, E. Three, F. Four, G. Five, H. Six, et al. A TEST study of "
        "nothing. Test Journal, 2021.": "A TEST study of nothing",
    }
    for entry, expected in cases.items():
        assert matcher.guess_title(entry) == expected, (entry, matcher.guess_title(entry))
    title = "A TEST method for checking citations"
    for labelled in (f"<i>RETRACTED:</i> {title}", f"RETRACTED ARTICLE: {title}",
                     f"WITHDRAWN: {title}", f"<i>Retracted</i>\n   : {title}"):
        assert matcher.title_similarity(labelled, title) == 1.0, labelled
    # Comparison only: the stored title keeps its label.
    labelled_work = work(f"RETRACTED: {title}", ["Anna Example"], 2020)
    result = matcher.match_record(record(ENTRY), fake_search([labelled_work]))
    assert result.matched_paper.title == f"RETRACTED: {title}", result.notes
    # A label in the MIDDLE is not removed (only a leading one).
    assert matcher.title_similarity(f"On RETRACTED: {title}", title) < 1.0


def check_title_found_note() -> None:
    """U5 product note: the title fits but the author and year do not -> the verdict
    stays "could not verify", with a clear note. A plain miss gets no such note."""
    impostor = work("A TEST method for checking citations", ["Zed Other"], 1990)
    result = matcher.match_record(record(ENTRY), fake_search([impostor]))
    assert result.verdict == "could not verify" and result.matched_paper is None
    note = next(n for n in result.notes if n.startswith("found a paper with this title"))
    assert "'A TEST method for checking citations', 1990" in note, note
    assert "the first author and the year in the reference do not fit" in note, note
    # Right year, wrong author: 0.75 < 0.80, not accepted. (A wrong year with the
    # right author scores 0.85 and IS accepted, with the older "year differs" note.)
    author_only = work("A TEST method for checking citations", ["Zed Other"], 2020)
    result = matcher.match_record(record(ENTRY), fake_search([author_only]))
    assert result.verdict == "could not verify"
    assert any("but the first author in the reference does not fit" in n
               for n in result.notes), result.notes
    other = work("A completely different TEST paper about cooking", ["Anna Example"], 2020)
    result = matcher.match_record(record(ENTRY), fake_search([other]))
    assert not any(n.startswith("found a paper with this title") for n in result.notes)


def check_good_match() -> None:
    good = work("A TEST method for checking citations", ["Anna Example", "Bob Test"], 2020,
                doi="https://doi.org/10.0000/test")
    result = matcher.match_record(record(ENTRY), fake_search([good]))
    assert result.status == "matched" and result.verdict is None, result.notes
    assert result.match_score == 1.0 and result.matched_paper.doi == "10.0000/test"


def check_wrong_match_rejected() -> None:
    other = work("A completely different TEST paper about cooking", ["Anna Example"], 2020)
    result = matcher.match_record(record(ENTRY), fake_search([other]))
    assert result.verdict == "could not verify" and result.matched_paper is None
    # Same title, but another author and year: score 0.6, below 0.80.
    impostor = work("A TEST method for checking citations", ["Zed Other"], 1990)
    result = matcher.match_record(record(ENTRY), fake_search([impostor]))
    assert result.verdict == "could not verify", result.match_score


def check_ambiguous() -> None:
    # Two DIFFERENT titles (similarity 0.87 to each other), both close to the reference.
    one = work("A TEST method for checking citations in text", ["Anna Example"], 2020, wid="W1")
    two = work("A TEST method for checking citations of law", ["Anna Example"], 2020, wid="W2")
    result = matcher.match_record(record(ENTRY), fake_search([one, two]))
    assert result.verdict == "could not verify" and "ambiguous" in result.notes[0], result.notes


def check_versions_are_not_ambiguous() -> None:
    preprint = work("A TEST method for checking citations", ["Anna Example"], 2019, wid="W1")
    published = work("A TEST method for checking citations", ["Anna Example"], 2020, wid="W2")
    result = matcher.match_record(record(ENTRY), fake_search([preprint, published]))
    assert result.status == "matched" and result.matched_paper.year == 2020
    assert "versions" in result.notes[0]


def check_empty_result() -> None:
    result = matcher.match_record(record(ENTRY), fake_search([]))
    assert result.verdict == "could not verify" and "best score 0" in result.notes[0]
    result = matcher.match_record(record(""), fake_search([]))
    assert result.verdict == "could not verify" and "no reference entry" in result.notes[0]


def check_network_error() -> None:
    for error in (requests.ConnectionError("TEST: no network"), RateLimitGiveUp("TEST"),
                  budget.BudgetUsedUp("TEST"), budget.ServiceStopped("TEST")):
        result = matcher.match_record(record(ENTRY), fake_search(error=error))
        assert result.status == "error" and result.verdict is None, (error, result.notes)
        assert result.notes, error


def check_doi_first() -> None:
    entry = ENTRY + " doi: 10.0000/test."
    by_doi = work("A TEST method for checking citations", ["Anna Example"], 2020)
    result = matcher.match_record(record(entry), fake_search(results=[], doi_result=by_doi))
    assert result.status == "matched"


def check_saved_real_answers() -> None:
    """Real OpenAlex answers saved after the live check (samples/*.json)."""
    files = sorted(SAMPLES.glob("openalex_*.json"))
    assert files, "no saved samples yet: run the live check first"
    for path in files:
        sample = json.loads(path.read_text(encoding="utf-8"))
        result = matcher.match_record(record(sample["entry"]), fake_search(sample["results"]))
        got = result.matched_paper.title if result.matched_paper else result.verdict
        assert got == sample["expected"], (path.name, got)


# ------------------------------ the cascade ---------------------------------

GOOD = work("A TEST method for checking citations", ["Anna Example"], 2020, wid="W1")
OTHER = work("A TEST method for checking citations", ["Anna Example"], 2020,
             doi="10.0000/other", wid="W9")


def source(results=None, doi_result=None, error=None):
    return fake_search(results, doi_result, error)


def check_cascade_order() -> None:
    cascade = [("openalex", source([])), ("crossref", source([GOOD])),
               ("semanticscholar", source(error=AssertionError("must not be asked")))]
    result = matcher.match_record(record(ENTRY), sources=cascade)
    assert result.status == "matched" and result.matched_paper.source == "crossref"
    assert result.matched_paper.source_id == "https://openalex.org/W1"


def check_cascade_skips_failing_sources() -> None:
    cascade = [("openalex", source(error=requests.ConnectionError("TEST"))),
               ("crossref", source(error=RateLimitGiveUp("TEST"))),
               ("semanticscholar", source(error=budget.ServiceStopped("TEST"))),
               ("arxiv", {"title": lambda title: [GOOD]})]
    result = matcher.match_record(record(ENTRY), sources=cascade)
    assert result.status == "matched" and result.matched_paper.source == "arxiv"
    assert len([n for n in result.notes if n.startswith("matcher:")]) == 0   # matched: no noise


def check_cascade_nothing_found() -> None:
    cascade = [("openalex", source([])), ("crossref", source(error=requests.Timeout("TEST")))]
    result = matcher.match_record(record(ENTRY), sources=cascade)
    assert result.verdict == "could not verify" and result.status == "found"
    assert any("crossref: network" in n for n in result.notes), result.notes
    cascade = [("openalex", source(error=requests.Timeout("TEST")))]
    assert matcher.match_record(record(ENTRY), sources=cascade).status == "error"


def check_sources_disagree() -> None:
    entry = ENTRY + " doi: 10.0000/test."
    wrong_doi_paper = work("A cooking book about TEST soups", ["Zed Other"], 1999,
                           doi="10.0000/test")
    cascade = [("openalex", source(results=[], doi_result=wrong_doi_paper)),
               ("crossref", source([OTHER]))]
    result = matcher.match_record(record(entry), sources=cascade)
    assert result.verdict == "could not verify" and "sources disagree" in result.notes[-1]


def check_saved_answers_per_source() -> None:
    """REAL answers of Crossref, Semantic Scholar and arXiv saved from the live check."""
    from citecheck import sources
    readers = {"crossref": lambda a: [sources.from_crossref(i) for i in a["message"]["items"]],
               "semanticscholar": lambda a: [sources.from_s2(p) for p in a.get("data") or []],
               "arxiv": lambda a: [sources.from_arxiv(e) for e in
                                   sources.ET.fromstring(a).findall("a:entry", sources.ATOM)]}
    files = sorted(SAMPLES.glob("source_*.json"))
    assert files, "no saved source samples"
    for path in files:
        sample = json.loads(path.read_text(encoding="utf-8"))
        works = readers[sample["source"]](sample["answer"])
        cascade = [(sample["source"], {"title": lambda title, w=works: w})]
        result = matcher.match_record(record(sample["entry"]), sources=cascade)
        got = result.matched_paper.title if result.matched_paper else result.verdict
        assert got == sample["expected"], (path.name, got)


def check_glued_title_variant() -> None:
    entry = "[1] Anna Example. A stackaugmented TEST network. In Test Venue, 2020."
    fixed = work("A Stack-Augmented TEST Network", ["Anna Example"], 2020)
    asked = []

    def title_search(title):
        asked.append(title)
        return [fixed] if "stack-augmented" in title.lower() else []
    result = matcher.match_record(record(entry), sources=[("openalex", {"title": title_search})])
    assert result.status == "matched" and asked == ["A stackaugmented TEST network",
                                                    "A stack-augmented TEST network"], asked
    assert "splitting a glued word" in result.notes[-1]
    assert matcher.title_variants("Reaching state-of-theart results") == [
        "Reaching state-of-the-art results"]
    assert matcher.title_variants("Attention is all you need") == []


def check_semantic_scholar_order() -> None:
    from citecheck import sources
    names = [name for name, _ in sources.cascade()]
    if sources.S2_KEY:
        assert names == ["openalex", "crossref", "semanticscholar", "arxiv"]
    else:   # without a key it is asked only when the other three found nothing
        assert names == ["openalex", "crossref", "arxiv", "semanticscholar"]
    assert sources.s2_headers() == ({"x-api-key": sources.S2_KEY} if sources.S2_KEY else {})


class FakeErrorResponse:
    """A3: a FAKE error reply; its URL holds FAKE secrets that must never reach a note."""
    url = "http://export.arxiv.org/api/query?key=TESTkeyA3&mailto=test.a3@example.invalid"
    headers = {}

    def __init__(self, status_code):
        self.status_code = status_code


A3_SECRETS = ("http", "export.arxiv.org", "TESTkeyA3", "test.a3@example.invalid")


def check_error_note_has_status() -> None:
    """A3: an error status shows its number; other errors keep the type name."""
    for error, words in ((webcache.HttpStatusError(FakeErrorResponse(403)), "(HTTP 403)"),
                         (requests.ConnectionError(f"TEST {FakeErrorResponse.url}"),
                          "(ConnectionError)")):
        result = matcher.match_record(record(ENTRY), fake_search(error=error))
        note = " | ".join(result.notes)
        assert f"network or server error {words}" in note, note
        assert not any(secret in note for secret in A3_SECRETS), note


CHECKS = [
    ("title, author and year are read from entries", check_guess_title),
    ("U5: titles without quotes (Springer, long APA, CEUR, unquoted)",
     check_guess_title_without_quotes),
    ("U5: clear note when the title fits but author or year do not", check_title_found_note),
    ("section 11: no cut at vs./v., no leading et al., labels ignored in comparison",
     check_vs_et_al_and_labels),
    ("good match is accepted", check_good_match),
    ("wrong match is rejected", check_wrong_match_rejected),
    ("two different close papers = ambiguous", check_ambiguous),
    ("two versions of one paper are not ambiguous", check_versions_are_not_ambiguous),
    ("empty result = could not verify", check_empty_result),
    ("network error, rate limit and budget do not crash", check_network_error),
    ("A3: an error status shows its number in the note (no URL or key)",
     check_error_note_has_status),
    ("a DOI in the entry is used first", check_doi_first),
    ("saved real OpenAlex answers give the same result", check_saved_real_answers),
    ("cascade: the second source matches, the third is not asked", check_cascade_order),
    ("cascade: failing sources are skipped", check_cascade_skips_failing_sources),
    ("cascade: nothing found / every source failed", check_cascade_nothing_found),
    ("cascade: DOI and title point to different papers", check_sources_disagree),
    ("saved real answers of each other source", check_saved_answers_per_source),
    ("a title with a glued word is tried again split", check_glued_title_variant),
    ("Semantic Scholar's place in the cascade (key or no key)", check_semantic_scholar_order),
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


LIVE_PAPERS = [(LIVE_PAPER, LIVE_LIMIT), ("1409.1556", 15)]


def entries_of(paper: str, limit: int) -> list[CitationRecord]:
    """One record per distinct reference entry the Finder found in a cached paper."""
    from citecheck.check_finder import read_pdf  # reads the PDF; the Matcher takes text
    records, seen = [], set()
    for found in finder.find_citations(read_pdf(CACHE_DIR / f"{paper}.pdf")):
        if found.reference_text and found.reference_text not in seen:
            seen.add(found.reference_text)
            found.notes = []   # Finder notes are not about matching
            records.append(found)
    return records[:limit]


def live_check() -> None:
    """Match reference entries of two cached papers through the cascade."""
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    logging.getLogger("citecheck").setLevel("WARNING")
    before = budget.summary()["external"]
    for paper, limit in LIVE_PAPERS:
        if not (CACHE_DIR / f"{paper}.pdf").exists():
            print(f"live check for {paper} NOT RUN: the PDF is not in pilot/cache")
            continue
        records = entries_of(paper, limit)
        for item in records:
            matcher.match_record(item)
        by_source = Counter(r.matched_paper.source for r in records if r.matched_paper)
        unverified = [r for r in records if r.verdict == "could not verify"]
        errors = [r for r in records if r.status == "error"]
        print(f"\n=== live check: {len(records)} reference entries of {paper}")
        print(f"matched per source: {dict(by_source)}, could not verify: {len(unverified)}, "
              f"errors: {len(errors)}   (NOT checked by a human)")
        for item in records:
            paper_found = item.matched_paper
            found = (f"{paper_found.title}  [{paper_found.source}, score {item.match_score}]"
                     if paper_found else f"-- {item.verdict or item.status}")
            print(f"- {item.reference_text[:100]}\n    -> {found}")
            for note in item.notes:
                print(f"       note: {note[:170]}")
    print(f"\nexternal requests in this check: {budget.summary()['external'] - before}")
    print(f"budget so far: {budget.summary()}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failed = run_checks()
    if len(sys.argv) > 1 and sys.argv[1] == "live":
        live_check()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
