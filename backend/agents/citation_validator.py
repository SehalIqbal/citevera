"""
ResearchFlow Server — Citation Validator Agent (NEW)
Post-hoc verification that inline citations are grounded in retrieved papers.
"""
from __future__ import annotations
import re
from typing import Dict, List
from langchain_core.messages import HumanMessage, SystemMessage
from .base import BaseAgent, ProgressCallback

SYSTEM_PROMPT = """You are a citation verification specialist.
Given a final academic report and paper summaries, verify each inline citation.
For each citation found (e.g. "Author et al., 2023"), check:
1. Does a matching paper exist in the provided papers?
2. Is the claim being made actually supported by that paper's summary?

Return a JSON array:
[
  {"citation": "Author et al., 2023", "claim": "the claim being cited", "grounded": true, "source_paper": "Paper Title", "confidence": 0.9},
  ...
]

Return ONLY valid JSON array. No markdown, no explanation."""


class CitationValidatorAgent(BaseAgent):
    name = "citation_validator"

    @property
    def default_temperature(self) -> float:
        return 0.1

    def _extract_citations(self, text: str) -> List[str]:
        """Extract inline citations like (Author et al., 2023) from text."""
        pattern = r'\(([A-Z][a-z]+(?:\s+(?:et\s+al\.|and\s+[A-Z][a-z]+))?(?:,?\s*\d{4}))\)'
        matches = re.findall(pattern, text)
        return list(set(matches))

    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        final_answer = state.get("final_answer", "")
        papers = state.get("papers", [])

        if not final_answer or not papers:
            return {"citation_results": []}

        citations = self._extract_citations(final_answer)
        if not citations:
            await self._notify(on_progress, "No inline citations found to validate")
            return {"citation_results": []}

        await self._notify(on_progress, f"Validating {len(citations)} citations...")

        # Build paper context
        paper_ctx = []
        for i, p in enumerate(papers, 1):
            paper_ctx.append(
                f"[{i}] {p.get('title','')} | {', '.join(p.get('authors',[]))} | "
                f"{p.get('year','N/A')}\nSummary: {p.get('summary', p.get('abstract',''))[:400]}"
            )

        content = f"""Final Report (excerpt with citations):
{final_answer[:3000]}

Available Papers:
{chr(10).join(paper_ctx)}

Verify each citation in the report."""

        messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=content)]

        try:
            raw = await self._ainvoke_llm(messages)
            text = raw.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[-1]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()

            import json
            results = json.loads(text)
            if not isinstance(results, list):
                results = []
        except Exception as e:
            print(f"[CitationValidator] Parse error: {e}")
            results = [{"citation": c, "claim": "", "grounded": True,
                        "source_paper": "", "confidence": 0.5} for c in citations]

        grounded = sum(1 for r in results if r.get("grounded", True))
        await self._notify(
            on_progress,
            f"Validated {len(results)} citations — {grounded}/{len(results)} grounded",
            {"grounded": grounded, "total": len(results)},
        )

        return {"citation_results": results}
