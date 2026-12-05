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
- Part E: an optional services["step"] callback (see tell) hears when each agent
  starts and ends, for the live agent panel. It never changes a result.
Main function: run_pipeline(draft_text) -> list of CitationRecord.
"""
import operator
import os
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from citecheck import (budget, critic, finder, finder_backup, judge, matcher,
                       retraction_checker, retriever)
from citecheck.log import get_logger
from citecheck.record import BUDGET_SKIPPED, NOT_CHECKED, CitationRecord

logger = get_logger("graph")

MAX_PARALLEL = 3

# F2: at most this many citations are checked in one run (ONE setting:
# CITECHECK_MAX_CITATIONS). The first N are checked; the rest are marked
# "not checked" with the reason "over the limit of N per run", and no step runs
# for them (no lookups, no model calls).
MAX_CITATIONS_SETTING = "CITECHECK_MAX_CITATIONS"
# Long drafts, Part B: 100 (was 30). The request budget file is the real safety;
# this setting can still be set LOWER for a run.
DEFAULT_MAX_CITATIONS = 100
BUDGET_REASON = "request budget reached"
# Part D: citations before "start from" are skipped on purpose.
EARLIER_REASON = "already checked in an earlier run"


def max_citations() -> int:
    """The per-run limit from CITECHECK_MAX_CITATIONS (a whole number above 0),
    else the default."""
    value = os.environ.get(MAX_CITATIONS_SETTING, "").strip()
    return int(value) if value.isdigit() and int(value) > 0 else DEFAULT_MAX_CITATIONS


def apply_limit(records: list[CitationRecord], limit: int) -> None:
    """Mark every record after the first `limit` as over the limit."""
    for record in records[limit:]:
        record.over_limit = True
        record.skip_reason = "cap"
        record.checkable = False
        record.not_checkable_reason = f"over the limit of {limit} per run"
        record.notes.append(f"not checked: over the limit of {limit} citations per run "
                            f"(setting {MAX_CITATIONS_SETTING})")


def skip_earlier(records: list[CitationRecord]) -> None:
    """Part D: citations BEFORE the chosen start. No step runs for them and they
    keep their numbers (citation 16 is still 16)."""
    for record in records:
        record.skip_reason = "earlier"
        record.checkable = False
        record.not_checkable_reason = EARLIER_REASON
        record.notes.append(f"not checked: {EARLIER_REASON} (this run started at a "
                            "later citation)")


def skip_for_budget(record: CitationRecord, kind: str) -> None:
    """Part B: the request budget was used up BEFORE this citation started, so
    it is skipped with no step run. ("kind" is "groq" or "external".)"""
    record.skip_reason = "budget"
    record.checkable = False
    record.not_checkable_reason = BUDGET_REASON
    record.notes.append(f"not checked: {BUDGET_REASON} (the {kind} request budget was "
                        "used up before this citation started)")

# The steps. Tests replace them with fakes; a missing step is skipped.
DEFAULT_SERVICES = {"match": matcher.match_record,
                    "retraction": retraction_checker.check_record,
                    "retrieve": retriever.retrieve,
                    "judge": judge.judge_record,
                    "backup": finder_backup.ask,
                    "critic": critic.second_round,
                    "rounds_left": critic.groq_rounds_left,
                    "budget_used_up": budget.used_up}

# Part E: the per-citation steps in order, and the agent name the panel uses.
CITATION_STEPS = ["match", "retraction", "retrieve", "judge"]
AGENT_OF = {"match": "matcher", "retraction": "retraction", "retrieve": "retriever",
            "judge": "judge"}


def tell(services: dict, agent, event: str, index=None, record=None, extra=None) -> None:
    """Part E: tell the optional "step" callback (the live agent panel) what
    happens. No callback = nothing happens. It only reports: a problem in it is
    logged and never changes a result."""
    step = services.get("step")
    if step is None:
        return
    try:
        step(agent, event, index, record, extra)
    except Exception as error:
        logger.warning("progress report failed: %s", type(error).__name__)


def log_step_time(index: int, agent: str, started: float, failed: bool = False) -> None:
    """Timing log only: how many seconds one agent step took for one citation,
    e.g. "citation 3: judge took 12.4 s". It includes any wait inside the step
    (the pause between Groq calls, waits after 429 answers, network time)."""
    seconds = time.monotonic() - started
    logger.info("citation %d: %s took %.1f s%s", index + 1, agent, seconds,
                " (failed)" if failed else "")


class PipelineState(TypedDict):
    draft: str
    services: dict
    records: list
    start_from: int          # Part D: 1 = the first citation (the default)
    # Each branch adds (index, record); operator.add joins the lists.
    done: Annotated[list, operator.add]
    rechecked: Annotated[list, operator.add]


def find_node(state: PipelineState) -> dict:
    services = state["services"]
    tell(services, "finder", "start")
    # The LLM backup reads only citations the rules cannot read (fakes leave it out).
    records = finder.find_citations(state["draft"], backup=services.get("backup"))
    logger.info("found %d citations to check", len(records))
    # Part D: skip the citations before the start; the limit counts only the rest.
    start = state.get("start_from", 1)
    skip_earlier(records[:start - 1])
    rest = records[start - 1:]
    limit = max_citations()
    if len(rest) > limit:
        logger.warning("%d citations from the start: only the first %d are checked (%s)",
                       len(rest), limit, MAX_CITATIONS_SETTING)
        apply_limit(rest, limit)
    tell(services, "finder", "end", extra=records)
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
    steps = list(CITATION_STEPS)
    # Already skipped (over the limit, or Part D: before the start): no step at all.
    skipped = record.over_limit or record.skip_reason == "earlier"
    used_up = ""
    if not skipped and "budget_used_up" in services:
        used_up = services["budget_used_up"]()   # "" while both budgets have room
    if skipped:
        steps = []        # nothing is looked up at all
    elif used_up:
        # Part B, THE LINE: the budget is used up before this citation STARTS, so
        # it is skipped. A citation that already started keeps its NOT RUN error.
        skip_for_budget(record, used_up)
        tell(services, None, "skipped", branch["index"], record)   # Part E: not work
        steps = []
    elif not record.checkable:
        # U1: table text or a fragment. The paper is still matched and checked
        # for retraction, but there is no claim to judge: no passages, no Groq call.
        steps = ["match", "retraction"]
    index = branch["index"]
    reported = []   # Part E: the steps already told to the panel for this citation
    current = ""
    try:
        for step in steps:
            if step in services:
                current = step
                was_error = record.status == "error"
                tell(services, AGENT_OF[step], "start", index, record)
                started = time.monotonic()
                record = services[step](record)
                log_step_time(index, AGENT_OF[step], started)   # timing log only
                if step == "retrieve":
                    # Timing log only: the Retriever's sub-steps for this citation.
                    parts = retriever.timing_line()
                    if parts:
                        logger.info("citation %d: retriever: %s", index + 1, parts)
                # "error" only if THIS step made the citation fail.
                failed = record.status == "error" and not was_error
                tell(services, AGENT_OF[step], "error" if failed else "end", index, record)
                reported.append(step)
        if not record.checkable and record.verdict is None and record.status != "error":
            record.verdict = NOT_CHECKED   # a "could not verify" from the Matcher is kept
    except Exception as error:   # one bad citation must not stop the others
        record.status = "error"
        record.notes.append(f"pipeline error in this citation: {type(error).__name__}")
        logger.warning("citation %d failed: %s", branch["index"] + 1, type(error).__name__)
        if current and current not in reported:
            log_step_time(index, AGENT_OF[current], started, failed=True)   # timing log only
            tell(services, AGENT_OF[current], "error", index, record)
            reported.append(current)
    # Part E: a citation that is checked counts once for every agent, also when a
    # step had nothing to do (table text) or did not run after an error ("pass").
    if steps:
        for step in CITATION_STEPS:
            if step in services and step not in reported:
                tell(services, AGENT_OF[step], "pass", index, record)
    # Fix batch 1: a budget skip says so (its verdict is the table-text label).
    outcome = BUDGET_SKIPPED if record.skip_reason == "budget" else record.verdict or record.status
    logger.info("citation %d: %s", branch["index"] + 1, outcome)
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
    tell(services, "critic", "chosen", extra=chosen)   # Part E: which ones, and why
    if not chosen:
        return END
    logger.info("critic: %d citations get a second round", len(chosen))
    return [Send("recheck", {"index": index, "reason": reason,
                             "record": state["records"][index], "services": services})
            for index, reason in chosen]


def recheck_node(branch: dict) -> dict:
    """The second round for ONE citation. Never raises."""
    record: CitationRecord = branch["record"]
    services = branch["services"]
    before = list(record.passages)   # Part E: to tell "new answer" from "kept the first answer"
    tell(services, "critic", "start", branch["index"], record, branch["reason"])
    failed = False
    started = time.monotonic()
    try:
        record = services["critic"](record, branch["reason"])
    except Exception as error:
        record.notes.append(f"critic error in this citation: {type(error).__name__}; "
                            "kept the first answer")
        failed = True
    log_step_time(branch["index"], "critic", started, failed)   # timing log only
    tell(services, "critic", "error" if failed else "end", branch["index"], record, before)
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
                 max_parallel: int = MAX_PARALLEL, start_from: int = 1) -> list[CitationRecord]:
    """Check every citation in a draft and return the records. Part D: with
    start_from N, citations 1 to N-1 are skipped ("already checked in an earlier run")."""
    state = {"draft": draft_text, "services": services or DEFAULT_SERVICES,
             "records": [], "start_from": start_from, "done": [], "rechecked": []}
    result = build_graph().invoke(state, config={"max_concurrency": max_parallel})
    return result["records"]
