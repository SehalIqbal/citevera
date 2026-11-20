"""
ResearchFlow Server — Pipeline Orchestrator
LangGraph StateGraph-based pipeline with parallel fan-out/fan-in,
conditional feedback loop, and WebSocket progress streaming.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any, Callable, Coroutine, Dict, Optional

from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph, START, END

from core.config import settings
from core.state import AgentStatus, GraphState, PipelineResult, SessionRecord
from core.session_store import session_store
from agents.planner import PlannerAgent
from agents.searcher import SearcherAgent
from agents.summarizer import SummarizerAgent
from agents.critic import CriticAgent
from agents.writer import WriterAgent
from agents.citation_validator import CitationValidatorAgent
from agents.rag import RAGPipeline

logger = logging.getLogger(__name__)

ProgressCallback = Optional[Callable[[str, str, dict], Coroutine[Any, Any, None]]]

AGENT_ORDER = ["planner", "searcher", "rag", "summarizer", "critic", "writer", "citation_validator"]


def _get_progress(config: RunnableConfig) -> ProgressCallback:
    """Extract the progress callback from LangGraph config."""
    return (config.get("configurable") or {}).get("on_progress")


async def _notify(callback: ProgressCallback, agent: str, event_type: str,
                  message: str, data: dict | None = None):
    """Send a structured progress event if callback is set."""
    if callback:
        await callback(agent, message, {"type": event_type, **(data or {})})


class PipelineOrchestrator:
    """
    Orchestrates the 7-agent pipeline using LangGraph with:
    - Parallel RAG + Summarizer (fan-out / fan-in)
    - Conditional Critic → Searcher feedback loop
    - Progress callbacks for WebSocket streaming
    """

    def __init__(self):
        self.planner = PlannerAgent()
        self.searcher = SearcherAgent()
        self.summarizer = SummarizerAgent()
        self.critic = CriticAgent()
        self.writer = WriterAgent()
        self.citation_validator = CitationValidatorAgent()
        self.rag = RAGPipeline()
        self.graph = self._build_graph()

    # Graph Construction
    def _build_graph(self) -> Any:
        """Build and compile the LangGraph StateGraph."""
        builder = StateGraph(GraphState)

        # Register nodes
        builder.add_node("planner", self._planner_node)
        builder.add_node("searcher", self._searcher_node)
        builder.add_node("rag", self._rag_node)
        builder.add_node("summarizer", self._summarizer_node)
        builder.add_node("critic", self._critic_node)
        builder.add_node("refine", self._refine_node)
        builder.add_node("writer", self._writer_node)
        builder.add_node("citation_validator", self._citation_validator_node)

        # Edges — sequential backbone
        builder.add_edge(START, "planner")
        builder.add_edge("planner", "searcher")

        # Fan-out: searcher → [rag, summarizer] in parallel
        builder.add_edge("searcher", "rag")
        builder.add_edge("searcher", "summarizer")

        # Fan-in: both converge into critic
        builder.add_edge("rag", "critic")
        builder.add_edge("summarizer", "critic")

        # Conditional: critic decides whether to refine or proceed
        builder.add_conditional_edges(
            "critic",
            self._should_continue,
            {"refine": "refine", "writer": "writer"},
        )

        # Refine loops back to searcher
        builder.add_edge("refine", "searcher")

        # Sequential tail
        builder.add_edge("writer", "citation_validator")
        builder.add_edge("citation_validator", END)

        return builder.compile()

    # Node Implementations

    async def _planner_node(self, state: GraphState, config: RunnableConfig) -> dict:
        cb = _get_progress(config)
        await _notify(cb, "planner", "agent_start", "Starting research planner...")
        result = await self.planner.run(dict(state), cb)
        await _notify(cb, "planner", "agent_complete", "Plan ready")
        return {
            "research_plan": result.get("research_plan"),
            "keywords": result.get("keywords", []),
            "agent_statuses": {**state.get("agent_statuses", {}), "planner": AgentStatus.COMPLETED.value},
        }

    async def _searcher_node(self, state: GraphState, config: RunnableConfig) -> dict:
        cb = _get_progress(config)
        iteration = state.get("iteration", 0)
        await _notify(cb, "searcher", "agent_start", f"Searching (iteration {iteration + 1})...")
        result = await self.searcher.run(dict(state), cb)
        papers = result.get("papers", [])
        await _notify(cb, "searcher", "agent_complete", f"Found {len(papers)} papers")
        return {
            "papers": papers,
            "agent_statuses": {**state.get("agent_statuses", {}), "searcher": AgentStatus.COMPLETED.value},
        }

    async def _rag_node(self, state: GraphState, config: RunnableConfig) -> dict:
        """Run RAG pipeline in a thread executor (CPU-heavy embedding work)."""
        cb = _get_progress(config)
        await _notify(cb, "rag", "agent_start", "Building RAG index...")
        papers = state.get("papers", [])
        query = state.get("query", "")
        if not papers:
            await _notify(cb, "rag", "agent_complete", "No papers for RAG")
            return {"rag_context": ""}

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self.rag.build_index, papers)
        rag_context = await loop.run_in_executor(None, self.rag.get_context_string, query)
        await _notify(cb, "rag", "agent_complete", "RAG index ready")
        return {
            "rag_context": rag_context,
            "agent_statuses": {**state.get("agent_statuses", {}), "rag": AgentStatus.COMPLETED.value},
        }

    async def _summarizer_node(self, state: GraphState, config: RunnableConfig) -> dict:
        cb = _get_progress(config)
        await _notify(cb, "summarizer", "agent_start", "Summarizing papers...")
        result = await self.summarizer.run(dict(state), cb)
        await _notify(cb, "summarizer", "agent_complete", "Summaries complete")
        return {
            "papers": result.get("papers", []),
            "agent_statuses": {**state.get("agent_statuses", {}), "summarizer": AgentStatus.COMPLETED.value},
        }

    async def _critic_node(self, state: GraphState, config: RunnableConfig) -> dict:
        cb = _get_progress(config)
        await _notify(cb, "critic", "agent_start", "Critical analysis...")
        result = await self.critic.run(dict(state), cb)
        score = result.get("confidence_score", 0)
        await _notify(cb, "critic", "agent_complete", f"Confidence: {score:.2f}")
        return {
            "critique": result.get("critique", ""),
            "consensus": result.get("consensus", ""),
            "confidence_score": score,
            "refinement_keywords": result.get("refinement_keywords", []),
            "agent_statuses": {**state.get("agent_statuses", {}), "critic": AgentStatus.COMPLETED.value},
        }

    async def _refine_node(self, state: GraphState, config: RunnableConfig) -> dict:
        """Merge refinement keywords and increment iteration counter."""
        cb = _get_progress(config)
        refinement_kw = state.get("refinement_keywords", [])
        current_kw = state.get("keywords", [])
        merged = list(set(current_kw + refinement_kw))
        iteration = state.get("iteration", 0) + 1
        await _notify(
            cb, "critic", "refinement",
            f"Confidence {state.get('confidence_score', 0):.2f} < {settings.CONFIDENCE_THRESHOLD} "
            f"— re-searching with: {refinement_kw}",
        )
        return {"keywords": merged, "iteration": iteration}

    async def _writer_node(self, state: GraphState, config: RunnableConfig) -> dict:
        cb = _get_progress(config)
        await _notify(cb, "writer", "agent_start", "Writing synthesis...")
        result = await self.writer.run(dict(state), cb)
        await _notify(cb, "writer", "agent_complete", "Report generated")
        return {
            "final_answer": result.get("final_answer", ""),
            "references": result.get("references", ""),
            "agent_statuses": {**state.get("agent_statuses", {}), "writer": AgentStatus.COMPLETED.value},
        }

    async def _citation_validator_node(self, state: GraphState, config: RunnableConfig) -> dict:
        cb = _get_progress(config)
        await _notify(cb, "citation_validator", "agent_start", "Validating citations...")
        result = await self.citation_validator.run(dict(state), cb)
        await _notify(cb, "citation_validator", "agent_complete", "Validation complete")
        return {
            "citation_results": result.get("citation_results", []),
            "agent_statuses": {**state.get("agent_statuses", {}), "citation_validator": AgentStatus.COMPLETED.value},
        }

    # Routing
    def _should_continue(self, state: GraphState) -> str:
        """Decide whether to refine (loop) or proceed to writer."""
        confidence = state.get("confidence_score", 1.0)
        refinement_kw = state.get("refinement_keywords", [])
        iteration = state.get("iteration", 0)
        max_iterations = settings.MAX_REFINEMENT_LOOPS

        if confidence >= settings.CONFIDENCE_THRESHOLD:
            return "writer"
        if iteration >= max_iterations:
            return "writer"
        if refinement_kw:
            return "refine"
        return "writer"

    # Public Entry Point
    async def run(
        self,
        query: str,
        deep_research: bool = False,
        on_progress: ProgressCallback = None,
    ) -> PipelineResult:
        """Execute the full LangGraph pipeline and return a PipelineResult."""
        session_id = str(uuid.uuid4())
        created_at = datetime.utcnow()

        # Register session
        record = SessionRecord(
            session_id=session_id, query=query, status="running", created_at=created_at
        )
        session_store.put(record)

        # Initial state
        initial_state: GraphState = {
            "query": query,
            "deep_research": deep_research,
            "keywords": [],
            "papers": [],
            "rag_context": "",
            "critique": "",
            "consensus": "",
            "confidence_score": 0.0,
            "refinement_keywords": [],
            "final_answer": "",
            "references": "",
            "citation_results": [],
            "research_plan": {},
            "iteration": 0,
            "error": "",
            "agent_statuses": {a: AgentStatus.PENDING.value for a in AGENT_ORDER},
        }

        config: RunnableConfig = {"configurable": {"on_progress": on_progress}}
        error = None

        try:
            final_state = await self.graph.ainvoke(initial_state, config=config)
        except asyncio.CancelledError:
            error = "Pipeline cancelled (client disconnected)"
            final_state = initial_state
            try:
                await _notify(on_progress, "pipeline", "error", error)
            except Exception:
                pass
        except Exception as e:
            error = str(e)
            final_state = initial_state
            await _notify(on_progress, "pipeline", "error", error)

        if error:
            final_state["error"] = error

        # Build result
        result = self._build_result(session_id, final_state, created_at)

        # Update session
        record.status = "failed" if final_state.get("error") else "completed"
        record.result = result
        session_store.put(record)

        await _notify(on_progress, "pipeline", "pipeline_complete", "Pipeline finished",
                       {"session_id": session_id})

        return result

    def _build_result(self, session_id: str, state: dict, created_at) -> PipelineResult:
        """Convert raw state dict into a PipelineResult."""
        papers = []
        for p in state.get("papers", []):
            if isinstance(p, dict):
                papers.append(p)
            else:
                papers.append(p.model_dump() if hasattr(p, "model_dump") else dict(p))

        return PipelineResult(
            session_id=session_id,
            query=state.get("query", ""),
            research_plan=state.get("research_plan"),
            keywords=state.get("keywords", []),
            papers=papers,
            critique=state.get("critique", ""),
            consensus=state.get("consensus", ""),
            confidence_score=state.get("confidence_score", 0.0),
            final_answer=state.get("final_answer", ""),
            references=state.get("references", ""),
            citation_results=state.get("citation_results", []),
            agent_statuses={k: v if isinstance(v, str) else (v.value if hasattr(v, "value") else str(v))
                            for k, v in state.get("agent_statuses", {}).items()},
            iteration=state.get("iteration", 0),
            error=state.get("error") or None,
            created_at=created_at,
        )
