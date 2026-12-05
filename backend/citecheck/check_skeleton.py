"""
Check the project skeleton. Makes no Groq call and prints no setting values.
Run from backend/:
  python -m citecheck.check_skeleton
"""
import importlib
import io
import logging
import re
import sys

import groq
import httpx
from pydantic import ValidationError

from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp, call_with_retry
from citecheck.record import CitationRecord, MatchedPaper
from core.config import Settings, settings

PLACEHOLDERS = ["finder", "matcher", "retriever", "judge",
                "retraction_checker", "critic", "reporter"]


def expect_error(error_type, action) -> Exception:
    """Run action() and return the error. Fail if there was no such error."""
    try:
        action()
    except error_type as error:
        return error
    raise AssertionError(f"expected {error_type.__name__}, but there was no error")


def check_placeholders() -> None:
    for name in PLACEHOLDERS:
        importlib.import_module(f"citecheck.{name}")


def check_settings_are_set() -> None:
    # Print only yes or no. Never print the values.
    key_set = bool(settings.GROQ_API_KEY.strip())
    model_set = bool(settings.GROQ_MODEL.strip())
    print(f"     API key set: {'yes' if key_set else 'no'}")
    print(f"     model set:   {'yes' if model_set else 'no'}")
    assert key_set and model_set, "set both in backend/.env"


def check_old_default_gone() -> None:
    default = Settings.model_fields["GROQ_MODEL"].default
    assert default == "", "the GROQ_MODEL default in config.py is not empty"
    # An empty model must give a clear error. The key here is a dummy value.
    empty = Settings(GROQ_API_KEY="dummy-not-a-real-key", GROQ_MODEL="")
    error = expect_error(ValueError, empty.get_llm)
    assert "GROQ_MODEL is not set" in str(error), "the error message is not clear"


def sample_record() -> CitationRecord:
    # Made-up example values, only for this test.
    paper = MatchedPaper(title="EXAMPLE title", authors=["Example Author"], year=2000)
    return CitationRecord(sentence="EXAMPLE sentence [1].",
                          reference_text="[1] EXAMPLE reference entry.",
                          matched_paper=paper, match_score=0.5)


def check_sample_record() -> None:
    record = sample_record()
    # Fields that nobody filled in yet must be empty.
    assert record.verdict is None and record.confidence is None
    assert record.retracted is None and record.status == "found"
    record.verdict, record.confidence, record.status = "cannot tell", "low", "judged"
    record.passages.append("EXAMPLE passage")
    assert record.matched_paper.doi is None


def check_wrong_verdict_rejected() -> None:
    # When the record is created ...
    expect_error(ValidationError, lambda: CitationRecord(
        sentence="x", reference_text="y", verdict="unsupported"))
    # ... and when it is changed later.
    record = sample_record()
    expect_error(ValidationError, lambda: setattr(record, "verdict", "unsupported"))
    # A match score above 1 is wrong too.
    expect_error(ValidationError, lambda: setattr(record, "match_score", 1.5))


def check_logging() -> None:
    logger = get_logger("check")
    parent = logging.getLogger("citecheck")
    handler = parent.handlers[0]
    old_level = parent.level
    captured = io.StringIO()
    old_stream = handler.setStream(captured)  # collect the lines in memory
    try:
        parent.setLevel("INFO")
        logger.info("started")
        logger.debug("hidden detail")
        parent.setLevel("DEBUG")
        logger.debug("shown detail")
    finally:  # always put the real settings back
        handler.setStream(old_stream)
        parent.setLevel(old_level)
    text = captured.getvalue()
    print("     example line: " + text.splitlines()[0])
    assert re.match(r"\d\d:\d\d:\d\d INFO citecheck\.check \| started", text)
    assert "hidden detail" not in text and "shown detail" in text
    # This line appears below only if CITECHECK_LOG_LEVEL is DEBUG.
    logger.debug("detail level is on")


def fake_429(headers: dict) -> groq.RateLimitError:
    """The same error type that Groq's library raises, built by hand.
    Nothing is sent over the network."""
    request = httpx.Request("POST", "https://example.invalid")
    response = httpx.Response(429, headers=headers, request=request)
    return groq.RateLimitError("fake rate limit", response=response, body=None)


def check_rate_limit() -> None:
    calls, waits = [], []

    def always_fails():
        calls.append(1)
        raise fake_429({})  # no "retry-after": the default wait is used

    expect_error(RateLimitGiveUp, lambda: call_with_retry(always_fails, sleep=waits.append))
    assert len(calls) == 4, "expected 1 call and 3 retries"
    assert waits == [20, 20, 20], "expected three waits of 20 seconds"

    calls.clear()
    waits.clear()

    def fails_once():
        calls.append(1)
        if len(calls) == 1:
            raise fake_429({"retry-after": "7"})  # Groq asks for 7 seconds
        return "ok"

    assert call_with_retry(fails_once, sleep=waits.append) == "ok"
    assert waits == [7], "expected the wait that was asked for"

    calls.clear()

    def other_error():
        calls.append(1)
        raise KeyError("not a rate limit")

    expect_error(KeyError, lambda: call_with_retry(other_error, sleep=waits.append))
    assert len(calls) == 1, "other errors must not be retried"


def check_wait_cap() -> None:
    calls, waits = [], []

    def asks_too_long():
        calls.append(1)
        if len(calls) == 1:
            raise fake_429({"retry-after": "3600"})  # asks for one hour
        return "ok"

    handler = logging.getLogger("citecheck").handlers[0]
    captured = io.StringIO()
    old_stream = handler.setStream(captured)  # collect the lines in memory
    try:
        assert call_with_retry(asks_too_long, sleep=waits.append) == "ok"
    finally:
        handler.setStream(old_stream)
    text = captured.getvalue()
    print(text, end="")  # show the collected lines
    assert waits == [60], "expected the wait to be cut to 60 seconds"
    assert "using the cap" in text, "expected a log line about the cap"


def check_reset_run() -> None:
    import tempfile
    from pathlib import Path
    from citecheck import budget
    old_file = budget.BUDGET_FILE
    budget.BUDGET_FILE = Path(tempfile.mkdtemp()) / "test_budget.json"   # not the real one
    try:
        for _ in range(3):
            budget.note_give_up("TESTservice")
        assert "TESTservice" in budget.summary()["stopped"]
        budget.spend("groq", "groq")
        data = budget.reset_run("TESTrun", 5, 7)
        assert data["stopped"] == [] and data["give_ups_in_a_row"] == {}
        assert data["limits"] == {"groq": 6, "external": 7} and data["groq"] == 1
    finally:
        budget.BUDGET_FILE = old_file


def check_placeholder_values() -> None:
    from core.config import real_value
    from citecheck import sources
    # Made-up TEST values only; no real key is used here.
    for placeholder in ("", "   ", "your_semantic_scholar_api_key_here", "my_key_here",
                        "YOUR_KEY_X", "short123"):
        assert real_value(placeholder) == "", placeholder
    assert real_value("TESTkeyAbCdEf0123456789") == "TESTkeyAbCdEf0123456789"
    assert real_value('"TESTkeyAbCdEf0123456789"') == "TESTkeyAbCdEf0123456789"
    assert real_value("someone@example.org", email=True) == "someone@example.org"
    assert real_value("your_email_here@example.org", email=True) == ""
    assert real_value("not-an-email-address", email=True) == ""
    # The cascade order and the header follow "real key present" (with
    # Semantic Scholar switched ON: it is off by default, fix batch 1).
    import os
    old = sources.S2_KEY
    old_setting = os.environ.get(sources.S2_SETTING)
    os.environ[sources.S2_SETTING] = "1"
    try:
        sources.S2_KEY = real_value("your_semantic_scholar_api_key_here")
        assert [n for n, _ in sources.cascade()][-1] == "semanticscholar"
        assert sources.s2_headers() == {}
        sources.S2_KEY = real_value("TESTkeyAbCdEf0123456789")
        assert [n for n, _ in sources.cascade()][2] == "semanticscholar"
        assert sources.s2_headers() == {"x-api-key": "TESTkeyAbCdEf0123456789"}
    finally:
        sources.S2_KEY = old
        os.environ.pop(sources.S2_SETTING, None)
        if old_setting is not None:
            os.environ[sources.S2_SETTING] = old_setting


class CollectLines(logging.Handler):
    """Keeps the messages of one logger in a list (for the timing log checks)."""

    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def collect_log(name: str, action) -> list[str]:
    """Run action() and return the INFO (and higher) messages of the logger
    `name`, without printing them. The logger's settings are put back after."""
    log = logging.getLogger(name)
    handler, old_level, old_propagate = CollectLines(), log.level, log.propagate
    log.addHandler(handler)
    log.setLevel("INFO")
    log.propagate = False
    try:
        action()
    finally:
        log.removeHandler(handler)
        log.setLevel(old_level)
        log.propagate = old_propagate
    return handler.lines


def check_rate_limit_timing_log() -> None:
    """Timing log: one line per Groq call with the number of 429 answers and the
    seconds waited after them. The waits themselves are the same as before."""
    lines = collect_log("citecheck.rate_limit", lambda: call_with_retry(lambda: "ok"))
    assert lines == ["groq call: 0 answers 429, 0 s waited after them"], lines

    calls, waits = [], []

    def fails_twice():
        calls.append(1)
        if len(calls) == 1:
            raise fake_429({"retry-after": "7"})
        if len(calls) == 2:
            raise fake_429({})   # no "retry-after": the default 20 s
        return "ok"
    lines = collect_log("citecheck.rate_limit",
                        lambda: call_with_retry(fails_twice, sleep=waits.append))
    assert waits == [7, 20], waits
    assert lines[-1] == "groq call: 2 answers 429, 27 s waited after them", lines

    def always_fails():
        raise fake_429({})
    waits.clear()
    lines = collect_log("citecheck.rate_limit", lambda: expect_error(
        RateLimitGiveUp, lambda: call_with_retry(always_fails, sleep=waits.append)))
    assert waits == [20, 20, 20], waits
    assert lines[-1] == "groq call: 4 answers 429, 60 s waited after them (gave up)", lines


CHECKS = [
    ("all placeholders import", check_placeholders),
    ("model and key are set", check_settings_are_set),
    ("old llama default is gone", check_old_default_gone),
    ("sample record works", check_sample_record),
    ("wrong verdict is rejected", check_wrong_verdict_rejected),
    ("logging works", check_logging),
    ("rate-limit helper retries, then stops", check_rate_limit),
    ("rate-limit wait is capped at 60 seconds", check_wait_cap),
    ("timing log: per Groq call, 429 answers and seconds waited", check_rate_limit_timing_log),
    ("reset_run clears stopped services and sets new limits", check_reset_run),
    ("placeholder keys and emails count as 'no key'", check_placeholder_values),
]


def main() -> int:
    return 1 if run_checks() else 0


def run_checks() -> int:
    """Run all checks; returns the number of failures."""
    failed = 0
    for name, check in CHECKS:
        try:
            check()
            print(f"PASS {name}")
        except AssertionError as error:
            failed += 1
            print(f"FAIL {name}: {error}")
        except Exception as error:
            # Print only the error type: a message could contain a setting value.
            failed += 1
            print(f"FAIL {name}: {type(error).__name__}")
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


if __name__ == "__main__":
    sys.exit(main())
