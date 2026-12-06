"""
Check the live agent panel data (Part E, step 2A): the "step" callback in the
graph and the board in agent_board.py. All services are FAKE (no network, no model).
Run from backend/:
  python -m citecheck.check_agents
"""
import logging
import os
import sys

from fastapi.testclient import TestClient

from citecheck import agent_board, api, fakes, graph, matcher
from citecheck.check_graph import FAKE_DRAFT, fake_services

STATES = {"waiting", "working", "done", "skipped", "error"}


def demo_services(critic=None) -> dict:
    """The app's FAKE services plus a fake Critic (the app's fakes have none).
    The default fake Critic keeps the first answer."""
    services = fakes.services()
    services["critic"] = critic or (lambda record, reason: record)
    services["rounds_left"] = lambda: 5
    return services


def recorder(board, events: list):
    """A step callback that writes down (agent, event, citation number) and
    passes the call on to the board."""
    def step(agent, event, index=None, record=None, extra=None):
        events.append((agent, event, None if index is None else index + 1))
        board.step(agent, event, index, record, extra)
    return step


def run_with_board(draft: str, services: dict, **options):
    board, events = agent_board.AgentBoard(), []
    services = dict(services, step=recorder(board, events))
    board.set_services(services)
    records = graph.run_pipeline(draft, services, **options)
    return records, board.snapshot(), events


def check_order() -> None:
    """Finder first; per citation Matcher -> Retraction -> Retriever -> Judge,
    each start before its end; the Critic only after every Judge."""
    _, agents, events = run_with_board(fakes.DEMO_DRAFT, demo_services())
    assert events[:2] == [("finder", "start", None), ("finder", "end", None)], events[:2]
    order = ["matcher", "retraction", "retriever", "judge"]
    for number in range(1, 10):
        mine = [(agent, event) for agent, event, n in events if n == number and agent in order]
        agents_seen = list(dict.fromkeys(agent for agent, _ in mine))
        assert agents_seen == order, (number, mine)
        for agent in order:
            kinds = [event for a, event in mine if a == agent]
            assert kinds in (["start", "end"], ["start", "error"], ["pass"]), (number, agent, kinds)
    # Citation 6: the fake Matcher fails, so the other three only "pass".
    six = [(a, e) for a, e, n in events if n == 6]
    assert six[:2] == [("matcher", "start"), ("matcher", "error")], six
    assert [e for _, e in six[2:]] == ["pass"] * 3, six
    # Citation 9 is table text: no Retriever and no Judge work.
    nine = [(a, e) for a, e, n in events if n == 9]
    assert ("retriever", "pass") in nine and ("judge", "pass") in nine, nine
    last_judge = max(i for i, (a, _, _) in enumerate(events) if a == "judge")
    first_critic = min(i for i, (a, _, _) in enumerate(events) if a == "critic")
    assert first_critic > last_judge
    assert agents["matcher"]["done"] == agents["matcher"]["total"] == 9
    assert agents["judge"]["done"] == agents["judge"]["total"] == 9
    # Citation 6 failed in the Matcher, the other 8 worked: "done" with 1 problem.
    assert agents["matcher"]["state"] == "done" and agents["matcher"]["problems"] == 1
    assert agents["judge"]["state"] == "done" and agents["judge"]["problems"] == 0
    assert agents["finder"]["state"] == "done" and agents["finder"]["detail"] == "Found 9 citations"
    assert agents["critic"] == {"state": "done", "now": [], "done": 1, "total": 1,
                                "detail": "kept the first answer", "problems": 0}, agents["critic"]
    assert agents["reporter"]["state"] == "waiting"   # only the API runs the Reporter


def check_critic_details() -> None:
    """The Critic's details: which citation and why, then "new answer"."""
    def new_answer(record, reason):
        record.passages = ["NEW TEST passage."]
        return record
    board, events = agent_board.AgentBoard(), []
    services = dict(demo_services(new_answer), step=recorder(board, events))
    details = []
    real_step = services["step"]

    def step(agent, event, index=None, record=None, extra=None):
        real_step(agent, event, index, record, extra)
        if agent == "critic":
            details.append(board.snapshot()["critic"]["detail"])
    services["step"] = step
    graph.run_pipeline(fakes.DEMO_DRAFT, services)
    assert details == ["Citation 3: low confidence", "second look: low confidence",
                       "new answer"], details


def check_parallel_numbers() -> None:
    """Citations that run at the same time are all listed in "now" (at most 3)."""
    board, most = agent_board.AgentBoard(), {"matcher": 0}

    def step(agent, event, index=None, record=None, extra=None):
        board.step(agent, event, index, record, extra)
        now = board.snapshot()["matcher"]["now"]
        most["matcher"] = max(most["matcher"], len(now))
    services = dict(fake_services(pause=0.2), step=step)
    graph.run_pipeline(FAKE_DRAFT, services, max_parallel=3)
    assert 2 <= most["matcher"] <= 3, most


def check_skipped_not_counted() -> None:
    """Cap, earlier and budget skips are not work for any agent."""
    old = os.environ.get(graph.MAX_CITATIONS_SETTING)
    try:
        os.environ[graph.MAX_CITATIONS_SETTING] = "2"
        _, agents, events = run_with_board(FAKE_DRAFT, fake_services(), start_from=3)
    finally:
        if old is None:
            os.environ.pop(graph.MAX_CITATIONS_SETTING, None)
        else:
            os.environ[graph.MAX_CITATIONS_SETTING] = old
    assert {n for _, _, n in events if n} == {3, 4}, events   # 1, 2 earlier; 5 cap
    assert agents["matcher"]["done"] == agents["matcher"]["total"] == 2
    assert agents["judge"]["done"] == agents["judge"]["total"] == 2
    assert agents["retraction"]["state"] == "skipped"        # these fakes have none
    # Budget: used up after 2 citations started (one at a time).
    calls = {"n": 0}

    def used_up():
        calls["n"] += 1
        return "groq" if calls["n"] > 2 else ""
    services = dict(fake_services(), budget_used_up=used_up)
    _, agents, _ = run_with_board(FAKE_DRAFT, services, max_parallel=1)
    assert agents["matcher"]["done"] == agents["matcher"]["total"] == 2, agents["matcher"]
    assert agents["judge"]["state"] == "done"
    # Budget used up before anything starts: no work at all.
    services = dict(fake_services(), budget_used_up=lambda: "groq")
    _, agents, _ = run_with_board(FAKE_DRAFT, services)
    for name in agent_board.PER_CITATION:
        assert agents[name]["state"] == "skipped" and agents[name]["done"] == 0, agents[name]


def check_fast_run_through_api() -> None:
    """A fast (FAKE, no pause) run through the API ends with no agent "working"
    and the counts full; the old status keys are unchanged."""
    client = TestClient(__import__("citecheck_app").app)
    api.SERVICES = demo_services()
    try:
        answer = client.post("/api/citecheck/jobs", json={"text": fakes.DEMO_DRAFT}).json()
        job = client.get(f"/api/citecheck/jobs/{answer['job_id']}").json()
        report = client.get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()
    finally:
        api.SERVICES = None
    assert set(job) == {"job_id", "status", "progress", "events", "error", "agents"}, set(job)
    assert job["status"] == "done" and set(job["progress"]) == {"done", "total"}
    assert all(set(event) == {"citation", "verdict", "status"} for event in job["events"])
    assert "agents" not in report and "board" not in report
    agents = job["agents"]
    assert list(agents) == agent_board.AGENTS
    for name, info in agents.items():
        assert set(info) == {"state", "now", "done", "total", "detail", "problems"}, (name, info)
        assert info["state"] in {"done", "skipped"} and info["now"] == [], (name, info)
    assert agents["finder"]["done"] is None and agents["reporter"]["total"] is None
    assert agents["reporter"] == {"state": "done", "now": [], "done": None, "total": None,
                                  "detail": "9 results", "problems": 0}, agents["reporter"]
    assert agents["matcher"]["done"] == agents["matcher"]["total"] == 9
    assert agents["matcher"]["problems"] == 1          # citation 6 (the fake fails)
    assert agents["critic"]["state"] == "done"


def check_error_only_when_all_failed() -> None:
    """2B-1 a): "error" only when EVERY citation an agent worked on failed."""
    # Every fake Matcher call fails ("TEST" is in every sentence).
    _, agents, _ = run_with_board(FAKE_DRAFT, fake_services(fail_on="TEST"))
    assert agents["matcher"]["state"] == "error" and agents["matcher"]["problems"] == 5
    # The Retriever and the Judge only "passed" (no work): "done", no problems.
    assert agents["retriever"]["state"] == agents["judge"]["state"] == "done"
    assert agents["judge"]["problems"] == 0
    # Only one of five fails: "done" with 1 problem.
    _, agents, _ = run_with_board(FAKE_DRAFT, fake_services(fail_on="three"))
    assert agents["matcher"]["state"] == "done" and agents["matcher"]["problems"] == 1


def check_new_board_waits() -> None:
    """Before a job runs, every agent is "waiting" with no detail."""
    agents = agent_board.AgentBoard().snapshot()
    assert all(info["state"] == "waiting" and info["detail"] == "" and info["now"] == []
               for info in agents.values()), agents
    assert all(info["state"] in STATES for info in agents.values())


def check_detail_cleaning() -> None:
    """Links, emails and key-like text are removed; at most 60 characters."""
    clean = agent_board.clean_detail
    assert clean("See https://example.org/a?key=1 now") == "See now"
    assert clean("at www.example.com/x and doi.org/10.1/x") == "at and"
    assert clean("DOI 10.0000/fake.1") == "DOI 10.0000/fake.1"    # a DOI is kept
    made_up = "name" + "@" + "example.invalid"   # a made-up address, built in parts
    assert clean(f"mail {made_up} please") == "mail please"
    assert clean("key gsk_" + "A" * 20 + " end") == "key end"
    assert clean("token " + "x" * 40) == "token"
    # 2B-1 b): a long DOI is kept (cut with the rest), not removed as key-like.
    long_doi = "10.1234/" + "abcdefghij" * 6
    kept = clean(f"DOI {long_doi}")
    assert kept.startswith("DOI 10.1234/abcdefghij") and kept.endswith("…"), kept
    assert len(kept) <= agent_board.MAX_DETAIL
    assert clean(f"({long_doi[:30]})") == f"({long_doi[:30]})"   # in brackets too
    assert clean("10.1234-" + "x" * 40) == ""                     # no "/": not a DOI
    long_text = clean("word " * 40)
    assert len(long_text) <= agent_board.MAX_DETAIL and long_text.endswith("…")
    assert clean(None) == "" and clean("  ") == ""
    # The Matcher's start detail is the reference, cleaned.
    from citecheck.record import CitationRecord
    record = CitationRecord(sentence="TEST claim [1].",
                            reference_text="[1] A. Author. TEST. https://example.org/p?id=7")
    board = agent_board.AgentBoard()
    board.step("matcher", "start", 0, record)
    assert board.snapshot()["matcher"]["detail"] == "[1] A. Author. TEST."
    # A "pass" (the agent did not run) gives no detail, except the Judge's.
    from citecheck.record import MatchedPaper
    record.matched_paper = MatchedPaper(title="TEST paper", doi="10.0000/test.1")
    assert agent_board.detail_for("retriever", "pass", record, None) == ""
    assert agent_board.detail_for("judge", "pass", record, None) == "nothing to judge"
    assert agent_board.detail_for("retriever", "end", record, None) == "kept 0 parts"
    # A "start" with no detail clears the old one (no other citation's DOI shown).
    board.step("retraction", "start", 1, record)
    board.step("retraction", "end", 1, record)
    assert board.snapshot()["retraction"]["detail"] == "10.0000/test.1"
    unmatched = CitationRecord(sentence="TEST claim [2].", reference_text="[2] B. Author. TEST.")
    board.step("retraction", "start", 2, unmatched)
    assert board.snapshot()["retraction"]["detail"] == ""


def check_no_callback_same_results() -> None:
    """Without the callback, or with a callback that breaks, the results are the
    same as with the board."""
    plain = graph.run_pipeline(fakes.DEMO_DRAFT, demo_services())
    with_board, _, _ = run_with_board(fakes.DEMO_DRAFT, demo_services())

    def broken(*args):
        raise RuntimeError("TEST: a broken progress callback")
    with_broken = graph.run_pipeline(fakes.DEMO_DRAFT, dict(demo_services(), step=broken))
    dump = lambda records: [record.model_dump() for record in records]   # noqa: E731
    assert dump(plain) == dump(with_board) == dump(with_broken)


def check_fake_pause() -> None:
    """CITECHECK_FAKE_PAUSE slows only the FAKE steps; bad values give 0."""
    old = os.environ.get(fakes.PAUSE_SETTING)
    try:
        for value in ("", "abc", "-1", "nan", "0"):
            os.environ[fakes.PAUSE_SETTING] = value
            assert fakes.fake_pause() == 0.0, value
            assert fakes.services()["match"] is fakes.match, value
        os.environ[fakes.PAUSE_SETTING] = "99"
        assert fakes.fake_pause() == fakes.MAX_PAUSE
        # The fake step asks to sleep for the setting (no clock measuring: the
        # Windows clock is too coarse for a short pause).
        os.environ[fakes.PAUSE_SETTING] = "0.05"
        step = fakes.services()["retrieve"]
        slept = []
        real_sleep = fakes.time.sleep
        fakes.time.sleep = slept.append
        try:
            step(fakes_record())
        finally:
            fakes.time.sleep = real_sleep
        assert slept == [0.05], slept
        # The real services are not touched.
        assert graph.DEFAULT_SERVICES["match"] is matcher.match_record
    finally:
        if old is None:
            os.environ.pop(fakes.PAUSE_SETTING, None)
        else:
            os.environ[fakes.PAUSE_SETTING] = old


def fakes_record():
    from citecheck.record import CitationRecord
    return CitationRecord(sentence="TEST claim [1].", reference_text="[1] A. Author. TEST. 2020.")


CHECKS = [
    ("order: Finder, then each citation's agents, Critic last", check_order),
    ("Critic details: which citation and why, then new answer", check_critic_details),
    ("parallel citations are all listed in 'now' (at most 3)", check_parallel_numbers),
    ("cap, earlier and budget skips are not counted as work", check_skipped_not_counted),
    ("fast run through the API: all finished, old keys the same", check_fast_run_through_api),
    ("error only when every citation failed; else done + problems", check_error_only_when_all_failed),
    ("a new job: every agent waiting", check_new_board_waits),
    ("detail cleaning: no links, emails, keys; short", check_detail_cleaning),
    ("no callback or a broken one: same results", check_no_callback_same_results),
    ("CITECHECK_FAKE_PAUSE: fake steps only, bad values give 0", check_fake_pause),
]


def run_checks() -> int:
    import tempfile
    from pathlib import Path
    log = logging.getLogger("citecheck")
    old = log.level
    log.setLevel("CRITICAL")
    old_runs_dir = api.RUNS_DIR
    temp = tempfile.TemporaryDirectory()
    api.RUNS_DIR = Path(temp.name) / "runs"   # fake runs are never saved in data/runs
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
        api.RUNS_DIR = old_runs_dir
        temp.cleanup()
    log.setLevel(old)
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(1 if run_checks() else 0)
