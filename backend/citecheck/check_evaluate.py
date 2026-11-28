"""
Check the evaluation scripts with FAKE components (no network, no Groq).
Run from backend/:
  python -m citecheck.check_evaluate
"""
import sys
import tempfile
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmark"
sys.path.insert(0, str(BENCHMARK))

import evaluate  # noqa: E402
from citecheck import budget, retriever  # noqa: E402
from citecheck.record import MatchedPaper  # noqa: E402


def check_metrics_known_answers() -> None:
    # gold:  T T T F F ; predicted: T F T T F  -> tp 2, fn 1, fp 1, tn 1
    m = evaluate.metrics([True, True, True, False, False], [True, False, True, True, False])
    assert (m["tp"], m["fn"], m["fp"], m["tn"]) == (2, 1, 1, 1)
    assert m["accuracy"] == 0.6 and m["precision"] == 0.667 and m["recall"] == 0.667
    assert m["f1"] == 0.667
    # Zero-division cases give n/a (None), never a crash.
    none_predicted = evaluate.metrics([True, False], [False, False])
    assert none_predicted["precision"] is None and none_predicted["recall"] == 0.0
    assert none_predicted["f1"] is None
    assert evaluate.metrics([], [])["accuracy"] is None
    all_wrong = evaluate.metrics([True, False], [False, True])
    assert all_wrong["precision"] == 0.0 and all_wrong["f1"] == 0.0


def check_cannot_tell_both_ways() -> None:
    assert evaluate.predicted_positive("cannot tell", True) is True
    assert evaluate.predicted_positive("cannot tell", False) is False
    assert evaluate.predicted_positive("contradicted", False) is True
    assert evaluate.predicted_positive("could not verify", False) is True
    assert evaluate.predicted_positive("supported", True) is False
    assert evaluate.predicted_positive("ok", True) is False


def rows() -> list[dict]:
    """Made-up TEST rows in the Set A shape."""
    out = []
    for n, label in enumerate(["supported (assumed)", "wrong (by construction)"] * 2, start=1):
        out.append({"id": f"T{n}", "paper_id": "0000.0000", "sentence_number": n,
                    "sentence": f"TEST claim {n} [1].", "cited_reference": "[1] TEST.",
                    "abstract_paper_title": f"TEST paper {n}", "abstract_paper_doi": "",
                    "abstract_paper_arxiv_id": "", "abstract_paper_pdf_url": "",
                    "abstract": "First TEST sentence. Second TEST sentence.",
                    "label": label, "label_source": "auto, not checked by a human", "how_made": ""})
    return out


def fake_services(calls: list, modes: list | None = None) -> dict:
    def match(record):
        record.matched_paper = MatchedPaper(title="TEST")
        return record

    def retrieve(record, mode):
        if modes is not None:
            modes.append(mode)
        record.passages = ["TEST passage"]
        return record

    def decide(claim, passages):
        calls.append(claim)
        budget.spend("groq", "groq")   # counted like a real call (temporary budget file)
        label = "supported" if claim.endswith(("1 [1].", "3 [1].")) else "cannot tell"
        return {"label": label, "quote": "", "confidence": "low", "notes": [], "problem": "",
                "method": "structured", "tokens": {"input": 10, "output": 2}}

    def second_round(record, reason):
        calls.append("second round")
        return record
    return {"match": match, "retrieve": retrieve, "decide": decide, "second_round": second_round}


def with_temp_state(action):
    """Use a temporary cache folder and budget file, so nothing real is touched."""
    old_cache, old_budget = evaluate.CACHE, budget.BUDGET_FILE
    folder = Path(tempfile.mkdtemp())
    evaluate.CACHE, budget.BUDGET_FILE = folder / "cache", folder / "budget.json"
    old_results = evaluate.RESULTS
    evaluate.RESULTS = folder / "results"
    try:
        return action()
    finally:
        evaluate.CACHE, budget.BUDGET_FILE, evaluate.RESULTS = old_cache, old_budget, old_results


def check_resume_and_partial_line() -> None:
    def action():
        calls = []
        services = fake_services(calls)
        first = evaluate.evaluate(rows(), ["abstract_only"], services, max_calls=5)
        assert len(first["answers"]["abstract_only"]) == 2 and "max-calls" in first["stopped"]
        text = evaluate.report(rows(), first, "test")
        assert text.startswith("**run is partial: 2 of 4 examples**"), text[:80]
        second = evaluate.evaluate(rows(), ["abstract_only"], services, max_calls=100)
        assert len(second["answers"]["abstract_only"]) == 4 and len(calls) == 4   # 2 + 2, not 6
        text = evaluate.report(rows(), second, "test")
        assert "run is partial" not in text
        assert "| abstract_only | 4 | 1.0 | 1.0 | 1.0 | 1.0 |" in text, text
    with_temp_state(action)


def check_price_not_set() -> None:
    assert evaluate.cost_line({"input": 100, "output": 10}, 2) == "price not set"
    old = evaluate.PRICES
    try:
        path = Path(tempfile.mkdtemp()) / "prices.json"
        path.write_text('{"input_usd_per_million_tokens": 1.0, '
                        '"output_usd_per_million_tokens": 2.0}', encoding="utf-8")
        evaluate.PRICES = path
        line = evaluate.cost_line({"input": 1_000_000, "output": 500_000}, 2)
        assert line.startswith("1.000000 USD per example"), line
    finally:
        evaluate.PRICES = old


def check_switches_turn_parts_off() -> None:
    def action():
        calls, modes = [], []
        services = fake_services(calls, modes)
        evaluate.evaluate(rows()[:1], ["meaning_only", "keyword_only", "no_critic"], services, 100)
        assert modes == ["meaning", "keyword", "hybrid"], modes
        calls.clear()
        run = evaluate.evaluate(rows()[1:2], ["no_critic"], services, 100)   # cannot tell, low
        assert "second round" not in calls                  # no_critic: no Critic
        evaluate.evaluate(rows()[1:2], ["full"], services, 100)
        assert calls[-1] == "second round"                   # full: the Critic runs
        assert run["answers"]["no_critic"]["T2"]["verdict"] == "cannot tell"
        existence = evaluate.evaluate(rows()[:2], ["existence"], services, 100)
        assert {a["verdict"] for a in existence["answers"]["existence"].values()} == {"ok"}
    with_temp_state(action)
    # The real Retriever switch: keyword mode ignores the meaning model completely.
    def no_meaning_model(texts):
        raise AssertionError("keyword mode must not use the meaning model")
    order, _ = retriever.rank_passages("cats", ["dogs bark", "cats sleep", "birds fly"],
                                       embedder=no_meaning_model, mode="keyword")
    assert order[0] == 1, order


def check_set_a_subsets() -> None:
    """--set a_claims_v2 / a_claims_both and --no-pilot pick the right rows
    (made-up TEST file in a temporary folder; no model calls)."""
    import csv
    folder = Path(tempfile.mkdtemp())
    test_rows = rows()   # T1/T2 = sentence 1, T3/T4 = sentence 3
    for r in test_rows:
        r["agree"] = "yes" if r["id"] in ("T1", "T2") else "no"
        r["in_gate2_pilot"] = "yes" if r["id"] in ("T1", "T2") else "no"
    with open(folder / "set_a_claims_v2.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(test_rows[0]))
        writer.writeheader()
        writer.writerows(test_rows)
    ids = lambda chosen: [r["id"] for r in chosen]   # noqa: E731
    extended, name = evaluate.select_rows("a_claims_v2", folder=folder)
    assert ids(extended) == ["T1", "T2", "T3", "T4"] and name == "set_a_claims_v2"
    both, name = evaluate.select_rows("a_claims_both", folder=folder)
    assert ids(both) == ["T1", "T2"] and name == "set_a_claims_both"
    no_pilot, name = evaluate.select_rows("a_claims_v2", no_pilot=True, folder=folder)
    assert ids(no_pilot) == ["T3", "T4"] and name == "set_a_claims_v2_no_pilot"
    both_no_pilot, name = evaluate.select_rows("a_claims_both", no_pilot=True, folder=folder)
    assert both_no_pilot == [] and name == "set_a_claims_both_no_pilot"
    # The real file, if built: the primary subset is complete pairs with agree = yes.
    real = evaluate.HERE / "set_a_claims_v2.csv"
    if real.exists():
        primary, _ = evaluate.select_rows("a_claims_both")
        assert primary and all(r["agree"] == "yes" for r in primary)
        assert len(primary) % 2 == 0


CHECKS = [
    ("metrics on a tiny table with known answers (and zero division)", check_metrics_known_answers),
    ("Set A subsets: a_claims_v2, a_claims_both, --no-pilot", check_set_a_subsets),
    ("'cannot tell' is counted both ways", check_cannot_tell_both_ways),
    ("resume from the cache, and the partial-run line", check_resume_and_partial_line),
    ("price not set / price from prices.json", check_price_not_set),
    ("the switches really turn parts off", check_switches_turn_parts_off),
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
