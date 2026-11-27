"""
The LangGraph pipeline (build step 8): Finder -> one branch per citation
(Matcher -> Retriever -> Judge) -> collect.

    find ──► check (citation 1) ──┐
         ├─► check (citation 2) ──┼─► collect ──► END
         └─► check (citation 3) ──┘

- At most MAX_PARALLEL branches run at the same time (rate limits).
- An error in one citation sets that record's status to "error" with a note;
  the other citations go on.
Main function: run_pipeline(draft_text) -> list of CitationRecord.
"""
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from citecheck import finder, finder_backup, judge, matcher, retriever
from citecheck.log import get_logger
from citecheck.record import CitationRecord

logger = get_logger("graph")

MAX_PARALLEL = 3

# The three steps for one citation. Tests replace them with fakes.
DEFAULT_SERVICES = {"match": matcher.match_record,
                    "retrieve": retriever.retrieve,
                    "judge": judge.judge_record,
                    "backup": finder_backup.ask}


class PipelineState(TypedDict):
    draft: str
    services: dict
    records: list
    # Each branch adds (index, record); operator.add joins the lists.
    done: Annotated[list, operator.add]


def find_node(state: PipelineState) -> dict:
    # The LLM backup reads only citations the rules cannot read (fakes leave it out).
    records = finder.find_citations(state["draft"], backup=state["services"].get("backup"))
    logger.info("found %d citations to check", len(records))
    return {"records": records}


def send_branches(state: PipelineState):
    """One "check" branch per record; straight to "collect" if there are none."""
    if not state["records"]:
        return "collect"
    return [Send("check", {"index": index, "record": record, "services": state["services"]})
            for index, record in enumerate(state["records"])]


def check_node(branch: dict) -> dict:
    """Matcher -> Retriever -> Judge for ONE citation. Never raises."""
    record: CitationRecord = branch["record"]
    services = branch["services"]
    try:
        for step in ("match", "retrieve", "judge"):
            record = services[step](record)
    except Exception as error:   # one bad citation must not stop the others
        record.status = "error"
        record.notes.append(f"pipeline error in this citation: {type(error).__name__}")
        logger.warning("citation %d failed: %s", branch["index"] + 1, type(error).__name__)
    logger.info("citation %d: %s", branch["index"] + 1, record.verdict or record.status)
    return {"done": [(branch["index"], record)]}


def collect_node(state: PipelineState) -> dict:
    """Put the records back in the order of the draft."""
    ordered = [record for _, record in sorted(state["done"], key=lambda pair: pair[0])]
    return {"records": ordered}


def build_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("find", find_node)
    graph.add_node("check", check_node)
    graph.add_node("collect", collect_node)
    graph.add_edge(START, "find")
    graph.add_conditional_edges("find", send_branches, ["check", "collect"])
    graph.add_edge("check", "collect")
    graph.add_edge("collect", END)
    return graph.compile()


def run_pipeline(draft_text: str, services: dict | None = None,
                 max_parallel: int = MAX_PARALLEL) -> list[CitationRecord]:
    """Check every citation in a draft and return the records."""
    state = {"draft": draft_text, "services": services or DEFAULT_SERVICES,
             "records": [], "done": []}
    result = build_graph().invoke(state, config={"max_concurrency": max_parallel})
    return result["records"]
