"""
Several Groq keys, for EVALUATION runs only (benchmark/evaluate.py --multi-key).

How it works:
- It is ON only when the environment variable EVAL_MULTI_KEY is "1". The
  evaluation script sets it; the live app never does, so the app keeps using
  the single key GROQ_API_KEY exactly as before.
- Each request goes to the next key in turn: key 1, 2, 3, 1, 2, 3 ...
- Every key gets the same model, prompt and settings; only the key differs.
- A key that answers 429 (rate limit or daily limit) is skipped for as long
  as Groq asks (its "retry-after" wait), and the SAME request is sent again
  with the next key.
- If every key answers 429, the error is passed on, and the normal rate-limit
  helper (call_with_retry) waits and tries again, as it always did.
- Logs and the budget file name keys only as "key 1", "key 2", "key 3".
Requests are sent one at a time (no threads).
"""
import os
import time

from langchain_core.callbacks import UsageMetadataCallbackHandler

from citecheck import budget
from citecheck.log import get_logger
from citecheck.rate_limit import wait_seconds

FLAG = "EVAL_MULTI_KEY"
logger = get_logger("groq_keys")

# The clock; the check script replaces it, so that it does not really wait.
NOW = time.monotonic

# Shared by every RotatingLLM, because judge.make_llm() builds a new one for
# each decision. "turn" = which key in the list is next; "skip_until" =
# {key number: time until which that key is skipped}.
_state = {"turn": 0, "skip_until": {}}


class AllKeysExhausted(Exception):
    """Every key is skipped for now. status_code 429 makes call_with_retry
    treat it like a normal rate limit: wait, then try again."""
    status_code = 429


def multi_key_on() -> bool:
    """True only in evaluation runs that ask for several keys."""
    return os.environ.get(FLAG) == "1"


# U4a: the Judge's reasoning effort, as a PROCESS setting (an environment
# variable set by evaluate.py --judge-effort). Not set = the library sends no
# setting, exactly as in v1.
EFFORT_FLAG = "JUDGE_REASONING_EFFORT"
EFFORTS = ("low", "medium", "high")


def effort_options() -> dict:
    """{} when no effort is set, else {"reasoning_effort": value} for ChatGroq."""
    effort = os.environ.get(EFFORT_FLAG, "")
    if not effort:
        return {}
    if effort not in EFFORTS:
        raise ValueError(f"{EFFORT_FLAG} must be one of {EFFORTS}, not {effort!r}")
    return {"reasoning_effort": effort}


def reset() -> None:
    """Start again with key 1 and no skipped keys (used by the checks)."""
    _state["turn"] = 0
    _state["skip_until"] = {}


def is_rate_limit(error: Exception) -> bool:
    """Groq's rate-limit and daily-limit errors both have HTTP status 429."""
    return getattr(error, "status_code", None) == 429


def tokens_used(handler: UsageMetadataCallbackHandler) -> int:
    """Input + output tokens, as reported by the API for one request."""
    return sum(counts.get("input_tokens", 0) + counts.get("output_tokens", 0)
               for counts in handler.usage_metadata.values())


class RotatingLLM:
    """Looks like a ChatGroq model to judge.py (it has invoke and
    with_structured_output), but sends each request with the next key."""

    def __init__(self, models: list[tuple[int, object]]):
        self.models = models   # (key number, the same model built with that key)

    def with_structured_output(self, *args, **kwargs):
        """The same structured-output settings for every key."""
        return RotatingLLM([(number, model.with_structured_output(*args, **kwargs))
                            for number, model in self.models])

    def invoke(self, prompt):
        sent = 0            # requests sent by this invoke
        last_error = None
        for _ in range(len(self.models)):          # look at each key at most once
            position = _state["turn"] % len(self.models)
            _state["turn"] = position + 1          # the next request starts at the next key
            number, model = self.models[position]
            if _state["skip_until"].get(number, 0) > NOW():
                continue                           # this key is exhausted for now
            if sent > 0:
                # A retry on another key is a new request: count it in the
                # overall budget too (judge.one_call counted the first one).
                budget.spend("groq", "groq")
            sent += 1
            budget.note_key(number, calls=1)
            handler = UsageMetadataCallbackHandler()   # counts this request's tokens
            try:
                answer = model.invoke(prompt, config={"callbacks": [handler]})
            except Exception as error:
                if not is_rate_limit(error):
                    raise                          # other errors: passed on, as before
                seconds = wait_seconds(error)
                _state["skip_until"][number] = NOW() + seconds
                logger.warning("key %d hit a rate or daily limit (429): skipped for %g s, "
                               "trying the next key", number, seconds)
                last_error = error
                continue
            budget.note_key(number, tokens=tokens_used(handler))
            return answer
        # Every key hit a limit. Forget the skips, so that after the normal
        # pause (call_with_retry) all keys are tried again.
        _state["skip_until"] = {}
        logger.warning("all %d keys hit a limit: pausing as usual", len(self.models))
        if last_error is not None:
            raise last_error
        raise AllKeysExhausted("every Groq key is skipped for now")


def make_groq_model(key: str):
    """One ChatGroq model, built exactly like judge.make_llm() (GROQ_MODEL,
    temperature 0, library retries OFF); only the key is different."""
    from langchain_groq import ChatGroq
    from core.config import settings
    model = settings.GROQ_MODEL.strip().strip('"').strip("'")
    if not model:
        raise ValueError("GROQ_MODEL is not set. Add it to backend/.env.")
    return ChatGroq(model=model, api_key=key, temperature=0, max_retries=0,
                    **effort_options())


def make_rotating_llm(keys=None, make_model=make_groq_model) -> RotatingLLM:
    """A RotatingLLM over the real keys from backend/.env (or the given
    (number, key) pairs, in the checks)."""
    from core.config import groq_key_list
    keys = groq_key_list() if keys is None else keys
    if not keys:
        raise ValueError("EVAL_MULTI_KEY=1, but no Groq key is set in backend/.env")
    return RotatingLLM([(number, make_model(key)) for number, key in keys])
