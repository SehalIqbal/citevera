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
                return judge.Verdict(**fake.structured)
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
    # Fix batch 1: EVERY piece needs 4 or more words; one short piece fails the quote.
    assert not real("reads every page of the draft ... it then", passages)
    assert not real("the TEST ... in order ... three public", passages)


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
    # (e) one piece of fewer than 4 words makes the whole quote fail.
    assert not real(f"{first} ... inject prompts", FAKE_PASSAGES)
    # The card shows the quote as the Judge wrote it (with its U+2011 hyphen).
    item = CitationRecord(sentence="TEST claim [1].", reference_text="[1] TEST entry.",
                          passages=list(FAKE_PASSAGES), status="matched")
    llm = FakeLLM({"label": "supported", "quote": RUN_QUOTE_1, "confidence": "high"})
    result = judge.judge_record(item, llm)
    assert result.evidence_quote == RUN_QUOTE_1 and result.confidence == "high"
    assert not any("quote dropped" in note for note in result.notes)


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
    ("quotes with '...': every piece 4+ words, in order", check_quote_with_dots),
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
        budget.BUDGET_FILE, judge.SLEEP = old_file, old_sleep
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
