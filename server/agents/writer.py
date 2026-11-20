"""
ResearchFlow Server — Writer Agent (Enhanced)
RAG-grounded academic synthesis with inline citations.
"""
from __future__ import annotations
from typing import Dict, List
from langchain_core.messages import HumanMessage, SystemMessage
from .base import BaseAgent, ProgressCallback

SYSTEM_PROMPT = """You are an expert academic writer producing research synthesis reports.
You will receive a research question, paper summaries, critical analysis, and RAG context.

Write a comprehensive academic answer with these sections:
## Introduction - Brief context and significance
## Literature Review - Synthesized findings with (Author et al., Year) citations
## Critical Analysis - Gaps, weaknesses, consensus
## Conclusion - Direct evidence-based answer
## References - APA format

Rules: Use inline citations. 600-900 words. Grounded ONLY in provided papers and RAG context."""


class WriterAgent(BaseAgent):
    name = "writer"

    @property
    def default_temperature(self) -> float:
        return 0.4

    def _format_references(self, papers: List[Dict]) -> str:
        refs = []
        for p in papers:
            authors = ", ".join(p.get("authors", [])) or "Unknown"
            year = p.get("year", "n.d.")
            title = p.get("title", "Untitled")
            url = p.get("url", "")
            ref = f"{authors} ({year}). {title}."
            if url:
                ref += f" Retrieved from {url}"
            refs.append(ref)
        return "\n".join(refs)

    def _build_context(self, query, papers, critique, consensus, rag_context):
        paper_ctx = []
        for i, p in enumerate(papers, 1):
            paper_ctx.append(
                f"[{i}] {p.get('title','')} | {', '.join(p.get('authors',[]))} | {p.get('year','N/A')}\n"
                f"Summary: {p.get('summary', p.get('abstract',''))[:500]}"
            )
        sections = [f"Research Question: {query}",
                     f"\n===PAPER SUMMARIES===\n" + "\n".join(paper_ctx)]
        if rag_context:
            sections.append(f"\n===RAG GROUNDING CONTEXT===\n{rag_context}")
        sections.append(f"\n===CRITICAL ANALYSIS===\n{critique}")
        sections.append(f"\n===CONSENSUS & CONFLICTS===\n{consensus}")
        sections.append("\nNow write the comprehensive academic synthesis report.")
        return "\n".join(sections)

    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        query = state.get("query", "")
        papers = state.get("papers", [])
        critique = state.get("critique", "")
        consensus = state.get("consensus", "")
        rag_context = state.get("rag_context", "")

        await self._notify(on_progress, "Synthesizing final academic report...")
        context = self._build_context(query, papers, critique, consensus, rag_context)
        messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=context)]

        try:
            final_answer = await self._ainvoke_llm(messages)
        except Exception as e:
            final_answer = f"[Writer Error] Could not generate synthesis: {e}"

        references = self._format_references(papers)
        await self._notify(on_progress, f"Report complete — {len(final_answer.split())} words",
                           {"word_count": len(final_answer.split())})
        return {"final_answer": final_answer, "references": references}
