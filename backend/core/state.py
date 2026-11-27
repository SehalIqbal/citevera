"""
ResearchFlow Server — State Models
Pydantic models for the pipeline state, API responses, and session records.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
import operator
from typing import Annotated, Any, Dict, List, Optional, TypedDict

from pydantic import BaseModel, Field, model_validator


# Enums
class AgentStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


# Data Models
class Paper(BaseModel):
    """A single academic paper."""
    title: str = ""
    authors: List[str] = Field(default_factory=list)
    abstract: str = ""
    url: str = ""
    year: int | str = "N/A"
    source: str = ""
    id: str = ""
    summary: str = ""
    full_text: str = ""  # populated in deep-research mode


class ResearchPlan(BaseModel):
    """Output of the PlannerAgent."""
    original_query: str = ""
    sub_questions: List[str] = Field(default_factory=list)
    search_keywords: List[str] = Field(default_factory=list)
    domain: str = ""
    strategy_notes: str = ""


class CitationResult(BaseModel):
    """A single citation verification result."""
    citation: str = ""
    claim: str = ""
    grounded: bool = True
    source_paper: str = ""
    confidence: float = 1.0

    @model_validator(mode="before")
    @classmethod
    def _coerce_none_fields(cls, values: Any) -> Any:
        """Coerce None values from LLM JSON output to safe defaults."""
        if isinstance(values, dict):
            if values.get("source_paper") is None:
                values["source_paper"] = ""
            if values.get("claim") is None:
                values["claim"] = ""
            if values.get("citation") is None:
                values["citation"] = ""
            if values.get("confidence") is None:
                values["confidence"] = 0.5
        return values


class AgentProgress(BaseModel):
    """Real-time progress update from an agent."""
    agent: str
    status: AgentStatus = AgentStatus.PENDING
    message: str = ""
    data: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# Pipeline State
class PipelineState(BaseModel):
    """Full state passed through the LangGraph pipeline."""
    # Input
    query: str = ""
    deep_research: bool = False

    # Planner
    research_plan: Optional[ResearchPlan] = None

    # Searcher
    keywords: List[str] = Field(default_factory=list)
    papers: List[Paper] = Field(default_factory=list)

    # RAG
    rag_context: str = ""

    # Summarizer (summaries are stored inside each Paper.summary)

    # Critic
    critique: str = ""
    consensus: str = ""
    confidence_score: float = 0.0
    refinement_keywords: List[str] = Field(default_factory=list)

    # Writer
    final_answer: str = ""
    references: str = ""

    # Citation Validator
    citation_results: List[CitationResult] = Field(default_factory=list)

    # Pipeline metadata
    iteration: int = 0
    error: Optional[str] = None
    agent_statuses: Dict[str, AgentStatus] = Field(default_factory=dict)

    class Config:
        arbitrary_types_allowed = True


# API Response Models
class PipelineResult(BaseModel):
    """Serializable result returned by the API."""
    session_id: str
    query: str
    research_plan: Optional[ResearchPlan] = None
    keywords: List[str] = Field(default_factory=list)
    papers: List[Paper] = Field(default_factory=list)
    critique: str = ""
    consensus: str = ""
    confidence_score: float = 0.0
    final_answer: str = ""
    references: str = ""
    citation_results: List[CitationResult] = Field(default_factory=list)
    agent_statuses: Dict[str, str] = Field(default_factory=dict)
    iteration: int = 0
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class SessionRecord(BaseModel):
    """An entry in the in-memory session store."""
    session_id: str
    query: str
    status: str = "running"  # running | completed | failed
    result: Optional[PipelineResult] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class EvaluationRequest(BaseModel):
    """Request body for the evaluation endpoint."""
    query: str
    ground_truth: Optional[str] = None


class EvaluationResult(BaseModel):
    """Response for the evaluation endpoint."""
    query: str
    researchflow_answer: str = ""
    baseline_answer: str = ""
    papers_retrieved: int = 0
    researchflow_metrics: Dict[str, float] = Field(default_factory=dict)
    baseline_metrics: Dict[str, float] = Field(default_factory=dict)
    comparison: Dict[str, float] = Field(default_factory=dict)


# LangGraph State
class GraphState(TypedDict, total=False):
    """
    LangGraph node state schema.

    Each node receives the full state and returns a *partial* dict with only
    the fields it wants to update.  LangGraph merges updates automatically.
    ``total=False`` allows nodes to omit unchanged fields.
    """
    # Input
    query: str
    deep_research: bool

    # Planner
    research_plan: dict
    keywords: list

    # Searcher
    papers: list

    # RAG
    rag_context: str

    # Critic
    critique: str
    consensus: str
    confidence_score: float
    refinement_keywords: list

    # Writer
    final_answer: str
    references: str

    # Citation Validator
    citation_results: list

    # Pipeline metadata
    iteration: int
    error: str
    agent_statuses: Annotated[dict, operator.or_]

