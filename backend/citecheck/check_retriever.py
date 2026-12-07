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
import tempfile
from pathlib import Path

import requests

from citecheck import budget, fakes, finder, matcher, openalex, retriever, sources, webcache
from citecheck.rate_limit import RateLimitGiveUp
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
    # C4: the paper has no PDF link, so that is said first (was: silent).
    assert record.passages == [] and record.notes[-1] == retriever.NO_ABSTRACT_NOTE
    assert len(record.notes) == 2 and record.notes[0].endswith("(reason code: no_pdf_link)")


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


# --------------------------- hybrid and full text ----------------------------

# Made-up TEST passages: only one of them is about the claim.
FILLER = ["The TEST weather was sunny and warm all week.",
          "A TEST recipe needs flour, sugar and two eggs.",
          "The TEST train leaves the station at nine.",
          "Our TEST garden has roses and tulips in spring.",
          "The TEST museum opens a new hall next month.",
          "A TEST football match ended in a draw.",
          "The TEST library lends books for three weeks."]


def flat_embedder(texts):
    """A fake meaning model that sees no difference between texts."""
    return [[1.0, 0.0] for _ in texts]


def check_keyword_finds_planted() -> None:
    planted = "Transformers rely on self-attention instead of recurrence."
    pool = FILLER[:3] + [planted] + FILLER[3:]
    order, note = retriever.rank_passages("self-attention replaces recurrence in Transformers",
                                          pool, embedder=flat_embedder)
    assert pool[order[0]] == planted and note == ""


def check_meaning_finds_planted() -> None:
    # No shared topic word with the query: keyword search alone cannot find it.
    planted = "Kittens nap for most of the day."
    pool = FILLER[:4] + [planted] + FILLER[4:]
    query = "Young cats sleep a lot."
    assert not (retriever.topic_words(query) & retriever.topic_words(planted))
    order, _ = retriever.rank_passages(query, pool)   # the REAL local model
    assert pool[order[0]] == planted, [pool[i] for i in order[:3]]


def check_fusion() -> None:
    # Item 2 is 2nd and 1st; item 0 is 1st and 3rd; item 1 is 3rd and 2nd.
    order = retriever.fuse([3.0, 1.0, 2.0], [0.0, 1.0, 2.0])
    assert order == [2, 0, 1], order
    assert retriever.ranks([5.0, 5.0, 1.0]) == [0, 0, 2]   # ties share a place
    assert retriever.fuse([1.0, 2.0]) == [1, 0]


def check_best_abstract_kept() -> None:
    abstract = ["An abstract about TEST soil and farming."]
    full = [f"Self-attention TEST passage number {n} about Transformers." for n in range(8)]
    chosen, rest, _ = retriever.choose_passages("self-attention in Transformers", abstract, full,
                                                embedder=flat_embedder)
    assert len(chosen) == retriever.TOP_PASSAGES and abstract[0] in chosen
    assert rest and not set(rest) & set(chosen)


def check_abstract_copy_dropped() -> None:
    abstract = ["We present a TEST model that reads long documents quickly."]
    full = ["We present a TEST model that reads long documents very quickly.",
            "A different TEST paragraph about the experiments."]
    chosen, rest, _ = retriever.choose_passages("TEST model", abstract, full,
                                                embedder=flat_embedder)
    assert len(chosen + rest) == 2 and full[0] not in chosen + rest


def check_token_limit() -> None:
    long_parts = [" ".join(["word"] * 70) + f" {n}" for n in range(5)]
    chosen, _, _ = retriever.choose_passages("a claim", long_parts, [], embedder=flat_embedder)
    assert retriever.estimated_tokens("a claim", chosen) <= retriever.MAX_PROMPT_TOKENS
    assert all(len(p.split()) <= retriever.MAX_PASSAGE_WORDS for p in chosen)


def paper_with(abstract="", arxiv_id=None, pdf_url=None):
    return MatchedPaper(title="TEST paper", abstract=abstract, arxiv_id=arxiv_id, pdf_url=pdf_url)


def check_full_text_used() -> None:
    item = CitationRecord(sentence="Self-attention replaces recurrence [1].", reference_text="[1] T.",
                          matched_paper=paper_with("A TEST abstract about models."), status="matched")
    full = ["Self-attention replaces recurrence in our TEST model."] + FILLER
    item = retriever.retrieve(item, get_full_text=lambda p: (full, ""), embedder=flat_embedder)
    assert full[0] in item.passages and "A TEST abstract about models." in item.passages
    assert item.extra_passages


def check_pdf_failure_and_size_limit() -> None:
    def too_large(service, url):
        raise webcache.TooLarge(url)

    def broken(service, url):
        raise requests.ConnectionError("TEST")
    old = webcache.get_pdf
    try:
        for fake, words in ((too_large, "larger than"), (broken, "could not be downloaded"),
                            (lambda s, u: None, "gave no PDF")):
            webcache.get_pdf = fake
            parts, note = retriever.full_text_passages(paper_with(pdf_url="https://example.invalid/x.pdf"))
            assert parts == [] and words in note, note
    finally:
        webcache.get_pdf = old
    # The record keeps working with the abstract only.
    item = CitationRecord(sentence="TEST claim [1].", reference_text="[1] T.", status="matched",
                          matched_paper=paper_with("A TEST abstract."))
    item = retriever.retrieve(item, get_full_text=lambda p: ([], "full text could not be read"),
                              embedder=flat_embedder)
    assert item.passages == ["A TEST abstract."] and item.status == "matched"
    assert retriever.pdf_source(paper_with()) == ("", "")
    assert retriever.pdf_source(paper_with(arxiv_id="1706.03762"))[0] == "arxiv"
    assert not retriever.readable("short")


TIME = r"\d+\.\d s"   # a number of seconds in the timing line, e.g. "0.0 s"


def check_timing_line() -> None:
    """Timing log only: retrieve() keeps the seconds of each sub-step (fake
    embedder, fake full text, no network), and the passages it chooses are
    exactly those chosen without the timing code (choose_passages called alone)."""
    import re
    abstract = "A TEST abstract about models. It has two short sentences."
    full = ["Self-attention replaces recurrence in our TEST model."] + FILLER
    item = CitationRecord(sentence="Self-attention replaces recurrence [1].", reference_text="[1] T.",
                          matched_paper=paper_with(abstract), status="matched")
    item = retriever.retrieve(item, get_full_text=lambda p: (full, ""), embedder=flat_embedder)
    line = retriever.timing_line()
    count = len(retriever.cut_passages(abstract)) + len(full)
    pattern = (f"^abstract {TIME}; full text {TIME}; {count} passages \\(cut {TIME}\\); "
               f"embeddings for {count} passages {TIME} \\(no saved copy: computed now\\); "
               f"ranking {TIME}$")
    assert re.match(pattern, line), line
    assert retriever.timing_line() == ""   # read once, then forgotten
    # Same passages as without the timing code.
    query = retriever.judge.claim_for(item)
    chosen, rest, _ = retriever.choose_passages(query, retriever.cut_passages(abstract), full,
                                                embedder=flat_embedder)
    assert item.passages == chosen and item.extra_passages == rest
    # Keyword-only ranking: no embeddings are computed, and the line says so.
    item = CitationRecord(sentence="Self-attention replaces recurrence [1].", reference_text="[1] T.",
                          matched_paper=paper_with(abstract), status="matched")
    retriever.retrieve(item, get_full_text=lambda p: (full, ""), mode="keyword")
    assert "; embeddings not used; ranking " in retriever.timing_line()


def check_timing_full_text_source() -> None:
    """Timing log only: the line says whether the full text came from the saved
    text (cache) or was downloaded, with the PDF read time. Fakes, no network;
    the cache files go to a temporary folder."""
    import tempfile
    text = "Self-attention replaces recurrence in this TEST model. " * 60   # readable
    old = (webcache.cache_file, webcache.get_pdf, retriever.pdf_text)
    with tempfile.TemporaryDirectory() as folder:
        def temp_cache_file(service, key, suffix=".json"):
            return Path(folder) / service / (str(abs(hash(key))) + suffix)
        webcache.cache_file = temp_cache_file
        webcache.get_pdf = lambda service, url: Path(folder) / "fake.pdf"
        retriever.pdf_text = lambda path: text
        try:
            lines = []
            for _ in range(2):   # 1st: downloaded (and saved), 2nd: from the saved text
                item = CitationRecord(sentence="Self-attention replaces recurrence [1].",
                                      reference_text="[1] T.", status="matched",
                                      matched_paper=paper_with("A TEST abstract.", arxiv_id="0000.00001"))
                retriever.retrieve(item, embedder=flat_embedder)
                lines.append(retriever.timing_line())
                assert item.passages
        finally:
            webcache.cache_file, webcache.get_pdf, retriever.pdf_text = old
    assert "; full text downloaded (download 0.0 s, PDF read 0.0 s) " in lines[0], lines[0]
    assert "; full text from cache " in lines[1], lines[1]


def check_full_text_reason_codes() -> None:
    """C4: EVERY path that ends with 0 full-text passages gives a note with its
    reason code, and the note reaches the record (Technical details). Fakes only."""
    import tempfile
    old = (webcache.cache_file, webcache.get_pdf, retriever.pdf_text)
    seen = {}
    with tempfile.TemporaryDirectory() as folder:
        count = [0]

        def temp_cache_file(service, key, suffix=".json"):
            count[0] += 1   # a new file name every time: nothing is "already saved"
            return Path(folder) / service / (str(count[0]) + suffix)
        webcache.cache_file = temp_cache_file

        def raises(error):
            def fake(service, url):
                raise error
            return fake

        def unreadable(path):
            raise ValueError("TEST broken PDF")
        cases = {
            "too_large": (raises(webcache.TooLarge("TEST")), None),
            "not_run": (raises(budget.BudgetUsedUp("TEST budget")), None),
            "download_failed": (raises(requests.ConnectionError("TEST")), None),
            "not_a_pdf": (lambda service, url: None, None),
            "parse_failed": (lambda service, url: Path(folder) / "x.pdf", unreadable),
            "too_little_text": (lambda service, url: Path(folder) / "x.pdf", lambda path: "TEST"),
        }
        try:
            for code, (get_pdf, read) in cases.items():
                webcache.get_pdf = get_pdf
                retriever.pdf_text = read or old[2]
                passages, note = retriever.full_text_passages(paper_with(arxiv_id="0000.00001"))
                seen[code] = (passages, note)
        finally:
            webcache.cache_file, webcache.get_pdf, retriever.pdf_text = old
    seen["no_pdf_link"] = retriever.full_text_passages(paper_with())
    assert set(seen) == retriever.FULL_TEXT_CODES
    for code, (passages, note) in seen.items():
        assert passages == [] and note.endswith(f"(reason code: {code})"), (code, note)
    # The note reaches the record, also when the abstract is used.
    item = CitationRecord(sentence="TEST claim [1].", reference_text="[1] T.", status="matched",
                          matched_paper=paper_with("A TEST abstract about routing."))
    item = retriever.retrieve(item, embedder=flat_embedder)
    assert any(n.endswith("(reason code: no_pdf_link)") for n in item.notes), item.notes


def check_no_evidence() -> None:
    item = CitationRecord(sentence="TEST claim [1].", reference_text="[1] T.", status="matched",
                          matched_paper=paper_with(""))
    item = retriever.retrieve(item, get_full_text=lambda p: ([], ""))
    assert item.passages == [] and item.notes == [retriever.NO_ABSTRACT_NOTE]


# ---------------- R1: OpenAlex lookup by DOI (fake lookups, no network) ----------------

def crossref_like_record(**paper_fields) -> CitationRecord:
    """A paper as Crossref gives it: a DOI, but no abstract and no OpenAlex ID."""
    fields = {"title": "TEST paper", "doi": "10.9999/TEST.1", "source": "crossref", **paper_fields}
    return CitationRecord(sentence="Self-attention replaces recurrence [1].", reference_text="[1] T.",
                          matched_paper=MatchedPaper(**fields), status="matched")


def must_not_be_called(*_):
    raise AssertionError("this lookup must not run")


def check_doi_lookup_fills_passages() -> None:
    calls = []

    def fake_by_doi(doi):
        calls.append(doi)
        return {"id": "https://openalex.org/W999", "abstract": "Self-attention replaces "
                "recurrence in this TEST model.", "arxiv_id": "", "pdf_url": None}
    item = retriever.retrieve(crossref_like_record(arxiv_id="1234.56789"), get_by_doi=fake_by_doi,
                              get_work=must_not_be_called, get_full_text=lambda p: ([], ""),
                              embedder=flat_embedder)
    assert calls == ["10.9999/TEST.1"], calls                     # exactly one lookup
    assert item.passages == ["Self-attention replaces recurrence in this TEST model."]
    assert retriever.DOI_TEXT_NOTE in item.notes
    paper = item.matched_paper
    assert paper.openalex_id == "https://openalex.org/W999"      # filled: it was missing
    assert paper.arxiv_id == "1234.56789"                        # kept: it was already there


def check_doi_lookup_only_when_needed() -> None:
    cases = [crossref_like_record(abstract="A TEST abstract about self-attention."),  # has an abstract
             crossref_like_record(openalex_id="https://openalex.org/W1"),             # has an OpenAlex ID
             crossref_like_record(doi=None)]                                          # no DOI
    for item in cases:
        item = retriever.retrieve(item, get_by_doi=must_not_be_called,
                                  get_work=lambda _: {"id": "W1"},
                                  get_full_text=lambda p: ([], ""), embedder=flat_embedder)
        assert retriever.DOI_TEXT_NOTE not in item.notes
        assert retriever.NO_TEXT_FETCHED_NOTE not in item.notes


def check_doi_lookup_failure_note() -> None:
    def raising(error):
        def lookup(_):
            raise error
        return lookup
    for lookup in (raising(requests.ConnectionError("TEST")), raising(RateLimitGiveUp("TEST")),
                   raising(budget.BudgetUsedUp("TEST")), lambda _: None):
        item = retriever.retrieve(crossref_like_record(), get_by_doi=lookup,
                                  get_work=must_not_be_called, get_full_text=lambda p: ([], ""))
        assert item.passages == [] and item.status == "matched", item.notes
        assert item.notes == [retriever.NO_TEXT_FETCHED_NOTE, retriever.NO_ABSTRACT_NOTE], item.notes


class FakeErrorResponse:
    """A3: a FAKE error reply; its URL holds FAKE secrets that must never reach a note."""
    url = "https://arxiv.org/pdf/1706.03762?key=TESTkeyA3&mailto=test.a3@example.invalid"
    headers = {}

    def __init__(self, status_code):
        self.status_code = status_code


A3_SECRETS = ("http", "arxiv.org", "TESTkeyA3", "test.a3@example.invalid")


def check_error_notes_have_status() -> None:
    """A3: the PDF note and the abstract-error note show "HTTP 403"; a
    connection error still shows its type name; no URL, key or email."""
    forbidden = webcache.HttpStatusError(FakeErrorResponse(403))
    broken = requests.ConnectionError(f"TEST {FakeErrorResponse.url}")
    old = webcache.get_pdf
    try:
        for error, words in ((forbidden, "(HTTP 403)"), (broken, "(ConnectionError)")):
            def fake_pdf(service, url, error=error):
                raise error
            webcache.get_pdf = fake_pdf
            _, note = retriever.full_text_passages(
                paper_with(pdf_url="https://example.invalid/a3-test-not-cached.pdf"))
            assert note == (f"full text could not be downloaded {words} "
                            "(reason code: download_failed)"), note   # C4: code added

            def fake_work(openalex_id, error=error):
                raise error
            paper = paper_with("")
            paper.openalex_id = "https://openalex.org/W1"
            item = CitationRecord(sentence="TEST claim [1].", reference_text="[1] T.",
                                  status="matched", matched_paper=paper)
            item = retriever.retrieve(item, get_work=fake_work, get_full_text=lambda p: ([], ""))
            assert f"retriever failed: network or server error {words}" in item.notes, item.notes
            assert not any(s in n for s in A3_SECRETS for n in item.notes + [note]), item.notes
    finally:
        webcache.get_pdf = old


# ---- the last-resort abstract from Europe PMC (FAKE lookups and answers only) ----

FAKE_ABSTRACT = "Self-attention can replace recurrence. This is a TEST abstract."


def no_text_record(**paper_fields) -> CitationRecord:
    """A matched paper with a DOI, an OpenAlex ID and no text (the usual case)."""
    fields = {"openalex_id": "https://openalex.org/W1", "source": "openalex", **paper_fields}
    return crossref_like_record(**fields)


def retrieve_with_backup(record, get_backup, full=()):
    return retriever.retrieve(record, get_work=lambda _: {"id": "W1"},
                              get_full_text=lambda p: (list(full), ""),
                              embedder=flat_embedder, get_backup=get_backup)


def europepmc_answer(doi: str, abstract: str | None) -> dict:
    hit = {"doi": doi}
    if abstract is not None:
        hit["abstractText"] = abstract
    return {"resultList": {"result": [hit]}}


def with_fake_answer(answer, action):
    """Run action() while webcache.get_json gives this FAKE answer."""
    real = webcache.get_json
    webcache.get_json = lambda *args, **kwargs: answer
    try:
        return action()
    finally:
        webcache.get_json = real


def real_lookup_with(answer):
    """The real europepmc_abstract on a FAKE answer."""
    return lambda doi: with_fake_answer(answer, lambda: REAL_EUROPEPMC(doi))


def check_backup_doi_match() -> None:
    # The DOI differs only in capital letters; tags are removed.
    answer = europepmc_answer("10.9999/test.1", f"<h4>Abstract</h4> {FAKE_ABSTRACT}")
    item = retrieve_with_backup(no_text_record(), real_lookup_with(answer))
    assert item.passages and "Self-attention" in item.passages[0], item.passages
    assert "<h4>" not in " ".join(item.passages)
    assert retriever.BACKUP_NOTE in item.notes
    assert retriever.NO_ABSTRACT_NOTE not in item.notes


def check_backup_doi_mismatch() -> None:
    answer = europepmc_answer("10.9999/another.paper", FAKE_ABSTRACT)
    item = retrieve_with_backup(no_text_record(), real_lookup_with(answer))
    assert item.passages == [] and retriever.BACKUP_NOTE not in item.notes, item.notes
    assert item.notes[-1] == retriever.NO_ABSTRACT_NOTE


def check_backup_no_abstract() -> None:
    for answer in (europepmc_answer("10.9999/test.1", None), {"resultList": {"result": []}}, None):
        item = retrieve_with_backup(no_text_record(), real_lookup_with(answer))
        assert item.passages == [] and item.status == "matched"
        assert item.notes == [retriever.NO_ABSTRACT_NOTE], item.notes


def check_backup_errors() -> None:
    def raising(error):
        def lookup(_):
            raise error
        return lookup
    for error in (requests.ConnectionError("TEST"), RateLimitGiveUp("TEST"), ValueError("TEST"),
                  budget.BudgetUsedUp("TEST"), budget.ServiceStopped("TEST")):
        item = retrieve_with_backup(no_text_record(), raising(error))
        assert item.passages == [] and item.status == "matched", item.notes
        assert item.notes == [f"{retriever.BACKUP_FAILED_NOTE} ({type(error).__name__})",
                              retriever.NO_ABSTRACT_NOTE], item.notes


def check_backup_not_for_papers_with_text() -> None:
    cases = [(no_text_record(abstract="A TEST abstract of its own."), []),
             (no_text_record(), ["A TEST full-text passage."]),
             (no_text_record(doi=None), [])]
    for record, full in cases:
        item = retrieve_with_backup(record, must_not_be_called, full)
        assert retriever.BACKUP_NOTE not in item.notes
        assert not any(n.startswith(retriever.BACKUP_FAILED_NOTE) for n in item.notes)


def check_backup_request_counted_and_paced() -> None:
    """The real path with a FAKE requests.get and a temporary budget and cache."""
    class Reply:
        status_code = 200

        def json(self):
            return europepmc_answer("10.9999/test.1", FAKE_ABSTRACT)
    old = (budget.BUDGET_FILE, webcache.CACHE_ROOT, webcache.requests.get)
    with tempfile.TemporaryDirectory() as folder:
        budget.BUDGET_FILE = Path(folder) / "budget.json"
        webcache.CACHE_ROOT = Path(folder)
        webcache.requests.get = lambda *args, **kwargs: Reply()
        try:
            assert REAL_EUROPEPMC("10.9999/TEST.1") == FAKE_ABSTRACT
            assert REAL_EUROPEPMC("10.9999/TEST.1") == FAKE_ABSTRACT   # from the cache
            assert budget.summary()["by_service"] == {"europepmc": 1}
        finally:
            budget.BUDGET_FILE, webcache.CACHE_ROOT, webcache.requests.get = old
    assert webcache.PAUSES["europepmc"] >= 1.0


def check_backup_off_in_fake_mode() -> None:
    assert fakes.services()["retrieve"] is not retriever.retrieve


REAL_EUROPEPMC = sources.europepmc_abstract


CHECKS = [
    ("abstract is rebuilt from the inverted index", check_abstract_rebuilt),
    ("passages are short and lose nothing", check_cut_passages),
    ("a real saved OpenAlex abstract gives passages", check_real_abstract),
    ("the passages closest to the sentence are kept", check_pick_passages),
    ("missing abstract gives the 'cannot tell' note", check_missing_abstract),
    ("no matched paper: retriever is skipped", check_no_matched_paper),
    ("network error and budget do not crash", check_errors_handled),
    ("keyword ranking puts a planted passage first", check_keyword_finds_planted),
    ("meaning ranking finds a planted passage with no shared word", check_meaning_finds_planted),
    ("reciprocal rank fusion", check_fusion),
    ("the best abstract passage is always kept", check_best_abstract_kept),
    ("passages stay short and the prompt under 1,200 tokens", check_token_limit),
    ("full-text copies of the abstract are dropped", check_abstract_copy_dropped),
    ("full-text passages are used next to the abstract", check_full_text_used),
    ("PDF failure and size limit fall back to the abstract", check_pdf_failure_and_size_limit),
    ("timing log: seconds per Retriever sub-step, same passages chosen", check_timing_line),
    ("timing log: full text from cache or downloaded", check_timing_full_text_source),
    ("A3: error notes show the HTTP status number (no URL or key)",
     check_error_notes_have_status),
    ("no abstract and no full text: the cannot-tell note", check_no_evidence),
    ("C4: every path with 0 full-text passages gives a reason code", check_full_text_reason_codes),
    ("R1: a Crossref-like paper gets passages through OpenAlex by DOI", check_doi_lookup_fills_passages),
    ("R1: no lookup when there is an abstract, an OpenAlex ID or no DOI", check_doi_lookup_only_when_needed),
    ("R1: a failed lookup gives the new note and no crash", check_doi_lookup_failure_note),
    ("backup: same DOI -> the abstract is used, with a note", check_backup_doi_match),
    ("backup: another DOI in the answer is not used", check_backup_doi_mismatch),
    ("backup: no abstract at Europe PMC -> as before", check_backup_no_abstract),
    ("backup: a service error or a used-up budget only means no text", check_backup_errors),
    ("backup: never asked for a paper with text or without a DOI",
     check_backup_not_for_papers_with_text),
    ("backup: counted as europepmc, cached, 1 s apart", check_backup_request_counted_and_paced),
    ("backup: fake mode does not use the real Retriever", check_backup_off_in_fake_mode),
]


def run_checks() -> int:
    # These checks never call the real Europe PMC: papers without text would.
    sources.europepmc_abstract = lambda doi: ""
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
    full_counts = {}
    for record in matched:
        full_counts[id(record)] = len(retriever.full_text_passages(record.matched_paper)[0])
        retriever.retrieve(record)
    has_abstract = [r for r in matched if r.matched_paper.abstract]
    has_full = [r for r in matched if full_counts[id(r)]]
    neither = [r for r in matched if not r.passages]
    print(f"\n=== live check: {len(matched)} matched papers of {LIVE_PAPER}")
    print(f"with an abstract: {len(has_abstract)}, with full text: {len(has_full)}, "
          f"with neither: {len(neither)}")
    tokens = [retriever.estimated_tokens(r.sentence, r.passages) for r in matched if r.passages]
    if tokens:
        print(f"estimated Judge prompt tokens: min {min(tokens)}, max {max(tokens)}")
    for record in matched:
        print(f"- {record.matched_paper.title[:70]} [{record.matched_paper.source}]: "
              f"{len(record.passages)} passages, {full_counts[id(record)]} full-text passages in pool")
        for note in record.notes:
            if "Judge should" not in note and "table or figure" not in note:
                print(f"    note: {note}")
    for record in [r for r in matched if r.passages][:5]:
        print(f"\nsentence: {record.sentence[:200]}")
        print(f"paper:    {record.matched_paper.title}")
        for passage in record.passages:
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
