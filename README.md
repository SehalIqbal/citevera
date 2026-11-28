# Agentic Citation Verification

A multi-agent system (LangGraph) that checks the citations in a draft. For every
citation it asks three questions:

1. **Does the cited paper really exist?** (it is matched to a real paper)
2. **Has it been retracted?** (Crossref / Retraction Watch data)
3. **Does it support the sentence that cites it?** (supported / contradicted / cannot tell)

The results are **flags for a human to review**. They are not a judgement about any
author, and a flag can be wrong.

"Cannot tell" means that the text we could read (abstract and open full text)
does not settle the question. It is **not** the same as "unsupported", and we
report how often it happens.

## How it works

```
draft text (.txt / .docx / pasted)
   │
   ▼
Finder ─ finds each citing sentence and its reference entry
   │      (rules for numbered [1] and author-year (Smith, 2020) styles;
   │       an LLM backup only for citations the rules cannot read)
   ▼
one branch per citation (at most 3 at the same time)
   ├─ Matcher ─ finds the real paper: OpenAlex → Crossref → arXiv → Semantic Scholar
   │            (accepted only if title, first author and year fit; else "could not verify")
   ├─ Retraction Checker ─ looks the DOI up in Crossref's retraction data
   ├─ Retriever ─ abstract + open full text, cut into short passages,
   │              ranked by keywords (BM25) and meaning (a local embedding model)
   └─ Judge ─ an LLM gives supported / contradicted / cannot tell + a quote,
              which must really appear in the passages
   ▼
Critic ─ gives a few unclear citations one more round with new passages
   ▼
Reporter ─ counts, the "cannot tell" rate, and all citations in review order
```

## Setup on Windows

You need Python 3.12 and Node.js 18 or newer.

```powershell
# Backend
cd backend
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt      # only for the tests (pytest)
copy env.example .env                     # then fill in your own values in .env

# Frontend
cd ..\frontend
npm install
```

### Settings in `backend/.env` (names only; never share the values)

| Variable | Needed? | What it is |
|---|---|---|
| `GROQ_API_KEY` | yes | your Groq API key |
| `GROQ_API_KEY_2`, `GROQ_API_KEY_3` | no | extra Groq keys, used only by `benchmark\evaluate.py --multi-key` (the app always uses `GROQ_API_KEY`) |
| `GROQ_MODEL` | yes | the Groq model name (there is no default on purpose) |
| `SEMANTIC_SCHOLAR_API_KEY` | no | a free Semantic Scholar key; without one, Semantic Scholar is asked last |
| `CITECHECK_CONTACT_EMAIL` | no | a contact email for Crossref's "polite pool" |
| `CITECHECK_LOG_LEVEL` | no | `INFO` (default) or `DEBUG` |

Leave optional values empty (a placeholder text is treated as empty). The `.env`
file is ignored by Git; never commit it.

### Models

- The Judge uses the Groq model you set in `GROQ_MODEL`. The free tier's rate
  limits are small, so long drafts can be slow or stop with a clear note.
- The Retriever uses the local embedding model `all-mpnet-base-v2`
  (sentence-transformers). The library downloads it once; after that it is used
  from the local cache.

## Running it

```powershell
# Backend API (port 8001), from backend/ with the venv active
uvicorn citecheck_app:app --port 8001

# Frontend, from frontend/
npm run dev
```

Open http://localhost:5173 and choose **Check citations**. Paste a draft (with its
reference list) or upload a .txt or .docx file.

API (for other tools): `POST /api/citecheck/jobs` (JSON text),
`POST /api/citecheck/jobs/upload` (file), `GET /api/citecheck/jobs/{id}`,
`GET /api/citecheck/jobs/{id}/report`.

## Checks and tests (offline: no network, no model calls)

```powershell
cd backend
python run_all_checks.py           # all check scripts, one line each
python -m pytest tests -q          # the same checks plus a few direct tests
cd ..\frontend
npm run lint
npm run build
node scripts\check_citecheck_api.mjs   # the page's service module against a FAKE-data server
```

Each check script can also be run alone, for example `python -m citecheck.check_finder`.
Some have a `live` mode that makes a few real requests (see the top of each file).

## Benchmark and evaluation

```powershell
# from the project root, with the backend venv
backend\venv\Scripts\python.exe benchmark\build_benchmark.py papers   # choose papers (fixed seed)
backend\venv\Scripts\python.exe benchmark\build_benchmark.py a        # Set A: automatic pairs
backend\venv\Scripts\python.exe benchmark\build_benchmark.py b        # Set B: rows to label by hand
backend\venv\Scripts\python.exe benchmark\build_benchmark.py c        # Set C: retraction test
backend\venv\Scripts\python.exe benchmark\load.py                     # validate and count
backend\venv\Scripts\python.exe benchmark\evaluate.py --set a --limit 3 --max-calls 25
backend\venv\Scripts\python.exe benchmark\evaluate.py --set c
```

- **Set A** pairs a real citing sentence with the abstract of the paper it cites
  ("supported (assumed)") and with the abstract of an unrelated paper ("wrong (by
  construction)"). These labels are automatic and not checked by a human.
- **Set B** (`benchmark/to_label.csv`) has empty label columns for people to fill
  in; see `benchmark/LABELLING_GUIDE.md`.
- **Set C** lists retracted and non-retracted DOIs taken from Crossref itself, so
  it tests that the lookup works, not that the retraction data is complete.
- No price is assumed: fill in `benchmark/prices.json` to get a cost per document.
  See `EVALUATION_PLAN.md` for what a full run needs.

## Limits (please read)

- Results are flags for a human. "Cannot tell" is common when only the abstract
  is available; paywalled full text is never read.
- Matching uses public indexes; a paper missing from all of them is "could not
  verify", and PDF text errors in a reference can still break a match.
- Many arXiv-only papers cannot be checked for retraction (their DOIs are not in Crossref).
- All numbers so far come from small samples. The Gate 2 pilot labels were
  proposed by an AI assistant and the Set A labels are automatic; neither was
  checked by a human.
- Free-tier rate limits can stop a step; the report then shows a warning.
- English drafts only; numbered and author-year citation styles only.

## AI use

This project was built with help from an AI coding assistant (Claude Code). Every
step and what the assistant did is logged in `AI_LOG.md`; choices are explained
in `DECISIONS.md`.

## Folder map

| Folder / file | What it holds |
|---|---|
| `backend/citecheck/` | the citation checker: finder, author_year, finder_backup, matcher, sources, openalex, webcache, retriever, judge, critic, retraction_checker, graph, reporter, api, budget, fakes, and the `check_*.py` scripts |
| `backend/citecheck_app.py` | the API app (port 8001) |
| `backend/core/config.py` | settings read from `backend/.env` |
| `backend/tests/` | the pytest suite |
| `backend/run_all_checks.py` | all offline checks in one command |
| `frontend/src/pages/CheckPage.jsx`, `frontend/src/components/citecheck/`, `frontend/src/services/citecheck.js` | the "Check citations" page |
| `benchmark/` | benchmark builder, loader, evaluation, labelling guide, small data files |
| `pilot/` | the Gate 2 accuracy pilot and its report |
| `DECISIONS.md`, `RUN_REPORT*.md`, `AI_LOG.md` | decisions, run reports and the AI-use log |
| `backend/agents/`, `backend/pipeline/`, `backend/api/`, `backend/main.py`, older frontend pages, `benchmark.json` | earlier starter code that is not part of the citation checker (kept for now) |
