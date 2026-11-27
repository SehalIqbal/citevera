"""
Check the Finder's LLM backup.
Run from backend/:
  python -m citecheck.check_finder_backup        offline checks with a FAKE model
  python -m citecheck.check_finder_backup live   also a small live run (at most 8 Groq calls)
"""
import logging
import sys
import tempfile
from pathlib import Path

import groq
import httpx

from citecheck import budget, finder, finder_backup, judge

# TEST TEXT: made-up authors and works.
REFERENCES = """
References
Smith, A. (2020). TEST title one. Test Journal.
Lee, C. (2019). TEST title three. Test Journal.
"""
HARD = "Shown (compare the work of Smith, 2020)."   # the rules cannot read this one
LIVE_CASES = [
    "Shown (compare the work of Smith, 2020).",
    "Shown (see the work of Smith 2020).",
    "Shown (in Smith, 2020).",
    "Shown (Smith, 2020, as cited in Lee, 2019).",
]
MAX_LIVE_CALLS = 8


class FakeLLM:
    """A made-up model: "answer" is a dict, or an exception to raise."""

    def __init__(self, answer, plain=""):
        self.answer, self.plain, self.calls = answer, plain, 0

    def with_structured_output(self, schema, method=None, strict=None):
        fake = self

        class Runner:
            def invoke(self, prompt):
                fake.calls += 1
                if isinstance(fake.answer, Exception):
                    raise fake.answer
                return finder_backup.Reading(**fake.answer)
        return Runner()

    def invoke(self, prompt):
        self.calls += 1
        if isinstance(self.plain, Exception):
            raise self.plain

        class Reply:
            content = self.plain
        return Reply()


def run(llm, text=HARD):
    return finder.find_citations(text + REFERENCES,
                                 backup=lambda raw: finder_backup.ask(raw, llm))


def check_good_answer() -> None:
    records = run(FakeLLM({"authors": ["Smith"], "year": "2020"}))
    assert len(records) == 1 and "TEST title one" in records[0].reference_text, records[0].notes
    assert "LLM backup read it as (Smith, 2020)" in records[0].notes[-1]


def check_invented_name_rejected() -> None:
    for answer, words in (({"authors": ["Jones"], "year": "2020"}, "'Jones' is not written"),
                          ({"authors": ["Smith"], "year": "2021"}, "'2021' is not written")):
        records = run(FakeLLM(answer))
        assert records[0].reference_text == "", answer
        assert "could not read this citation clearly" in records[0].notes[0]
        assert words in records[0].notes[1], records[0].notes


def check_broken_answer() -> None:
    records = run(FakeLLM(ValueError("TEST broken"), plain="no idea"))
    assert records[0].reference_text == "" and "could not be read" in records[0].notes[1]
    # A plain-text JSON answer is still read.
    records = run(FakeLLM(ValueError("TEST"), plain='{"authors": ["Smith"], "year": "2020"}'))
    assert "TEST title one" in records[0].reference_text


def check_rate_limit_give_up() -> None:
    request = httpx.Request("POST", "https://example.invalid")
    error = groq.RateLimitError("fake", response=httpx.Response(429, request=request), body=None)
    llm = FakeLLM(error)
    records = run(llm)
    assert records[0].reference_text == "" and "rate limit" in records[0].notes[1]
    assert llm.calls == 4   # 1 call + 3 retries of our helper


def check_budget_used_up() -> None:
    data = budget._read()
    data["limits"] = {"groq": 0, "external": 0}
    budget._write(data)
    llm = FakeLLM({"authors": ["Smith"], "year": "2020"})
    records = run(llm)
    assert records[0].reference_text == "" and "NOT RUN" in records[0].notes[1]
    assert llm.calls == 0
    data["limits"] = {"groq": 1000, "external": 1000}
    budget._write(data)


def check_only_unreadable_citations() -> None:
    llm = FakeLLM({"authors": ["Smith"], "year": "2020"})
    records = run(llm, "Shown (Smith, 2020) and (Nobody, 2001).")
    assert llm.calls == 0 and len(records) == 2   # normal and unmatched forms: no LLM call
    assert run(FakeLLM({"authors": [], "year": ""}))[0].reference_text == ""


CHECKS = [
    ("good answer helps match the reference", check_good_answer),
    ("invented name or year is rejected", check_invented_name_rejected),
    ("broken answer keeps the old note", check_broken_answer),
    ("rate-limit give-up keeps the old note", check_rate_limit_give_up),
    ("budget used up: no call", check_budget_used_up),
    ("only unreadable citations are sent to the LLM", check_only_unreadable_citations),
]


def run_checks() -> int:
    log = logging.getLogger("citecheck")
    old_level, old_file, old_sleep = log.level, budget.BUDGET_FILE, judge.SLEEP
    log.setLevel("CRITICAL")
    budget.BUDGET_FILE = Path(tempfile.mkdtemp()) / "test_budget.json"   # not the real one
    judge.SLEEP = lambda seconds: None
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


def live_run() -> None:
    if "groq" in budget.summary()["stopped"]:
        print("live run NOT RUN (rate limited)")
        return
    start = budget.summary()["groq"]
    print("\n=== live run on made-up hard cases (TEST text)")
    for text in LIVE_CASES:
        if budget.summary()["groq"] - start + 2 > MAX_LIVE_CALLS:
            print("STOPPING: the 8-call limit")
            break
        for record in finder.find_citations(text + REFERENCES, backup=finder_backup.ask):
            print(f"- {text}\n    reference: {record.reference_text or '-'}")
            for note in record.notes:
                print(f"    note: {note}")
    print(f"\nGroq calls: {budget.summary()['groq'] - start}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failed = run_checks()
    if len(sys.argv) > 1 and sys.argv[1] == "live" and not failed:
        live_run()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
