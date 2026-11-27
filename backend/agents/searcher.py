"""
ResearchFlow Server — Searcher Agent (Enhanced)
Parallel ArXiv + Semantic Scholar search with citation graph traversal,
fuzzy deduplication, and optional deep-research PDF text extraction.
"""
from __future__ import annotations

import asyncio
import io
import time
from difflib import SequenceMatcher
from typing import Any, Dict, List
import logging

logger = logging.getLogger(__name__)

import arxiv
import requests
from langchain_core.messages import HumanMessage, SystemMessage

from core.config import settings
from .base import BaseAgent, ProgressCallback


class SearcherAgent(BaseAgent):
    """Retrieves academic papers from multiple sources in parallel."""

    name = "searcher"

    @property
    def default_temperature(self) -> float:
        return 0.1

    # ArXiv Search
    def _search_arxiv(self, keywords: List[str], max_results: int) -> List[Dict]:
        """Search ArXiv for papers matching keywords."""
        papers = []
        seen_ids = set()
        per_kw = min(3, max(2, max_results // max(len(keywords[:2]), 1)))

        # Custom Client: small page_size, generous delay to avoid 429
        client = arxiv.Client(page_size=per_kw, delay_seconds=5.0, num_retries=1)

        for kw_idx, kw in enumerate(keywords[:2]):  # limit to 2 keywords
            if kw_idx > 0:
                time.sleep(5)  # 5s gap between keyword searches

            try:
                search = arxiv.Search(
                    query=kw,
                    max_results=per_kw,
                    sort_by=arxiv.SortCriterion.Relevance,
                )
                for result in client.results(search):
                    if result.entry_id not in seen_ids:
                        seen_ids.add(result.entry_id)
                        papers.append({
                            "title": result.title,
                            "authors": [a.name for a in result.authors[:5]],
                            "abstract": result.summary[:2000],
                            "url": result.pdf_url or result.entry_id,
                            "year": result.published.year if result.published else "N/A",
                            "source": "arxiv",
                            "id": result.entry_id,
                        })
            except Exception as e:
                err_str = str(e)
                if "429" in err_str or "503" in err_str:
                    logger.warning(f"[Searcher] ArXiv rate-limited for '{kw}', skipping remaining ArXiv searches")
                    break  # stop all ArXiv searches — Semantic Scholar will provide papers
                logger.warning(f"[Searcher] ArXiv error for '{kw}': {e}")

        return papers[:max_results]

    # Semantic Scholar Search
    def _search_semantic_scholar(self, keywords: List[str], max_results: int) -> List[Dict]:
        """Search Semantic Scholar for papers."""
        papers = []
        seen_ids = set()
        headers = {}
        if settings.SEMANTIC_SCHOLAR_API_KEY:
            headers["x-api-key"] = settings.SEMANTIC_SCHOLAR_API_KEY

        for kw in keywords[:3]:
            try:
                url = "https://api.semanticscholar.org/graph/v1/paper/search"
                params = {
                    "query": kw,
                    "limit": max(2, max_results // 2 + 1),
                    "fields": "title,authors,abstract,year,externalIds,openAccessPdf",
                }
                resp = requests.get(url, params=params, headers=headers, timeout=10)
                if resp.status_code == 200:
                    data = resp.json().get("data") or []
                    for paper in data:
                        pid = paper.get("paperId", "")
                        if pid and pid not in seen_ids:
                            seen_ids.add(pid)
                            pdf_url = ""
                            if paper.get("openAccessPdf"):
                                pdf_url = paper["openAccessPdf"].get("url", "")
                            papers.append({
                                "title": paper.get("title", ""),
                                "authors": [a["name"] for a in paper.get("authors", [])[:5]],
                                "abstract": (paper.get("abstract") or "")[:2000],
                                "url": pdf_url or f"https://www.semanticscholar.org/paper/{pid}",
                                "year": paper.get("year", "N/A"),
                                "source": "semantic_scholar",
                                "id": pid,
                            })
                time.sleep(0.3)
            except Exception as e:
                print(f"[Searcher] Semantic Scholar error for '{kw}': {e}")

        return papers[:max_results]

    # Citation Graph Traversal
    def _get_references(self, paper_id: str, source: str, max_refs: int = 3) -> List[Dict]:
        """Fetch references for a paper from Semantic Scholar."""
        if source != "semantic_scholar" or not paper_id:
            return []

        try:
            url = f"https://api.semanticscholar.org/graph/v1/paper/{paper_id}/references"
            params = {
                "fields": "title,authors,abstract,year,externalIds",
                "limit": max_refs,
            }
            headers = {}
            if settings.SEMANTIC_SCHOLAR_API_KEY:
                headers["x-api-key"] = settings.SEMANTIC_SCHOLAR_API_KEY

            resp = requests.get(url, params=params, headers=headers, timeout=10)
            if resp.status_code == 200:
                refs = []
                data = resp.json().get("data") or []
                for item in data:
                    cited = item.get("citedPaper", {})
                    if cited.get("title") and cited.get("abstract"):
                        refs.append({
                            "title": cited.get("title", ""),
                            "authors": [a["name"] for a in cited.get("authors", [])[:5]],
                            "abstract": (cited.get("abstract") or "")[:2000],
                            "url": f"https://www.semanticscholar.org/paper/{cited.get('paperId', '')}",
                            "year": cited.get("year", "N/A"),
                            "source": "citation_graph",
                            "id": cited.get("paperId", ""),
                        })
                return refs
        except Exception as e:
            print(f"[Searcher] Citation graph error: {e}")
        return []

    # Fuzzy Deduplication
    def _deduplicate(self, papers: List[Dict]) -> List[Dict]:
        """Remove duplicate papers using fuzzy title matching."""
        unique = []
        for p in papers:
            title = p["title"].lower().strip()
            is_dup = False
            for u in unique:
                similarity = SequenceMatcher(None, title, u["title"].lower().strip()).ratio()
                if similarity > 0.85:
                    is_dup = True
                    break
            if not is_dup:
                unique.append(p)
        return unique

    # Deep Research: PDF Text Extraction
    MAX_DEEP_PAPERS = 3  # limit PDF downloads for speed

    def _download_pdf_text(self, url: str) -> str:
        """Download a PDF from *url* and return extracted text (best-effort)."""
        if not url or not url.lower().endswith(".pdf"):
            # ArXiv PDF URLs always end in .pdf; for others, try anyway
            if "arxiv.org" not in url:
                return ""
        try:
            resp = requests.get(url, timeout=30, stream=True)
            resp.raise_for_status()
            from pypdf import PdfReader  # lazy import to avoid startup cost
            reader = PdfReader(io.BytesIO(resp.content))
            pages_text = []
            for page in reader.pages[:20]:  # cap at 20 pages
                text = page.extract_text()
                if text:
                    pages_text.append(text)
            full = "\n".join(pages_text)
            logger.info(f"[Searcher] Extracted {len(full)} chars from PDF: {url[:80]}")
            return full[:15_000]  # cap to avoid huge payloads
        except Exception as e:
            logger.warning(f"[Searcher] PDF extraction failed for {url[:80]}: {e}")
            return ""

    def _enrich_with_full_text(self, papers: List[Dict]) -> List[Dict]:
        """Download and parse PDFs for top papers (deep research mode)."""
        for p in papers[: self.MAX_DEEP_PAPERS]:
            url = p.get("url", "")
            text = self._download_pdf_text(url)
            if text:
                p["full_text"] = text
        return papers

    # Main Run
    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        keywords = state.get("keywords", [])
        max_papers = settings.MAX_PAPERS
        deep_research = state.get("deep_research", False)

        if not keywords:
            return {"papers": [], "error": "No keywords provided"}

        await self._notify(on_progress, f"Searching with {len(keywords)} keywords...")

        # Run ArXiv and Semantic Scholar in parallel
        loop = asyncio.get_event_loop()
        arxiv_task = loop.run_in_executor(None, self._search_arxiv, keywords, max_papers)
        ss_task = loop.run_in_executor(None, self._search_semantic_scholar, keywords, max_papers)

        try:
            arxiv_papers, ss_papers = await asyncio.gather(arxiv_task, ss_task)
        except asyncio.CancelledError:
            logger.warning("[Searcher] Search cancelled (client likely disconnected)")
            return {"papers": state.get("papers", [])}

        await self._notify(
            on_progress,
            f"Found {len(arxiv_papers)} ArXiv + {len(ss_papers)} Semantic Scholar papers",
        )

        # Citation graph traversal for top Semantic Scholar papers
        citation_papers = []
        top_ss = [p for p in ss_papers if p.get("abstract")][:2]
        for p in top_ss:
            try:
                refs = await loop.run_in_executor(
                    None, self._get_references, p["id"], p["source"], 2
                )
                citation_papers.extend(refs)
            except asyncio.CancelledError:
                logger.warning("[Searcher] Citation traversal cancelled")
                break

        if citation_papers:
            await self._notify(
                on_progress,
                f"Found {len(citation_papers)} additional papers via citation graph",
            )

        # Merge and deduplicate
        all_papers = arxiv_papers + ss_papers + citation_papers
        unique_papers = self._deduplicate(all_papers)[:max_papers]

        # Deep research: download PDFs and extract full text
        if deep_research and unique_papers:
            await self._notify(
                on_progress,
                f"Deep research: downloading PDFs for top {min(self.MAX_DEEP_PAPERS, len(unique_papers))} papers...",
            )
            unique_papers = await loop.run_in_executor(
                None, self._enrich_with_full_text, unique_papers
            )
            enriched = sum(1 for p in unique_papers if p.get("full_text"))
            await self._notify(
                on_progress,
                f"Extracted full text from {enriched} papers",
            )

        await self._notify(
            on_progress,
            f"{len(unique_papers)} unique papers after deduplication",
            {"count": len(unique_papers)},
        )

        return {"papers": unique_papers}
