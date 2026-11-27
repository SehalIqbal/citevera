"""
ResearchFlow Server — Critic Agent (Enhanced)
Parallel critique + consensus with confidence scoring for feedback loop.
"""
from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage

from .base import BaseAgent, ProgressCallback

CRITIQUE_PROMPT = """You are a rigorous academic peer reviewer and research critic.
You will be given a research question and summaries of relevant papers.
Your job is to critically analyze the body of literature and identify:

1. **Research Gaps**: Important questions the literature has NOT addressed
2. **Methodological Weaknesses**: Common flaws or limitations across the studies
3. **Missing Perspectives**: Viewpoints, populations, or contexts underrepresented
4. **Contradictions**: Where papers disagree or present conflicting findings
5. **Strengths**: What the literature has established well and reliably

Be constructively critical, specific, and grounded in the actual papers provided.
Format your response with clear headings for each section."""

CONSENSUS_PROMPT = """You are an expert research analyst.
Given the paper summaries below, identify:
- The 3 most agreed-upon findings across papers
- The 2 most contested or debated points
- The overall maturity level of this research area (emerging/developing/mature)

Be concise and specific."""

CONFIDENCE_PROMPT = """You are a research quality assessor.
Given the research question and the critical analysis below, assess:

1. **confidence_score**: A float 0.0-1.0 representing how well the retrieved literature addresses the research question. 
   - 0.0-0.3: Very poor coverage, major gaps
   - 0.3-0.5: Partial coverage, significant gaps
   - 0.5-0.7: Moderate coverage, some gaps
   - 0.7-1.0: Good coverage, minor gaps only

2. **refinement_keywords**: If confidence < 0.7, suggest 2-3 NEW search keywords that would fill the biggest gaps. If confidence >= 0.7, return an empty list.

Return ONLY valid JSON:
{"confidence_score": 0.75, "refinement_keywords": []}"""


class CriticAgent(BaseAgent):
    """Critical analysis with confidence scoring for the feedback loop."""

    name = "critic"

    def _build_literature_overview(self, papers: List[Dict]) -> str:
        """Build a structured text overview of all paper summaries."""
        lines = []
        for i, p in enumerate(papers, 1):
            lines.append(f"--- Paper {i} ---")
            lines.append(f"Title: {p.get('title', 'Untitled')}")
            lines.append(f"Authors: {', '.join(p.get('authors', []))}")
            lines.append(f"Year: {p.get('year', 'N/A')}")
            lines.append(f"Summary:\n{p.get('summary', p.get('abstract', ''))}")
            lines.append("")
        return "\n".join(lines)

    async def _critique(self, query: str, overview: str) -> str:
        messages = [
            SystemMessage(content=CRITIQUE_PROMPT),
            HumanMessage(content=f"Research Question: {query}\n\nRetrieved Literature:\n{overview}\n\nPlease provide a critical analysis."),
        ]
        return await self._ainvoke_llm(messages)

    async def _consensus(self, query: str, overview: str) -> str:
        messages = [
            SystemMessage(content=CONSENSUS_PROMPT),
            HumanMessage(content=f"Research Question: {query}\n\nPapers:\n{overview}"),
        ]
        return await self._ainvoke_llm(messages)

    async def _assess_confidence(self, query: str, critique: str) -> dict:
        messages = [
            SystemMessage(content=CONFIDENCE_PROMPT),
            HumanMessage(content=f"Research Question: {query}\n\nCritical Analysis:\n{critique}"),
        ]
        raw = await self._ainvoke_llm(messages)

        # Parse JSON response
        try:
            text = raw.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[-1]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()
            data = json.loads(text)
            return {
                "confidence_score": float(data.get("confidence_score", 0.5)),
                "refinement_keywords": data.get("refinement_keywords", []),
            }
        except (json.JSONDecodeError, ValueError):
            # Try to extract a number from the text
            numbers = re.findall(r"0\.\d+", raw)
            score = float(numbers[0]) if numbers else 0.5
            return {"confidence_score": score, "refinement_keywords": []}

    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        query = state.get("query", "")
        papers = state.get("papers", [])

        if not papers:
            return {
                "critique": "No papers to analyze.",
                "consensus": "",
                "confidence_score": 0.0,
                "refinement_keywords": [],
            }

        await self._notify(on_progress, f"Analyzing {len(papers)} papers for gaps and strengths...")

        overview = self._build_literature_overview(papers)

        # Run critique and consensus in parallel
        critique_text, consensus_text = await asyncio.gather(
            self._critique(query, overview),
            self._consensus(query, overview),
        )

        await self._notify(on_progress, "Assessing research coverage confidence...")

        # Assess confidence for the feedback loop
        confidence = await self._assess_confidence(query, critique_text)

        await self._notify(
            on_progress,
            f"Analysis complete — confidence: {confidence['confidence_score']:.2f}",
            {"confidence": confidence["confidence_score"]},
        )

        return {
            "critique": critique_text,
            "consensus": consensus_text,
            "confidence_score": confidence["confidence_score"],
            "refinement_keywords": confidence["refinement_keywords"],
        }
