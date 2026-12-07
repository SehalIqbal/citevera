# citevera: agentic citation verification

**citevera checks every citation in a draft: is the cited paper real, has it been
retracted, and does it support the sentence that cites it?** ("citevera" is a working
name, set in `frontend/src/brand.js`.)

It is a multi-agent system (LangGraph). For every citation it asks three questions:

1. **Does the cited paper really exist?** (it is matched to a real paper)
2. **Has it been retracted?** (Crossref / Retraction Watch data)
3. **Does it support the sentence that cites it?** (supported / contradicted / cannot tell)

The results are **flags for a human to review**. citevera never accuses anyone: a
flag is not a judgement about any author, and a flag can be wrong.

"Cannot tell" means that the text we could read (abstract and open full text)
does not settle the question. It is **not** the same as "unsupported", and we
report how often it happens.

## What the stamps mean

Each citation gets one stamp on its result card (the same words as in the app):

- **Supported**: the paper says what your sentence says.
- **Probably supported**: the paper seems to agree, but we could not show an exact quote. Please read the paper.
- **Needs a look**: the paper is real and found, but our check could not settle it. It does not mean the citation is wrong.
- **Could not verify**: we could not confirm the paper (the card says why). It may still be real.
- **Contradicted**: the paper seems to say the opposite.
- **Retracted**: the paper was withdrawn. Do not rely on it.
- **Skipped**: not checked: table text, a book or other non-paper source, or too many citations in one run.

## The agents

- **Finder**: finds each citing sentence and its reference (rules for numbered and author-year styles, an LLM backup for hard cases).
- **Matcher**: finds the real paper in OpenAlex, Crossref and arXiv (Semantic Scholar only if switched on); else "could not verify".
- **Retraction Checker**: looks the DOI up in Crossref's retraction data.
- **Retriever**: cuts the abstract and open full text into passages and ranks them by keywords (BM25) and meaning (a local embedding model).
- **Judge**: an LLM gives supported / contradicted / cannot tell plus a quote, which must really appear in the passages.
- **Critic**: gives a few unclear citations one more round with new passages.
- **Reporter**: counts, the "cannot tell" rate, and all citations in review order.

The citations run in parallel branches (at most 3 at the same time).

## Data sources

Papers are looked up in OpenAlex, Crossref and arXiv. Retraction data comes from Crossref
(which includes Retraction Watch). When a paper with a DOI has no abstract and no open full
text from these, its abstract is asked from **Europe PMC** (EMBL-EBI), and the card says so.

Abstracts from Europe PMC: courtesy of [Europe PMC](https://europepmc.org). The publishers
or authors may hold copyright in them.

## Setup on Windows

Tested with Python 3.12.10 and Node.js 24.15.0.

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
| `GROQ_API_KEY_2`, `GROQ_API_KEY_3` | no | extra Groq keys. When 2 or more keys are set, the app and the evaluation use all of them in turn; the environment variable `CITECHECK_SINGLE_KEY=1` switches back to `GROQ_API_KEY` only |
| `GROQ_MODEL` | yes | the Groq model name (there is no default on purpose) |
| `OPENALEX_API_KEY` | no | an OpenAlex key, sent in a request header |
| `CROSSREF_MAILTO` | no | a contact email for Crossref's "polite pool" (the old name `CITECHECK_CONTACT_EMAIL` still works) |
| `SEMANTIC_SCHOLAR_API_KEY` | no | a free Semantic Scholar key (used only when Semantic Scholar is switched on, see below) |
| `CITECHECK_LOG_LEVEL` | no | `INFO` (default) or `DEBUG` |

Leave optional values empty (a placeholder text is treated as empty). The `.env`
file is ignored by Git; never commit it. Semantic Scholar is off by default; to
switch it on, set the environment variable `CITECHECK_USE_SEMANTIC_SCHOLAR=1`
before starting the backend (it is read from the environment, not from `.env`).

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

Open http://localhost:5173 (the check page opens directly). Paste a draft (with its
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
node scripts\check_display.mjs         # the words and stamps on the result cards
```

Each check script can also be run alone, for example `python -m citecheck.check_finder`.
Some have a `live` mode that makes a few real requests (see the top of each file).

## Benchmark and evaluation

The benchmark is in `benchmark/`: how to label it is in `benchmark/LABELLING_GUIDE.md`,
and what a full evaluation run needs is in `EVALUATION_PLAN.md`. Main commands, from the
project root:

```powershell
backend\venv\Scripts\python.exe benchmark\load.py                     # validate and count
backend\venv\Scripts\python.exe benchmark\evaluate.py --set a --limit 3 --max-calls 25
backend\venv\Scripts\python.exe benchmark\evaluate.py --set c
```

## Limits (please read)

- Results are flags for a human. "Needs a look" is common when only the abstract
  is available; paywalled full text is never read.
- Matching uses public indexes; a paper missing from all of them is "could not
  verify", and text errors in a reference can still break a match. A made-up arXiv
  ID can fall back to a title match; the card then warns you to check the reference.
- Many arXiv-only papers cannot be checked for retraction (their DOIs are not in Crossref).
- The quote check skips quote parts shorter than 15 characters. A book that no index
  finds is "Skipped", so a made-up book is not flagged. Table text glued to a real
  sentence is skipped as a whole.
- All numbers so far come from small samples, and their labels were not checked by
  a human (the pilot labels were proposed by an AI assistant; Set A labels are automatic).
- English drafts only; numbered and author-year styles only. Free-tier rate limits
  can stop a step; the report then shows a warning.

## AI use

This project was built with help from an AI coding assistant (Claude Code). Every
step and what the assistant did is logged in `AI_LOG.md`; choices are explained
in `DECISIONS.md`.

## Folder map

| Folder / file | What it holds |
|---|---|
| `backend/citecheck/` | the citation checker: finder, author_year, finder_backup, matcher, sources, openalex, webcache, retriever, judge, groq_keys, critic, retraction_checker, graph, reporter, agent_board, api, budget, fakes, and the `check_*.py` scripts |
| `backend/citecheck_app.py` | the API app (port 8001) |
| `backend/core/config.py` | settings read from `backend/.env` |
| `backend/tests/` | the pytest suite |
| `backend/run_all_checks.py` | all offline checks in one command |
| `frontend/src/pages/CheckPage.jsx`, `frontend/src/components/citecheck/`, `frontend/src/services/citecheck.js` | the "Check citations" page |
| `benchmark/` | benchmark builder, loader, evaluation, labelling guide, small data files |
| `pilot/` | the Gate 2 accuracy pilot and its report |
| `DECISIONS.md`, `RUN_REPORT*.md`, `AI_LOG.md` | decisions, run reports and the AI-use log |
