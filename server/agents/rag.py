"""
ResearchFlow Server — Enhanced RAG Pipeline
Hybrid search (FAISS dense + BM25 sparse) with cross-encoder reranking
and semantic chunking.
"""
from __future__ import annotations
import logging
import os
import pickle
import re
from typing import Dict, List, Optional
import numpy as np
from core.config import settings

logger = logging.getLogger(__name__)


class RAGPipeline:
    """
    Hybrid RAG pipeline:
    - Dense: FAISS with all-mpnet-base-v2 embeddings
    - Sparse: BM25 keyword matching
    - Reranking: cross-encoder/ms-marco-MiniLM-L-6-v2
    """

    def __init__(self):
        self.chunks: List[Dict] = []
        self.embeddings: Optional[np.ndarray] = None
        self.index = None
        self._faiss_ok = False
        self._embedder = None
        self._reranker = None
        self._bm25 = None
        self._paper_fingerprint: str = ""  # tracks whether papers changed
        self._try_load_faiss()
        # Attempt to restore a previously persisted index from disk
        if self.load_index():
            logger.info("[RAG] Loaded persisted index from disk (%d chunks).", len(self.chunks))

    @property
    def embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer
            self._embedder = SentenceTransformer(settings.EMBED_MODEL)
        return self._embedder

    @property
    def reranker(self):
        if self._reranker is None:
            try:
                from sentence_transformers import CrossEncoder
                self._reranker = CrossEncoder(settings.RERANK_MODEL)
            except Exception:
                print("[RAG] Cross-encoder not available, skipping reranking")
        return self._reranker

    def _try_load_faiss(self):
        try:
            import faiss  # noqa: F401
            self._faiss_ok = True
        except ImportError:
            print("[RAG] FAISS not available — using numpy cosine similarity fallback.")

    # Semantic Chunking
    def _chunk_paper(self, paper: Dict, max_chunks: int = 3) -> List[Dict]:
        """Split paper text into semantic chunks (paragraph-aware)."""
        text = paper.get("full_text", "") or paper.get("abstract", "") or paper.get("summary", "")
        if not text.strip():
            return [self._make_chunk(paper["title"], paper)]

        # Split on paragraph boundaries (double newline, or sentence boundaries)
        paragraphs = re.split(r'\n\s*\n|\. (?=[A-Z])', text)
        paragraphs = [p.strip() for p in paragraphs if len(p.strip()) > 30]

        if not paragraphs:
            return [self._make_chunk(text[:500], paper)]

        # Merge small paragraphs into chunks of ~300 words
        chunks = []
        current = ""
        for para in paragraphs:
            if len((current + " " + para).split()) > 300 and current:
                chunks.append(self._make_chunk(current, paper))
                current = para
            else:
                current = (current + " " + para).strip()
        if current:
            chunks.append(self._make_chunk(current, paper))

        return chunks[:max_chunks]

    def _make_chunk(self, text: str, paper: Dict) -> Dict:
        return {
            "text": text,
            "title": paper.get("title", ""),
            "authors": paper.get("authors", []),
            "year": paper.get("year", "N/A"),
            "url": paper.get("url", ""),
            "source": paper.get("source", ""),
        }

    # Index Building
    @staticmethod
    def _fingerprint(papers: List[Dict]) -> str:
        """Create a lightweight fingerprint to detect whether the paper set changed."""
        ids = sorted(p.get("id", p.get("title", "")) for p in papers)
        return "|".join(ids)

    def build_index(self, papers: List[Dict]) -> None:
        """Embed all paper chunks and build dense + sparse indices.

        Skips rebuilding when the paper set matches the currently loaded index.
        """
        fp = self._fingerprint(papers)
        if fp and fp == self._paper_fingerprint and self.chunks:
            logger.info("[RAG] Paper set unchanged — reusing cached index (%d chunks).", len(self.chunks))
            return

        self.chunks = []
        for paper in papers:
            self.chunks.extend(self._chunk_paper(paper))

        if not self.chunks:
            return

        texts = [c["text"] for c in self.chunks]
        self.embeddings = self.embedder.encode(texts, show_progress_bar=False)

        # Dense index (FAISS)
        if self._faiss_ok:
            import faiss
            dim = self.embeddings.shape[1]
            self.index = faiss.IndexFlatL2(dim)
            self.index.add(self.embeddings.astype("float32"))

        # Sparse index (BM25)
        try:
            from rank_bm25 import BM25Okapi
            tokenized = [t.lower().split() for t in texts]
            self._bm25 = BM25Okapi(tokenized)
        except ImportError:
            logger.warning("[RAG] rank_bm25 not available — using dense-only search.")

        # Persist index + fingerprint
        store_dir = os.path.dirname(settings.VECTOR_STORE_PATH)
        if store_dir:
            os.makedirs(store_dir, exist_ok=True)
        with open(settings.VECTOR_STORE_PATH + ".pkl", "wb") as f:
            pickle.dump(
                {"chunks": self.chunks, "embeddings": self.embeddings, "fingerprint": fp},
                f,
            )
        self._paper_fingerprint = fp

        logger.info("[RAG] Index built: %d chunks from %d papers.", len(self.chunks), len(papers))

    # Hybrid Query
    def query(self, query: str, top_k: int = None) -> List[Dict]:
        """Hybrid retrieval: dense + sparse with reciprocal rank fusion."""
        top_k = top_k or settings.MAX_CHUNKS
        if not self.chunks:
            return []

        # Dense retrieval
        q_emb = self.embedder.encode([query])
        if self._faiss_ok and self.index is not None:
            import faiss  # noqa
            _, dense_idx = self.index.search(q_emb.astype("float32"), min(top_k * 2, len(self.chunks)))
            dense_ranking = [i for i in dense_idx[0] if 0 <= i < len(self.chunks)]
        else:
            q_norm = q_emb / (np.linalg.norm(q_emb) + 1e-8)
            emb_norm = self.embeddings / (np.linalg.norm(self.embeddings, axis=1, keepdims=True) + 1e-8)
            scores = (emb_norm @ q_norm.T).squeeze()
            dense_ranking = np.argsort(scores)[::-1][:top_k * 2].tolist()

        # Sparse retrieval (BM25)
        if self._bm25 is not None:
            bm25_scores = self._bm25.get_scores(query.lower().split())
            sparse_ranking = np.argsort(bm25_scores)[::-1][:top_k * 2].tolist()
        else:
            sparse_ranking = dense_ranking

        # Reciprocal Rank Fusion
        k = 60  # RRF constant
        rrf_scores = {}
        for rank, idx in enumerate(dense_ranking):
            rrf_scores[idx] = rrf_scores.get(idx, 0) + 1.0 / (k + rank + 1)
        for rank, idx in enumerate(sparse_ranking):
            rrf_scores[idx] = rrf_scores.get(idx, 0) + 1.0 / (k + rank + 1)

        fused_ranking = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)

        # Cross-encoder reranking (top candidates only)
        candidates = fused_ranking[:top_k * 2]
        if self.reranker and len(candidates) > 1:
            pairs = [(query, self.chunks[i]["text"][:512]) for i in candidates]
            try:
                rerank_scores = self.reranker.predict(pairs)
                ranked_pairs = sorted(zip(candidates, rerank_scores), key=lambda x: x[1], reverse=True)
                final_indices = [idx for idx, _ in ranked_pairs[:top_k]]
            except Exception:
                final_indices = candidates[:top_k]
        else:
            final_indices = candidates[:top_k]

        return [self.chunks[i] for i in final_indices]

    def get_context_string(self, query: str, top_k: int = None) -> str:
        """Return retrieved chunks as formatted string for LLM context."""
        chunks = self.query(query, top_k)
        lines = []
        for i, c in enumerate(chunks, 1):
            lines.append(
                f"[Source {i}] {c['title']} ({', '.join(c['authors'])}, {c['year']})\n{c['text']}"
            )
        return "\n\n".join(lines)

    def load_index(self) -> bool:
        """Load a previously saved index from disk (FAISS + BM25)."""
        path = settings.VECTOR_STORE_PATH + ".pkl"
        if not os.path.exists(path):
            return False
        try:
            with open(path, "rb") as f:
                data = pickle.load(f)
            self.chunks = data["chunks"]
            self.embeddings = data["embeddings"]
            self._paper_fingerprint = data.get("fingerprint", "")

            # Rebuild FAISS dense index
            if self._faiss_ok:
                import faiss
                dim = self.embeddings.shape[1]
                self.index = faiss.IndexFlatL2(dim)
                self.index.add(self.embeddings.astype("float32"))

            # Rebuild BM25 sparse index
            try:
                from rank_bm25 import BM25Okapi
                tokenized = [c["text"].lower().split() for c in self.chunks]
                self._bm25 = BM25Okapi(tokenized)
            except ImportError:
                pass

            return True
        except Exception as e:
            logger.warning("[RAG] Failed to load persisted index: %s", e)
            return False

