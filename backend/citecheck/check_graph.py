"""
Check the LangGraph pipeline.
Run from backend/:
  python -m citecheck.check_graph        offline checks, all services FAKE
  python -m citecheck.check_graph live   also ONE small end-to-end run on a
                                         made-up 3-citation draft (at most 20 Groq calls)
"""
import logging
import sys
import threading
import time

from citecheck import budget, graph
from citecheck.record import NOT_CHECKED, CitationRecord, MatchedPaper

# TEST TEXT, made up for checking the pipeline. [1] and [2] are real, well-known
# papers; [3] is a made-up entry that should give "could not verify".
LIVE_DRAFT = """TEST DRAFT (made up for checking the pipeline, not a real paper)

The Transformer is based only on attention and does not use recurrence [1].
Residual learning makes it easier to train very deep networks [2].
A TEST method checks every citation in a draft automatically [3].

References
[1] Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, Llion Jones, Aidan N. Gomez,
Lukasz Kaiser, and Illia Polosukhin. Attention is all you need. In Advances in Neural
Information Processing Systems, 2017.
[2] Kaiming He, Xiangyu Zhang, Shaoqing Ren, and Jian Sun. Deep residual learning for image
recognition. In Proceedings of CVPR, 2016.
[3] Test Author. A TEST method that does not exist for checking citations automatically.
TEST Venue, 2021.
"""
MAX_LIVE_CALLS = 20

FAKE_DRAFT = ("TEST claim one [1]. TEST claim two [2]. TEST claim three [3]. "
              "TEST claim four [4]. TEST claim five [5].\n\nReferences\n"
              + "".join(f"[{n}] Author {n}. TEST entry {n}. Venue, 2000.\n" for n in range(1, 6)))


def fake_services(fail_on: str = "", pause: float = 0.0, counter: dict | None = None):
    """Fake Matcher, Retriever and Judge: no network, no model."""
    counter = counter if counter is not None else {}
    lock = threading.Lock()

    def match(record):
        with lock:
            counter["now"] = counter.get("now", 0) + 1
            counter["most"] = max(counter.get("most", 0), counter["now"])
        time.sleep(pause)   # makes branches overlap, to test the parallel limit
        with lock:
            counter["now"] -= 1
        if fail_on and fail_on in record.sentence:
            raise RuntimeError("TEST failure")
        record.matched_paper = MatchedPaper(title="TEST paper")
        record.status = "matched"
        return record

    def retrieve(record):
        record.passages = ["TEST passage."]
        return record

    def judge(record):
        record.verdict, record.confidence, record.status = "supported", "low", "judged"
        return record
    return {"match": match, "retrieve": retrieve, "judge": judge}


def check_all_fake() -> None:
    records = graph.run_pipeline(FAKE_DRAFT, fake_services())
    assert len(records) == 5 and all(r.status == "judged" for r in records)
    assert [r.sentence for r in records] == [f"TEST claim {w} [{n}]." for n, w in
                                             enumerate(["one", "two", "three", "four", "five"], 1)]


def check_one_error_does_not_stop_others() -> None:
    records = graph.run_pipeline(FAKE_DRAFT, fake_services(fail_on="three"))
    statuses = [r.status for r in records]
    assert statuses == ["judged", "judged", "error", "judged", "judged"], statuses
    assert "pipeline error" in records[2].notes[-1]


def check_parallel_limit() -> None:
    counter = {}
    graph.run_pipeline(FAKE_DRAFT, fake_services(pause=0.3, counter=counter), max_parallel=3)
    assert 1 < counter["most"] <= 3, counter   # really parallel, never more than 3


def check_no_citations() -> None:
    assert graph.run_pipeline("A TEST draft without citations.", fake_services()) == []
    assert graph.run_pipeline("", fake_services()) == []


def check_table_skips_judge() -> None:
    """U1: a table-like "sentence" is matched but never retrieved or judged."""
    calls = {"retrieve": 0, "judge": 0}
    services = fake_services()
    for step in ("retrieve", "judge"):
        def counted(record, step=step, real=services[step]):
            calls[step] += 1
            return real(record)
        services[step] = counted
    draft = ("TEST claim one [1]. TEST-Net [2] 12.10 3.40 TEST-Big 11.85 3.12 TEST-Small 14.02 "
             "4.51 TEST-Tiny 15.33 5.07 TEST-Huge 10.91 2.98 Table 9.\n\nReferences\n"
             "[1] Author 1. TEST entry 1. Venue, 2000.\n[2] Author 2. TEST entry 2. Venue, 2000.\n")
    records = graph.run_pipeline(draft, services)
    assert [r.verdict for r in records] == ["supported", NOT_CHECKED], [r.verdict for r in records]
    assert calls == {"retrieve": 1, "judge": 1}, calls            # only the normal sentence
    assert records[1].matched_paper is not None and records[1].not_checkable_reason


def check_citation_limit() -> None:
    """F2 point 8: with CITECHECK_MAX_CITATIONS=2, the first 2 citations are checked;
    the other 3 are "not checked" (over the limit), reach NO service, and the report
    says so. A missing or bad setting gives the default (100)."""
    import os
    from citecheck import reporter
    calls = {"match": 0, "judge": 0}
    services = fake_services()
    for step in ("match", "judge"):
        def counted(record, step=step, real=services[step]):
            calls[step] += 1
            return real(record)
        services[step] = counted
    old = os.environ.get(graph.MAX_CITATIONS_SETTING)
    try:
        os.environ[graph.MAX_CITATIONS_SETTING] = "2"
        records = graph.run_pipeline(FAKE_DRAFT, services)
        for value in ("", "abc", "0", "-4"):
            os.environ[graph.MAX_CITATIONS_SETTING] = value
            assert graph.max_citations() == graph.DEFAULT_MAX_CITATIONS, value
    finally:
        os.environ.pop(graph.MAX_CITATIONS_SETTING, None)
        if old is not None:
            os.environ[graph.MAX_CITATIONS_SETTING] = old
    assert graph.max_citations() == graph.DEFAULT_MAX_CITATIONS == 100
    assert [r.verdict for r in records[:2]] == ["supported", "supported"]
    assert all(r.verdict == NOT_CHECKED and r.over_limit and r.matched_paper is None
               for r in records[2:]), [r.verdict for r in records]
    assert records[4].not_checkable_reason == "over the limit of 2 per run"
    assert [r.skip_reason for r in records] == ["", "", "cap", "cap", "cap"]  # Part B (a)
    assert calls == {"match": 2, "judge": 2}, calls          # nothing for the other 3
    report = reporter.make_report(records)
    assert report["limit_message"].startswith("Only the first 2 of 5 citations were checked")
    assert report["summary_counts"]["skipped"] == 3
    assert reporter.make_report(records[:2])["limit_message"] == ""
    stop = report["stop_summary"]                            # Part C
    assert stop["checked_to"] == 2 and stop["skipped_from"] == 3 and stop["total"] == 5
    assert stop["skipped_count"] == 3 and stop["one_block"] and stop["reasons"] == ["cap"]
    assert stop["last_checked"] == {"number": 2, "start": "TEST claim two [2]."}
    assert reporter.make_report(records[:2])["stop_summary"] is None


def check_budget_reached() -> None:
    """Part B (b): the request budget runs out while citation 2 is being judged.
    Citation 2 had started, so it stays an error with its NOT RUN note; citations
    3-5 never started, so they are SKIPPED with the reason "budget" and reach no
    service. One branch at a time, so the order is fixed. No real budget is used."""
    from citecheck import reporter
    state = {"used_up": "", "judged": 0, "matched": 0}
    services = fake_services()
    real_match = services["match"]

    def match(record):
        state["matched"] += 1
        return real_match(record)

    def judge(record):
        state["judged"] += 1
        if state["judged"] == 2:              # the budget runs out DURING this call
            state["used_up"] = "groq"
            record.status = "error"
            record.notes.append("Judge NOT RUN: the groq budget of 10 requests is used up")
            return record
        record.verdict, record.confidence, record.status = "supported", "high", "judged"
        return record
    services.update({"match": match, "judge": judge,
                     "budget_used_up": lambda: state["used_up"]})
    records = graph.run_pipeline(FAKE_DRAFT, services, max_parallel=1)
    assert [r.skip_reason for r in records] == ["", "", "budget", "budget", "budget"],         [r.skip_reason for r in records]
    assert records[0].verdict == "supported"
    assert records[1].status == "error" and "NOT RUN" in " ".join(records[1].notes)
    assert all(r.verdict == NOT_CHECKED and r.matched_paper is None and
               r.not_checkable_reason == graph.BUDGET_REASON for r in records[2:])
    assert state["matched"] == 2 and state["judged"] == 2, state     # nothing for 3-5
    report = reporter.make_report(records)
    assert "3 citations not checked: request budget reached" in report["limit_message"]
    assert [i["skip_reason"] for i in sorted(report["items"], key=lambda i: i["number"])] ==         ["", "", "budget", "budget", "budget"]
    stop = report["stop_summary"]                            # Part C
    assert stop["checked_to"] == 2 and stop["skipped_numbers"] == [3, 4, 5]
    assert stop["reasons"] == ["budget"] and stop["one_block"]


def check_budget_skip_wording() -> None:
    """Fix batch 1: a citation skipped because the request budget was used up says
    "not checked: the request budget was used up" in the log line AND in the card's
    reason; table text or a fragment keeps its own words. Fakes only."""
    from citecheck import reporter
    from citecheck.check_skeleton import collect_log
    from citecheck.record import BUDGET_SKIPPED
    services = dict(fake_services(), budget_used_up=lambda: "groq")   # used up from the start
    out = {}
    lines = collect_log("citecheck.graph",
                        lambda: out.update(records=graph.run_pipeline(FAKE_DRAFT, services)))
    outcome = sorted(line for line in lines if line.startswith("citation ") and ": not checked" in line)
    assert outcome == [f"citation {n}: not checked: the request budget was used up"
                       for n in range(1, 6)], outcome
    assert not any("table or fragment" in line for line in lines), lines
    items = reporter.make_report(out["records"])["items"]
    assert all(item["review_reason"] == BUDGET_SKIPPED for item in items), items
    # Real table text keeps its wording (no skip_reason).
    table = CitationRecord(sentence="1 2 3 [1].", reference_text="[1] TEST.", verdict=NOT_CHECKED,
                           checkable=False, not_checkable_reason="mostly numbers")
    assert reporter.review_reason(table)[1] == "not a checkable claim: mostly numbers"


def check_normal_run_skips_nothing() -> None:
    """Part B (c): budget left and under the limit: nothing is skipped."""
    from citecheck import reporter
    services = fake_services()
    services["budget_used_up"] = lambda: ""
    records = graph.run_pipeline(FAKE_DRAFT, services)
    assert all(r.status == "judged" and r.skip_reason == "" for r in records)
    report = reporter.make_report(records)
    assert report["limit_message"] == "" and report["summary_counts"]["skipped"] == 0
    assert report["stop_summary"] is None                    # Part C: no block


def check_stop_summary_edges() -> None:
    """Part C: a gap in the skipped numbers (parallel budget stop), a stop before
    the first citation, and the first 8 words of a long sentence."""
    from citecheck import reporter
    from citecheck.record import CitationRecord

    def rec(sentence, skip=""):
        return CitationRecord(sentence=sentence, reference_text="[1] T.", skip_reason=skip)
    long = "TEST one two three four five six seven eight nine [1]."
    gap = reporter.stop_summary([rec(long), rec("b", "budget"), rec("c"), rec("d", "budget")])
    assert gap["checked_to"] == 1 and gap["skipped_numbers"] == [2, 4] and not gap["one_block"]
    assert gap["last_checked"]["start"] == "TEST one two three four five six seven…"
    none_checked = reporter.stop_summary([rec("a", "budget"), rec("b", "cap")])
    assert none_checked["checked_to"] == 0 and none_checked["last_checked"] is None
    assert none_checked["reasons"] == ["budget", "cap"]


def counted_services(calls: dict) -> dict:
    """Fake services that count every call of every step (Part D)."""
    services = fake_services()
    for step in ("match", "retrieve", "judge"):
        def counted(record, step=step, real=services[step]):
            calls.setdefault(step, []).append(record.sentence)
            return real(record)
        services[step] = counted
    services["budget_used_up"] = lambda: ""
    return services


def check_start_from() -> None:
    """Part D: start_from 3: citations 1 and 2 are "earlier" and reach NO service;
    3 to 5 are checked; numbers stay as in the draft; the stop summary says so."""
    from citecheck import reporter
    calls = {}
    records = graph.run_pipeline(FAKE_DRAFT, counted_services(calls), start_from=3)
    assert [r.skip_reason for r in records] == ["earlier", "earlier", "", "", ""]
    assert all(r.verdict == NOT_CHECKED and r.matched_paper is None and
               r.not_checkable_reason == graph.EARLIER_REASON for r in records[:2])
    assert all(r.status == "judged" for r in records[2:])
    assert len(calls["match"]) == len(calls["judge"]) == 3, calls
    assert not any("one" in c or "two" in c for c in calls["match"]), calls
    report = reporter.make_report(records)
    items = {i["number"]: i for i in report["items"]}
    assert items[1]["skip_reason"] == "earlier" and items[5]["skip_reason"] == ""
    assert items[1]["review_reason"] == "skipped: already checked in an earlier run"
    assert report["summary_counts"]["skipped"] == 2
    assert report["summary_counts"]["skipped_earlier"] == 2
    stop = report["stop_summary"]
    assert stop["started_at"] == 3 and stop["earlier_count"] == 2
    assert stop["checked_to"] == 5 and stop["skipped_count"] == 0 and stop["skipped_from"] is None
    assert stop["last_checked"]["number"] == 5
    assert report["limit_message"] == ""


def check_start_from_with_cap() -> None:
    """Part D: cap 2 and start_from 3: only 3 and 4 are checked, 5 is "cap"."""
    import os
    from citecheck import reporter
    calls = {}
    old = os.environ.get(graph.MAX_CITATIONS_SETTING)
    os.environ[graph.MAX_CITATIONS_SETTING] = "2"
    try:
        records = graph.run_pipeline(FAKE_DRAFT, counted_services(calls), start_from=3)
    finally:
        os.environ.pop(graph.MAX_CITATIONS_SETTING, None)
        if old is not None:
            os.environ[graph.MAX_CITATIONS_SETTING] = old
    assert [r.skip_reason for r in records] == ["earlier", "earlier", "", "", "cap"]
    assert len(calls["match"]) == 2, calls
    report = reporter.make_report(records)
    stop = report["stop_summary"]
    assert (stop["started_at"], stop["checked_to"], stop["skipped_from"]) == (3, 4, 5)
    assert stop["reasons"] == ["cap"] and stop["one_block"] and stop["skipped_count"] == 1
    assert report["limit_message"].startswith("Only citations 3 to 4 of 5 citations were checked")


def check_start_from_one_is_unchanged() -> None:
    """Part D: start_from 1 gives the same result as no start_from."""
    from citecheck import reporter
    plain = graph.run_pipeline(FAKE_DRAFT, counted_services({}))
    one = graph.run_pipeline(FAKE_DRAFT, counted_services({}), start_from=1)
    assert [r.model_dump() for r in plain] == [r.model_dump() for r in one]
    assert reporter.make_report(one)["stop_summary"] is None


def check_start_from_and_budget() -> None:
    """Part D with Part B: start_from 2, and the budget is used up after citation 3
    was judged: 1 is "earlier", 2-3 checked, 4-5 "budget"."""
    from citecheck import reporter
    state = {"used_up": "", "judged": 0}
    services = fake_services()
    real_judge = services["judge"]

    def judge(record):
        state["judged"] += 1
        if state["judged"] == 2:
            state["used_up"] = "external"
        return real_judge(record)
    services.update({"judge": judge, "budget_used_up": lambda: state["used_up"]})
    records = graph.run_pipeline(FAKE_DRAFT, services, max_parallel=1, start_from=2)
    assert [r.skip_reason for r in records] == ["earlier", "", "", "budget", "budget"],         [r.skip_reason for r in records]
    stop = reporter.make_report(records)["stop_summary"]
    assert (stop["started_at"], stop["checked_to"], stop["skipped_from"]) == (2, 3, 4)
    assert stop["reasons"] == ["budget"]


def check_step_timing_log() -> None:
    """Timing log: one line per agent step per citation ("citation 3: judge took
    0.0 s"), also for the Critic and for a step that failed. Results unchanged."""
    import re
    from citecheck.check_skeleton import collect_log
    services = dict(fake_services(fail_on="three"), critic=lambda record, reason: record,
                    rounds_left=lambda: 5)
    fake_judge = services["judge"]

    def judge_one_round(record):   # the Critic only looks at first-round answers
        record = fake_judge(record)
        record.rounds = 1
        return record
    services["judge"] = judge_one_round
    out = {}
    lines = collect_log("citecheck.graph",
                        lambda: out.update(records=graph.run_pipeline(FAKE_DRAFT, services)))
    timing = [line for line in lines if " took " in line]
    pattern = re.compile(r"^citation (\d): (matcher|retriever|judge|critic) took \d+\.\d s( \(failed\))?$")
    assert timing and all(pattern.match(line) for line in timing), timing
    for number in (1, 2, 4, 5):
        for agent in ("matcher", "retriever", "judge"):
            assert any(line.startswith(f"citation {number}: {agent} took ") for line in timing)
    assert any(line.startswith("citation 3: matcher took ") and line.endswith("(failed)")
               for line in timing), timing
    assert any(": critic took " in line for line in timing), timing   # a second look ran
    plain = graph.run_pipeline(FAKE_DRAFT, dict(services))
    assert [r.model_dump() for r in out["records"]] == [r.model_dump() for r in plain]


def check_retriever_timing_line() -> None:
    """Timing log only: with the REAL Retriever (fake abstract, fake full text,
    fake embedder: no network, no model) the graph logs one line per citation,
    "citation N: retriever: abstract ... s; ...; ranking ... s"."""
    from citecheck import retriever
    from citecheck.check_skeleton import collect_log
    services = fake_services()
    fake_match = services["match"]

    def match_with_abstract(record):
        record = fake_match(record)
        record.matched_paper.abstract = "A TEST abstract about the claim."
        return record
    services["match"] = match_with_abstract
    services["retrieve"] = lambda record: retriever.retrieve(
        record, get_full_text=lambda paper: (["A TEST full-text passage."], ""),
        embedder=lambda texts: [[1.0, 0.0] for _ in texts])
    out = {}
    lines = collect_log("citecheck.graph",
                        lambda: out.update(records=graph.run_pipeline(FAKE_DRAFT, services)))
    timing = sorted(line for line in lines if ": retriever: " in line)
    assert len(timing) == 5, timing
    for number, line in enumerate(timing, 1):
        assert line.startswith(f"citation {number}: retriever: abstract ") and "; ranking " in line, line
    assert all(r.passages for r in out["records"])


CHECKS = [
    ("graph runs with all services faked, order kept", check_all_fake),
    ("timing log: seconds per agent step per citation", check_step_timing_log),
    ("timing log: one Retriever sub-step line per citation", check_retriever_timing_line),
    ("an error in one citation does not stop the others", check_one_error_does_not_stop_others),
    ("at most 3 citations run at the same time", check_parallel_limit),
    ("draft without citations gives an empty list", check_no_citations),
    ("U1: table text is matched but not judged", check_table_skips_judge),
    ("F2.8: over the per-run limit: not checked, no service called", check_citation_limit),
    ("Part B: request budget reached: started = error, not started = SKIPPED",
     check_budget_reached),
    ("fix batch 1: budget skip says 'the request budget was used up' (log and card)",
     check_budget_skip_wording),
    ("Part B: a normal run has no skipped citations", check_normal_run_skips_nothing),
    ("Part C: stop summary with a gap, or before the first citation", check_stop_summary_edges),
    ("Part D: start_from 3: 1-2 earlier (no service), 3-5 checked", check_start_from),
    ("Part D: start_from 3 with cap 2: 3-4 checked, 5 cap", check_start_from_with_cap),
    ("Part D: start_from 1 is the same as none", check_start_from_one_is_unchanged),
    ("Part D: start_from with the budget stop (Part B)", check_start_from_and_budget),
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


def live_run() -> None:
    stopped = budget.summary()["stopped"]
    if "groq" in stopped or "openalex" in stopped:
        print(f"live run NOT RUN (rate limited: {stopped})")
        return
    start = budget.summary()
    if budget.LIMITS["groq"] - start["groq"] < MAX_LIVE_CALLS:
        print("live run NOT RUN: not enough Groq budget left")
        return
    print("\n=== live end-to-end run on the made-up 3-citation draft")
    records = graph.run_pipeline(LIVE_DRAFT)
    for number, record in enumerate(records, 1):
        print(f"\n--- citation {number}")
        print(f"sentence:   {record.sentence}")
        print(f"reference:  {record.reference_text[:100]}")
        paper = record.matched_paper
        print(f"matched:    {paper.title + f' ({paper.year}, DOI {paper.doi})' if paper else '-'}"
              f"  score {record.match_score}")
        print(f"passages:   {len(record.passages)}")
        print(f"verdict:    {record.verdict}   confidence: {record.confidence}   status: {record.status}")
        print(f"quote:      {record.evidence_quote!r}")
        for note in record.notes:
            print(f"note:       {note}")
    end = budget.summary()
    print(f"\nGroq calls: {end['groq'] - start['groq']}, "
          f"external requests: {end['external'] - start['external']}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failed = run_checks()
    if len(sys.argv) > 1 and sys.argv[1] == "live" and not failed:
        live_run()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
