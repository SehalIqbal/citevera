"""
The LangGraph pipeline: Finder -> one branch per citation (Matcher ->
Retraction Checker -> Retriever -> Judge) -> collect -> Critic -> (one more
round for some citations) -> END.

    find ──► check (citation 1) ──┐                 ┌─► recheck (citation k) ─┐
         ├─► check (citation 2) ──┼─► collect ──►───┤                         ├─► merge ─► END
         └─► check (citation 3) ──┘   (critic edge) └─────────── (none) ──────┴─────────► END

- At most MAX_PARALLEL branches run at the same time (rate limits).
- An error in one citation sets that record's status to "error" with a note;
  the other citations go on.
- The Critic (a conditional edge) sends at most 25% extra Judge rounds back.
Main function: run_pipeline(draft_text) -> list of CitationRecord.
"""
import operator
import os
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from citecheck import (critic, finder, finder_backup, judge, matcher, retraction_checker,
                       retriever)
from citecheck.log import get_logger
from citecheck.record import NOT_CHECKED, CitationRecord

logger = get_logger("graph")

MAX_PARALLEL = 3

# F2: at most this many citations are checked in one run (ONE setting:
# CITECHECK_MAX_CITATIONS). The first N are checked; the rest are marked
# "not checked" with the reason "over the limit of N per run", and no step runs
# for them (no lookups, no model calls).
MAX_CITATIONS_SETTING = "CITECHECK_MAX_CITATIONS"
DEFAULT_MAX_CITATIONS = 30


def max_citations() -> int:
    """The per-run limit from CITECHECK_MAX_CITATIONS (a whole number above 0),
    else the default."""
    value = os.environ.get(MAX_CITATIONS_SETTING, "").strip()
    return int(value) if value.isdigit() and int(value) > 0 else DEFAULT_MAX_CITATIONS


def apply_limit(records: list[CitationRecord], limit: int) -> None:
    """Mark every record after the first `limit` as over the limit."""
    for record in records[limit:]:
        record.over_limit = True
        record.checkable = False
        record.not_checkable_reason = f"over the limit of {limit} per run"
        record.notes.append(f"not checked: over the limit of {limit} citations per run "
                            f"(setting {MAX_CITATIONS_SETTING})")

# The steps. Tests replace them with fakes; a missing step is skipped.
DEFAULT_SERVICES = {"match": matcher.match_record,
                    "retraction": retraction_checker.check_record,
                    "retrieve": retriever.retrieve,
                    "judge": judge.judge_record,
                    "backup": finder_backup.ask,
                    "critic": critic.second_round,
                    "rounds_left": critic.groq_rounds_left}


class PipelineState(TypedDict):
    draft: str
    services: dict
    records: list
    # Each branch adds (index, record); operator.add joins the lists.
    done: Annotated[list, operator.add]
    rechecked: Annotated[list, operator.add]


def find_node(state: PipelineState) -> dict:
    # The LLM backup reads only citations the rules cannot read (fakes leave it out).
    records = finder.find_citations(state["draft"], backup=state["services"].get("backup"))
    logger.info("found %d citations to check", len(records))
    limit = max_citations()
    if len(records) > limit:
        logger.warning("%d citations: only the first %d are checked (%s)",
                       len(records), limit, MAX_CITATIONS_SETTING)
        apply_limit(records, limit)
    return {"records": records}


def send_branches(state: PipelineState):
    """One "check" branch per record; straight to "collect" if there are none."""
    if not state["records"]:
        return "collect"
    return [Send("check", {"index": index, "record": record, "services": state["services"]})
            for index, record in enumerate(state["records"])]


def check_node(branch: dict) -> dict:
    """Matcher -> Retraction Checker -> Retriever -> Judge for ONE citation. Never raises."""
    record: CitationRecord = branch["record"]
    services = branch["services"]
    steps = ["match", "retraction", "retrieve", "judge"]
    if record.over_limit:
        steps = []        # F2: over the per-run limit: nothing is looked up at all
    elif not record.checkable:
        # U1: table text or a fragment. The paper is still matched and checked
        # for retraction, but there is no claim to judge: no passages, no Groq call.
        steps = ["match", "retraction"]
    try:
        for step in steps:
            if step in services:
                record = services[step](record)
        if not record.checkable and record.verdict is None and record.status != "error":
            record.verdict = NOT_CHECKED   # a "could not verify" from the Matcher is kept
    except Exception as error:   # one bad citation must not stop the others
        record.status = "error"
        record.notes.append(f"pipeline error in this citation: {type(error).__name__}")
        logger.warning("citation %d failed: %s", branch["index"] + 1, type(error).__name__)
    logger.info("citation %d: %s", branch["index"] + 1, record.verdict or record.status)
    progress = services.get("progress")
    if progress:
        progress(branch["index"], record)   # for the API's progress view
    return {"done": [(branch["index"], record)]}


def collect_node(state: PipelineState) -> dict:
    """Put the records back in the order of the draft."""
    ordered = [record for _, record in sorted(state["done"], key=lambda pair: pair[0])]
    return {"records": ordered}


def critic_edge(state: PipelineState):
    """The Critic's conditional edge: "recheck" branches, or END."""
    services = state["services"]
    if "critic" not in services:
        return END
    rounds_left = services["rounds_left"]() if "rounds_left" in services else 0
    chosen = critic.choose(state["records"], rounds_left)
    if not chosen:
        return END
    logger.info("critic: %d citations get a second round", len(chosen))
    return [Send("recheck", {"index": index, "reason": reason,
                             "record": state["records"][index], "services": services})
            for index, reason in chosen]


def recheck_node(branch: dict) -> dict:
    """The second round for ONE citation. Never raises."""
    record: CitationRecord = branch["record"]
    try:
        record = branch["services"]["critic"](record, branch["reason"])
    except Exception as error:
        record.notes.append(f"critic error in this citation: {type(error).__name__}; "
                            "kept the first answer")
    return {"rechecked": [(branch["index"], record)]}


def merge_node(state: PipelineState) -> dict:
    """Put the second-round records back in their places."""
    records = list(state["records"])
    for index, record in state["rechecked"]:
        records[index] = record
    return {"records": records}


def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("find", find_node)
    graph.add_node("check", check_node)
    graph.add_node("collect", collect_node)
    graph.add_node("recheck", recheck_node)
    graph.add_node("merge", merge_node)
    graph.add_edge(START, "find")
    graph.add_conditional_edges("find", send_branches, ["check", "collect"])
    graph.add_edge("check", "collect")
    graph.add_conditional_edges("collect", critic_edge, ["recheck", END])
    graph.add_edge("recheck", "merge")
    graph.add_edge("merge", END)
    return graph.compile()


def run_pipeline(draft_text: str, services: dict | None = None,
                 max_parallel: int = MAX_PARALLEL) -> list[CitationRecord]:
    """Check every citation in a draft and return the records."""
    state = {"draft": draft_text, "services": services or DEFAULT_SERVICES,
             "records": [], "done": [], "rechecked": []}
    result = build_graph().invoke(state, config={"max_concurrency": max_parallel})
    return result["records"]
