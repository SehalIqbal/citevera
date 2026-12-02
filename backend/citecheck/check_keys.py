"""
Check K1: the optional OpenAlex key, Crossref email and Semantic Scholar key.
Offline: no network (requests.get is replaced by a fake), FAKE values only,
the real budget is not touched, and new answers go to a temporary folder.
The real cache is only READ (check 4). Run from backend/:
  python -m citecheck.check_keys
"""
import io
import json
import logging
import shutil
import sys
import tempfile
from pathlib import Path

import requests

from citecheck import budget, openalex, sources, webcache

# FAKE values: they are never real keys. The checks look for them everywhere.
FAKE_OPENALEX_KEY = "TESTopenalexKEY0123456789"
FAKE_EMAIL = "test.mailto.k1@example.invalid"
FAKE_S2_KEY = "TESTs2KEYabcdef0123456789"
FAKE_VALUES = (FAKE_OPENALEX_KEY, FAKE_EMAIL, FAKE_S2_KEY)


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self.headers = {}
        self._payload = payload if payload is not None else {"results": [], "message": {"items": []},
                                                              "data": []}

    def json(self):
        return self._payload


class Sandbox:
    """Fake network, fake budget, a temporary cache; everything is put back after."""

    def __init__(self, openalex_key="", email="", s2_key="", reply=None):
        self.values = (openalex_key, email, s2_key)
        self.reply = reply or (lambda url: FakeResponse())
        self.sent = []          # (url, params, headers) of every "request"

    def fake_get(self, url, params=None, headers=None, **_):
        self.sent.append((url, dict(params or {}), dict(headers or {})))
        return self.reply(url)

    def __enter__(self):
        self.saved = (webcache.OPENALEX_KEY, webcache.CONTACT_EMAIL, sources.S2_KEY,
                      webcache.requests.get, webcache.CACHE_ROOT, openalex.CACHE_DIR,
                      budget.spend, budget.note_success, budget.note_give_up, dict(webcache.PAUSES))
        webcache.OPENALEX_KEY, webcache.CONTACT_EMAIL, sources.S2_KEY = self.values
        webcache.requests.get = self.fake_get
        self.temp = Path(tempfile.mkdtemp())
        webcache.CACHE_ROOT, openalex.CACHE_DIR = self.temp, self.temp / "openalex"
        budget.spend = budget.note_success = budget.note_give_up = lambda *a, **k: None
        for name in webcache.PAUSES:
            webcache.PAUSES[name] = 0.0      # no waiting between fake requests
        return self

    def __exit__(self, *_):
        (webcache.OPENALEX_KEY, webcache.CONTACT_EMAIL, sources.S2_KEY, webcache.requests.get,
         webcache.CACHE_ROOT, openalex.CACHE_DIR, budget.spend, budget.note_success,
         budget.note_give_up, pauses) = self.saved
        webcache.PAUSES.update(pauses)
        shutil.rmtree(self.temp, ignore_errors=True)

    def saved_text(self) -> str:
        return "".join(p.read_text(encoding="utf-8") for p in self.temp.rglob("*") if p.is_file())


def ask_all_three() -> None:
    openalex.get_json(f"{openalex.API}/works/W1?select=id")
    sources.crossref_title("A TEST title about citation checking")
    sources.s2_title("A TEST title about citation checking")


def check_headers_when_set() -> None:
    with Sandbox(FAKE_OPENALEX_KEY, FAKE_EMAIL, FAKE_S2_KEY) as box:
        ask_all_three()
        (oa_url, oa_params, oa_h), (cr_url, cr_params, cr_h), (s2_url, s2_params, s2_h) = box.sent
        assert oa_h["Authorization"] == f"Bearer {FAKE_OPENALEX_KEY}"
        assert cr_h["User-Agent"] == f"{webcache.USER_AGENT} mailto:{FAKE_EMAIL}"
        assert "Authorization" not in cr_h and "x-api-key" not in cr_h
        assert s2_h["x-api-key"] == FAKE_S2_KEY and "Authorization" not in s2_h
        # Never in the URL or the query string.
        for url, params, _ in box.sent:
            text = url + json.dumps(params)
            assert not any(v in text for v in FAKE_VALUES), text


def check_nothing_when_not_set() -> None:
    with Sandbox() as box:
        ask_all_three()
        for _, params, headers in box.sent:
            assert headers == {"User-Agent": webcache.USER_AGENT}, headers   # exactly as before K1
            assert "mailto" not in params


def check_cache_key_unchanged() -> None:
    """The same file name with and without the settings, and it holds no value."""
    url = f"{openalex.API}/works/W1?select=id"
    names = []
    for values in (("", "", ""), (FAKE_OPENALEX_KEY, FAKE_EMAIL, FAKE_S2_KEY)):
        with Sandbox(*values) as box:
            ask_all_three()
            names.append(sorted(p.relative_to(box.temp).as_posix() for p in box.temp.rglob("*.json")))
            assert f"openalex/{openalex._cache_file(url).name}" in names[-1]
    assert names[0] == names[1] and len(names[0]) == 3, names


def existing_cache_requests():
    """(service, how to ask again) for every saved answer in the REAL cache."""
    root = webcache.CACHE_ROOT
    for path in sorted((root / "openalex").glob("*.json")):
        url = json.loads(path.read_text(encoding="utf-8"))["url"]
        if url.startswith("http"):                 # not "(saved from a search)"
            yield "openalex", path, (lambda u=url: openalex.get_json(u))
    for service in ("crossref", "semanticscholar"):
        for path in sorted((root / service).glob("*.json")):
            key = json.loads(path.read_text(encoding="utf-8"))["url"]
            base, _, params = key.partition("?{")
            params = json.loads("{" + params) if params else {}
            yield service, path, (lambda s=service, b=base, p=params:
                                  webcache.get_json(s, b, p or None, extra=sources.crossref_extra(),
                                                    headers=sources.s2_headers()))


def check_existing_cache_still_found() -> None:
    """With FAKE settings on, every saved answer is found again: no request at all."""
    def no_network(*_, **__):
        raise AssertionError("a request was sent for an answer that is in the cache")
    real_root, real_dir = webcache.CACHE_ROOT, openalex.CACHE_DIR
    saved = (webcache.OPENALEX_KEY, webcache.CONTACT_EMAIL, sources.S2_KEY, webcache.requests.get)
    webcache.OPENALEX_KEY, webcache.CONTACT_EMAIL, sources.S2_KEY = FAKE_VALUES
    webcache.requests.get = no_network
    counts = {}
    try:
        for service, path, ask in existing_cache_requests():
            answer = ask()
            assert answer == json.loads(path.read_text(encoding="utf-8"))["answer"], path.name
            counts[service] = counts.get(service, 0) + 1
    finally:
        webcache.OPENALEX_KEY, webcache.CONTACT_EMAIL, sources.S2_KEY, webcache.requests.get = saved
        webcache.CACHE_ROOT, openalex.CACHE_DIR = real_root, real_dir
    print(f"     found again with no request: {counts}")


def check_values_never_leak() -> None:
    """Scan the log output (DEBUG), error messages and saved files for the fake values."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    loggers = [logging.getLogger("citecheck"), logging.getLogger()]
    old_levels = [log.level for log in loggers]
    for log in loggers:
        log.addHandler(handler)
        log.setLevel(logging.DEBUG)
    errors = []

    def server_error(url):
        return FakeResponse(500)

    def network_error(url):
        raise requests.ConnectionError(f"TEST connection failed for {url}")
    try:
        with Sandbox(FAKE_OPENALEX_KEY, FAKE_EMAIL, FAKE_S2_KEY) as box:
            ask_all_three()                            # answers saved to the temporary cache
            saved = box.saved_text()
            for reply in (server_error, network_error):
                box.reply = reply
                for ask in (lambda: openalex.get_json(f"{openalex.API}/works/W2?select=id"),
                            lambda: sources.crossref_title("Another TEST title"),
                            lambda: sources.s2_title("Another TEST title")):
                    try:
                        ask()
                    except Exception as error:         # the same errors the app would see
                        errors.append(f"{type(error).__name__}: {error!r} {error}")
            status = "\n".join(sources.key_status())
    finally:
        for log, level in zip(loggers, old_levels):
            log.removeHandler(handler)
            log.setLevel(level)
    assert len(errors) == 6, errors
    assert status == "OpenAlex key: set\nCrossref email: set\nSemantic Scholar key: set", status
    for name, text in (("log", stream.getvalue()), ("errors", "\n".join(errors)),
                       ("saved cache files", saved), ("status", status)):
        assert text is not None
        assert not any(v in text for v in FAKE_VALUES), f"a fake value appears in the {name}"


def check_status_not_set() -> None:
    with Sandbox():
        assert sources.key_status() == ["OpenAlex key: not set", "Crossref email: not set",
                                        "Semantic Scholar key: not set"]


CHECKS = [
    ("headers are added when the settings are set", check_headers_when_set),
    ("no extra header when they are not set (as before)", check_nothing_when_not_set),
    ("the cache file name is the same with and without them", check_cache_key_unchanged),
    ("every answer in the real cache is still found (no request)", check_existing_cache_still_found),
    ("values never appear in logs, errors, saved files or the status", check_values_never_leak),
    ("status says 'not set' when nothing is set", check_status_not_set),
]


def run_checks() -> int:
    """Run every check; returns the number that failed (used by run_all_checks.py)."""
    failed = 0
    for name, check in CHECKS:
        try:
            check()
            print(f"PASS {name}")
        except Exception as error:
            failed += 1
            # Only the type and a short message (the fake values never reach here).
            print(f"FAIL {name}: {type(error).__name__} {str(error)[:200]}")
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


if __name__ == "__main__":
    sys.exit(1 if run_checks() else 0)
