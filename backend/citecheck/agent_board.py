"""
Part E: the live "agent flow" board of one job (for the panel on the results page).

The pipeline calls an optional "step" callback (graph.tell) before and after each
agent's work. This board turns those calls into a small dict that the page reads
when it polls GET /jobs/{id}:

    {"judge": {"state": "working", "now": [4, 6], "done": 5, "total": 15,
               "detail": "The TEST method is supported by its…"}, ...}

- It only REPORTS. It never changes a record or a result.
- Citations run in threads, so every change happens under one lock.
- States: waiting, working, done, skipped (no work for this agent in this run,
  or its service is not there), error (EVERY citation it worked on failed, or
  the job failed while it worked). "problems" counts the citations that failed.
- Finder and Reporter run once per job, so their "done" and "total" are None.
- Citations skipped on purpose (cap, budget, earlier) are not work for any agent.
- Details are short and cleaned (clean_detail): only text from the user's draft
  and the matched paper, no links, no emails, no key-like text.
"""
import re
import threading

from citecheck.reporter import first_words

AGENTS = ["finder", "matcher", "retraction", "retriever", "judge", "critic", "reporter"]
PER_CITATION = ["matcher", "retraction", "retriever", "judge"]   # one round per citation
ONCE_PER_JOB = ["finder", "reporter"]                            # no citation numbers
# The service name of each agent (as in graph.DEFAULT_SERVICES). A missing service
# means "skipped" (for example the Critic, which the FAKE services do not have).
SERVICE_OF = {"matcher": "match", "retraction": "retraction", "retriever": "retrieve",
              "judge": "judge", "critic": "critic"}

MAX_DETAIL = 60   # characters
EMAIL = re.compile(r"\S+@\S+")                                    # anything with an @
LINK = re.compile(r"\S*://\S*"                                    # http://..., ftp://...
                  r"|\bwww\.\S+"                                  # www.example.com
                  r"|\b[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}/\S*")    # doi.org/10.1/x (not 10.1/x)
KEY_LIKE = re.compile(r"\b(?:gsk_|sk-)\S+"                        # common API key starts
                      r"|[A-Za-z0-9_-]{32,}")                     # a very long run of letters


def looks_like_doi(word: str) -> bool:
    """A DOI starts with "10." and contains a "/" (for example 10.1038/nature14539)."""
    word = word.lstrip("([{\"'")
    return word.startswith("10.") and "/" in word


def unsafe_word(word: str) -> bool:
    """True for a word that may be a link, an email or a key. A DOI is kept, even
    a long one (it is cut with the rest of the detail)."""
    if looks_like_doi(word):
        return False
    return any(pattern.search(word) for pattern in (EMAIL, LINK, KEY_LIKE))


def clean_detail(text) -> str:
    """A detail that is safe to show: no links, emails or key-like words, one line,
    at most about 60 characters ("…" when cut). "" when nothing is left."""
    words = str(text or "").split()
    text = " ".join(word for word in words if not unsafe_word(word))
    if len(text) > MAX_DETAIL:
        text = text[:MAX_DETAIL - 1].rstrip() + "…"
    return text


def detail_for(agent: str, event: str, record, extra) -> str:
    """The short detail for one event, only from what the code already has
    ("" = no detail). It is cleaned by the board afterwards."""
    if agent == "finder" and event == "end":
        return f"Found {len(extra)} citation{'' if len(extra) == 1 else 's'}"
    if agent == "reporter" and event == "end":
        return f"{extra['citations']} result{'' if extra['citations'] == 1 else 's'}"
    if agent == "critic" and event == "chosen":
        if not extra:
            return "no citation needed a second look"
        numbers = ", ".join(str(index + 1) for index, _ in extra)
        reasons = "; ".join(dict.fromkeys(reason for _, reason in extra))
        return f"Citation{'s' if len(extra) > 1 else ''} {numbers}: {reasons}"
    if agent == "critic" and event == "start":
        return f"second look: {extra}"        # "extra" is the Critic's reason
    if agent == "critic" and event in ("end", "error"):
        # "extra" is the list of passages BEFORE the second round.
        changed = event == "end" and record.passages != extra
        return "new answer" if changed else "kept the first answer"
    if record is None or event == "error":
        return ""
    if event == "pass":   # the agent did not run for this citation
        return "nothing to judge" if agent == "judge" else ""
    paper = record.matched_paper
    if agent == "matcher":
        if event == "start":
            return record.reference_text
        if paper:
            return f"{paper.source or 'a source'}: {paper.title}"
        return "could not verify" if record.verdict == "could not verify" else ""
    if agent == "retraction":
        return (paper.doi or "") if paper else ""
    if agent == "retriever":
        if not paper:
            return ""
        return paper.title if event == "start" else f"kept {len(record.passages)} parts"
    if agent == "judge":
        if record.verdict == "could not verify" or record.status == "error":
            return "nothing to judge"
        return first_words(record.sentence)
    return ""


class AgentBoard:
    """The state of the 7 agents for one job. Use step() as the "step" callback."""

    def __init__(self):
        self._lock = threading.Lock()
        # "worked" = citations this agent really ran for (a "pass" is not work);
        # "errors" = how many of them failed in this agent.
        self._agents = {name: {"now": set(), "busy": False, "done": 0, "total": None,
                               "worked": 0, "errors": 0, "finished": False, "failed": False,
                               "unavailable": False, "detail": ""}
                        for name in AGENTS}

    def set_services(self, services: dict) -> None:
        """An agent whose service is missing does no work in this run: "skipped"."""
        with self._lock:
            for name, service in SERVICE_OF.items():
                self._agents[name]["unavailable"] = service not in services

    def step(self, agent, event, index=None, record=None, extra=None) -> None:
        """The callback for graph.tell. Events: start, end, error, pass (counted as
        done, nothing to do), chosen (Critic), skipped (a budget skip; agent None)."""
        detail = clean_detail(detail_for(agent, event, record, extra)) if agent else ""
        number = None if index is None else index + 1      # citation numbers start at 1
        with self._lock:
            if event == "skipped":
                # Part B: skipped for the budget before it started: not work for anyone.
                for name in PER_CITATION:
                    if self._agents[name]["total"]:
                        self._agents[name]["total"] -= 1
                return
            info = self._agents[agent]
            # The latest detail is shown. A "start" always replaces it (also with ""),
            # so the tip never shows another citation's detail as the current one.
            if detail or event == "start":
                info["detail"] = detail
            if event == "start":
                if number is None:
                    info["busy"] = True
                else:
                    info["now"].add(number)
            elif event in ("end", "error", "pass"):
                if number is None:
                    info["busy"], info["finished"] = False, True
                else:
                    info["now"].discard(number)
                    info["done"] += 1
                if event in ("end", "error"):
                    info["worked"] += 1
                if event == "error":
                    info["errors"] += 1
            if agent == "finder" and event == "end":
                # Only citations that are not skipped on purpose are work.
                work = sum(not record.skip_reason for record in extra)
                for name in PER_CITATION:
                    self._agents[name]["total"] = work
            if agent == "critic" and event == "chosen":
                info["total"] = len(extra)
                info["finished"] = not extra      # nothing chosen: the Critic is done

    def fail(self) -> None:
        """The whole job failed: agents that were working show "error"."""
        with self._lock:
            for info in self._agents.values():
                if info["now"] or info["busy"]:
                    info["now"], info["busy"], info["failed"] = set(), False, True

    @staticmethod
    def _state(info: dict) -> str:
        if info["unavailable"]:
            return "skipped"
        if info["now"] or info["busy"]:
            return "working"
        if info["failed"]:
            return "error"
        if info["total"] is None:                 # not known yet (or once per job)
            return "done" if info["finished"] else "waiting"
        if info["total"] == 0:                    # no citation to work on
            return "done" if info["finished"] else "skipped"
        if info["done"] >= info["total"]:
            # "error" only when EVERY citation it worked on failed; otherwise "done"
            # (the failures are counted in "problems").
            all_failed = info["worked"] > 0 and info["errors"] == info["worked"]
            return "error" if all_failed else "done"
        return "waiting"                          # between citations

    def snapshot(self) -> dict:
        """A copy for the polled job status (plain JSON values only)."""
        with self._lock:
            return {name: {"state": self._state(info),
                           "now": sorted(info["now"]),
                           "done": None if name in ONCE_PER_JOB else info["done"],
                           "total": None if name in ONCE_PER_JOB else info["total"],
                           "detail": info["detail"],
                           "problems": info["errors"]}   # citations that failed here
                    for name, info in self._agents.items()}
