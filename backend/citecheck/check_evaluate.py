"""
Check the evaluation scripts with FAKE components (no network, no Groq).
Run from backend/:
  python -m citecheck.check_evaluate
"""
import os
import sys
import tempfile
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmark"
sys.path.insert(0, str(BENCHMARK))

import evaluate  # noqa: E402
from citecheck import budget, judge, retriever  # noqa: E402
from citecheck.record import NOT_CHECKED, MatchedPaper  # noqa: E402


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


# TEST TEXT, made up: a results row, mostly numbers (U1 rule 3).
TABLE_SENTENCE = ("TEST-Net [1] 12.10 3.40 TEST-Big 11.85 3.12 TEST-Small 14.02 4.51 "
                  "TEST-Tiny 15.33 5.07 TEST-Huge 10.91 2.98 Table 9.")


def set_b_rows(labels: list[str]) -> list[dict]:
    """Made-up TEST rows in the Set B shape. B013 has a table-like sentence
    (U1: the Finder's rule marks it "not checked"); its claim stays a normal
    TEST claim. B103's paper title differs from what the fake Matcher finds."""
    out = []
    for n, (example_id, label) in enumerate(zip(["B013", "B101", "B102", "B103"], labels), 1):
        sentence = TABLE_SENTENCE if example_id == "B013" else f"TEST claim {n} [1]."
        out.append({"id": example_id, "paper_id": "0000.0000", "sentence_number": n,
                    "sentence": sentence, "claim_checked": f"TEST claim {n} [1].",
                    "cited_reference": f"[1] TEST reference {n}.",
                    "matched_title": f"TEST paper {n}" if example_id != "B103" else "OTHER paper",
                    "matched_year": "", "matched_doi": "", "evidence_passages": "TEST passage",
                    "label_person_1": label, "label_person_2": "", "notes": ""})
    return out


def check_set_b() -> None:
    """--set b: reading, --no-table-fragments, both 'cannot tell' tables, the
    'contradicted: 0 rows' note, separate files, and the gold label never
    changes an answer. Fakes only: the real Groq model is never built."""
    import csv
    labels = ["supported", "cannot tell", "supported", "cannot tell"]
    folder = Path(tempfile.mkdtemp())
    with open(folder / "b.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(set_b_rows(labels)[0]))
        writer.writeheader()
        writer.writerows(set_b_rows(labels))
    rows, name = evaluate.read_set_b(folder / "b.csv")
    assert [r["id"] for r in rows] == ["B013", "B101", "B102", "B103"] and name == "set_b"
    short, name = evaluate.read_set_b(folder / "b.csv", no_table_fragments=True)
    assert [r["id"] for r in short] == ["B101", "B102", "B103"]
    assert name == "set_b_no_table_fragments"

    def no_real_model():
        raise AssertionError("the check must never build the real Groq model")

    def run(rows):
        calls = []
        services = fake_services(calls)
        services["match"] = lambda record: (setattr(record, "matched_paper", MatchedPaper(
            title="TEST paper " + record.reference_text.split()[-1].strip("."))) or record)
        services["abstract"] = lambda paper: "First TEST sentence. Second TEST sentence."
        # Reference 3 (row B102) gets OTHER passages than the labellers saw.
        services["retrieve"] = lambda record, mode: (setattr(record, "passages", [
            "OTHER passage" if "reference 3" in record.reference_text else "TEST passage"])
            or record)
        return evaluate.evaluate(rows, evaluate.SYSTEMS, services, max_calls=100)

    def action():
        old_make = judge.make_llm
        judge.make_llm = no_real_model
        try:
            result = run(rows)
            text = evaluate.report(rows, result, "set_b")
            assert (evaluate.RESULTS / "set_b.md").exists() and (evaluate.RESULTS / "set_b.csv").exists()
            # The same rows with the OPPOSITE gold labels give the same answers.
            evaluate.CACHE = evaluate.CACHE.parent / "cache_flipped"
            flipped = [{**r, "label_person_1": "cannot tell" if r["label_person_1"] == "supported"
                        else "supported"} for r in rows]
            again = run(flipped)
        finally:
            judge.make_llm = old_make
        return result, text, again

    result, text, again = with_temp_state(action)
    answers = result["answers"]
    assert answers["no_critic"]["B103"]["verdict"] == "error"      # another paper matched
    assert answers["full"]["B103"]["verdict"] == "error"
    assert answers["existence"]["B103"]["verdict"] == "ok"
    # U1: the table row B013 is not judged at all (no Groq call), never scored.
    assert answers["no_critic"]["B013"]["verdict"] == NOT_CHECKED
    assert answers["abstract_only"]["B013"]["verdict"] == NOT_CHECKED
    assert answers["no_critic"]["B101"]["same_passages"] is True    # fake Retriever
    assert answers["abstract_only"]["B101"]["same_passages"] is False
    assert "AI-labelled (one blind AI pass" in text and "No human check has been done." in text
    assert "Set B has 0 'contradicted' rows" in text, text
    assert evaluate.CANNOT_TELL_WORDING[True] in text and evaluate.CANNOT_TELL_WORDING[False] in text
    # Scored: B101 (gold flag, cannot tell) and B102 (no flag, supported); B103 error.
    assert "| no_critic | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 | 0.0 | 1 |" in text, text
    assert "| no_critic | 2 | 1.0 | n/a | n/a | n/a | 0.5 | 0.0 | 1 |" in text, text
    # Scores on ONLY the rows with the labellers' passages (B101 here).
    assert answers["no_critic"]["B102"]["same_passages"] is False
    assert "- no_critic: same passages as the labellers in 1 of 2 examples" in text, text
    assert "- abstract_only: same passages as the labellers in 0 of 2 examples" in text, text
    assert "| no_critic | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0 |" in text, text
    assert "| no_critic | 1 | 1.0 | n/a | n/a | n/a | 1.0 | 0.0 | 0 |" in text, text
    assert "| abstract_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |" in text, text
    for example_id, answer in answers["full"].items():   # a Critic round = other passages
        if answer.get("second_round"):
            assert answer["same_passages"] is False, example_id
    for system in evaluate.SYSTEMS:
        assert ({i: a["verdict"] for i, a in result["answers"][system].items()}
                == {i: a["verdict"] for i, a in again["answers"][system].items()}), system
    # U1: the checked-rows section (B013 is not checked; B103 is an error).
    assert "- rows total 4, rows checked 3, rows not checked 1 ['B013']" in text, text
    assert evaluate.NOT_A_MODEL_GAIN in text
    assert "Cross-check: the rule flags exactly the 1 old table ids." in text
    assert "| no_critic | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 0.5 | 0.0 | 1 |" in text, text


def check_set_b_rule_not_ids() -> None:
    """U1: "not checked" is decided by the Finder's rule on the sentence, not by
    the old id list: a normal sentence with an old table id stays in, a table-like
    sentence with a new id is left out. The cross-check line says so."""
    rows = [{"id": "B018", "sentence": "TEST claim one [1]."},       # old table id, normal text
            {"id": "B999", "sentence": TABLE_SENTENCE}]              # new id, table text
    flagged = evaluate.not_checked_reasons(rows)
    assert list(flagged) == ["B999"] and "numbers" in flagged["B999"]
    line = evaluate.cross_check_line(rows, flagged)
    assert "DIFFERS" in line and "['B999']" in line and "['B018']" in line, line
    same = [{"id": "B013", "sentence": TABLE_SENTENCE}, {"id": "B101", "sentence": "TEST [1]."}]
    assert evaluate.cross_check_line(same, evaluate.not_checked_reasons(same)) == \
        "Cross-check: the rule flags exactly the 1 old table ids."


def check_judge_effort_run() -> None:
    """U4a: the effort setting is a process setting only, and the no_critic
    re-run reuses v1's paper and passages: no Matcher, no Retriever, and the
    Judge gets exactly the v1 passages. A table row gets no Judge call."""
    from citecheck import groq_keys
    old = os.environ.pop(groq_keys.EFFORT_FLAG, None)
    try:
        assert groq_keys.effort_options() == {}                    # default: v1, nothing sent
        os.environ[groq_keys.EFFORT_FLAG] = "high"
        assert groq_keys.effort_options() == {"reasoning_effort": "high"}
        os.environ[groq_keys.EFFORT_FLAG] = "extreme"
        try:
            groq_keys.effort_options()
            raise AssertionError("a wrong effort value must be refused")
        except ValueError:
            pass
    finally:
        os.environ.pop(groq_keys.EFFORT_FLAG, None)
        if old is not None:
            os.environ[groq_keys.EFFORT_FLAG] = old

    rows = set_b_rows(["supported", "cannot tell", "supported", "cannot tell"])
    v1 = {"B101": {"verdict": "supported", "same_passages": True,
                   "record": {"sentence": "s", "reference_text": "r", "status": "judged",
                              "passages": ["V1 passage A", "V1 passage B"]}}}
    seen = []

    def no_call(*args):
        raise AssertionError("Matcher and Retriever must not run when v1 is reused")

    def decide(claim, passages):
        seen.append(passages)
        return {"label": "cannot tell", "quote": "", "confidence": "low", "notes": [],
                "problem": "", "method": "structured", "tokens": {"input": 7, "output": 3}}
    services = {"match": no_call, "retrieve": no_call, "decide": decide,
                "reuse_v1": lambda example_id: v1.get(example_id)}
    table = evaluate.run_system_b("no_critic", rows[0], services)
    assert table["verdict"] == NOT_CHECKED and seen == []          # B013: no Judge call
    answer = evaluate.run_system_b("no_critic", rows[1], services)
    assert seen == [["V1 passage A", "V1 passage B"]] and answer["same_passages"] is True
    assert answer["verdict"] == "cannot tell" and answer["tokens"] == {"input": 7, "output": 3}
    missing = evaluate.run_system_b("no_critic", rows[2], services)  # no v1 answer saved
    assert missing["verdict"] == "error" and len(seen) == 1


def check_prompt_variant_and_names() -> None:
    """U3b: the prompt variant is a process setting only (default = v1 prompt,
    "scope" = v1 prompt + the one scope rule, wrong name refused), and each
    variant run gets its own cache/results name."""
    import argparse
    old = os.environ.pop(judge.PROMPT_FLAG, None)
    try:
        assert judge.current_prompt() == judge.PROMPT              # default: unchanged
        os.environ[judge.PROMPT_FLAG] = "scope"
        scope = judge.current_prompt()
        assert scope.replace(judge.SCOPE_RULE, "") == judge.PROMPT    # only the rule is added
        assert scope.count("Judge only the part of the sentence") == 1
        assert ('{{"label": "...", "quote": "...", "confidence": "...", "reason": "..."}}'
                in scope)                                                # JSON kept
        os.environ[judge.PROMPT_FLAG] = "other"
        try:
            judge.current_prompt()
            raise AssertionError("an unknown prompt name must be refused")
        except ValueError:
            pass
    finally:
        os.environ.pop(judge.PROMPT_FLAG, None)
        if old is not None:
            os.environ[judge.PROMPT_FLAG] = old
    args = lambda **kw: argparse.Namespace(**{"judge_effort": "", "judge_prompt": "",  # noqa: E731
                                              "rerun_v1": False, **kw})
    assert evaluate.variant_name(args()) == ""
    assert evaluate.variant_name(args(judge_effort="high")) == "effort_high"
    assert evaluate.variant_name(args(judge_prompt="scope")) == "prompt_scope"
    assert evaluate.variant_name(args(rerun_v1=True)) == "rerun_v1"


def check_set_b2_report() -> None:
    """--set b2: read like Set B with its own name, the label note says two AI passes
    and their agreement, and the agreed-rows tables use only rows where both passes
    agree. Fakes only (no Groq, temporary cache)."""
    import csv
    rows = set_b_rows(["supported", "cannot tell", "supported", "cannot tell"])
    rows[1]["label_person_2"], rows[2]["label_person_2"] = "cannot tell", "cannot tell"
    rows[0]["label_person_2"], rows[3]["label_person_2"] = "supported", "supported"
    folder = Path(tempfile.mkdtemp())
    with open(folder / "b2.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    read, name = evaluate.read_set_b(folder / "b2.csv", name="set_b2")
    assert name == "set_b2" and len(read) == 4

    def action():
        calls = []
        services = fake_services(calls)
        services["match"] = lambda record: (setattr(record, "matched_paper", MatchedPaper(
            title="TEST paper " + record.reference_text.split()[-1].strip("."))) or record)
        services["abstract"] = lambda paper: "First TEST sentence."
        result = evaluate.evaluate(read, ["no_critic"], services, max_calls=100)
        return evaluate.report(read, result, "set_b2")
    text = with_temp_state(action)
    assert "Set B2 labels are AI labels: two separate AI passes" in text, text
    assert "agreement 2/4. No human check has been done." in text, text
    # Agreed rows: B101 (cannot tell / cannot tell) and B013 (table row, not checked)
    assert "### rows where both label passes agree (2 of 4)" in text, text
    assert "| no_critic | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0 |" in text, text
    assert "Note: Set B2 has 0 'contradicted' rows" in text


def check_judge_notes_saved() -> None:
    """The Judge's notes (for example "quote dropped") are kept in the saved
    record of every path: Set A (also the cache file, and "full" after it), Set B,
    and the v1 re-run. The real judge.check_answer makes the note; no Groq call."""
    import json

    def decide(claim, passages):
        made_up = {"label": "supported", "quote": "TEST words that are not in the passage",
                   "confidence": "high"}
        checked, notes = judge.check_answer(made_up, passages)
        return {**checked, "notes": notes, "problem": "", "method": "structured", "tokens": {}}

    def dropped(record: dict) -> bool:
        # Also: the AI's own label and the (empty) reason are saved.
        return (any("quote dropped" in note for note in record["notes"])
                and record["ai_label"] == "supported" and record["reason"] == "")

    def action():
        services = fake_services([])
        services["decide"] = decide
        result = evaluate.evaluate(rows()[:1], ["no_critic", "full"], services, max_calls=10)
        for system in ("no_critic", "full"):
            assert dropped(result["answers"][system]["T1"]["record"]), system
        saved = json.loads(evaluate.cache_path("no_critic", "T1").read_text(encoding="utf-8"))
        assert dropped(saved["record"]) and saved["record"]["evidence_quote"] == ""
        # Set B (run_system_b) and the v1 re-run (judge_v1_passages).
        row = set_b_rows(["supported"] * 4)[1]
        services["match"] = lambda record: (setattr(record, "matched_paper",
                                                    MatchedPaper(title="TEST paper 2")) or record)
        assert dropped(evaluate.run_system_b("no_critic", row, services)["record"])
        v1 = {"verdict": "supported", "same_passages": True,
              "record": {"sentence": "s", "reference_text": "r", "status": "judged",
                         "passages": ["V1 passage"]}}
        services["reuse_v1"] = lambda example_id: v1
        assert dropped(evaluate.run_system_b("no_critic", row, services)["record"])
    with_temp_state(action)


CHECKS = [
    ("Judge notes (e.g. quote dropped) are saved in each record", check_judge_notes_saved),
    ("metrics on a tiny table with known answers (and zero division)", check_metrics_known_answers),
    ("Set A subsets: a_claims_v2, a_claims_both, --no-pilot", check_set_a_subsets),
    ("'cannot tell' is counted both ways", check_cannot_tell_both_ways),
    ("resume from the cache, and the partial-run line", check_resume_and_partial_line),
    ("price not set / price from prices.json", check_price_not_set),
    ("the switches really turn parts off", check_switches_turn_parts_off),
    ("Set B: reading, table rows, both tables, no gold use", check_set_b),
    ("U1: Set B 'not checked' comes from the rule, not the id list", check_set_b_rule_not_ids),
    ("U4a: effort is a process setting; v1 passages reused; table rows not judged",
     check_judge_effort_run),
    ("U3b: prompt variant is a process setting; variant run names",
     check_prompt_variant_and_names),
    ("--set b2: own name, two-pass label note, agreed-rows tables", check_set_b2_report),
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
