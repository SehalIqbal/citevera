"""
Check the model-based Set A filter (benchmark/classify_set_a.py) with a FAKE
model. No network, no Groq calls; a temporary budget file and cache are used.
Run from backend/:
  python -m citecheck.check_classify_set_a
"""
import sys
import tempfile
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmark"
sys.path.insert(0, str(BENCHMARK))

import classify_set_a as cl  # noqa: E402
from citecheck import budget, judge  # noqa: E402


class FakeLLM:
    """Gives back the prepared answers one by one (an Exception is raised)."""

    def __init__(self, answers):
        self.answers, self.calls, self.prompts = list(answers), 0, []

    def with_structured_output(self, schema, method=None, strict=None):
        fake = self

        class Runner:
            def invoke(self, prompt):
                fake.calls += 1
                fake.prompts.append(prompt)
                answer = fake.answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer
        return Runner()


def batch(*types) -> cl.BatchAnswer:
    return cl.BatchAnswer(answers=[cl.SentenceType(number=n, type=t, reason="TEST reason")
                                   for n, t in enumerate(types, start=1)])


def with_temp_state(action):
    """Temporary cache and budget file; no pause between fake calls."""
    old = cl.CACHE, budget.BUDGET_FILE, judge.SLEEP
    folder = Path(tempfile.mkdtemp())
    cl.CACHE, budget.BUDGET_FILE, judge.SLEEP = folder / "cache", folder / "budget.json", lambda s: None
    try:
        return action()
    finally:
        cl.CACHE, budget.BUDGET_FILE, judge.SLEEP = old


ITEMS = [("T1", "TESTNet [1] introduces a new TEST layer for small images."),
         ("T3", "We used the TEST optimizer [2] with a learning rate of 0.1."),
         ("T5", "TEST models are known to need large amounts of data [3].")]


def check_good_batch_and_cache() -> None:
    def run():
        llm = FakeLLM([batch("claim_about_cited_work", "method_use", "background_claim")])
        types, sent = cl.classify(ITEMS, lambda: llm, "TEST-model")
        assert sent == 1 and llm.calls == 1
        assert [types[i]["type"] for i, _ in ITEMS] == ["claim_about_cited_work", "method_use",
                                                         "background_claim"]
        # Only the sentence text is sent: no abstract, label or verdict words.
        assert "abstract" not in llm.prompts[0].lower() and "supported (assumed)" not in llm.prompts[0]
        again = FakeLLM([])
        types2, sent2 = cl.classify(ITEMS, lambda: again, "TEST-model")
        assert sent2 == 0 and again.calls == 0 and types2 == types     # re-run: 0 calls
    with_temp_state(run)


def check_bad_batch_retried_then_failed() -> None:
    def run():
        wrong_numbers = cl.BatchAnswer(answers=[cl.SentenceType(number=1, type="other", reason="x")])
        llm = FakeLLM([ValueError("not JSON"), wrong_numbers])
        types, sent = cl.classify(ITEMS, lambda: llm, "TEST-model")
        assert llm.calls == 2                                   # one retry, no more
        assert all(types[i]["type"] == "model failed" for i, _ in ITEMS)
        assert not list(cl.CACHE.glob("*.json"))                 # failures are not cached
        llm2 = FakeLLM([ValueError("bad"), batch("other", "other", "own_results")])
        types2, _ = cl.classify(ITEMS, lambda: llm2, "TEST-model")
        assert llm2.calls == 2 and types2["T5"]["type"] == "own_results"   # retry worked
    with_temp_state(run)


def check_budget_stop() -> None:
    def run():
        budget.spend("groq", "groq")                             # create the temp file
        data = budget.summary()
        data["limits"] = {"groq": data["groq"] + 1, "external": 10}
        budget._write(data)
        try:
            cl.classify(ITEMS, lambda: FakeLLM([]), "TEST-model")
            raise AssertionError("did not stop when the budget was too small")
        except budget.BudgetUsedUp:
            pass
    with_temp_state(run)


def check_long_reason_cut() -> None:
    long_reason = cl.BatchAnswer(answers=[cl.SentenceType(number=1, type="other",
                                                          reason="one two three four five six "
                                                                 "seven eight nine ten eleven twelve thirteen")])
    assert len(cl.read_batch(long_reason, 1)[0]["reason"].split()) == 12


def check_pairs_and_columns() -> None:
    def row(i, number, label, sentence):
        return {"id": f"T{i}", "paper_id": "0000.0000", "sentence_number": str(number),
                "sentence": sentence, "label": label}
    rows = [row(1, 1, "supported (assumed)", ITEMS[0][1]), row(2, 1, "wrong (by construction)", ITEMS[0][1]),
            row(3, 2, "supported (assumed)", ITEMS[1][1]), row(4, 2, "wrong (by construction)", ITEMS[1][1])]
    types = {"T1": {"type": "claim_about_cited_work", "reason": "r"},
             "T2": {"type": "claim_about_cited_work", "reason": "r"},
             "T3": {"type": "background_claim", "reason": "r"},
             "T4": {"type": "background_claim", "reason": "r"}}
    out, info = cl.build_rows(rows, types, [cl.normal("TESTNet [1] introduces a new TEST layer for small images")])
    assert [r["id"] for r in out] == ["T1", "T2", "T3", "T4"]          # model keeps both pairs
    assert out[0]["agree"] == "yes" and out[2]["agree"] == "no"       # rules drop "We used ..."
    assert out[2]["rule_decision"] == "drop" and out[0]["in_gate2_pilot"] == "yes"
    assert out[2]["in_gate2_pilot"] == "no"
    types["T3"] = types["T4"] = {"type": "model failed", "reason": ""}
    out, _ = cl.build_rows(rows, types, [])
    assert [r["id"] for r in out] == ["T1", "T2"]                      # failed = left out


CHECKS = [
    ("a good batch is read; a re-run uses the cache (0 calls)", check_good_batch_and_cache),
    ("a bad batch is retried once, then 'model failed'", check_bad_batch_retried_then_failed),
    ("stops before sending when the run budget is too small", check_budget_stop),
    ("reasons are cut to 12 words", check_long_reason_cut),
    ("pairs stay together; new columns; failed sentences left out", check_pairs_and_columns),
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
