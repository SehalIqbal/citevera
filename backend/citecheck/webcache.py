"""
One careful way to ask external services (OpenAlex, Crossref, Semantic Scholar,
arXiv, PDF downloads):
- every answer is saved on disk (backend/data/cache/<service>/), so the same
  question never makes a second request;
- every request is counted in the budget BEFORE it is sent;
- requests to the same service are kept apart (PAUSES, from each service's docs);
- HTTP 429 (rate limit) is retried by our helper; after 3 give-ups in a row
  the budget stops that service.
"""
import hashlib
import json
import os
import threading
import time
from pathlib import Path

import requests

from citecheck import budget
from core.config import real_value, settings
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp, call_with_retry

CACHE_ROOT = Path(__file__).resolve().parents[1] / "data" / "cache"
# A polite, generic name for our program. It has no personal details.
USER_AGENT = "citecheck-course-project/0.1 (student project)"
# Optional contact email for Crossref (backend/.env or the environment); never
# hardcoded or logged. K1: CROSSREF_MAILTO first, then the older name.
CONTACT_EMAIL = real_value(os.environ.get("CROSSREF_MAILTO") or settings.CROSSREF_MAILTO
                           or os.environ.get("CITECHECK_CONTACT_EMAIL")
                           or settings.CITECHECK_CONTACT_EMAIL, email=True)
# K1: optional OpenAlex API key (backend/.env or the environment); never logged.
OPENALEX_KEY = real_value(os.environ.get("OPENALEX_API_KEY") or settings.OPENALEX_API_KEY)
TIMEOUT_SECONDS = 30
MAX_PDF_BYTES = 20 * 1024 * 1024    # larger PDFs are skipped

# Seconds between two requests to the same service (see DECISIONS.md).
PAUSES = {"openalex": 1.0, "crossref": 1.1, "semanticscholar": 1.1, "arxiv": 3.1, "pdf": 1.0,
          "europepmc": 1.1}

logger = get_logger("web")
_locks = {name: threading.Lock() for name in PAUSES}
_last = {name: 0.0 for name in PAUSES}


class HttpStatusError(Exception):
    """A reply with an error status. "status_code" lets rate_limit.py see 429."""

    def __init__(self, response: requests.Response):
        super().__init__(f"HTTP {response.status_code}")
        self.status_code = response.status_code
        self.response = response


def short_error(error: Exception) -> str:
    """A3: a short, safe name of an error for a card note: "HTTP 403" for an
    error status (only the number, never the URL), else the error's type name
    ("ConnectionError"), as before."""
    if isinstance(error, HttpStatusError):
        return f"HTTP {error.status_code}"
    return type(error).__name__


class TooLarge(Exception):
    """A download bigger than the limit."""


def cache_file(service: str, key: str, suffix: str = ".json") -> Path:
    return CACHE_ROOT / service / (hashlib.sha1(key.encode("utf-8")).hexdigest() + suffix)


def _wait_turn(service: str) -> None:
    """Keep requests to one service apart, also across threads."""
    with _locks[service]:
        wait = _last[service] + PAUSES[service] - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[service] = time.monotonic()


def service_headers(service: str) -> dict:
    """K1: the headers for one service. The key and the email go ONLY in headers
    (never in the URL, so never in the cache key, a saved file or an error
    message). Nothing extra when the setting is empty: the request is as before."""
    if service == "openalex" and OPENALEX_KEY:
        return {"Authorization": f"Bearer {OPENALEX_KEY}"}
    if service == "crossref" and CONTACT_EMAIL:
        return {"User-Agent": f"{USER_AGENT} mailto:{CONTACT_EMAIL}"}
    return {}


def _send(service: str, url: str, params: dict | None, stream: bool = False,
          headers: dict | None = None):
    """One real request. "headers" can hold an API key; it is never logged or cached."""
    budget.spend("external", service)          # counted before it is sent
    _wait_turn(service)
    all_headers = {"User-Agent": USER_AGENT, **service_headers(service), **(headers or {})}
    response = requests.get(url, params=params, headers=all_headers,
                            timeout=TIMEOUT_SECONDS, stream=stream)
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise HttpStatusError(response)
    return response


def _retrying(service: str, action):
    try:
        result = call_with_retry(action)
    except RateLimitGiveUp:
        budget.note_give_up(service)
        raise
    budget.note_success(service)
    return result


def get_json(service: str, url: str, params: dict | None = None, extra: dict | None = None,
             headers: dict | None = None):
    """The JSON answer (or None for 404), from the cache if we asked before.
    "extra" parameters (like a contact email) and "headers" (like an API key)
    are sent but are NOT part of the cache key and are never written to disk."""
    key = url + "?" + json.dumps(params or {}, sort_keys=True)
    path = cache_file(service, key)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["answer"]
    full = {**(params or {}), **(extra or {})}

    def ask():
        response = _send(service, url, full, headers=headers)
        return None if response is None else response.json()
    answer = _retrying(service, ask)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": key, "answer": answer}), encoding="utf-8")
    return answer


def get_text(service: str, url: str, params: dict | None = None) -> str | None:
    """Like get_json, for text answers (arXiv sends XML)."""
    key = url + "?" + json.dumps(params or {}, sort_keys=True)
    path = cache_file(service, key)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["answer"]

    def ask():
        response = _send(service, url, params)
        return None if response is None else response.text
    answer = _retrying(service, ask)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"url": key, "answer": answer}), encoding="utf-8")
    return answer


def get_pdf(service: str, url: str) -> Path | None:
    """Download a PDF once and return its file. None if it is missing or not a
    PDF. Raises TooLarge for files over MAX_PDF_BYTES. Failures are remembered
    in a small marker file, so a bad URL is not asked again."""
    path = cache_file(service, url, ".pdf")
    marker = cache_file(service, url, ".skip.json")
    if path.exists():
        return path
    if marker.exists():
        reason = json.loads(marker.read_text(encoding="utf-8"))["reason"]
        if reason == "too large":
            raise TooLarge(url)
        return None

    def download():
        response = _send(service, url, None, stream=True)
        if response is None:
            return None, "not found"
        size = int(response.headers.get("content-length") or 0)
        if size > MAX_PDF_BYTES:
            return None, "too large"
        data = b""
        for chunk in response.iter_content(64 * 1024):
            data += chunk
            if len(data) > MAX_PDF_BYTES:
                return None, "too large"
        if not data.startswith(b"%PDF"):
            return None, "not a PDF"
        return data, ""
    data, reason = _retrying(service, download)
    path.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        marker.write_text(json.dumps({"url": url, "reason": reason}), encoding="utf-8")
        if reason == "too large":
            raise TooLarge(url)
        return None
    path.write_bytes(data)
    return path
