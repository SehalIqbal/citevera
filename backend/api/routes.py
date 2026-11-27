"""
ResearchFlow Server — REST API Routes
"""
from __future__ import annotations
import asyncio
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel
from core.session_store import session_store
from core.state import EvaluationRequest
from pipeline.orchestrator import PipelineOrchestrator

router = APIRouter(prefix="/api", tags=["research"])


class ResearchRequest(BaseModel):
    query: str
    deep_research: bool = False


class ResearchResponse(BaseModel):
    session_id: str
    status: str
    message: str


# Health
@router.get("/health")
async def health_check():
    return {"status": "ok", "service": "researchflow"}


# Submit Research Query
@router.post("/research", response_model=ResearchResponse)
async def start_research(req: ResearchRequest, background_tasks: BackgroundTasks):
    """Submit a research query — runs pipeline in background."""
    orchestrator = PipelineOrchestrator()

    async def _run():
        await orchestrator.run(req.query, deep_research=req.deep_research)

    background_tasks.add_task(asyncio.ensure_future, _run())

    # The session_id will be created by the orchestrator — we need to wait briefly
    await asyncio.sleep(0.1)
    sessions = session_store.list_recent(1)
    sid = sessions[0].session_id if sessions else "pending"

    return ResearchResponse(session_id=sid, status="running", message="Pipeline started")


# Get Result
@router.get("/research/{session_id}")
async def get_research_result(session_id: str):
    record = session_store.get(session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "session_id": record.session_id,
        "query": record.query,
        "status": record.status,
        "result": record.result.model_dump() if record.result else None,
        "created_at": record.created_at.isoformat(),
    }


# Get Status
@router.get("/research/{session_id}/status")
async def get_research_status(session_id: str):
    record = session_store.get(session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"session_id": record.session_id, "status": record.status}


# List Sessions
@router.get("/sessions")
async def list_sessions(limit: int = 10):
    records = session_store.list_recent(limit)
    return [
        {
            "session_id": r.session_id,
            "query": r.query,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
            "has_result": r.result is not None,
        }
        for r in records
    ]


# Evaluation
@router.post("/evaluate")
async def evaluate_query(req: EvaluationRequest):
    """Run ResearchFlow vs single-LLM evaluation on a single query."""
    from pipeline.evaluator import EvaluationRunner
    runner = EvaluationRunner()
    result = await runner.evaluate_single_query(req.query, req.ground_truth)
    return result
