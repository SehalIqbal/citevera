"""
ResearchFlow Server — Planner Agent (NEW)
Decomposes a complex research query into sub-questions and a search strategy.
"""
from __future__ import annotations

import json
from typing import Any, Dict

from langchain_core.messages import HumanMessage, SystemMessage

from .base import BaseAgent, ProgressCallback

SYSTEM_PROMPT = """You are a senior research strategist. Given a research question, produce a JSON plan:

{
  "sub_questions": ["question1", "question2", "question3"],
  "search_keywords": ["keyword phrase 1", "keyword phrase 2", "keyword phrase 3", "keyword phrase 4", "keyword phrase 5"],
  "domain": "e.g. Machine Learning, NLP, Computer Vision",
  "strategy_notes": "Brief notes on how to approach this research"
}

Rules:
- Decompose into 2-4 focused sub-questions that together answer the main query
- Generate 3-5 search keyword phrases optimized for academic databases (ArXiv, Semantic Scholar)
- Keep keywords academic and specific (not generic)
- Return ONLY valid JSON, no markdown, no explanation"""


class PlannerAgent(BaseAgent):
    """Decomposes queries into sub-questions and generates a search strategy."""

    name = "planner"

    @property
    def default_temperature(self) -> float:
        return 0.2

    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        query = state.get("query", "")
        await self._notify(on_progress, "Analyzing query and building research plan...")

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=f"Research question: {query}"),
        ]

        try:
            raw = await self._ainvoke_llm(messages)
            plan = self._parse_plan(raw, query)
        except Exception as e:
            print(f"[Planner] Error: {e}")
            plan = self._fallback_plan(query)

        await self._notify(
            on_progress,
            f"Plan ready: {len(plan['sub_questions'])} sub-questions, "
            f"{len(plan['search_keywords'])} keywords",
            {"plan": plan},
        )

        return {
            "research_plan": plan,
            "keywords": plan["search_keywords"],
        }

    def _parse_plan(self, raw: str, query: str) -> dict:
        """Parse the LLM JSON output into a plan dict."""
        # Strip markdown code fences if present
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()

        try:
            data = json.loads(text)
            return {
                "original_query": query,
                "sub_questions": data.get("sub_questions", [query])[:4],
                "search_keywords": data.get("search_keywords", [query])[:5],
                "domain": data.get("domain", "Computer Science"),
                "strategy_notes": data.get("strategy_notes", ""),
            }
        except (json.JSONDecodeError, KeyError):
            return self._fallback_plan(query)

    def _fallback_plan(self, query: str) -> dict:
        """Fallback when LLM output can't be parsed."""
        words = query.split()
        return {
            "original_query": query,
            "sub_questions": [query],
            "search_keywords": [" ".join(words[:6])],
            "domain": "Computer Science",
            "strategy_notes": "Fallback: using original query as-is.",
        }
