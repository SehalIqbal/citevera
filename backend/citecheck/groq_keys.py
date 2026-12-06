"""
Several Groq keys (GROQ_API_KEY, GROQ_API_KEY_2, GROQ_API_KEY_3), used together.

How it works:
- ON when 2 or more real keys are set (the app and the evaluation), or when
  EVAL_MULTI_KEY is "1". OFF with CITECHECK_SINGLE_KEY=1: then only
  GROQ_API_KEY is used, exactly as before.
- Each key has its OWN pause between its requests (KEY_PAUSE_SECONDS, the
  same 10 seconds as the single-key pause in judge.py). A request takes the key
  that is free soonest, so with 3 keys up to 3 requests can be sent at the same
  time (one per key), and the load is spread: key 1, 2, 3, 1, 2, 3 ...
- Every key gets the same model, prompt and settings; only the key differs.
- A key that answers 429 (rate limit or daily limit) is skipped for as long
  as Groq asks (its "retry-after" wait), and the SAME request is sent again
  with the next key.
- If every key answers 429, the error is passed on, and the normal rate-limit
  helper (call_with_retry) waits and tries again, as it always did.
- Logs and the budget file name keys only as "key 1", "key 2", "key 3".
"""
import os
import threading
import time

from langchain_core.callbacks import UsageMetadataCallbackHandler

from citecheck import budget
from citecheck.log import get_logger
from citecheck.rate_limit import wait_seconds

FLAG = "EVAL_MULTI_KEY"                 # "1" = several keys (evaluation runs)
SINGLE_FLAG = "CITECHECK_SINGLE_KEY"    # "1" = use only GROQ_API_KEY, as before
KEY_PAUSE_SECONDS = 10   # per key; the same as judge.PAUSE_SECONDS (8K tokens per minute, not verified)
logger = get_logger("groq_keys")

# The clock and the wait; the check scripts replace them, so they do not really wait.
NOW = time.monotonic
SLEEP = time.sleep

# Shared by every RotatingLLM, because judge.make_llm() builds a new one for
# each decision. "free_at" = {key number: time when that key may send again}
# (its own pause); "skip_until" = {key number: time until which that key is
# skipped after a 429}. Citations run in threads, so changes are made under a lock.
_state = {"free_at": {}, "skip_until": {}}
_keys_lock = threading.Lock()


class AllKeysExhausted(Exception):
    """Every key is skipped for now. status_code 429 makes call_with_retry
    treat it like a normal rate limit: wait, then try again."""
    status_code = 429


def multi_key_on(keys=None) -> bool:
    """True when several keys should be used: EVAL_MULTI_KEY=1, or 2 or more real
    keys are set and CITECHECK_SINGLE_KEY is not "1". ("keys" can be given in the
    checks; otherwise the real (number, key) list is read from the settings.)"""
    if os.environ.get(FLAG) == "1":
        return True
    if os.environ.get(SINGLE_FLAG) == "1":
        return False
    if keys is None:
        from core.config import groq_key_list
        keys = groq_key_list()
    return len(keys) >= 2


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


# C1: a fixed seed for every Judge and Critic request, so repeat requests are
# as alike as the provider allows. The Groq client library accepts "seed"
# (checked offline in its code); whether Groq's servers really give the same
# answer for the same seed is NOT verified. CITECHECK_JUDGE_SEED=off sends no seed.
SEED = 7
SEED_SETTING = "CITECHECK_JUDGE_SEED"


def seed_options() -> dict:
    """{"model_kwargs": {"seed": 7}} for ChatGroq, or {} when the seed is off."""
    if os.environ.get(SEED_SETTING, "").strip().lower() == "off":
        return {}
    return {"model_kwargs": {"seed": SEED}}


def reset() -> None:
    """Start again: every key free, none skipped (used by the checks)."""
    with _keys_lock:
        _state["free_at"] = {}
        _state["skip_until"] = {}


def take_key(numbers: list[int], tried: set) -> tuple[int | None, float]:
    """Choose the key for the next request: not tried yet in this request, not
    skipped after a 429, and free soonest (the lowest number when several are
    free). Reserve its next slot (its own pause). Returns (key number, time at
    which it may send), or (None, 0) when no key is left."""
    with _keys_lock:
        now = NOW()
        usable = [n for n in numbers
                  if n not in tried and _state["skip_until"].get(n, 0) <= now]
        if not usable:
            return None, 0.0
        number = min(usable, key=lambda n: (_state["free_at"].get(n, 0.0), n))
        start = max(now, _state["free_at"].get(number, 0.0))
        _state["free_at"][number] = start + KEY_PAUSE_SECONDS
        return number, start


def is_rate_limit(error: Exception) -> bool:
    """Groq's rate-limit and daily-limit errors both have HTTP status 429."""
    return getattr(error, "status_code", None) == 429


def tokens_used(handler: UsageMetadataCallbackHandler) -> int:
    """Input + output tokens, as reported by the API for one request."""
    return sum(counts.get("input_tokens", 0) + counts.get("output_tokens", 0)
               for counts in handler.usage_metadata.values())


class RotatingLLM:
    """Looks like a ChatGroq model to judge.py (it has invoke and
    with_structured_output), but sends each request with the key that is free
    soonest. It keeps each key's own pause, so judge.one_call skips its single
    shared pause for it (paces_itself)."""

    paces_itself = True

    def __init__(self, models: list[tuple[int, object]]):
        self.models = models   # (key number, the same model built with that key)

    def with_structured_output(self, *args, **kwargs):
        """The same structured-output settings for every key."""
        return RotatingLLM([(number, model.with_structured_output(*args, **kwargs))
                            for number, model in self.models])

    def invoke(self, prompt):
        models = dict(self.models)   # key number -> model
        tried = set()                # keys tried by this request (each at most once)
        last_error = None
        while True:
            number, start = take_key(list(models), tried)
            if number is None:
                break                              # no key left for this request
            tried.add(number)
            wait = max(0.0, start - NOW())
            if wait > 0:
                SLEEP(wait)   # this key's own pause; other keys can send meanwhile
            # Logging only: one line per request, the key NUMBER (never the key)
            # and how long this request waited for that key's own pause.
            logger.info("groq request: key %d (waited %.1f s)", number, wait)
            if len(tried) > 1:
                # A retry on another key is a new request: count it in the
                # overall budget too (judge.one_call counted the first one).
                budget.spend("groq", "groq")
            budget.note_key(number, calls=1)
            handler = UsageMetadataCallbackHandler()   # counts this request's tokens
            try:
                answer = models[number].invoke(prompt, config={"callbacks": [handler]})
            except Exception as error:
                if not is_rate_limit(error):
                    raise                          # other errors: passed on, as before
                seconds = wait_seconds(error)
                with _keys_lock:
                    _state["skip_until"][number] = NOW() + seconds
                logger.warning("key %d hit a rate or daily limit (429): skipped for %g s, "
                               "trying the next key", number, seconds)
                last_error = error
                continue
            budget.note_key(number, tokens=tokens_used(handler))
            return answer
        # Every key hit a limit. Forget the skips, so that after the normal
        # pause (call_with_retry) all keys are tried again.
        with _keys_lock:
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
                    **effort_options(), **seed_options())   # C1: a fixed seed


def make_rotating_llm(keys=None, make_model=make_groq_model) -> RotatingLLM:
    """A RotatingLLM over the real keys from backend/.env (or the given
    (number, key) pairs, in the checks)."""
    from core.config import groq_key_list
    keys = groq_key_list() if keys is None else keys
    if not keys:
        raise ValueError("several Groq keys were asked for, but no Groq key is set in backend/.env")
    return RotatingLLM([(number, make_model(key)) for number, key in keys])
