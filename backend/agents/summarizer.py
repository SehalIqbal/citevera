"""
ResearchFlow Server — Summarizer Agent (Enhanced)
Concurrent per-paper summarization using asyncio.gather.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage

from .base import BaseAgent, ProgressCallback

SYSTEM_PROMPT = """You are an expert academic paper summarizer.
Given a paper's title, authors, year, and abstract, produce a structured summary with:

1. **Core Contribution** (1-2 sentences): What is the main idea or finding?
2. **Methodology** (1-2 sentences): What approach, technique, or method is used?
3. **Key Results** (1-2 sentences): What were the main outcomes or findings?
4. **Relevance** (1 sentence): How is this relevant to the research question?

Be precise, academic, and avoid fluff. Use the paper's own terminology."""


class SummarizerAgent(BaseAgent):
    """Summarizes retrieved papers concurrently."""

    name = "summarizer"

    @property
    def default_temperature(self) -> float:
        return 0.2

    async def _summarize_one(self, paper: Dict, query: str, idx: int, total: int) -> Dict:
        """Summarize a single paper."""
        content = f"""Research Question: {query}

Paper Title: {paper['title']}
Authors: {', '.join(paper.get('authors', []))}
Year: {paper.get('year', 'N/A')}
Source: {paper.get('source', 'unknown')}

Abstract:
{paper.get('abstract', 'No abstract available.')}

Please summarize this paper in relation to the research question."""

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=content),
        ]

        try:
            summary = await self._ainvoke_llm(messages)
        except Exception as e:
            summary = f"[Summarizer Error] Could not summarize: {e}"

        return {**paper, "summary": summary}

    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        query = state.get("query", "")
        papers = state.get("papers", [])

        if not papers:
            return {"papers": []}

        await self._notify(on_progress, f"Summarizing {len(papers)} papers concurrently...")

        # Summarize all papers concurrently
        tasks = [
            self._summarize_one(p, query, i, len(papers))
            for i, p in enumerate(papers)
        ]
        summarized = await asyncio.gather(*tasks)

        await self._notify(
            on_progress,
            f"All {len(summarized)} papers summarized",
            {"count": len(summarized)},
        )

        return {"papers": list(summarized)}
