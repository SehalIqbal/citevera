"""
Check the Judge.
Run from backend/:
  python -m citecheck.check_judge              offline checks with a FAKE model
  python -m citecheck.check_judge regression   also ONE live run on the 31 scored
                                               pilot rows (at most 100 Groq calls)
The offline checks use a separate, temporary budget file, so they never
count against the real run budget.
"""
import csv
import logging
import sys
import tempfile
from pathlib import Path

import groq
import httpx

from citecheck import budget, finder, judge, retriever
from citecheck.record import NOT_CHECKED, CitationRecord

PILOT = Path(__file__).resolve().parents[2] / "pilot"
REGRESSION_FILE = PILOT / "judge_regression_results.csv"
MAX_REGRESSION_CALLS = 100

PASSAGES = ["We present TEST-Net, a model that classifies images of cats.",
            "TEST-Net reaches 90% accuracy on the TEST benchmark."]


class FakeReply:
    def __init__(self, content):
        self.content = content


class FakeLLM:
    """A made-up model. "structured" is what the structured call returns (or an
    exception to raise); "plain" is the text of the plain call."""

    def __init__(self, structured=None, plain=""):
        self.structured, self.plain, self.calls = structured, plain, 0

    def with_structured_output(self, schema, method=None, strict=None):
        fake = self

        class Runner:
            def invoke(self, prompt):
                fake.calls += 1
                if isinstance(fake.structured, Exception):
                    raise fake.structured
                # A test answer without a reason gets "" (the real model must send one).
                return judge.Verdict(**{"reason": "", **fake.structured})
        return Runner()

    def invoke(self, prompt):
        self.calls += 1
        if isinstance(self.plain, Exception):
            raise self.plain
        return FakeReply(self.plain)


def rate_limit_error() -> groq.RateLimitError:
    request = httpx.Request("POST", "https://example.invalid")
    return groq.RateLimitError("fake", response=httpx.Response(429, request=request), body=None)


def record(sentence="TEST-Net classifies cat images [1].", notes=None) -> CitationRecord:
    return CitationRecord(sentence=sentence, reference_text="[1] TEST entry.",
                          passages=list(PASSAGES), status="matched", notes=notes or [])


def check_good_answer() -> None:
    llm = FakeLLM({"label": "supported", "quote": "a model that classifies images of cats",
                   "confidence": "high"})
    result = judge.judge_record(record(), llm)
    assert (result.verdict, result.confidence, result.status) == ("supported", "high", "judged")
    assert result.evidence_quote == "a model that classifies images of cats" and llm.calls == 1


def check_broken_answer() -> None:
    llm = FakeLLM(ValueError("TEST: broken structured answer"), plain="I am not sure.")
    result = judge.judge_record(record(), llm)
    assert result.status == "error" and result.verdict is None, result
    assert "could not be read" in " ".join(result.notes)


def check_plain_text_answer() -> None:
    llm = FakeLLM(ValueError("TEST"), plain='{"label": "cannot tell", "quote": "none", '
                                            '"confidence": "medium"}')
    result = judge.judge_record(record(), llm)
    assert result.verdict == "cannot tell" and result.confidence == "medium" and llm.calls == 2
    assert "plain-text fallback" in result.notes[0]
    words_only = judge.read_plain_answer("Label: supported\nQuote: TEST-Net reaches 90%")
    assert words_only["label"] == "supported" and words_only["quote"] == "TEST-Net reaches 90%"
    assert judge.read_plain_answer("This is unsupported.")["label"] == ""


def check_bad_quote() -> None:
    llm = FakeLLM({"label": "supported", "quote": "words that are not in the paper",
                   "confidence": "high"})
    result = judge.judge_record(record(), llm)
    assert result.evidence_quote == "" and result.confidence == "low"   # high -> medium -> low
    assert any("quote dropped" in note for note in result.notes)
    llm = FakeLLM({"label": "contradicted", "quote": "none", "confidence": "high"})
    result = judge.judge_record(record(), llm)
    assert result.verdict == "cannot tell" and result.confidence == "low"
    # A quote with other quote marks and spaces still counts as real.
    assert judge.quote_is_real("TEST-Net  reaches 90% accuracy", PASSAGES)


def check_quote_with_dots() -> None:
    # Made-up TEST passages, not from any paper.
    passages = ["The TEST system reads every page of the draft in order.",
                "It then checks each reference against three public TEST indexes."]
    real = judge.quote_is_real
    assert real("reads every page of the draft ... checks each reference against three", passages)
    assert real("reads every page of the draft … checks each reference against three", passages)
    # A piece that is not in the passages (an invented piece) is rejected.
    assert not real("reads every page of the draft ... and fixes every wrong citation", passages)
    # The pieces must come in the same order.
    assert not real("checks each reference against three ... reads every page of the draft",
                    passages)
    # C2 (was: every piece needs 4 words): a part shorter than 15 characters is
    # not checked, but at least one part of 15 or more must be there and be found.
    assert real("reads every page of the draft ... it then", passages)
    assert not real("the TEST ... in order ... three public", passages)   # nothing long enough


# Fix batch 1: the two quotes dropped in a real run are used as TEST TEXT only.
# The passage around them is made up (FAKE); no rule below knows these words.
RUN_QUOTE_1 = ("we alternate the generation of thoughts and actions so that the "
               "task‑solving trajectory consists of")          # U+2011 hyphen
RUN_QUOTE_2 = ("using Indirect Prompt Injection, that enable adversaries to remotely ... "
               "inject prompts into data li")
FAKE_PASSAGES = [
    "FAKE TEST passage. In our method we alternate the generation of thoughts and actions "
    "so that the task-solving trajectory consists of several steps.",
    "FAKE TEST passage. We show new attacks using Indirect Prompt Injection, that enable "
    "adversaries to remotely (without a direct interface) inject prompts into data likely "
    "to be retrieved."]


def check_quote_normalised() -> None:
    real = judge.quote_is_real
    # (a) a non-breaking hyphen (U+2011) in the quote, a normal "-" in the passage.
    assert "‑" in RUN_QUOTE_1 and real(RUN_QUOTE_1, FAKE_PASSAGES)
    # Other ways of writing the same characters: dashes, minus, smart quotes,
    # ligature, spaces, case.
    passages = ["The TEST rate fell from 5–10 % to −2 % in the “final” run of the ﬁlter."]
    assert real("fell from 5-10 % to -2 % in the \"final\" run of the filter", passages)
    assert real("FELL  FROM 5—10 %", passages)
    # (b) "..." with two pieces in the passage, in order: real.
    assert real(RUN_QUOTE_2, FAKE_PASSAGES)
    assert real(RUN_QUOTE_2.replace("...", "…"), FAKE_PASSAGES)
    # (c) the same pieces in the wrong order: dropped.
    first, second = RUN_QUOTE_2.split(" ... ")
    assert not real(f"{second} ... {first}", FAKE_PASSAGES)
    # (d) a made-up quote: still dropped (normalising never relaxes the words).
    assert not real("we alternate thoughts and actions to solve every task perfectly",
                    FAKE_PASSAGES)
    # (e) C2: a part shorter than 15 characters is not checked (was: it failed the quote).
    assert real(f"{first} ... inject prompts", FAKE_PASSAGES)
    assert not real(f"{first} ... inject prompts into every TEST database", FAKE_PASSAGES)
    # The card shows the quote as the Judge wrote it (with its U+2011 hyphen).
    item = CitationRecord(sentence="TEST claim [1].", reference_text="[1] TEST entry.",
                          passages=list(FAKE_PASSAGES), status="matched")
    llm = FakeLLM({"label": "supported", "quote": RUN_QUOTE_1, "confidence": "high"})
    result = judge.judge_record(item, llm)
    assert result.evidence_quote == RUN_QUOTE_1 and result.confidence == "high"
    assert not any("quote dropped" in note for note in result.notes)


# C2: the SWE-bench abstract (as saved from OpenAlex) and the quote that was
# dropped in a real run, both as TEST TEXT only (no rule knows these words).
SWE_ABSTRACT = ("To this end, we introduce SWE-bench, an evaluation framework consisting of "
                "$2,294$ software engineering problems drawn from real GitHub issues and "
                "corresponding pull requests across $12$ popular Python repositories. Given a "
                "codebase along with a description of an issue to be resolved, a language model "
                "is tasked with editing the codebase to address the issue.")
SWE_QUOTE = ("Given a codebase ... a language model is tasked with editing the codebase to "
             "address the issue.")


def check_quote_c2() -> None:
    """C2: the quote rules on real and made-up text, and the cases that must fail."""
    real = judge.quote_is_real
    # The real case: "Given a codebase" (16 characters) and the rest, in order.
    assert real(SWE_QUOTE, [SWE_ABSTRACT])
    assert real(SWE_QUOTE.replace("...", "…"), [SWE_ABSTRACT])
    assert real(SWE_QUOTE.replace(" ... ", " [...] "), [SWE_ABSTRACT])
    # A non-breaking hyphen (U+2011) in the quote, a normal "-" in the passage.
    assert real("introduce SWE\u2011bench, an evaluation framework", [SWE_ABSTRACT])
    # A ligature, a soft hyphen and a word broken at a line end in the PDF text.
    pdf = ["The TEST ﬁlter keeps the ef\u00adfective multi- agent plans for lan- guage tasks."]
    assert real("the TEST filter keeps the effective multi-agent plans", pdf)
    assert real("plans for language tasks", pdf)
    # Spliced from two passages, in order: real. Each part must be inside ONE passage.
    two = ["FAKE TEST passage one says the planner reads every draft twice.",
           "FAKE TEST passage two says the checker writes one short report."]
    assert real("the planner reads every draft twice ... the checker writes one short report", two)
    assert not real("reads every draft twice. FAKE TEST passage two says", two)   # runs across
    # MUST STILL FAIL: a made-up quote, swapped parts, one part not in the passages,
    # and a quote with no part long enough to check.
    assert not real("a language model is tasked with fixing every bug in the codebase",
                    [SWE_ABSTRACT])
    assert not real("a language model is tasked with editing the codebase ... Given a codebase "
                    "along with a description", [SWE_ABSTRACT])
    assert not real("Given a codebase ... a language model writes a TEST report for the issue",
                    [SWE_ABSTRACT])
    assert not real("Given ... a codebase", [SWE_ABSTRACT])
    # KNOWN LIMIT of the 15-character rule (shown, not hidden): a made-up SHORT
    # part between "..." is not checked, so this quote with the invented words
    # "we prove that" (13 characters) is ACCEPTED. A made-up part of 15 or more
    # characters ("we prove formally that") is caught.
    assert real("Given a codebase ... we prove that ... a language model is tasked with "
                "editing the codebase", [SWE_ABSTRACT])
    assert not real("Given a codebase ... we prove formally that ... a language model is "
                    "tasked with editing the codebase", [SWE_ABSTRACT])
    # The reason says which part failed, and why.
    assert "part 2 of 2 not found" in judge.quote_problem(
        "Given a codebase ... a language model writes a TEST report", [SWE_ABSTRACT])
    assert "out of order" in judge.quote_problem(
        "a language model is tasked with editing ... Given a codebase along", [SWE_ABSTRACT])
    item = record()
    llm = FakeLLM({"label": "supported", "quote": "TEST-Net reaches 99% accuracy", "confidence": "high"})
    result = judge.judge_record(item, llm)
    assert result.evidence_quote == "" and any("part 1 of 1 not found" in n for n in result.notes)


# A real case from a saved run (citation 27): the Judge quoted "τ-bench", the
# OpenAlex abstract writes "$τ$-bench" and the PDF full text writes "τ -bench".
# Before this fix the true quote was dropped. (Test text only.)
TAU_QUOTE = ("We propose τ-bench, a benchmark emulating dynamic conversations between a user "
             "(simulated by language models) and a language agent provided with "
             "domain-specific API tools and policy guidelines.")
TAU_ABSTRACT = ("We propose $τ$-bench, a benchmark emulating dynamic conversations between a "
                "user (simulated by language models) and a language agent provided with "
                "domain-specific API tools and policy guidelines.")
TAU_FULL_TEXT = TAU_ABSTRACT.replace("$τ$-bench", "τ -bench")


def check_quote_latex_symbol() -> None:
    """A symbol written as "$τ$-bench", "τ -bench" or "τ-bench" compares the same."""
    real = judge.quote_is_real
    assert real(TAU_QUOTE, [TAU_ABSTRACT])
    assert real(TAU_QUOTE, [TAU_FULL_TEXT])
    assert real(TAU_ABSTRACT, [TAU_FULL_TEXT])
    # MUST STILL FAIL: a different symbol or different words.
    assert not real(TAU_QUOTE.replace("τ", "σ"), [TAU_ABSTRACT])
    assert not real(TAU_QUOTE.replace("dynamic", "static"), [TAU_FULL_TEXT])
    # The whole answer: the real quote is kept, so no "quote dropped" note.
    answer = {"label": "supported", "quote": TAU_QUOTE, "confidence": "high"}
    checked, notes = judge.check_answer(answer, [TAU_FULL_TEXT])
    assert checked["quote"] == TAU_QUOTE and checked["confidence"] == "high", (checked, notes)
    assert not notes, notes


# ---- the AI's reason (card "why" text) -------------------------------------

GOOD_QUOTE = "a model that classifies images of cats"
TEST_REASON = "The TEST passages say the model classifies cat images; they do not show speed."


def check_reason_present() -> None:
    """A reason from the AI is kept on the record, with the AI's label and the
    passages the Judge saw."""
    llm = FakeLLM({"label": "supported", "quote": GOOD_QUOTE, "confidence": "high",
                   "reason": TEST_REASON})
    result = judge.judge_record(record(), llm)
    assert result.reason == TEST_REASON and result.ai_label == "supported"
    assert result.judge_passages == PASSAGES and result.verdict == "supported"


def check_reason_missing() -> None:
    """No reason (an empty one, or an old saved answer without the field): "".
    Nothing is made up."""
    llm = FakeLLM({"label": "supported", "quote": GOOD_QUOTE, "confidence": "high", "reason": ""})
    assert judge.judge_record(record(), llm).reason == ""
    old_answer = {"label": "cannot tell", "quote": "none", "confidence": "medium"}
    checked, _ = judge.check_answer(old_answer, PASSAGES)
    assert checked["reason"] == "" and checked["ai_label"] == "cannot tell"


def check_reason_fallback_is_empty() -> None:
    """The plain-text fallback never keeps a reason, even if the text has one,
    and a missing reason never breaks reading the label."""
    with_reason = ('{"label": "cannot tell", "quote": "none", "confidence": "medium", '
                   '"reason": "TEST reason in plain text"}')
    llm = FakeLLM(ValueError("TEST"), plain=with_reason)
    result = judge.judge_record(record(), llm)
    assert result.verdict == "cannot tell" and result.confidence == "medium"
    assert result.reason == "" and "plain-text fallback" in result.notes[0]
    no_reason = judge.read_plain_answer('{"label": "supported", "quote": "x", "confidence": "high"}')
    assert no_reason["label"] == "supported" and no_reason["reason"] == ""
    assert judge.read_plain_answer("Label: supported\nQuote: TEST")["reason"] == ""


def check_reason_cut_to_one_line() -> None:
    """A long reason with line breaks becomes one line of at most 400 characters."""
    long_reason = "TEST first line.\n\n  " + "word " * 200
    llm = FakeLLM({"label": "cannot tell", "quote": "none", "confidence": "low",
                   "reason": long_reason})
    reason = judge.judge_record(record(), llm).reason
    assert len(reason) <= judge.MAX_REASON_CHARS and "\n" not in reason and "  " not in reason
    assert reason.startswith("TEST first line. word word")


def check_reason_changes_no_rule() -> None:
    """Label, quote, confidence and notes are the same with and without a reason,
    for every rule (kept quote, dropped quote, contradicted without a quote,
    supported without a quote, unreadable)."""
    answers = [
        {"label": "supported", "quote": GOOD_QUOTE, "confidence": "high"},
        {"label": "supported", "quote": "TEST words not in the paper", "confidence": "high"},
        {"label": "contradicted", "quote": "none", "confidence": "high"},
        {"label": "contradicted", "quote": "TEST words not in the paper", "confidence": "medium"},
        {"label": "supported", "quote": "", "confidence": "medium"},
        {"label": "cannot tell", "quote": "none", "confidence": "low"},
        {"label": "maybe", "quote": "", "confidence": "high"},
    ]
    for answer in answers:
        plain_answer, plain_notes = judge.check_answer(answer, PASSAGES)
        with_answer, with_notes = judge.check_answer({**answer, "reason": TEST_REASON}, PASSAGES)
        for field in ("label", "quote", "confidence"):
            assert plain_answer[field] == with_answer[field], (answer, field)
        assert plain_notes == with_notes, answer


def check_ai_label_kept() -> None:
    """When our rules change the AI's answer, the AI's own label and reason stay."""
    llm = FakeLLM({"label": "contradicted", "quote": "TEST words not in the paper",
                   "confidence": "high", "reason": TEST_REASON})
    result = judge.judge_record(record(), llm)
    assert any("quote dropped" in note for note in result.notes)
    assert result.verdict == "cannot tell" and result.ai_label == "contradicted"
    assert result.reason == TEST_REASON and result.evidence_quote == ""
    # A dropped quote on "supported": label unchanged, AI label still kept.
    llm = FakeLLM({"label": "supported", "quote": "TEST words not in the paper",
                   "confidence": "high", "reason": TEST_REASON})
    result = judge.judge_record(record(), llm)
    assert (result.verdict, result.ai_label, result.confidence) == ("supported", "supported", "low")


def check_old_cached_answers_not_reused() -> None:
    """PROMPT_VERSION is 2: an answer saved under version 1 (no reason) is not reused."""
    import json
    assert judge.PROMPT_VERSION == "2"
    old_dir, old_version = judge.CACHE_DIR, judge.PROMPT_VERSION
    judge.CACHE_DIR = Path(tempfile.mkdtemp())
    try:
        llm = NamedFakeLLM({"label": "supported", "quote": GOOD_QUOTE, "confidence": "high",
                            "reason": TEST_REASON})
        judge.PROMPT_VERSION = "1"                          # an answer saved by the old version
        key = judge.cache_key("TEST claim", "openalex:W1", PASSAGES, "TEST-model")
        (judge.CACHE_DIR / f"{key}.json").write_text(json.dumps(
            {"label": "cannot tell", "quote": "none", "confidence": "low",
             "method": "structured"}), encoding="utf-8")
        judge.PROMPT_VERSION = old_version                  # back to version 2
        result = judge.decide("TEST claim", PASSAGES, llm, paper_id="openalex:W1")
        assert llm.calls == 1 and judge.CACHE_NOTE not in result["notes"]
        assert result["label"] == "supported" and result["reason"] == TEST_REASON
    finally:
        judge.CACHE_DIR, judge.PROMPT_VERSION = old_dir, old_version


class NamedFakeLLM(FakeLLM):
    """A fake with a model name, so the Judge's saved-answer cache is used."""
    model_name = "TEST-model"


def check_answer_cache() -> None:
    """C1: the same question twice gives the same answer and NO second model
    request (no budget used); a changed prompt version, passages, paper or model
    misses the cache; errors and nameless fakes are not saved."""
    old_dir, old_version = judge.CACHE_DIR, judge.PROMPT_VERSION
    judge.CACHE_DIR = Path(tempfile.mkdtemp()) / "judge"
    answer = {"label": "supported", "quote": "TEST-Net reaches 90% accuracy", "confidence": "high"}
    try:
        llm = NamedFakeLLM(answer)
        first = judge.decide("TEST claim", PASSAGES, llm, paper_id="openalex:W1")
        spent = budget.summary()["groq"]
        second = judge.decide("TEST claim", PASSAGES, llm, paper_id="openalex:W1")
        assert llm.calls == 1 and budget.summary()["groq"] == spent      # zero new requests
        assert {k: second[k] for k in ("label", "quote", "confidence")} == \
               {k: first[k] for k in ("label", "quote", "confidence")}
        assert judge.CACHE_NOTE in second["notes"] and judge.CACHE_NOTE not in first["notes"]
        # Each of these must miss the cache (one new request each).
        judge.decide("TEST claim", PASSAGES[:1], llm, paper_id="openalex:W1")        # passages
        judge.decide("TEST claim", PASSAGES, llm, paper_id="openalex:W2")            # paper
        judge.decide("TEST other claim", PASSAGES, llm, paper_id="openalex:W1")      # claim
        judge.PROMPT_VERSION = "TEST-2"
        judge.decide("TEST claim", PASSAGES, llm, paper_id="openalex:W1")            # prompt version
        assert llm.calls == 5, llm.calls
        other = NamedFakeLLM(answer)
        other.model_name = "TEST-other-model"
        judge.decide("TEST claim", PASSAGES, other, paper_id="openalex:W1")          # model
        assert other.calls == 1
        # No paper ID (the evaluation scripts) or no model name (old fakes): never saved.
        plain_fake = FakeLLM(answer)
        judge.decide("TEST claim", PASSAGES, plain_fake, paper_id="openalex:W1")
        judge.decide("TEST claim", PASSAGES, plain_fake, paper_id="openalex:W1")
        assert plain_fake.calls == 2
        judge.decide("TEST claim", PASSAGES, llm)
        judge.decide("TEST claim", PASSAGES, llm)
        assert llm.calls == 7
        # An error (here: a rate limit) is not saved, so it is tried again next time.
        failing = NamedFakeLLM(rate_limit_error())
        assert judge.decide("TEST claim 3", PASSAGES, failing, paper_id="openalex:W1")["problem"]
        failing.structured = answer
        before = failing.calls
        judge.decide("TEST claim 3", PASSAGES, failing, paper_id="openalex:W1")
        assert failing.calls == before + 1
        # judge_record passes the matched paper's ID: a second record with the same
        # claim, paper and passages makes no request.
        from citecheck.record import MatchedPaper
        twice = NamedFakeLLM(answer)
        for _ in range(2):
            item = record()
            item.matched_paper = MatchedPaper(title="TEST paper", source="openalex", source_id="W9")
            judge.judge_record(item, twice)
        assert twice.calls == 1 and item.verdict == "supported"
    finally:
        judge.CACHE_DIR, judge.PROMPT_VERSION = old_dir, old_version


def check_seed_option() -> None:
    """C1: a fixed seed for the real model, and a setting to turn it off."""
    import os
    from citecheck import groq_keys
    old = os.environ.pop(groq_keys.SEED_SETTING, None)
    try:
        assert groq_keys.seed_options() == {"model_kwargs": {"seed": groq_keys.SEED}}
        os.environ[groq_keys.SEED_SETTING] = "off"
        assert groq_keys.seed_options() == {}
    finally:
        os.environ.pop(groq_keys.SEED_SETTING, None)
        if old is not None:
            os.environ[groq_keys.SEED_SETTING] = old
    from langchain_groq import ChatGroq    # built offline only: no request is sent
    model = ChatGroq(model="TEST-model", api_key="TEST-not-a-key", temperature=0,
                     max_retries=0, **groq_keys.seed_options())
    assert model._default_params.get("seed") == groq_keys.SEED


def check_rate_limit_give_up() -> None:
    llm = FakeLLM(rate_limit_error())
    result = judge.judge_record(record(), llm)
    assert result.verdict == "could not verify" and result.status == "error"
    assert llm.calls == 4, llm.calls   # 1 call + 3 retries of OUR helper, nothing more


def check_no_passages_no_call() -> None:
    llm = FakeLLM({"label": "supported", "quote": "x", "confidence": "high"})
    item = record()
    item.passages = []
    result = judge.judge_record(item, llm)
    assert result.verdict == "cannot tell" and llm.calls == 0


def check_already_decided() -> None:
    item = record()
    item.verdict = "could not verify"
    llm = FakeLLM({"label": "supported", "quote": "x", "confidence": "high"})
    assert judge.judge_record(item, llm).verdict == "could not verify" and llm.calls == 0


def check_clause_cutting() -> None:
    many = [finder.MANY_CITATIONS_NOTE]
    sentence = ("Such tasks include question answering [5, 29], fact checking [56], "
                "and dialogue [41, 65].")
    item = CitationRecord(sentence=sentence, reference_text="[56] TEST.", notes=many)
    assert judge.claim_for(item) == "Such tasks include question answering [5, 29] ... fact checking [56]"
    item = CitationRecord(sentence=sentence, reference_text="[29] TEST.", notes=many)
    assert judge.claim_for(item) == "Such tasks include question answering [5, 29]"
    # Commas inside brackets do not cut.
    sentence = "Smith (2020) and others agree (Lee, 2019; Brown, 2021), as is known (Gray, 2018)."
    item = CitationRecord(sentence=sentence, reference_text="Lee, C. (2019). TEST.", notes=many)
    assert judge.claim_for(item) == "Smith (2020) and others agree (Lee, 2019; Brown, 2021)"
    # Without the note, or if the citation is not found: the whole sentence.
    item = CitationRecord(sentence=sentence, reference_text="Lee, C. (2019). TEST.")
    assert judge.claim_for(item) == sentence
    item = CitationRecord(sentence=sentence, reference_text="Nobody, Z. (2000).", notes=many)
    assert judge.claim_for(item) == sentence


def check_library_retries_off() -> None:
    """The real model object must have the library's own retries switched off.
    With several keys set, make_llm() gives one model per key: each is checked."""
    from citecheck import groq_keys
    try:
        llm = judge.make_llm()   # needs GROQ_MODEL and the key; makes NO call
    except ValueError as error:
        raise AssertionError(f"settings missing: {type(error).__name__}")
    models = ([model for _, model in llm.models] if isinstance(llm, groq_keys.RotatingLLM)
              else [llm])
    for model in models:
        assert model.max_retries == 0
        assert model.client._client.max_retries == 0   # the Groq client inside it
        assert model.temperature < 1e-6                 # the library stores 0 as 1e-08


def check_not_checkable_skips_model() -> None:
    """U1: a record marked as table text gets NOT_CHECKED and no model call."""
    llm = FakeLLM({"label": "supported", "quote": "a model that classifies images of cats",
                   "confidence": "high"})
    table = record()
    table.checkable, table.not_checkable_reason = False, "TEST reason"
    result = judge.judge_record(table, llm)
    assert result.verdict == NOT_CHECKED and llm.calls == 0 and result.rounds == 0


CHECKS = [
    ("good answer is used", check_good_answer),
    ("U1: not checkable record skips the model", check_not_checkable_skips_model),
    ("broken answer gives status error, not a guess", check_broken_answer),
    ("plain-text fallback answer is read", check_plain_text_answer),
    ("bad quote is dropped; contradicted needs a quote", check_bad_quote),
    ("quotes with '...': parts of 15+ characters, in order", check_quote_with_dots),
    ("C2: quote rules on real and made-up text; made-up, swapped, missing parts fail",
     check_quote_c2),
    ("quote check: '$τ$-bench', 'τ -bench' and 'τ-bench' compare the same (real case)",
     check_quote_latex_symbol),
    ("reason: kept with the AI label and the passages the Judge saw", check_reason_present),
    ("reason: missing or from an old answer gives ''", check_reason_missing),
    ("reason: the plain-text fallback gives ''", check_reason_fallback_is_empty),
    ("reason: one line, at most 400 characters", check_reason_cut_to_one_line),
    ("reason: label, quote, confidence and notes the same with and without it",
     check_reason_changes_no_rule),
    ("ai_label and reason kept when our rules change the answer", check_ai_label_kept),
    ("PROMPT_VERSION 2: old saved answers are not reused", check_old_cached_answers_not_reused),
    ("C1: same question twice = same answer, no second request; changes miss", check_answer_cache),
    ("C1: fixed seed for the real model, can be turned off", check_seed_option),
    ("quote check: both sides normalised (dashes, quotes, ligatures), words not relaxed",
     check_quote_normalised),
    ("rate-limit give-up gives 'could not verify'", check_rate_limit_give_up),
    ("no passages: cannot tell, no model call", check_no_passages_no_call),
    ("an already decided record is not judged again", check_already_decided),
    ("clause around this citation", check_clause_cutting),
    ("Groq library retries are off", check_library_retries_off),
]


def run_checks() -> int:
    log = logging.getLogger("citecheck")
    old_level, old_file, old_sleep = log.level, budget.BUDGET_FILE, judge.SLEEP
    log.setLevel("CRITICAL")
    budget.BUDGET_FILE = Path(tempfile.mkdtemp()) / "test_budget.json"   # not the real one
    judge.SLEEP = lambda seconds: None                                   # no real waiting
    old_cache, judge.CACHE_DIR = judge.CACHE_DIR, Path(tempfile.mkdtemp()) / "judge"   # C1: not the real one
    failed = 0
    try:
        for name, check in CHECKS:
            try:
                check()
                print(f"PASS {name}")
            except Exception as error:
                failed += 1
                print(f"FAIL {name}: {type(error).__name__} {error}")
    finally:
        log.setLevel(old_level)
        budget.BUDGET_FILE, judge.SLEEP, judge.CACHE_DIR = old_file, old_sleep, old_cache
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


REGRESSION_2_FILE = PILOT / "judge_regression_2_results.csv"   # after the run-2 upgrades
MAX_REGRESSION_2_CALLS = 40


def old_passages(row: dict) -> list[str]:
    """Run 1: the old keyword-only choice of 4 passages."""
    return retriever.pick_passages(retriever.cut_passages(row["abstract"]), row["sentence"])


def new_passages(row: dict) -> list[str]:
    """Run 2: the hybrid ranking (the pilot rows have an abstract only)."""
    chosen, _, _ = retriever.choose_passages(row["sentence"],
                                             retriever.cut_passages(row["abstract"]), [])
    return chosen


def regression(results_file=REGRESSION_FILE, passages_for=old_passages,
               max_calls=MAX_REGRESSION_CALLS) -> None:
    """The real Judge on the 31 pilot rows that were scored in Gate 2.
    Each results file is written only once; later runs only score it."""
    sys.path.insert(0, str(PILOT))
    from pilot import score_results   # the same scoring rules as the pilot
    if results_file.exists():
        print(f"regression NOT RUN: {results_file.name} already exists (run only once)")
        score_results(results_file, is_demo=False)
        return
    if "groq" in budget.summary()["stopped"]:
        print("regression NOT RUN (rate limited)")
        return
    with open(PILOT / "pilot_data.csv", encoding="utf-8", newline="") as f:
        data = list(csv.DictReader(f))
    with open(PILOT / "pilot_results.csv", encoding="utf-8", newline="") as f:
        scored = [int(row["row"]) for row in csv.DictReader(f)]
    start = budget.summary()["groq"]
    columns = ["row", "sentence", "expected", "model_label", "quote", "confidence", "method"]
    with open(results_file, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=columns)
        writer.writeheader()
        for number in scored:
            if budget.summary()["groq"] - start + 2 > max_calls:
                print(f"STOPPING before row {number}: the {max_calls}-call limit")
                break
            row = data[number - 1]
            result = judge.decide(row["sentence"], passages_for(row))
            # Anything that is not a real verdict counts as "error" (never correct).
            label = result["label"] if not result["problem"] else "error"
            writer.writerow({"row": number, "sentence": row["sentence"],
                             "expected": row["label"], "model_label": label,
                             "quote": result.get("quote", ""),
                             "confidence": result.get("confidence", ""),
                             "method": result["method"]})
            out.flush()
            print(f"row {number}: expected={row['label']} judge={label} ({result['method']})"
                  + (f" notes={result['notes']}" if result["notes"] else ""), flush=True)
    print(f"\nGroq calls in this regression: {budget.summary()['groq'] - start}\n")
    score_results(results_file, is_demo=False)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failed = run_checks()
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "regression" and not failed:
        regression()
    if action == "regression2" and not failed:   # after the run-2 upgrades
        regression(REGRESSION_2_FILE, new_passages, MAX_REGRESSION_2_CALLS)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
