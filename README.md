# ResearchFlow — Multi-Agent Research Assistant

> An advanced AI-powered research assistant that synthesizes academic literature through a coordinated multi-agent pipeline, leveraging LangGraph orchestration, Retrieval-Augmented Generation (RAG), and Groq LLMs to answer complex research questions comprehensively.

## Table of Contents

- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Installation](#installation)
- [Configuration](#configuration)
- [Quick Start](#quick-start)
- [Agent Descriptions](#agent-descriptions)
- [RAG Pipeline](#rag-pipeline)
- [Evaluation & Benchmarking](#evaluation--benchmarking)
- [Project Structure](#project-structure)

---

## Overview

**ResearchFlow** (Multi-Agent Research Assistant) is a sophisticated AI system designed to answer complex research questions by:

1. **Planning** — decomposing research queries into sub-questions and search strategies
2. **Searching** academic databases (ArXiv, Semantic Scholar) for relevant papers with citation graph traversal
3. **Deep Research** — optionally downloading and parsing full PDFs for richer context
4. **Summarizing** key findings from multiple sources concurrently
5. **Critically analyzing** the literature for gaps, weaknesses, and consensus
6. **Synthesizing** a comprehensive, well-cited academic report grounded in RAG-retrieved context
7. **Validating** all inline citations against source papers

### Key Differentiators

- **LangGraph orchestration**: StateGraph-based pipeline with parallel fan-out/fan-in and conditional feedback loops
- **7 specialized agents**: Planner → Searcher → RAG ‖ Summarizer → Critic → Writer → Citation Validator
- **Hybrid RAG**: FAISS dense + BM25 sparse retrieval with cross-encoder reranking and reciprocal rank fusion
- **Deep research mode**: Full PDF text extraction for top papers using pypdf
- **Feedback loop**: Critic assesses confidence and triggers re-search when coverage is insufficient
- **WebSocket streaming**: Real-time agent progress via structured `AgentProgress` events
- **Groq-powered**: Fast inference with llama-3.3-70b-versatile via Groq API
- **React dashboard**: Modern React/Vite frontend with live pipeline visualization

---

## Features

### Core Capabilities

- **Research Planning**: LLM-powered query decomposition into sub-questions and optimized search keywords
- **Parallel Paper Retrieval**: ArXiv + Semantic Scholar searched simultaneously with citation graph traversal
- **Deep Research Mode**: Downloads and parses PDFs (top 3 papers) for full-text RAG indexing
- **Hybrid RAG Index**: FAISS dense vectors + BM25 sparse matching + cross-encoder reranking
- **Concurrent Summarization**: All papers summarized in parallel via `asyncio.gather`
- **Critical Analysis**: Identifies gaps, methodological weaknesses, consensus, and contradictions
- **RAG-Grounded Synthesis**: Final report uses retrieved chunks to prevent hallucination
- **Citation Validation**: Post-hoc verification that all inline citations are grounded in source papers
- **Confidence-Based Refinement**: Automatic re-search when literature coverage is below threshold
- **Performance Evaluation**: ROUGE and BLEU metrics comparing multi-agent vs single-LLM baselines

### Quality Features

- Fuzzy deduplication of papers across ArXiv and Semantic Scholar
- Index persistence and cache-aware rebuilding
- Rate limiting with exponential backoff for ArXiv
- Structured error handling with graceful fallbacks
- In-memory LRU session store

---

## Architecture

### Pipeline Flow

```
User Query
    │
    ▼
┌─────────────────────────────────┐
│  1. Planner Agent               │  Decomposes query → sub-questions + keywords
└─────────┬───────────────────────┘
          ▼
┌─────────────────────────────────┐
│  2. Searcher Agent              │  ArXiv ‖ Semantic Scholar + citation graph
│     (+ Deep Research PDFs)      │  Optional full-text PDF extraction
└─────────┬───────────────────────┘
          ├──────────────┐
          ▼              ▼
┌──────────────┐  ┌──────────────┐
│ 3. RAG       │  │ 4. Summarizer│  ← Parallel fan-out / fan-in
│ FAISS+BM25   │  │  Concurrent  │
│ +Reranking   │  │  per-paper   │
└──────┬───────┘  └──────┬───────┘
       └────────┬────────┘
                ▼
┌─────────────────────────────────┐
│  5. Critic Agent                │  Critique ‖ Consensus + Confidence scoring
│     Confidence ≥ 0.7? ────────────→ Proceed to Writer
│     Confidence < 0.7? ────────────→ Refine keywords → loop back to Searcher
└─────────┬───────────────────────┘
          ▼
┌─────────────────────────────────┐
│  6. Writer Agent                │  RAG-grounded academic synthesis
└─────────┬───────────────────────┘
          ▼
┌─────────────────────────────────┐
│  7. Citation Validator          │  Verify inline citations against papers
└─────────┬───────────────────────┘
          ▼
    Final Report
```

### LangGraph State Machine

The pipeline is orchestrated using **LangGraph's `StateGraph`** with:
- **Nodes**: Each agent is a graph node receiving typed `GraphState` and returning delta updates
- **Fan-out / Fan-in**: RAG and Summarizer run in parallel after Searcher, converging before Critic
- **Conditional Edge**: Critic routes to either `refine` (loop back) or `writer` (proceed)
- **Progress Streaming**: Callbacks passed via `RunnableConfig` for WebSocket updates

### Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Orchestration** | LangGraph StateGraph | Pipeline coordination with parallel branches |
| **LLM** | Groq (llama-3.3-70b-versatile) | Language understanding and generation |
| **Search** | ArXiv API, Semantic Scholar API | Academic paper retrieval + citation graphs |
| **Dense Retrieval** | FAISS + Sentence Transformers (all-mpnet-base-v2) | Semantic similarity search |
| **Sparse Retrieval** | BM25 (rank_bm25) | Keyword-based matching |
| **Reranking** | CrossEncoder (ms-marco-MiniLM-L-6-v2) | Result reranking via cross-encoder |
| **PDF Parsing** | pypdf | Full-text extraction for deep research |
| **Backend** | FastAPI + WebSocket | REST API + real-time streaming |
| **Frontend** | React + Vite | Interactive research dashboard |
| **Evaluation** | ROUGE, BLEU, NLTK | Response quality metrics |

---

## Installation

### Prerequisites

- Python 3.9+
- Node.js 18+ (for frontend)
- Groq API key: [https://console.groq.com/keys](https://console.groq.com/keys)
- (Optional) Semantic Scholar API key: [https://www.semanticscholar.org/product/api](https://www.semanticscholar.org/product/api)

### Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```
2. Install the frontend dependencies:
   ```bash
   npm install
   ```

---

## Configuration

1. In the `backend` directory, copy the environment variables template file:
   ```bash
   cp env.example .env
   ```
2. Edit `.env` to configure your settings, especially the required Groq key:
   - `GROQ_API_KEY`: Your Groq API key (Required)
   - `SEMANTIC_SCHOLAR_API_KEY`: Your Semantic Scholar API key (Optional)

---

## Quick Start

1. **Start the FastAPI Backend**:
   From the `backend` directory (with your virtual environment active), run:
   ```bash
   uvicorn main:app --reload
   ```
   The backend API will start at `http://localhost:8000`.

2. **Start the React Frontend**:
   From the `frontend` directory, run:
   ```bash
   npm run dev
   ```
   The frontend development server will start at `http://localhost:5173`. Open this URL in your web browser to access the research dashboard.

---

## Agent Descriptions

### 1. Planner Agent (`backend/agents/planner.py`)
Decomposes the research query into 2-4 sub-questions and generates 3-5 optimized search keywords for academic databases.

### 2. Searcher Agent (`backend/agents/searcher.py`)
Retrieves papers from **ArXiv** and **Semantic Scholar** in parallel, performs citation graph traversal on top results, applies fuzzy deduplication. In **deep research mode**, downloads and parses PDFs (top 3 papers) using pypdf to extract full text.

### 3. RAG Pipeline (`backend/agents/rag.py`)
Builds a hybrid retrieval index:
- **Semantic chunking**: Paragraph-aware splitting (~300 words per chunk)
- **Dense retrieval**: FAISS index with all-mpnet-base-v2 embeddings
- **Sparse retrieval**: BM25 keyword matching
- **Reciprocal Rank Fusion**: Combines dense + sparse rankings
- **Cross-encoder reranking**: Final reranking with ms-marco-MiniLM
- **Cache-aware**: Persists index to disk and reuses when paper set unchanged

### 4. Summarizer Agent (`backend/agents/summarizer.py`)
Generates structured summaries for each paper concurrently (Core Contribution, Methodology, Key Results, Relevance).

### 5. Critic Agent (`backend/agents/critic.py`)
Runs critique and consensus analysis in parallel, then assesses confidence (0.0–1.0). If below threshold, suggests refinement keywords for re-search.

### 6. Writer Agent (`backend/agents/writer.py`)
Produces a comprehensive academic synthesis report with Introduction, Literature Review, Critical Analysis, Conclusion, and APA References — grounded in RAG context.

### 7. Citation Validator (`backend/agents/citation_validator.py`)
Extracts inline citations from the final report and verifies each is grounded in retrieved papers with confidence scores.

---

## RAG Pipeline

### Hybrid Retrieval Architecture

```
Query → Embed → FAISS L2 Search ──┐
                                   ├── Reciprocal Rank Fusion → Cross-Encoder Reranking → Top-K
Query → Tokenize → BM25 Scores ──┘
```

**Key Features:**
- **FAISS dense index** (with numpy cosine similarity fallback)
- **BM25 sparse index** via rank_bm25
- **Cross-encoder reranking** for precision on top candidates
- **Index persistence**: Saved to `backend/data/faiss_index.pkl`, auto-loaded on startup
- **Cache-aware rebuild**: Skips rebuilding when paper fingerprint unchanged

---

## Evaluation & Benchmarking

### Metrics
- **ROUGE-1 / ROUGE-2 / ROUGE-L**: N-gram overlap with ground truth
- **BLEU**: Precision-based similarity
- **Response length**: Word count comparison

### Running Evaluations

Via API:
```bash
POST /api/evaluate
{
  "query": "How does Chain-of-Thought prompting improve LLM reasoning?",
  "ground_truth": "Chain-of-Thought prompting..."
}
```

Benchmark queries are in `benchmark.json`.

---

## Project Structure

```
Multi-Agent-Research-Assistant/
├── backend/
│   ├── main.py                    # FastAPI entry point
│   ├── requirements.txt           # Python dependencies
│   ├── .env                       # Environment configuration
│   │
│   ├── agents/
│   │   ├── base.py                # BaseAgent abstract class
│   │   ├── planner.py             # Query decomposition + keyword generation
│   │   ├── searcher.py            # ArXiv + Semantic Scholar + deep research
│   │   ├── rag.py                 # Hybrid FAISS+BM25 RAG pipeline
│   │   ├── summarizer.py          # Concurrent paper summarization
│   │   ├── critic.py              # Critical analysis + confidence scoring
│   │   ├── writer.py              # RAG-grounded academic synthesis
│   │   └── citation_validator.py  # Post-hoc citation verification
│   │
│   ├── core/
│   │   ├── config.py              # Pydantic Settings + Groq LLM factory
│   │   ├── state.py               # GraphState, PipelineState, AgentProgress models
│   │   └── session_store.py       # In-memory LRU session store
│   │
│   ├── pipeline/
│   │   ├── orchestrator.py        # LangGraph StateGraph pipeline
│   │   └── evaluator.py           # ROUGE/BLEU evaluation framework
│   │
│   ├── api/
│   │   ├── routes.py              # REST API endpoints
│   │   └── websocket.py           # WebSocket real-time streaming
│   │
│   └── data/
│       └── faiss_index.pkl        # Persisted RAG index (auto-generated)
│
├── frontend/                      # React + Vite frontend
│   ├── src/
│   │   ├── components/            # UI components (AgentPipeline, PaperGrid, etc.)
│   │   ├── hooks/                 # useResearch, useWebSocket hooks
│   │   ├── pages/                 # ResearchPage, HistoryPage, EvaluationPage
│   │   └── services/              # API client
│   └── ...
│
├── benchmark.json                 # Evaluation benchmark queries
└── README.md
```