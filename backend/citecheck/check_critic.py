"""
Check the Critic loop.
Run from backend/:
  python -m citecheck.check_critic        offline checks, all services FAKE
  python -m citecheck.check_critic live   also ONE small live run (at most 15 Groq calls)
"""
import logging
import sys

from citecheck import budget, critic, graph
from citecheck.check_graph import LIVE_DRAFT
from citecheck.record import CitationRecord, MatchedPaper

MAX_LIVE_CALLS = 15

# TEST TEXT: three more, harder made-up sentences citing real, well-known papers.
HARD_DRAFT = LIVE_DRAFT.replace(
    "A TEST method checks every citation in a draft automatically [3].",
    "A TEST method checks every citation in a draft automatically [3].\n"
    "Transformers were first trained on an English-German translation task [1].\n"
    "Residual networks were tested on the CIFAR-10 data set as well [2].\n"
    "The Transformer is slower to train than recurrent models [1].")

EXTRA = ["TEST extra passage about the claim.", "Another TEST passage."]
FLAT = lambda texts: [[1.0, 0.0] for _ in texts]   # a fake meaning model


def judged(verdict="cannot tell", confidence="high", quote="", extra=True) -> CitationRecord:
    return CitationRecord(sentence="TEST claim [1].", reference_text="[1] TEST.", status="judged",
                          verdict=verdict, confidence=confidence, evidence_quote=quote,
                          passages=["TEST first passage."], rounds=1,
                          extra_passages=list(EXTRA) if extra else [])


def fake_decide(label="supported", quote="TEST extra passage", problem=""):
    calls = []

    def decide(claim, passages):
        calls.append(passages)
        return {"label": label, "quote": quote, "confidence": "medium", "notes": [],
                "problem": problem, "method": "structured"}
    decide.calls = calls
    return decide


def check_reasons() -> None:
    assert critic.reason_for_second_round(judged()) == "cannot tell, and unused passages exist"
    assert critic.reason_for_second_round(judged("supported", "low", "q")) == "low confidence"
    assert critic.reason_for_second_round(judged("supported", "high", "")).startswith("supported")
    assert critic.reason_for_second_round(judged("supported", "high", "q")) == ""
    done = judged()
    done.rounds = 2
    assert critic.reason_for_second_round(done) == ""   # never a third round


def check_second_round_uses_new_passages() -> None:
    decide = fake_decide()
    record = critic.second_round(judged(), "test", decide=decide, embedder=FLAT)
    assert len(decide.calls) == 1 and set(decide.calls[0]) == set(EXTRA)
    assert "TEST first passage." not in decide.calls[0]
    assert record.verdict == "supported" and record.rounds == 2


def check_no_quote_keeps_first() -> None:
    record = critic.second_round(judged(), "test", decide=fake_decide(quote=""), embedder=FLAT)
    assert record.verdict == "cannot tell" and record.rounds == 2
    assert "kept the first answer" in record.notes[-1]
    record = critic.second_round(judged(), "test", decide=fake_decide(problem="rate limit"),
                                 embedder=FLAT)
    assert record.verdict == "cannot tell"


def check_final_reason_and_passages() -> None:
    """The card explains the FINAL answer: when the Critic's second answer is
    used, its reason, AI label and passages replace round 1's; when the first
    answer is kept, round 1's stay."""
    def first() -> CitationRecord:
        record = judged()
        record.reason, record.ai_label = "FIRST TEST reason", "cannot tell"
        record.judge_passages = list(record.passages)
        return record

    def second(quote):
        def decide(claim, passages):
            return {"label": "supported", "quote": quote, "confidence": "medium", "notes": [],
                    "problem": "", "method": "structured", "reason": "SECOND TEST reason",
                    "ai_label": "supported"}
        return decide
    used = critic.second_round(first(), "test", decide=second("TEST extra passage"), embedder=FLAT)
    assert used.reason == "SECOND TEST reason" and used.ai_label == "supported"
    assert used.judge_passages == used.passages and set(used.judge_passages) == set(EXTRA)
    kept = critic.second_round(first(), "test", decide=second(""), embedder=FLAT)
    assert kept.reason == "FIRST TEST reason" and kept.ai_label == "cannot tell"
    assert kept.judge_passages == ["TEST first passage."] == kept.passages


def check_no_new_evidence() -> None:
    decide = fake_decide()
    record = critic.second_round(judged(extra=False), "test", decide=decide)
    assert decide.calls == [] and record.rounds == 1 and "no new evidence" in record.notes[-1]


def check_cap() -> None:
    records = [judged() for _ in range(8)]
    assert len(critic.choose(records, rounds_left=100)) == 2    # 25% of 8
    assert len(critic.choose(records, rounds_left=1)) == 1      # the budget is smaller
    assert len(critic.choose(records[:3], rounds_left=100)) == 1   # small draft: at least 1
    assert critic.choose(records[:3], rounds_left=0) == []          # ... but never over budget
    done = [judged("supported", "high", "q") for _ in range(3)]
    assert critic.choose(done, rounds_left=100) == []               # nobody qualifies: none


FAKE_DRAFT = ("".join(f"TEST claim {n} [{n}]. " for n in range(1, 9)) + "\n\nReferences\n"
              + "".join(f"[{n}] Author {n}. TEST entry {n}. Venue, 2000.\n" for n in range(1, 9)))


def fake_services(critic_step):
    def match(record):
        record.matched_paper, record.status = MatchedPaper(title="TEST"), "matched"
        return record

    def retrieve(record):
        record.passages, record.extra_passages = ["TEST passage."], list(EXTRA)
        return record

    def judge(record):
        record.verdict, record.confidence, record.status, record.rounds = \
            "cannot tell", "low", "judged", 1
        return record
    return {"match": match, "retrieve": retrieve, "judge": judge,
            "critic": critic_step, "rounds_left": lambda: 100}


def check_loop_in_graph() -> None:
    decide = fake_decide()
    step = lambda record, reason: critic.second_round(record, reason, decide=decide, embedder=FLAT)
    records = graph.run_pipeline(FAKE_DRAFT, fake_services(step))
    rounds = [r.rounds for r in records]
    assert rounds.count(2) == 2 and rounds.count(1) == 6, rounds   # once, and only 25% of 8
    assert len(decide.calls) == 2


def check_error_stays_inside() -> None:
    def broken(record, reason):
        raise RuntimeError("TEST critic failure")
    records = graph.run_pipeline(FAKE_DRAFT, fake_services(broken))
    assert len(records) == 8 and all(r.verdict == "cannot tell" for r in records)
    assert sum("critic error" in " ".join(r.notes) for r in records) == 2


CHECKS = [
    ("reasons for a second round", check_reasons),
    ("the second round uses new passages only", check_second_round_uses_new_passages),
    ("an answer without a real quote keeps the first one", check_no_quote_keeps_first),
    ("final answer's reason, AI label and passages (second answer used or not)",
     check_final_reason_and_passages),
    ("no new evidence: no call, first answer kept", check_no_new_evidence),
    ("cap: at most 25% extra, and within the budget", check_cap),
    ("loop in the graph happens once and only once", check_loop_in_graph),
    ("a critic error stays inside the record", check_error_stays_inside),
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
    start = budget.summary()
    if "groq" in start["stopped"]:
        print("live run NOT RUN (rate limited)")
        return
    if start.get("limits", budget.LIMITS)["groq"] - start["groq"] < MAX_LIVE_CALLS:
        print("live run NOT RUN: not enough Groq budget left")
        return
    services = dict(graph.DEFAULT_SERVICES)
    # This run may use at most 15 Groq calls in total.
    services["rounds_left"] = lambda: max(0, (start["groq"] + MAX_LIVE_CALLS
                                              - budget.summary()["groq"]) // 2)
    print("\n=== live run: the 3-citation draft plus 3 harder made-up sentences (TEST text)")
    for number, record in enumerate(graph.run_pipeline(HARD_DRAFT, services), 1):
        paper = record.matched_paper
        print(f"\n--- citation {number}: {record.sentence}")
        print(f"matched:  {paper.title + ' [' + str(paper.source) + ']' if paper else '-'}")
        print(f"verdict:  {record.verdict}  confidence: {record.confidence}  "
              f"rounds: {record.rounds}  retracted: {record.retracted}")
        print(f"quote:    {record.evidence_quote!r}")
        for note in record.notes:
            print(f"note:     {note[:200]}")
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
