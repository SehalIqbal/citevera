# CLAUDE.md: working notes for Claude Code

## 1. What we are building
A student course project (Agentic AI course, FAST-NUCES, 3-person team).
It is a multi-agent system (LangGraph) that checks the citations in a draft.
For each citation it checks three things:
1. Does the cited paper really exist?
2. Has it been retracted?
3. Does it actually support the sentence that cites it?

Support verdicts: supported, contradicted, cannot tell.
Also "could not verify" when a citation cannot be matched to a real paper.
The system flags citations for a human to review. It never accuses anyone.

Important design rule: if the abstract does not mention the claim, that is
"cannot tell", NOT "unsupported". We report the "cannot tell" rate honestly.

## 2. The old code in this folder (technical help only)
This folder holds an OLD codebase called ResearchFlow. It is my own earlier
project and we are using it as a starting point.
- ResearchFlow WRITES a cited literature review from a research question.
- The new project AUDITS citations in a draft that already exists.
- These are different jobs. We are modifying and reusing parts, not just
  renaming it.
- Never mention ResearchFlow in text written for the course (proposal, report,
  demo, README). Do not help hide the starter code if I am asked about it.

Old stack: Python, FastAPI, LangGraph (parallel branches + a loop), hybrid
retrieval (FAISS + BM25 + reranker), WebSocket progress, React dashboard,
Groq LLM. Folders: backend/ (port 8000) and frontend/ (React + Vite,
port 5173). About 2,080 lines of backend code. No tests. Sessions are kept
in memory. The old evaluation (ROUGE/BLEU on 3 questions) will be replaced.
Model name is set in one place: backend/core/config.py, value from backend/.env.

Old agents: Planner, Searcher, RAG, Summarizer, Critic (loop), Writer,
Citation Validator. The old Citation Validator only checks that the report's
citations match papers the system itself retrieved. It does NOT check
retractions or whether a paper supports a sentence. That gap is the new project.

Carried over (adapt): orchestration graph, parallel branches, critic loop,
hybrid retrieval, FastAPI + WebSocket, React dashboard shell.
New work (written by the team): Finder, Matcher, per-citation Retriever,
Judge prompt and schema, Retraction Checker, result cards, benchmark,
evaluation scripts, tests.

## 3. New agents (target design)
1. Finder: finds each citing sentence and its reference. Rules first
   (author-year and numbered styles), LLM fallback for hard cases.
2. Matcher: matches the reference to a real paper by title, authors, year,
   using Crossref, OpenAlex, Semantic Scholar, arXiv. Accept only above a
   similarity threshold, else "could not verify".
3. Retriever: finds the passages of the cited paper (abstract, open full
   text) closest to the citing sentence.
4. Judge: LLM verdict (supported / contradicted / cannot tell) plus a short
   evidence quote, as structured output.
5. Retraction Checker: DOI lookup in Crossref retraction data (free).
6. Critic: sends low-confidence cases back to the Retriever once.
7. Reporter: collects per-citation results for the dashboard.
Citations are processed in parallel (one branch per citation).

Scope IN: English drafts (pasted text or text/Word file), author-year and
numbered styles, papers with a public abstract or open full text.
Scope OUT: paywalled full text, arbitrary PDF layout parsing, non-English.

## 4. Current status (update this section after each step)
- Gate 1 DONE: old code runs again (one full end-to-end run succeeded).
- Gate 2 DONE (accuracy pilot, build step 2, in `pilot/`): 29/31 = 93.5%,
  GO by our own 75% threshold. See pilot/GATE2_REPORT.md, and read the
  caveats there (for example: small sample, labels not checked by a human).
- Step 3 DONE (project skeleton): new code is in backend/citecheck/ (agent
  placeholders, logging, citation record, rate-limit helper). Check it from
  backend/ with: python -m citecheck.check_skeleton
- Step 4 DONE (Finder): backend/citecheck/finder.py and author_year.py, rules
  for numbered and author-year styles, plus an LLM backup (finder_backup.py)
  for citations the rules cannot read. Checks: check_finder, check_finder_backup
- Step 5 DONE (Matcher): matcher.py + sources.py, cascade OpenAlex -> Crossref
  -> Semantic Scholar -> arXiv. Check: check_matcher. Semantic Scholar was
  rate limited in run 2 (no key); its live checks are NOT RUN.
- Step 6 DONE (Retriever): retriever.py, abstract + open full text, hybrid
  BM25 + local embeddings. Check: check_retriever
- Step 7 DONE (Judge): judge.py. Regression on the 31 pilot rows: 31/31 after
  the run-2 upgrades (labels not checked by a human). Check: check_judge
- Step 8 DONE (graph): graph.py, run_pipeline(draft_text). Check: check_graph
- Step 9 DONE (Retraction Checker): retraction_checker.py (Crossref /
  Retraction Watch). Check: check_retraction. Many arXiv DOIs cannot be checked.
- Step 10 DONE (Critic loop): critic.py, conditional edge in graph.py. Check: check_critic
- Step 11 DONE (Reporter + API, backend only): reporter.py, api.py,
  backend/citecheck_app.py (run: uvicorn citecheck_app:app --port 8001). Check: check_api
- Step 12 DONE (dashboard): frontend page "Check citations" (CheckPage.jsx,
  components/citecheck/, services/citecheck.js). Check: node scripts/check_citecheck_api.mjs
- Step 13 DONE WITH PROBLEMS (benchmark): benchmark/ (Set A 200 auto pairs,
  Set B 60 rows NOT YET LABELLED by a human, Set C 30+30 retraction DOIs).
  Set A labels are automatic and often too strong (see RUN_REPORT_3.md).
- Step 14 DONE WITH PROBLEMS (evaluation scripts): benchmark/evaluate.py works
  (smoke run only); the FULL evaluation is NOT RUN (see EVALUATION_PLAN.md).
- Step 15 DONE (tests, README, cleanup): python run_all_checks.py and
  python -m pytest tests -q (from backend/); README.md replaced. Old starter code removed in the
  cleanup (merged into main, tag post-cleanup).
- All checks run from backend/: python run_all_checks.py (or one: python -m citecheck.<name>).
- NEXT: by hand: label Set B, decide the evaluation option, then step 16.
  Read RUN_REPORT_3.md first.

## 5. Build order (one step at a time, finish and test each)
1. Get old code running (DONE)
2. Accuracy pilot (DONE)
3. Project skeleton (config with model switch, logging; maybe rename folders) (DONE)
4. Finder (DONE)   5. Matcher (DONE)   6. Retriever (DONE)   7. Judge (DONE)
8. Wire into the LangGraph graph (parallel per citation) (DONE)
9. Retraction Checker (DONE)   10. Critic loop (DONE)   11. Reporter + API (DONE)
12. Dashboard result cards (DONE)   13. Benchmark (DONE WITH PROBLEMS: Set B not labelled)
14. Evaluation scripts (DONE WITH PROBLEMS: full run not done)
15. Tests and cleanup (DONE; old starter code and benchmark.json removed in the cleanup on branch cleanup, commits cb76b17 to e60b819)
16. Report and demo

## 6. Setup facts
- Windows, VS Code, PowerShell. Python 3.12. Backend venv: backend/venv.
- Run backend from backend/ with venv active: uvicorn citecheck_app:app --port 8001
- Run frontend from frontend/: npm run dev
- Model is set in backend/.env as GROQ_MODEL=openai/gpt-oss-120b. Groq retired
  the old Llama 3.3 model, and model names and limits can change again.
  If something about a model name, price or rate limit matters, say "I did not
  verify this" instead of guessing.
- The Groq free tier is small (about 8K tokens per minute). Expect rate-limit
  errors if many calls run at once.
- NEVER open, print, copy or paste the contents of any .env file or API key.
  Do not put keys in code. Settings are read at startup, so restart the server
  after editing .env.

## 7. How to work with me
- I am a student. I must be able to explain every line to my instructor.
- Use simple English. Explain jargon. Keep answers short.
- One small step at a time: one file or one function.
- Before changing anything, say what you will change and why, then wait for my OK.
- Prefer simple, readable code with comments. No clever tricks.
- Do not rewrite whole files or refactor things I did not ask about.
- Do not add libraries without asking me first.
- After each change, tell me how to run it and how to tell it worked.
- When I paste an error: explain the cause first, then the fix.
- Never invent citations, paper titles, results, library functions or numbers.
- Tell me which build step we are on, what is done, what is next, and what
  could go wrong.

## 8. AI-use log (my course grades code originality)
After each task, add one line to AI_LOG.md: date, what you helped with,
which files. Keep it honest and short. Do not write report or proposal
text unless I ask.

## 9. The project proposal
docs/Project_Proposal_Citation_Verification.pdf is our course proposal.
- Read it only when I ask, or when you need to check what we promised
  (for example the pilot, the evaluation plan, or the agent list).
- It has known errors: the duration is inconsistent (1 month vs 3 months),
  some table labels are wrong, there is a stray text fragment in section 8.1,
  and the arXiv references are not verified yet. Do not treat these as facts.
- If the proposal and this file disagree, tell me and ask which is current.
- It is a course document: never copy text from it into code comments or the
  README without asking.