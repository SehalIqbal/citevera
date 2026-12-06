"""
The citation-check API (build step 11), a separate FastAPI router.

  POST /api/citecheck/jobs               start a check; returns a job id
       body (JSON): {"text": "..."}  or  {"filename": "draft.docx", "file_base64": "..."}
                    optional "start_from": N (Part D: skip citations 1 to N-1)
  POST /api/citecheck/jobs/upload        the same, as a normal file upload (field "file")
  POST /api/citecheck/extract            only read a .txt/.docx file and return its text
  GET  /api/citecheck/jobs/{job_id}      status and progress (poll this); Part E:
                                         also "agents" (the live agent panel)
  GET  /api/citecheck/jobs/{job_id}/report   the final report (when done)

Files can come as base64 text inside JSON or as a normal multipart upload
(needs python-multipart). Only .txt and .docx files are accepted.
Errors are short messages; no stack traces and no keys are ever returned.
"""
import base64
import binascii
import io
import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile
from pydantic import BaseModel

from citecheck import agent_board, budget, finder, graph, reporter
from citecheck.log import get_logger

logger = get_logger("api")
router = APIRouter(prefix="/api/citecheck", tags=["citecheck"])

MAX_TEXT_CHARS = 200_000          # about 30,000 words
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_JOBS = 50                     # older finished jobs are forgotten
SERVICES = None                   # None = the real services; tests put fakes here
TEST_MODE = False                 # True when the app runs with FAKE services
# Finished runs are saved here, one file per job (backend/data/ is ignored by Git).
# The checks point this to a temporary folder.
RUNS_DIR = Path(__file__).resolve().parents[1] / "data" / "runs"

_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()
_run_lock = threading.Lock()      # one check at a time (rate limits)


class JobRequest(BaseModel):
    text: str | None = None
    filename: str | None = None
    file_base64: str | None = None
    # Part D: start at this citation (1 = the first). Any type here, so that a bad
    # value gets OUR short message from checked_start (not a long validation error).
    start_from: Any = None


def text_from_file(filename: str, data: bytes) -> str:
    """The text of an uploaded .txt or .docx file, or an HTTP error."""
    name = (filename or "").lower()
    if not name.endswith((".txt", ".docx")):
        raise HTTPException(400, "only .txt and .docx files are accepted")
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, f"the file is larger than {MAX_FILE_BYTES // 2**20} MB")
    if name.endswith(".txt"):
        return data.decode("utf-8", errors="replace")
    try:
        import docx   # python-docx
        document = docx.Document(io.BytesIO(data))
        return "\n".join(paragraph.text for paragraph in document.paragraphs)
    except Exception:
        raise HTTPException(400, "the .docx file could not be read")


def checked_text(text: str) -> str:
    """Refuse an empty or too long draft."""
    if not text.strip():
        raise HTTPException(400, "the draft is empty")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(413, f"the draft is longer than {MAX_TEXT_CHARS} characters")
    return text


def draft_text(request: JobRequest) -> str:
    """The draft as plain text (JSON request), or an HTTP error with a clear message."""
    if request.file_base64 is not None:
        try:
            data = base64.b64decode(request.file_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(400, "file_base64 is not valid base64")
        return checked_text(text_from_file(request.filename or "", data))
    return checked_text(request.text or "")


def checked_start(value: Any, text: str) -> int:
    """Part D: the start citation from the request, or an HTTP error with a short
    message (the draft is never put in the message). Missing = 1."""
    if value is None:
        return 1
    if isinstance(value, bool) or not str(value).strip().isdigit():
        raise HTTPException(400, "start_from must be a whole number, 1 or more")
    number = int(str(value).strip())
    if number < 1:
        raise HTTPException(400, "start_from must be a whole number, 1 or more")
    found = len(finder.find_citations(text))     # rules only: no request, no model call
    if number > found:
        raise HTTPException(400, f"start_from is more than the number of citations "
                                 f"found ({found})")
    return number


def run_counting_tokens(text: str, services: dict, start_from: int = 1) -> tuple[list, int]:
    """Run the pipeline and add up the model tokens that the model itself reports
    (LangChain's usage callback). 0 when nothing was reported (for example fakes)."""
    from langchain_core.callbacks import get_usage_metadata_callback
    with get_usage_metadata_callback() as usage:
        records = graph.run_pipeline(text, services, start_from=start_from)
    tokens = sum(counts.get("total_tokens", 0) for counts in usage.usage_metadata.values())
    return records, tokens


def save_run(job_id: str, text: str, report: dict, start_from: int = 1) -> None:
    """Save one finished run as RUNS_DIR/<job_id>.json: the draft text and the
    report (the same report the API returns). A failure to save is only logged
    (without the draft text): the job stays "done"."""
    try:
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        data = {"job_id": job_id, "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "start_from": start_from, "draft_text": text, "report": report}
        (RUNS_DIR / f"{job_id}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except (OSError, TypeError, ValueError) as error:
        logger.warning("run %s was not saved: %s", job_id, type(error).__name__)


def run_job(job_id: str, text: str, start_from: int = 1) -> None:
    """Run the pipeline for one job. Never raises: a failure is stored in the job."""
    job = _jobs[job_id]
    board = job["board"]   # Part E: the live agent panel of this job
    with _run_lock:
        job["status"] = "running"
        before = budget.summary()
        started = time.monotonic()
        try:
            # A quick rules-only count, so the progress view knows the total.
            job["progress"]["total"] = len(finder.find_citations(text))
            services = dict(SERVICES or graph.DEFAULT_SERVICES)

            def progress(index, record):
                job["progress"]["done"] += 1
                job["events"].append({"citation": index + 1,
                                      "verdict": record.verdict, "status": record.status})
            services["progress"] = progress
            services["step"] = board.step          # Part E: each agent's start and end
            board.set_services(services)
            records, tokens = run_counting_tokens(text, services, start_from)
            after = budget.summary()
            used = {"groq": after["groq"] - before["groq"],
                    "external": after["external"] - before["external"]}
            board.step("reporter", "start")          # "working" only while make_report runs
            job["report"] = reporter.make_report(records, used)
            board.step("reporter", "end", extra=job["report"])
            job["report"]["test_mode"] = TEST_MODE   # fake results must be shown as fake
            # Part B: the request budget after this run (numbers only: used and cap).
            limits = after.get("limits", budget.LIMITS)
            job["report"]["budget"] = {kind: {"used": after[kind], "cap": limits[kind]}
                                       for kind in ("groq", "external")}
            # F2 point 4: time and model tokens of this run (tokens only when the
            # model reported them; None = not available). No prices are known.
            job["report"]["seconds"] = round(time.monotonic() - started, 1)
            job["report"]["model_tokens"] = tokens or None
            job["report"]["cost"] = "price not set"
            job["status"] = "done"
            save_run(job_id, text, job["report"], start_from)   # never raises
        except Exception as error:
            logger.warning("job %s failed: %s", job_id, type(error).__name__)
            board.fail()   # Part E: an agent that was working shows "error"
            job["status"] = "failed"
            job["error"] = f"the check failed ({type(error).__name__})"


@router.post("/jobs")
def start_job(request: JobRequest, background: BackgroundTasks) -> dict:
    """Start a check from JSON: pasted text, or a base64 file."""
    text = draft_text(request)
    return new_job(text, background, checked_start(request.start_from, text))


@router.post("/jobs/upload")
def start_upload(background: BackgroundTasks, file: UploadFile = File(...)) -> dict:
    """Start a check from a normal file upload (multipart form, field "file")."""
    data = file.file.read(MAX_FILE_BYTES + 1)   # one byte more shows "too large"
    return new_job(checked_text(text_from_file(file.filename or "", data)), background)


def formatted_text(filename: str, data: bytes) -> str:
    """F3: the text of a file for the text box, with its layout kept:
    - .docx: a blank line between paragraphs in the body, and one reference per
      line after the "References" / "Bibliography" heading (the Finder's own
      heading pattern), so the Finder splits the references the same way;
    - .txt: as written, with Windows line ends made plain and no byte-order mark.
    The same file rules and limits as text_from_file (which the upload routes use)."""
    text = text_from_file(filename, data)          # checks the type and size
    if not (filename or "").lower().endswith(".docx"):
        return text.replace("\r\n", "\n").lstrip("﻿")
    import docx   # python-docx (text_from_file has already read this file once)
    paragraphs = [p.text.strip() for p in docx.Document(io.BytesIO(data)).paragraphs]
    body, references, in_references = [], [], False
    for paragraph in paragraphs:
        if not paragraph:
            continue
        if not in_references and finder.HEADING_LINE.fullmatch(paragraph):
            in_references = True
            body.append(paragraph)          # the heading ends the body
            continue
        (references if in_references else body).append(paragraph)
    text = "\n\n".join(body)
    if references:
        text += "\n" + "\n".join(references)
    return text + "\n"


@router.post("/extract")
def extract_text(file: UploadFile = File(...)) -> dict:
    """F2 point 10: only READ a .txt or .docx file and return its text, so the page
    can put it in the text box (the user can see and edit it before checking).
    No check is started here. Same file rules and limits as an upload. F3: the
    paragraph breaks are kept (formatted_text)."""
    data = file.file.read(MAX_FILE_BYTES + 1)   # one byte more shows "too large"
    text = formatted_text(file.filename or "", data)
    if not text.strip():
        raise HTTPException(400, "the file has no text")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(413, f"the draft is longer than {MAX_TEXT_CHARS} characters")
    return {"filename": file.filename, "text": text}


def new_job(text: str, background: BackgroundTasks, start_from: int = 1) -> dict:
    job_id = uuid.uuid4().hex
    with _jobs_lock:
        if len(_jobs) >= MAX_JOBS:   # forget the oldest finished job
            finished = [key for key, job in _jobs.items() if job["status"] in ("done", "failed")]
            if not finished:
                raise HTTPException(503, "too many checks are running, please try later")
            del _jobs[finished[0]]
        _jobs[job_id] = {"status": "queued", "progress": {"done": 0, "total": None},
                         "events": [], "report": None, "error": "",
                         "board": agent_board.AgentBoard()}   # Part E: never sent as is
    background.add_task(run_job, job_id, text, start_from)
    return {"job_id": job_id, "status": "queued"}


def get_job(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "unknown job id")
    return job


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = get_job(job_id)
    # Part E: "agents" is new; the older keys are the same as before.
    return {"job_id": job_id, "status": job["status"], "progress": job["progress"],
            "events": job["events"], "error": job["error"],
            "agents": job["board"].snapshot()}


@router.get("/jobs/{job_id}/report")
def job_report(job_id: str) -> dict:
    job = get_job(job_id)
    if job["status"] == "failed":
        raise HTTPException(500, job["error"])
    if job["status"] != "done":
        raise HTTPException(409, "the check is not finished yet")
    return job["report"]
