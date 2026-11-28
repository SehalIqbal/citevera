"""
Check the multi-key evaluation mode (groq_keys.py) with FAKE keys and FAKE
models. Groq is called zero times: no real model is ever asked anything.
Run from backend/:
  python -m citecheck.check_multi_key
"""
import logging
import os
import sys
import tempfile
from pathlib import Path

from citecheck import budget, groq_keys, judge
from citecheck.rate_limit import call_with_retry
from core.config import groq_key_list, settings

# Made-up TEST keys. The last check proves none of them reaches a log or a file.
FAKE_KEYS = [(1, "TESTfakeKEY-number-one-000001"), (2, "TESTfakeKEY-number-two-000002"),
             (3, "TESTfakeKEY-number-three-0003")]


class FakeRateLimit(Exception):
    """Looks like Groq's 429 error (rate limit or daily limit)."""
    status_code = 429
    response = None   # no retry-after header: the default wait is used


class FakeModel:
    """Stands in for ChatGroq. Writes its key NUMBER to "sent" for every
    request, and fails with a fake 429 the first "fails" times."""

    def __init__(self, number: int, sent: list, fails: int = 0):
        self.number, self.sent, self.fails = number, sent, fails

    def with_structured_output(self, *args, **kwargs):
        return self

    def invoke(self, prompt, config=None):
        self.sent.append(self.number)
        if self.fails > 0:
            self.fails -= 1
            raise FakeRateLimit("TEST: too many requests")
        return f"answer from key {self.number}"


def rotating(sent: list, fails=(0, 0, 0)) -> groq_keys.RotatingLLM:
    """A RotatingLLM over the fake keys, built by the real make_rotating_llm."""
    numbers = {key: number for number, key in FAKE_KEYS}
    return groq_keys.make_rotating_llm(
        keys=FAKE_KEYS,
        make_model=lambda key: FakeModel(numbers[key], sent, fails[numbers[key] - 1]))


class Captured(logging.Handler):
    """Keeps every citecheck log line written during the checks."""
    lines: list = []

    def emit(self, record):
        Captured.lines.append(self.format(record))


def with_temp_state(action):
    """Temporary budget file, fixed clock, fresh key turn; all restored after."""
    old_file, old_now, old_sleep = budget.BUDGET_FILE, groq_keys.NOW, judge.SLEEP
    budget.BUDGET_FILE = Path(tempfile.mkdtemp()) / "run_budget.json"
    groq_keys.NOW = lambda: 1000.0          # the clock stands still: skips do not run out
    judge.SLEEP = lambda seconds: None      # judge.one_call must not really wait
    groq_keys.reset()
    handler = Captured()
    logging.getLogger("citecheck").addHandler(handler)
    try:
        return action()
    finally:
        logging.getLogger("citecheck").removeHandler(handler)
        budget.BUDGET_FILE, groq_keys.NOW, judge.SLEEP = old_file, old_now, old_sleep
        groq_keys.reset()


def check_rotation_order() -> None:
    """a) calls rotate 1, 2, 3, 1, 2, 3."""
    def action():
        sent = []
        llm = rotating(sent)
        answers = [llm.invoke("TEST prompt") for _ in range(6)]
        assert sent == [1, 2, 3, 1, 2, 3], sent
        assert answers[1] == "answer from key 2"
        by_key = budget.summary()["by_key"]
        assert {name: c["calls"] for name, c in by_key.items()} == {
            "key 1": 2, "key 2": 2, "key 3": 2}, by_key
        # A structured-output copy rotates too (same settings for every key).
        structured = llm.with_structured_output(dict, method="json_schema", strict=True)
        structured.invoke("TEST prompt")
        assert sent[-1] == 1, sent
    with_temp_state(action)


def check_exhausted_key_is_skipped() -> None:
    """b) a key that answers 429 is skipped, and the SAME call goes to the next key."""
    def action():
        sent = []
        llm = rotating(sent, fails=(0, 1, 0))     # key 2 fails once
        assert llm.invoke("TEST prompt") == "answer from key 1"
        assert llm.invoke("TEST prompt") == "answer from key 3"   # 2 failed, retried on 3
        assert llm.invoke("TEST prompt") == "answer from key 1"
        assert llm.invoke("TEST prompt") == "answer from key 3"   # 2 is still skipped
        assert sent == [1, 2, 3, 1, 3], sent
        data = budget.summary()
        assert data["groq"] == 1, data   # the retry on key 3 counts in the overall limit
        assert data["by_key"]["key 2"]["calls"] == 1
    with_temp_state(action)


def check_all_exhausted_pauses() -> None:
    """c) when every key answers 429, the normal helper pauses and tries again,
    and if the limits go on, the Judge gives up cleanly (no crash)."""
    def action():
        sent, waits = [], []
        llm = rotating(sent, fails=(1, 1, 1))     # every key fails once
        answer = call_with_retry(lambda: llm.invoke("TEST prompt"), sleep=waits.append)
        assert waits == [20], waits               # one normal pause (default 20 s)
        assert sent == [1, 2, 3, 1] and answer == "answer from key 1", sent
        # Limits that never end: the Judge returns "rate limit" instead of crashing.
        old_sleep = judge.SLEEP
        judge.SLEEP = waits.append
        try:
            stuck = rotating([], fails=(99, 99, 99))
            result = judge.decide("TEST claim [1].", ["TEST passage"], llm=stuck)
        finally:
            judge.SLEEP = old_sleep
        assert result["problem"] == "rate limit", result
    with_temp_state(action)


def check_flag_off_uses_first_key() -> None:
    """d) with the flag off, judge.make_llm() uses key 1 only (a normal ChatGroq;
    building it sends nothing). With the flag on, every real key is used."""
    names = ["GROQ_API_KEY", "GROQ_API_KEY_2", "GROQ_API_KEY_3", "GROQ_MODEL"]
    old = {name: getattr(settings, name) for name in names}
    old_flag = os.environ.pop(groq_keys.FLAG, None)
    try:
        for (number, key), name in zip(FAKE_KEYS, names):
            setattr(settings, name, key)
        settings.GROQ_MODEL = "TEST-model"
        llm = judge.make_llm()
        assert not isinstance(llm, groq_keys.RotatingLLM)
        assert llm.groq_api_key.get_secret_value() == FAKE_KEYS[0][1]
        os.environ[groq_keys.FLAG] = "1"
        rotating_llm = judge.make_llm()
        assert [n for n, _ in rotating_llm.models] == [1, 2, 3]
        assert [m.groq_api_key.get_secret_value() for _, m in rotating_llm.models] == [
            key for _, key in FAKE_KEYS]
        assert all(m.model_name == llm.model_name == "TEST-model"   # same model and
                   and m.temperature == llm.temperature             # settings as the
                   and m.max_retries == llm.max_retries == 0        # single-key model
                   for _, m in rotating_llm.models)
        # Empty and placeholder keys are left out; the numbers stay the slots.
        settings.GROQ_API_KEY_2 = "your_groq_api_key_here"
        settings.GROQ_API_KEY_3 = ""
        assert [n for n, _ in groq_key_list()] == [1]
    finally:
        for name, value in old.items():
            setattr(settings, name, value)
        os.environ.pop(groq_keys.FLAG, None)
        if old_flag is not None:
            os.environ[groq_keys.FLAG] = old_flag


def check_no_key_text_anywhere() -> None:
    """e) no key text in any log line or in the budget file."""
    def action():
        Captured.lines.clear()
        llm = rotating([], fails=(1, 1, 0))      # keys 1 and 2 fail: warnings are logged
        llm.invoke("TEST prompt")
        all_fail_once = rotating([], fails=(1, 1, 1))   # built once, so it recovers
        call_with_retry(lambda: all_fail_once.invoke("TEST prompt"), sleep=lambda seconds: None)
        budget_text = budget.BUDGET_FILE.read_text(encoding="utf-8")
        assert Captured.lines, "expected some warning lines"
        assert any("key 2" in line for line in Captured.lines), Captured.lines
        assert '"key 1"' in budget_text
        for _, key in FAKE_KEYS:
            for text in Captured.lines + [budget_text]:
                assert key not in text and "TESTfakeKEY" not in text, text
    with_temp_state(action)


CHECKS = [
    ("a) calls rotate 1, 2, 3, 1, 2, 3", check_rotation_order),
    ("b) an exhausted key is skipped; the same call goes to the next key",
     check_exhausted_key_is_skipped),
    ("c) all keys exhausted: pause and try again, never crash", check_all_exhausted_pauses),
    ("d) flag off: only the first key is used", check_flag_off_uses_first_key),
    ("e) no key text in any log line or budget file", check_no_key_text_anywhere),
]


def run_checks() -> int:
    failed = 0
    for name, check in CHECKS:
        try:
            check()
            print(f"PASS {name}")
        except Exception as error:
            failed += 1
            print(f"FAIL {name}: {type(error).__name__} {error}")
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(1 if run_checks() else 0)
