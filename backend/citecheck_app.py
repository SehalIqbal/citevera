"""
A small FastAPI app for the citation-check API only. The old app (main.py)
is not changed. Run from backend/ with the venv active:
  uvicorn citecheck_app:app --port 8001
CORS: only the allowed origins may call it from a browser (see allowed_origins
below; setting CITECHECK_ALLOWED_ORIGINS, comma-separated).
"""
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from citecheck import api, fakes, sources
from citecheck.api import router
from citecheck.log import get_logger

app = FastAPI(title="Citation check API")

# Test mode: FAKE services, no network, no Groq (for the dashboard checks).
# Start with:  set CITECHECK_FAKE_SERVICES=1  (PowerShell: $env:CITECHECK_FAKE_SERVICES="1")
if os.environ.get("CITECHECK_FAKE_SERVICES") == "1":
    api.SERVICES = fakes.services()
    api.TEST_MODE = True

# K1: once at startup, say only whether the optional keys are set (never a value).
_startup_log = get_logger("app")
for line in sources.key_status():
    _startup_log.info(line)

# CORS: which web page addresses (origins) may call this API from a browser.
# ONE setting: CITECHECK_ALLOWED_ORIGINS, comma-separated. The default is the
# local Vite dev server on its usual port 5173 and on 5174, which Vite takes
# when 5173 is busy (both as localhost and as 127.0.0.1). No "*", and no
# credentials (cookies) are allowed.
DEFAULT_ORIGINS = ("http://localhost:5173,http://127.0.0.1:5173,"
                   "http://localhost:5174,http://127.0.0.1:5174")


def allowed_origins() -> list[str]:
    """The allowed origins from CITECHECK_ALLOWED_ORIGINS (or the default)."""
    value = os.environ.get("CITECHECK_ALLOWED_ORIGINS", "").strip() or DEFAULT_ORIGINS
    return [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]


app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(),
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/api/citecheck/health")
def health() -> dict:
    return {"status": "ok"}
