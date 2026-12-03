"""
A hard budget for paid or rate-limited calls, kept in backend/data/run_budget.json
(data/ is ignored by Git). Every Groq request and every external request
(OpenAlex) is counted BEFORE it is sent, so the limit can never be passed.

Multi-key evaluation runs also keep a count per key ("key 1", "key 2", ...).

Also remembers rate-limit give-ups: after 3 in a row for one service, that
service is stopped for the rest of the run.
"""
import json
import threading
from pathlib import Path

BUDGET_FILE = Path(__file__).resolve().parents[1] / "data" / "run_budget.json"
LIMITS = {"groq": 150, "external": 400}   # hard limits for the whole run
MAX_GIVE_UPS_IN_A_ROW = 3

_lock = threading.Lock()  # several citations can run at the same time


class BudgetUsedUp(Exception):
    """Raised instead of making a call that would pass the limit."""


class ServiceStopped(Exception):
    """Raised for a service that was stopped after repeated rate limits."""


def _read() -> dict:
    if BUDGET_FILE.exists():
        return json.loads(BUDGET_FILE.read_text(encoding="utf-8"))
    return {"groq": 0, "external": 0, "by_service": {},
            "give_ups_in_a_row": {}, "stopped": []}


def _write(data: dict) -> None:
    BUDGET_FILE.parent.mkdir(parents=True, exist_ok=True)
    BUDGET_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def spend(kind: str, service: str) -> None:
    """Count one request of this kind ("groq" or "external"). Raises an error
    instead if the limit is reached or the service was stopped."""
    with _lock:
        data = _read()
        if service in data["stopped"]:
            raise ServiceStopped(f"{service} was stopped after repeated rate limits")
        limit = data.get("limits", LIMITS)[kind]   # a run can set its own limits in the file
        if data[kind] >= limit:
            raise BudgetUsedUp(f"the {kind} budget of {limit} requests is used up")
        data[kind] += 1
        data["by_service"][service] = data["by_service"].get(service, 0) + 1
        _write(data)


def note_key(number: int, calls: int = 0, tokens: int = 0) -> None:
    """Multi-key evaluation runs: add calls and tokens to ONE key's own count,
    stored as "by_key": {"key 1": {"calls": .., "tokens": ..}}. Only the key's
    NUMBER is written, never the key. Old files without "by_key" still work.
    (The overall "groq" count and its limit are kept by spend(), as before.)"""
    with _lock:
        data = _read()
        counts = data.setdefault("by_key", {}).setdefault(f"key {number}",
                                                          {"calls": 0, "tokens": 0})
        counts["calls"] += calls
        counts["tokens"] += tokens
        _write(data)


def note_give_up(service: str) -> None:
    """A call gave up after all rate-limit retries."""
    with _lock:
        data = _read()
        count = data["give_ups_in_a_row"].get(service, 0) + 1
        data["give_ups_in_a_row"][service] = count
        if count >= MAX_GIVE_UPS_IN_A_ROW and service not in data["stopped"]:
            data["stopped"].append(service)
        _write(data)


def note_success(service: str) -> None:
    """A call worked: the give-ups are no longer "in a row"."""
    with _lock:
        data = _read()
        if data["give_ups_in_a_row"].get(service):
            data["give_ups_in_a_row"][service] = 0
            _write(data)


def reset_run(name: str, new_groq: int, new_external: int) -> dict:
    """Start a new run: clear the stopped services and the give-up counters,
    and allow this many NEW requests from the current counts on. The totals
    are kept (they count the whole project)."""
    with _lock:
        data = _read()
        data["stopped"] = []
        data["give_ups_in_a_row"] = {}
        data[f"{name}_start"] = {"groq": data["groq"], "external": data["external"]}
        data["limits"] = {"groq": data["groq"] + new_groq,
                          "external": data["external"] + new_external}
        _write(data)
        return data


def used_up() -> str:
    """Which request budget is used up: "groq", "external", or "" if both still
    have room. Only READS the file (it counts nothing)."""
    with _lock:
        data = _read()
    limits = data.get("limits", LIMITS)
    for kind in ("groq", "external"):
        if data[kind] >= limits[kind]:
            return kind
    return ""


def summary() -> dict:
    """The current counts, for reports."""
    with _lock:
        return _read()
