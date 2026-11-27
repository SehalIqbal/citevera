"""
Talk to the OpenAlex API (https://api.openalex.org), a free index of papers.
No API key is needed for small use (docs: help.openalex.org/api/authentication).

Every answer is saved on disk in backend/data/cache/openalex/, so asking the
same question again makes no new request. Requests are counted in the budget
(budget.py) and are at least 1 second apart.
"""
import hashlib
import json
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode

import requests

from citecheck import budget
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp, call_with_retry

API = "https://api.openalex.org"
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "cache" / "openalex"
SERVICE = "openalex"
# A polite, generic name for our program. It has no personal details.
HEADERS = {"User-Agent": "citecheck-course-project/0.1 (student project)"}
MIN_SECONDS_BETWEEN = 1.0
TIMEOUT_SECONDS = 30
# The fields we need from a work (smaller answers).
FIELDS = "id,doi,display_name,publication_year,authorships,abstract_inverted_index"

logger = get_logger("openalex")
_lock = threading.Lock()
_last_request = [0.0]


class HttpStatusError(Exception):
    """A reply with an error status. "status_code" lets rate_limit.py see 429."""

    def __init__(self, response: requests.Response):
        super().__init__(f"HTTP {response.status_code}")
        self.status_code = response.status_code
        self.response = response


def _cache_file(url: str) -> Path:
    return CACHE_DIR / (hashlib.sha1(url.encode("utf-8")).hexdigest() + ".json")


def _send(url: str) -> dict | None:
    """One real request. Returns the JSON, or None for "404 not found"."""
    budget.spend("external", SERVICE)  # counted before it is sent
    with _lock:  # keep requests at least 1 second apart, also across threads
        wait = _last_request[0] + MIN_SECONDS_BETWEEN - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request[0] = time.monotonic()
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT_SECONDS)
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise HttpStatusError(response)
    return response.json()


def get_json(url: str) -> dict | None:
    """The answer for this URL, from the cache if we asked before.
    Errors are raised (and not cached), so they can be tried again later."""
    path = _cache_file(url)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["answer"]
    try:
        answer = call_with_retry(lambda: _send(url))
    except RateLimitGiveUp:
        budget.note_give_up(SERVICE)
        raise
    budget.note_success(SERVICE)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": url, "answer": answer}), encoding="utf-8")
    logger.debug("saved answer for %s", url)
    return answer


def search_works(title: str, per_page: int = 5) -> list[dict]:
    """Search works by text (docs: help.openalex.org/api/searching)."""
    params = urlencode({"search": title, "per-page": per_page, "select": FIELDS})
    answer = get_json(f"{API}/works?{params}")
    return (answer or {}).get("results", [])


def work_by_doi(doi: str) -> dict | None:
    """One work by its DOI, or None if OpenAlex does not know the DOI."""
    url = f"{API}/works/doi:{quote(doi, safe='/')}?{urlencode({'select': FIELDS})}"
    return get_json(url)


def work_by_id(openalex_id: str) -> dict | None:
    """One work by its OpenAlex ID, such as "https://openalex.org/W123"."""
    short = openalex_id.rsplit("/", 1)[-1]
    return get_json(f"{API}/works/{short}?{urlencode({'select': FIELDS})}")


def save_work(work: dict) -> None:
    """Put a work found by a search into the cache under its own ID, so the
    Retriever can read it later without a new request."""
    short = work["id"].rsplit("/", 1)[-1]
    path = _cache_file(f"{API}/works/{short}?{urlencode({'select': FIELDS})}")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"url": "(saved from a search)", "answer": work}),
                        encoding="utf-8")


def abstract_text(work: dict) -> str:
    """Rebuild the abstract from OpenAlex's "inverted index" (each word with
    its positions). Returns "" if the work has no abstract."""
    index = work.get("abstract_inverted_index") or {}
    positions = [(place, word) for word, places in index.items() for place in places]
    return " ".join(word for _, word in sorted(positions))
