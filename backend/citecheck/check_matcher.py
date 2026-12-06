"""
Check the Matcher.
Run from backend/:
  python -m citecheck.check_matcher          offline checks only (no network)
  python -m citecheck.check_matcher live     also ONE small live check on OpenAlex
                                             (at most 25 reference entries, cached)
"""
import csv
import json
from collections import Counter
import logging
import sys
from pathlib import Path

import requests

from citecheck import author_year, budget, finder, matcher, webcache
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


# Step A: six real reference lines from a user's draft, used as TEST TEXT only
# (no rule in matcher.py knows these words), with the expected titles.
STEP_A_REAL = {
    "[3] Wang, L., Ma, C., Feng, X., Zhang, Z., Yang, H., Zhang, J., Chen, Z., Tang, J., "
    "Chen, X., Lin, Y., Zhao, W. X., Wei, Z., and Wen, J.-R. A Survey on Large Language Model "
    "Based Autonomous Agents. Frontiers of Computer Science, 18(6), 186345, 2024. "
    "arXiv:2308.11432.": "A Survey on Large Language Model Based Autonomous Agents",
    "[12] Li, G., Hammoud, H. A. A. K., Itani, H., Khizbullin, D., and Ghanem, B. CAMEL: "
    "Communicative Agents for \"Mind\" Exploration of Large Language Model Society. In Advances "
    "in Neural Information Processing Systems 36 (NeurIPS), 2023. arXiv:2303.17760.":
        "CAMEL: Communicative Agents for \"Mind\" Exploration of Large Language Model Society",
    "[14] Jimenez, C. E., Yang, J., Wettig, A., Yao, S., Pei, K., Press, O., and Narasimhan, K. "
    "SWE-bench: Can Language Models Resolve Real-World GitHub Issues? In International "
    "Conference on Learning Representations (ICLR), 2024. arXiv:2310.06770.":
        "SWE-bench: Can Language Models Resolve Real-World GitHub Issues?",
    "[21] Russell, S. and Norvig, P. Artificial Intelligence: A Modern Approach, 4th edition. "
    "Pearson, 2020.": "Artificial Intelligence: A Modern Approach, 4th edition",
    "[22] Mialon, G., Fourrier, C., Swift, C., Wolf, T., LeCun, Y., and Scialom, T. GAIA: A "
    "Benchmark for General AI Assistants. In International Conference on Learning "
    "Representations (ICLR), 2024. arXiv:2311.12983.": "GAIA: A Benchmark for General AI Assistants",
    "[24] Yao, S., Shinn, N., Razavi, P., and Narasimhan, K. tau-bench: A Benchmark for "
    "Tool-Agent-User Interaction in Real-World Domains. arXiv preprint arXiv:2406.12045, 2024.":
        "tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains",
}
# Made-up entries of the same shape with other words (TEST TEXT), so the rule is
# not tuned to the six above: a small first letter, "A ...", an all-capital word
# with "?", "&", a lowercase name particle ("L. v.") and "Authors: Title".
STEP_A_MADE_UP = {
    "Okafor, N., Brandt, K. L., and Petrova, M.-A. iFlow: Fast TEST Routing for Sparse "
    "Networks. In Proceedings of the TEST Workshop, 2022.":
        "iFlow: Fast TEST Routing for Sparse Networks",
    "Haddad, R. and Lindqvist, E. A Field Guide to TEST Citation Tools. Journal of TEST "
    "Studies, 12(3), 45-67, 2021.": "A Field Guide to TEST Citation Tools",
    "Moreau, C., Sato, Y. T., & Werra, L. v. DELTA-Q: Can We Measure TEST Drift? arXiv "
    "preprint arXiv:0000.00000, 2019.": "DELTA-Q: Can We Measure TEST Drift?",
    "Moreau, C., Sato, Y. T., Werra, L. v.: DELTA-Q: Can We Measure TEST Drift? arXiv "
    "preprint arXiv:0000.00000, 2019.": "DELTA-Q: Can We Measure TEST Drift?",
}


def check_title_after_author_list() -> None:
    """Step A: the title starts right after the whole "Surname, Initials" list,
    whatever its first word looks like. Real lines and made-up ones."""
    for entry, expected in {**STEP_A_REAL, **STEP_A_MADE_UP}.items():
        assert matcher.guess_title(entry) == expected, (entry[:60], matcher.guess_title(entry))
    # Safety net: a piece that starts like a venue or an arXiv line is never the
    # title; with no other piece, there is no guess (made-up TEST TEXT).
    assert matcher.guess_title("Ann Example Writer. In Proceedings of the TEST Conference, "
                               "2020.") == ""
    assert matcher.guess_title("Ann Example Writer. arXiv preprint arXiv:0000.00000, 2020.") == ""
    # Step A refinement (made-up TEST TEXT after a made-up author list):
    authors = "Okafor, N., Brandt, K. L., and Petrova, M. "
    # a. A title that starts with "In" is kept when it does not look like a venue.
    assert matcher.guess_title(authors + "In Defense of TEST Methods. Journal of TEST, 12, "
                               "2020.") == "In Defense of TEST Methods"
    assert matcher.guess_title(authors + "In-Context TEST Learning. arXiv preprint "
                               "arXiv:0000.00000, 2021.") == "In-Context TEST Learning"
    # b. "In" + a venue word, or "In" + a year or an "(ABC)", is a venue: no guess.
    assert matcher.guess_title(authors + "In Proceedings of the TEST Conference, 2020.") == ""
    assert matcher.guess_title(authors + "In International TEST Conference on X (ABC), "
                               "2024.") == ""
    # c. KNOWN LIMIT: a title that starts like initials is read as more initials of
    # the last author ("Petrova, M. A. I." is a valid name), so its first letters are
    # lost. Before Step A the venue line was taken instead.
    assert matcher.guess_title(authors + "A. I. in TEST Medicine. Journal of TEST, 3, "
                               "2019.") == "in TEST Medicine"
    assert matcher.guess_title(authors + "S. TEST Something. Journal of TEST, 3, 2019.") ==         "TEST Something"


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


def with_s2_setting(value, action):
    """Run action() with CITECHECK_USE_SEMANTIC_SCHOLAR set to value (None = not
    set), then put the old value back."""
    import os
    from citecheck import sources
    old = os.environ.pop(sources.S2_SETTING, None)
    try:
        if value is not None:
            os.environ[sources.S2_SETTING] = value
        return action()
    finally:
        os.environ.pop(sources.S2_SETTING, None)
        if old is not None:
            os.environ[sources.S2_SETTING] = old


def check_semantic_scholar_order() -> None:
    from citecheck import sources

    def names():
        return [name for name, _ in sources.cascade()]
    # Fix batch 1: OFF by default (not set, or anything but "1").
    for value in (None, "", "0", "yes"):
        assert with_s2_setting(value, names) == ["openalex", "crossref", "arxiv"], value
    on = with_s2_setting("1", names)
    if sources.S2_KEY:
        assert on == ["openalex", "crossref", "semanticscholar", "arxiv"]
    else:   # without a key it is asked only when the other three found nothing
        assert on == ["openalex", "crossref", "arxiv", "semanticscholar"]
    assert sources.s2_headers() == ({"x-api-key": sources.S2_KEY} if sources.S2_KEY else {})


def check_semantic_scholar_off_no_note() -> None:
    """Fix batch 1: OFF = Semantic Scholar is never asked and the record has no
    note about it. ON and not answering = its note, as before. The real
    cascade() order is used, with fake sources (no network)."""
    from citecheck import sources
    fakes = {"OPENALEX": ("openalex", source([])), "CROSSREF_SOURCE": ("crossref", source([])),
             "ARXIV_SOURCE": ("arxiv", {"title": lambda title: []}),
             "SEMANTIC_SCHOLAR": ("semanticscholar",
                                  source(error=budget.ServiceStopped(
                                      "semanticscholar was stopped after repeated rate limits")))}
    old = {name: getattr(sources, name) for name in fakes}
    try:
        for name, fake in fakes.items():
            setattr(sources, name, fake)
        off = with_s2_setting(None, lambda: matcher.match_record(record(ENTRY),
                                                                 sources=sources.cascade()))
        on = with_s2_setting("1", lambda: matcher.match_record(record(ENTRY),
                                                               sources=sources.cascade()))
    finally:
        for name, value in old.items():
            setattr(sources, name, value)
    assert off.verdict == "could not verify"
    assert not any("semanticscholar" in note.lower() for note in off.notes), off.notes
    assert any(note.startswith("matcher: semanticscholar: NOT RUN") for note in on.notes), on.notes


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


# ---------------------------------------------------------------------------
# A4: first author in IEEE "X. Surname et al., ..." references
# ---------------------------------------------------------------------------

# Six test strings BUILT BY CLAUDE CODE in the IEEE "X. Surname et al." form,
# with the papers' real titles. They are NOT the user's exact reference text.
A4_REFS = {
    "Brown": '[1] T. B. Brown et al., "Language models are few-shot learners," in Proc. NeurIPS, 2020.',
    "Kaplan": '[2] J. Kaplan et al., "Scaling laws for neural language models," arXiv:2001.08361, 2020.',
    "Hoffmann": '[3] J. Hoffmann et al., "Training compute-optimal large language models," '
                'in Proc. NeurIPS, 2022.',
    "Hu": '[4] E. J. Hu et al., "LoRA: Low-rank adaptation of large language models," in Proc. ICLR, 2022.',
    "Wei": '[5] J. Wei et al., "Chain-of-thought prompting elicits reasoning in large language models," '
           'in Proc. NeurIPS, 2022.',
    "Carlini": '[6] N. Carlini et al., "Extracting training data from large language models," '
               'in Proc. USENIX Security, 2021.',
}
# The cached OpenAlex work of each paper (title, year, first 3 authors copied
# from backend/data/cache/openalex; nothing invented).
A4_WORKS = {
    "Brown": work("Language Models are Few-Shot Learners", ["Brown, Tom B.", "Benjamin Mann",
                                                            "Nick Ryder"], 2020, wid="W3030163527"),
    "Kaplan": work("Scaling Laws for Neural Language Models", ["Jared Kaplan", "Sam McCandlish",
                                                               "Tom Henighan"], 2020, wid="W3001279689"),
    "Hoffmann": work("Training Compute-Optimal Large Language Models",
                     ["Jordan Hoffmann", "Sebastian Borgeaud", "Arthur Mensch"], 2022, wid="W7133225605"),
    "Hu": work("LoRA: Low-Rank Adaptation of Large Language Models",
               ["J. Edward Hu", "Yelong Shen", "Phillip Wallis"], 2022, wid="W3168867926"),
    "Wei": work("Chain-Of-Thought Prompting Elicits Reasoning in Large Language Models",
                ["Jason Wei", "Xuezhi Wang", "Dale Schuurmans"], 2022, wid="W7133224126"),
    "Carlini": work("Extracting Training Data from Large Language Models",
                    ["Nicholas Carlini", "Florian Tramèr", "Eric Wallace"], 2020, wid="W3112689365"),
}
BENCH = Path(__file__).resolve().parents[2] / "benchmark"


def check_a4_six_ieee_references() -> None:
    """Rule 1: each test reference matches its cached OpenAlex work with score 1.0
    (Brown, whose OpenAlex name is "Brown, Tom B.", needs Fix B)."""
    for name, ref in A4_REFS.items():
        result = matcher.match_record(record(ref), fake_search([A4_WORKS[name]]))
        assert result.status == "matched" and result.match_score == 1.0, (name, result.notes)


def check_a4_comma_names() -> None:
    """Fix B: "Surname, Given" names and suffixes from an index give the surname."""
    for name, key in (("Brown, Tom B.", "brown"), ("van den Oord, Aäron", "oord"),
                      ("Brown Jr., Tom", "brown"), ("Brown, Tom B., Jr.", "brown"),
                      ("Tom Brown III", "brown"), ("OpenAI, Inc.", "openai"),
                      ("Tom B. Brown", "brown"), ("Ivan Ivanov", "ivanov"), ("", "")):
        assert matcher.work_author_key(name) == key, (name, matcher.work_author_key(name))


def check_a4_et_al_forms() -> None:
    """Rule 2: "et al" at the end of the first author is removed (with or without the dot)."""
    for ref in ('[1] T. B. Brown et al., "Language models are few-shot learners," 2020.',
                "Brown et al. (2020). Language models are few-shot learners.",
                "Tom B. Brown et al. Language models are few-shot learners. 2020.",
                '[1] T. B. Brown et al, "Language models are few-shot learners," 2020.'):
        assert matcher.first_author(ref) == "brown", (ref, matcher.first_author(ref))


def check_a4_no_false_match() -> None:
    """Rule 3: an invented title with "T. B. Brown et al." does not match; a real
    title with a wrong first author stays at 0.75 and is rejected."""
    invented = ('[1] T. B. Brown et al., "Curriculum-guided sparse retrieval for TEST audio '
                'captioning," in Proc. NeurIPS, 2020.')
    for candidates in ([A4_WORKS["Brown"]], list(A4_WORKS.values())):
        result = matcher.match_record(record(invented), fake_search(candidates))
        assert result.matched_paper is None, result.notes
    wrong = '[2] J. Smith et al., "Scaling laws for neural language models," arXiv:2001.08361, 2020.'
    title = matcher.guess_title(wrong)
    assert matcher.score(wrong, title, A4_WORKS["Kaplan"])["score"] == 0.75
    result = matcher.match_record(record(wrong), fake_search([A4_WORKS["Kaplan"]]))
    assert result.matched_paper is None, result.notes


def check_a4_made_up_sets_from_cache() -> None:
    """Rule 4: the made-up references (FABRICATED, WRONG_DETAILS) still match
    nothing, using the REAL saved answers. The network is blocked."""
    def no_network(*_, **__):
        raise requests.ConnectionError("TEST: network blocked in this check")
    with open(BENCH / "synthetic_refs.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    saved = webcache._send
    webcache._send = no_network
    try:
        for kind in ("FABRICATED", "WRONG_DETAILS"):
            part = [r for r in rows if r["kind"] == kind]
            hits = [r["id"] for r in part
                    if matcher.match_record(record(r["reference_text"])).matched_paper]
            assert len(part) == 30 and not hits, (kind, hits)
    finally:
        webcache._send = saved


def check_a4_old_keys_unchanged() -> None:
    """Rule 5: for every reference in the old data files, the first-author key is
    the same as without Fix A (none of them ends in "et al")."""
    files = {"u5_dev.csv": "reference_text", "u5_heldout.csv": "reference_text",
             "synthetic_refs.csv": "reference_text", "to_label_labelled.csv": "cited_reference",
             "to_label_b2_labelled.csv": "cited_reference", "set_a_auto_pairs.csv": "cited_reference"}
    count = 0
    for name, column in files.items():
        with open(BENCH / name, encoding="utf-8", newline="") as f:
            for ref in {row[column] for row in csv.DictReader(f)}:
                old_key = author_year.name_key(author_year.entry_surname(matcher.strip_number(ref)))
                assert matcher.first_author(ref) == old_key, (name, ref[:80])
                count += 1
    assert count == 420, count   # unique per file (388 across all files)


# ------------------------- Step B: lookup by arXiv ID -------------------------
# Made-up TEST TEXT, except the [24] line, which is a user's real reference line
# used as test text only. No rule in matcher.py knows these words.

def must_not_search(title):
    raise AssertionError("the title search must not run")


def id_cascade(found=None, title_results=None, calls=None):
    """A fake cascade: OpenAlex answers the arXiv-ID lookup with `found`; its
    title search returns title_results (or must not run when calls is None)."""
    def title_search(title):
        if calls is None:
            return must_not_search(title)
        calls.append(title)
        return title_results or []
    return [("openalex", {"title": title_search, "doi": lambda doi: None,
                          "arxiv_id": lambda arxiv_id: found}),
            ("crossref", {"title": title_search,
                          "doi": lambda doi: (_ for _ in ()).throw(AssertionError("crossref"))})]


ID_ENTRY_STYLES = [
    # no title can be guessed, and first_author() reads "n" here (the style it cannot read)
    "Okafor N, Brandt K. TEST Routing for Sparse Graph Networks. arXiv:0000.00001, 2021.",
    # a wrong title guess (the arXiv line is glued to the title by ";")
    "Okafor, N. et al.: TEST Routing for Sparse Graph Networks; arXiv:0000.00001, 2021",
]
ID_RECORD = work("TEST Routing for Sparse Graph Networks", ["Nadia Okafor", "Karl Brandt"], 2019,
                 wid="W77")
REAL_24 = ("[24] Yao, S., Shinn, N., Razavi, P., and Narasimhan, K. tau-bench: A Benchmark for "
           "Tool-Agent-User Interaction in Real-World Domains. arXiv preprint arXiv:2406.12045, 2024.")


def check_arxiv_id_right_paper() -> None:
    """(a) the ID finds the right paper: accepted even when the title guess is wrong
    or missing and the first author cannot be read; no title search; the year (2019
    vs 2021) is not used. Also the "Okafor N, Brandt K." author style."""
    for entry in ID_ENTRY_STYLES:
        assert matcher.guess_title(entry) != ID_RECORD["display_name"], entry
        result = matcher.match_record(record(entry), sources=id_cascade(found=ID_RECORD))
        assert result.status == "matched" and result.matched_paper.title == ID_RECORD["display_name"]
        assert any("matched by the arXiv ID" in note for note in result.notes), result.notes
    assert matcher.first_author(ID_ENTRY_STYLES[0]) == "n"            # the old rule fails here
    assert matcher.author_fits_entry(ID_ENTRY_STYLES[0], ID_RECORD)   # the new test does not


def check_arxiv_id_wrong_paper() -> None:
    """(b) the ID belongs to a different paper: rejected with a clear note, and the
    title search runs as before. A short record title never fits by chance."""
    other = work("A Different TEST Study of Weather Forecasting Methods", ["Ivan Other"], 2021)
    calls = []
    result = matcher.match_record(record(ID_ENTRY_STYLES[1]),
                                  sources=id_cascade(found=other, calls=calls))
    assert result.status != "matched" and calls, (result.status, calls)
    assert any("belongs to a different paper" in note for note in result.notes), result.notes
    # Same authors, other title: still rejected (the title must be in the entry).
    same_authors = work("Another TEST Paper on Something Else Entirely", ["Nadia Okafor"], 2021)
    assert not matcher.id_hit_fits(ID_ENTRY_STYLES[1], same_authors)
    # Right title words, no author in common: rejected.
    no_author = work("TEST Routing for Sparse Graph Networks", ["Ivan Other"], 2021)
    assert not matcher.id_hit_fits(ID_ENTRY_STYLES[1], no_author)
    # A record title shorter than ID_MIN_TITLE_WORDS cannot fit by chance.
    assert matcher.title_share_in_entry(work("TEST Routing", ["Nadia Okafor"], 2021),
                                        ID_ENTRY_STYLES[1]) == 0.0


def check_arxiv_id_greek_title() -> None:
    """(c) the [24] line and a fake record titled with the Greek letter: accepted
    without a title search. "τ-bench" and "tau-bench" fold to the same words."""
    assert matcher.fold_words("τ-bench") == matcher.fold_words("tau-bench") == ["tau", "bench"]
    fake = work("τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains",
                ["S. Yao", "N. Shinn", "P. Razavi", "K. Narasimhan"], 2024, wid="W24")
    assert matcher.arxiv_id_in(REAL_24) == "2406.12045"
    result = matcher.match_record(record(REAL_24), sources=id_cascade(found=fake))
    assert result.status == "matched" and result.matched_paper.title == fake["display_name"]


def check_arxiv_id_author_test() -> None:
    """Step B author test (option 2): the record's FIRST author must be among the
    first 4 words of the entry, or the entry's first author among the record's
    authors. Made-up TEST TEXT."""
    # S024-like: the right ID, but another first author ("Ostrowska") -> rejected,
    # although the record's 2nd author ("Brandt") is written in the entry.
    wrong_first = "Ostrowska, D., Brandt, K. TEST Routing for Sparse Graph Networks. arXiv:0000.00001, 2021."
    assert not matcher.author_fits_entry(wrong_first, ID_RECORD)
    result = matcher.match_record(record(wrong_first), sources=id_cascade(found=ID_RECORD, calls=[]))
    assert result.status != "matched", result.status
    assert any("first author in your reference does not fit" in n for n in result.notes), result.notes
    # "Okafor N, Brandt K." and "Firstname Surname and Firstname Surname." -> accepted.
    for entry in (ID_ENTRY_STYLES[0],
                  "Nadia Okafor and Karl Brandt. TEST Routing for Sparse Graph Networks. "
                  "arXiv:0000.00001, 2021."):
        assert matcher.author_fits_entry(entry, ID_RECORD), entry
        result = matcher.match_record(record(entry), sources=id_cascade(found=ID_RECORD))
        assert result.status == "matched", (entry, result.notes)


def check_arxiv_id_lookup_fails() -> None:
    """Step B: an ID lookup that cannot be asked (network error) does not stop the
    Matcher: the title path runs as before. Without a title, the result is the
    one from before Step B ("could not find a title"), not an error."""
    def failing(arxiv_id):
        raise requests.ConnectionError("TEST: network down")
    entry = "Okafor, N. and Brandt, K. TEST Routing for Sparse Graph Networks. arXiv:0000.00001, 2021."
    cascade = [("openalex", {"title": lambda title: [ID_RECORD], "doi": lambda doi: None,
                             "arxiv_id": failing})]
    result = matcher.match_record(record(entry), sources=cascade)
    assert result.status == "matched" and not any("arXiv ID" in n for n in result.notes)
    no_title = "Okafor N, Brandt K. arXiv:0000.00001, 2021."
    assert matcher.guess_title(no_title) == ""
    result = matcher.match_record(record(no_title), sources=cascade)
    assert result.status != "error" and result.verdict == "could not verify", result.status
    assert "could not find a title in the reference entry" in result.notes, result.notes


def check_no_arxiv_id_unchanged() -> None:
    """(d) no arXiv ID in the entry: the ID lookup is never asked, and the title
    path gives the same result as before. A DOI 10.48550/... is never sent to
    Crossref, and a DOI hit can also be accepted by the whole-entry rule."""
    cascade = [("openalex", {"title": lambda title: [GOOD], "doi": lambda doi: None,
                             "arxiv_id": lambda arxiv_id: (_ for _ in ()).throw(
                                 AssertionError("no ID lookup without an ID"))})]
    result = matcher.match_record(record(ENTRY), sources=cascade)
    assert result.status == "matched" and result.matched_paper.source_id == GOOD["id"]
    assert not any("arXiv ID" in note for note in result.notes)
    entry = ID_ENTRY_STYLES[1].replace("arXiv:0000.00001", "doi: 10.48550/arXiv.0000.00001")
    cascade = [("crossref", {"title": lambda title: [],
                             "doi": lambda doi: (_ for _ in ()).throw(AssertionError("crossref"))}),
               ("openalex", {"title": lambda title: [], "doi": lambda doi: ID_RECORD})]
    result = matcher.match_record(record(entry), sources=cascade)
    assert result.status == "matched" and result.matched_paper.title == ID_RECORD["display_name"]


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
    ("A4 rule 1: six IEEE 'X. Surname et al.' references match with score 1.0",
     check_a4_six_ieee_references),
    ("A4 Fix B: 'Surname, Given' names and Jr./III suffixes give the surname",
     check_a4_comma_names),
    ("A4 rule 2: 'et al' / 'et al.' after the first author gives the surname",
     check_a4_et_al_forms),
    ("A4 rule 3: invented title or wrong first author does not match", check_a4_no_false_match),
    ("A4 rule 4: made-up reference sets still match nothing (saved answers)",
     check_a4_made_up_sets_from_cache),
    ("A4 rule 5: first-author keys of the old data are unchanged", check_a4_old_keys_unchanged),
    ("a DOI in the entry is used first", check_doi_first),
    ("saved real OpenAlex answers give the same result", check_saved_real_answers),
    ("cascade: the second source matches, the third is not asked", check_cascade_order),
    ("cascade: failing sources are skipped", check_cascade_skips_failing_sources),
    ("cascade: nothing found / every source failed", check_cascade_nothing_found),
    ("cascade: DOI and title point to different papers", check_sources_disagree),
    ("saved real answers of each other source", check_saved_answers_per_source),
    ("a title with a glued word is tried again split", check_glued_title_variant),
    ("Step B (a): right arXiv ID accepted (wrong title guess, Okafor N style)",
     check_arxiv_id_right_paper),
    ("Step B (b): wrong arXiv ID rejected with a note; title search runs",
     check_arxiv_id_wrong_paper),
    ("Step B (c): the [24] line with a Greek-letter record title is accepted",
     check_arxiv_id_greek_title),
    ("Step B: author test (wrong first author rejected; Okafor N and full-name styles accepted)",
     check_arxiv_id_author_test),
    ("Step B: a failing ID lookup falls through to the title path (no error)",
     check_arxiv_id_lookup_fails),
    ("Step B (d): no arXiv ID = old behaviour; no 10.48550 DOI to Crossref",
     check_no_arxiv_id_unchanged),
    ("Step A: title right after the whole author list (real and made-up lines)",
     check_title_after_author_list),
    ("Semantic Scholar's place in the cascade (off by default; key or no key)",
     check_semantic_scholar_order),
    ("Semantic Scholar off: never asked, no note; on: its note as before",
     check_semantic_scholar_off_no_note),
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
