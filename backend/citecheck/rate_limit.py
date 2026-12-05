"""
Retry a call when Groq answers "too many requests" (HTTP error 429).
Use it like this:
  answer = call_with_retry(lambda: llm.invoke(prompt))
"""
import time

from citecheck.log import get_logger

DEFAULT_WAIT_SECONDS = 20  # used when Groq does not say how long to wait
MAX_WAIT_SECONDS = 60      # never wait longer than this for one retry
MAX_RETRIES = 3

logger = get_logger("rate_limit")


class RateLimitGiveUp(Exception):
    """Raised when the call still fails with 429 after all retries."""


def wait_seconds(error: Exception) -> float:
    """The wait Groq asks for (the "retry-after" header of its reply, in
    seconds). Returns the default if there is no usable value."""
    try:
        seconds = float(error.response.headers["retry-after"])
    except (AttributeError, KeyError, ValueError):
        return DEFAULT_WAIT_SECONDS
    return seconds if seconds >= 0 else DEFAULT_WAIT_SECONDS


def call_with_retry(call, sleep=time.sleep):
    """Run call() and return its result. On a 429 error: wait, then try again,
    up to MAX_RETRIES times. Other errors are passed on unchanged.
    The check script passes a fake "sleep" so that it does not really wait."""
    retries = 0
    waited = 0.0   # logging only: seconds slept after 429 answers in this call
    while True:
        try:
            result = call()
        except Exception as error:
            # Groq's errors carry the HTTP status in "status_code".
            if getattr(error, "status_code", None) != 429:
                raise
            if retries == MAX_RETRIES:
                logger.error("rate limit (429): giving up after %d retries", MAX_RETRIES)
                # Timing log: every answer was 429 (the first try and each retry).
                logger.info("groq call: %d answers 429, %g s waited after them (gave up)",
                            retries + 1, waited)
                raise RateLimitGiveUp(
                    f"Groq still says 'too many requests' after {MAX_RETRIES} retries. "
                    "Wait a while and try again."
                ) from error
            retries += 1
            seconds = wait_seconds(error)
            if seconds > MAX_WAIT_SECONDS:
                logger.warning("rate limit (429): %g seconds asked, using the cap of %d seconds",
                               seconds, MAX_WAIT_SECONDS)
                seconds = MAX_WAIT_SECONDS
            logger.warning("rate limit (429): waiting %g seconds, then retry %d of %d",
                           seconds, retries, MAX_RETRIES)
            sleep(seconds)
            waited += seconds
            continue
        # Timing log: one line per call. Each retry followed one 429 answer.
        logger.info("groq call: %d answers 429, %g s waited after them", retries, waited)
        return result
