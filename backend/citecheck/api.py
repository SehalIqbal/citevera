"""
The citation-check API (build step 11), a separate FastAPI router.

  POST /api/citecheck/jobs               start a check; returns a job id
       body (JSON): {"text": "..."}  or  {"filename": "draft.docx", "file_base64": "..."}
  GET  /api/citecheck/jobs/{job_id}      status and progress (poll this)
  GET  /api/citecheck/jobs/{job_id}/report   the final report (when done)

Files come as base64 text inside JSON, so no extra upload package is needed
(see DECISIONS.md). Only .txt and .docx files are accepted.
Errors are short messages; no stack traces and no keys are ever returned.
"""
import base64
import binascii
import io
import threading
import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from citecheck import budget, finder, graph, reporter
from citecheck.log import get_logger

logger = get_logger("api")
router = APIRouter(prefix="/api/citecheck", tags=["citecheck"])

MAX_TEXT_CHARS = 200_000          # about 30,000 words
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_JOBS = 50                     # older finished jobs are forgotten
SERVICES = None                   # None = the real services; tests put fakes here

_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()
_run_lock = threading.Lock()      # one check at a time (rate limits)


class JobRequest(BaseModel):
    text: str | None = None
    filename: str | None = None
    file_base64: str | None = None


def draft_text(request: JobRequest) -> str:
    """The draft as plain text, or an HTTP error with a clear message."""
    if request.file_base64 is not None:
        name = (request.filename or "").lower()
        if not name.endswith((".txt", ".docx")):
            raise HTTPException(400, "only .txt and .docx files are accepted")
        try:
            data = base64.b64decode(request.file_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(400, "file_base64 is not valid base64")
        if len(data) > MAX_FILE_BYTES:
            raise HTTPException(413, f"the file is larger than {MAX_FILE_BYTES // 2**20} MB")
        if name.endswith(".txt"):
            text = data.decode("utf-8", errors="replace")
        else:
            try:
                import docx   # python-docx
                document = docx.Document(io.BytesIO(data))
                text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            except Exception:
                raise HTTPException(400, "the .docx file could not be read")
    else:
        text = request.text or ""
    if not text.strip():
        raise HTTPException(400, "the draft is empty")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(413, f"the draft is longer than {MAX_TEXT_CHARS} characters")
    return text


def run_job(job_id: str, text: str) -> None:
    """Run the pipeline for one job. Never raises: a failure is stored in the job."""
    job = _jobs[job_id]
    with _run_lock:
        job["status"] = "running"
        before = budget.summary()
        try:
            # A quick rules-only count, so the progress view knows the total.
            job["progress"]["total"] = len(finder.find_citations(text))
            services = dict(SERVICES or graph.DEFAULT_SERVICES)

            def progress(index, record):
                job["progress"]["done"] += 1
                job["events"].append({"citation": index + 1,
                                      "verdict": record.verdict, "status": record.status})
            services["progress"] = progress
            records = graph.run_pipeline(text, services)
            after = budget.summary()
            used = {"groq": after["groq"] - before["groq"],
                    "external": after["external"] - before["external"]}
            job["report"] = reporter.make_report(records, used)
            job["status"] = "done"
        except Exception as error:
            logger.warning("job %s failed: %s", job_id, type(error).__name__)
            job["status"] = "failed"
            job["error"] = f"the check failed ({type(error).__name__})"


@router.post("/jobs")
def start_job(request: JobRequest, background: BackgroundTasks) -> dict:
    text = draft_text(request)
    job_id = uuid.uuid4().hex
    with _jobs_lock:
        if len(_jobs) >= MAX_JOBS:   # forget the oldest finished job
            finished = [key for key, job in _jobs.items() if job["status"] in ("done", "failed")]
            if not finished:
                raise HTTPException(503, "too many checks are running, please try later")
            del _jobs[finished[0]]
        _jobs[job_id] = {"status": "queued", "progress": {"done": 0, "total": None},
                         "events": [], "report": None, "error": ""}
    background.add_task(run_job, job_id, text)
    return {"job_id": job_id, "status": "queued"}


def get_job(job_id: str) -> dict:
    job = _jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "unknown job id")
    return job


@router.get("/jobs/{job_id}")
def job_status(job_id: str) -> dict:
    job = get_job(job_id)
    return {"job_id": job_id, "status": job["status"], "progress": job["progress"],
            "events": job["events"], "error": job["error"]}


@router.get("/jobs/{job_id}/report")
def job_report(job_id: str) -> dict:
    job = get_job(job_id)
    if job["status"] == "failed":
        raise HTTPException(500, job["error"])
    if job["status"] != "done":
        raise HTTPException(409, "the check is not finished yet")
    return job["report"]
