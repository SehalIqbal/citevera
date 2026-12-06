"""
Critic (build step 10): after the Judge, decide which citations get ONE more
round with new evidence.

A record is sent back (at most once) when:
  - the verdict is "cannot tell" and unused passages exist, or
  - the confidence is "low", or
  - the verdict is "supported" but there is no real quote.
The second round uses the NEXT-best passages (never the same ones), ranked
again with a short keyword query made from the claim (no LLM needed).
The second answer is kept ONLY if it has a real quote from those passages;
otherwise the first answer stays, with a note. So the Critic can never turn
"cannot tell" into "supported" (or "contradicted") without a real quote.
Global cap: at most 25% extra Judge calls compared with the first round, but at
least 1 per draft when any citation qualifies; never more than the budget allows.
"""
import math

from citecheck import budget, judge, retriever
from citecheck.log import get_logger
from citecheck.record import CitationRecord

logger = get_logger("critic")

MAX_EXTRA_SHARE = 0.25
CALLS_PER_ROUND = 2   # a Judge round can need 2 Groq requests (structured + fallback)


def reason_for_second_round(record: CitationRecord) -> str:
    """Why this record should get another round ("" = it should not)."""
    if record.status != "judged" or record.rounds != 1:
        return ""
    if record.verdict == "cannot tell" and record.extra_passages:
        return "cannot tell, and unused passages exist"
    if record.confidence == "low":
        return "low confidence"
    if record.verdict == "supported" and not record.evidence_quote:
        return "supported without a real quote"
    return ""


def groq_rounds_left() -> int:
    """How many more Judge rounds the Groq budget allows."""
    data = budget.summary()
    if "groq" in data["stopped"]:
        return 0
    limit = data.get("limits", budget.LIMITS)["groq"]
    return max(0, (limit - data["groq"]) // CALLS_PER_ROUND)


def choose(records: list[CitationRecord], rounds_left: int) -> list[tuple[int, str]]:
    """The records that get a second round: (index, reason), at most 25% of
    the first-round Judge calls and never more than the budget allows."""
    first_round = sum(1 for r in records if r.rounds == 1 and r.passages)
    wanted = [(i, reason_for_second_round(r)) for i, r in enumerate(records)]
    wanted = [(i, reason) for i, reason in wanted if reason]
    # 25% of the first round, but at least 1 when any citation qualifies
    # (so small drafts get a second round too); never more than the budget.
    share = math.floor(MAX_EXTRA_SHARE * first_round)
    cap = min(max(share, 1 if wanted else 0), rounds_left)
    if len(wanted) > cap:
        logger.info("critic: %d records want a second round, the cap allows %d",
                    len(wanted), cap)
    return wanted[:cap]


def short_query(claim: str) -> str:
    """A short keyword query made from the claim (citation markers removed)."""
    words = sorted(retriever.topic_words(claim), key=claim.lower().find)
    return " ".join(words[:12])


def second_round(record: CitationRecord, reason: str, decide=None,
                 embedder=None) -> CitationRecord:
    """One more Judge round with the next-best passages. C1: the real Judge
    gets the matched paper's ID, so a repeat of the same round uses the saved answer."""
    if decide is None:
        paper_id = judge.paper_key(record)
        decide = lambda claim, passages: judge.decide(claim, passages, paper_id=paper_id)  # noqa: E731
    if not record.extra_passages:
        record.notes.append(f"critic: wanted a second round ({reason}), but there is no new "
                            "evidence; kept the first answer")
        return record
    claim = judge.claim_for(record)
    order, _ = retriever.rank_passages(short_query(claim), record.extra_passages, embedder)
    new = [record.extra_passages[i] for i in order[:retriever.TOP_PASSAGES]]
    while len(new) > 1 and retriever.estimated_tokens(claim, new) > retriever.MAX_PROMPT_TOKENS:
        new.pop()
    result = decide(claim, new)
    record.rounds = 2
    if result.get("problem") or not result.get("quote"):
        record.notes.append(f"critic: second round ({reason}) gave "
                            f"{result.get('label') or 'no answer'} without a real quote; "
                            "kept the first answer")
        return record
    record.notes.append(f"critic: second round ({reason}) with {len(new)} new passages gave "
                        f"{result['label']} with a real quote (was {record.verdict})")
    record.verdict = result["label"]
    record.evidence_quote = result["quote"]
    record.confidence = result["confidence"]
    record.passages = new
    # The card explains the FINAL answer: the second answer's reason, AI label
    # and passages. (When the first answer is kept, these stay from round 1.)
    record.reason = result.get("reason", "")
    record.ai_label = result.get("ai_label", "")
    record.judge_passages = list(new)
    record.notes.extend(result["notes"])
    return record
