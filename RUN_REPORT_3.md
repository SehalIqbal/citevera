# RUN_REPORT_3.md: long run 3 (2026-11-27)

Written by Claude Code. **The run was interrupted once by the plan's usage
limit** (after the dashboard commit, while Set A was building) **and resumed**;
nothing was redone. Choices and verified docs: DECISIONS.md ("LONG RUN 3").
**No result here was checked by a human.**

## Status per part

| Part | Status | Result |
|---|---|---|
| 0a run state + report warning | DONE | `budget.reset_run()`; warning only for "NOT RUN" / "gave up" notes |
| 0b Semantic Scholar key | DONE | x-api-key header when a REAL key is present; without one it is asked last. **Real key present: no** |
| 0c glued titles | DONE | **The Joulin entry now matches** (arXiv, score 1.0); live 40 of 40 entries matched |
| 0d "..." quotes | DONE | every piece of 4+ words must be in the passages, in order (made-up tests only) |
| 0e retraction coverage | DONE | of the 19 earlier live papers, **3 changed** from "not checked" to checked via the published version (not checked 13 -> 10) |
| 0f Critic cap | DONE | at least 1 second round per draft when a citation qualifies |
| 0g multipart upload | DONE | /api/citecheck/jobs/upload next to the JSON endpoint |
| 0h AI_LOG correction | DONE | correction line appended (3 supported, 1 contradicted, 1 cannot tell, 1 could not verify) |
| B placeholder-key bug (after resume) | DONE | found and fixed, see below |
| 1 step 12 dashboard | DONE | page, cards, filters, notice; Node check 14/14; **no screenshot (no browser tool)** |
| 2 step 13 benchmark | DONE WITH PROBLEMS | Set A 200/200, Set B 60/60 (unlabelled), Set C 30+30; Set A labels often too strong |
| 3 step 14 evaluation | DONE WITH PROBLEMS | scripts work; smoke run only; full run NOT RUN (by plan) |
| 4 step 15 tests, README, cleanup | DONE | pytest suite, README replaced, requirements checked; nothing deleted |

**The placeholder-key bug.** The optional Semantic Scholar key and contact
email were read only from the Windows environment, so a value in
`backend/.env` was ignored. After fixing that, the settings showed that
`backend/.env` holds the env.example **placeholder text** for the Semantic
Scholar key (checked as yes/no; never printed), which would then have been
sent as a key. Now an empty or placeholder value counts as "no key" everywhere.

## Final checks

- `python run_all_checks.py`: **126 of 126** (12 scripts).
- `python -m pytest tests -q`: **21 passed** (1 warning from old code: core/state.py, Pydantic).
- `npm run lint`: **2 errors, both in OLD files** (CritiquePanel.jsx, HistoryPage.jsx; not touched,
  see DECISIONS CONFLICTS 10). All new and changed frontend files lint clean.
- `npm run build`: passes. `node scripts/check_citecheck_api.mjs`: 14/14. `pip check`: clean.

## Requests used in run 3 (backend/data/run_budget.json)

| | start | end | used | limit for run 3 |
|---|---|---|---|---|
| Groq | 77 | 95 | **18** | 40 |
| external | 131 | 684 | **553** | 900 |

**OpenAlex and Semantic Scholar were stopped** after 3 rate-limit give-ups in a
row each (during Set A); the rest of the run used their cached answers plus
Crossref and arXiv.

## Commits of run 3 (local, nothing pushed)

fix: run state and report warning · fix: matcher, quotes and retraction coverage ·
fix: critic cap and upload · step 12: dashboard · fix: ignore placeholder api key ·
step 13: benchmark tooling and auto data · step 14: evaluation scripts ·
step 15: tests, readme and cleanup.

## Samples to read by hand

### 5 dashboard cards (FAKE test data, as the page shows them, review order)

1. **#5 Supported**, confidence high, **RETRACTED** (notice 10.0000/fake.notice), rounds 1,
   review: "the cited paper was retracted"; quote from the paper: "the retracted TEST result";
   paper "FAKE TEST paper 5" with DOI / OpenAlex / arXiv links.
2. **#2 Contradicted**, medium, not retracted, review: "the cited paper seems to say the
   opposite"; quote: "the TEST method is fast".
3. **#4 Could not verify**, no paper, review: "no matching paper was found".
4. **#3 Cannot tell**, low, retraction not checked, review: "the verdict has low confidence".
5. **#1 Supported**, high, not retracted, no review reason; quote "the TEST method works as described".
The page also shows the summary counts, the cannot-tell rate, a TEST MODE banner and the
human-review notice. No screenshot: no browser tool was available.

### 10 Set A rows (5 sentences x 2; labels automatic)

| id | paper | label | sentence (start) | abstract of |
|---|---|---|---|---|
| A0001/2 | 1706.03762 | supported (assumed) / wrong | "We used beam search with a beam size of 4 and length penalty α = 0.6 [38]." | Google's NMT System / The Next Decade in AI |
| A0041/2 | 2005.11401 | supported / wrong | "We also compare to "Closed-Book QA" approaches [52] ..." | How Much Knowledge Can You Pack ... / End-To-End Memory Networks |
| A0081/2 | 1512.03385 | supported / wrong | "These plain networks are trained with BN [16] ..." | Batch Normalization / Exact solutions to the nonlinear dynamics ... |
| A0121/2 | 1502.03167 | supported / wrong | "The main difference to the network described in (Szegedy et al., 2014) ..." | Going Deeper with Convolutions / Massive Exploration of NMT Architectures |
| A0181/2 | 2312.10997 | supported / wrong | "Each training data point consists of one positive sample and five negative samples ..." | Dense Passage Retrieval / Augmented LLMs with Parametric Knowledge ... |

### 10 Set B rows (labels empty)

B001 Colossal-AI tensor parallelism [324–326] -> "Maximizing Parallelism in Distributed Training ...";
B002 smaller instruction-tuned models -> "Multitask Prompted Training Enables Zero-Shot ...";
B003 constitutional AI [369] -> "Constitutional AI: Harmlessness from AI Feedback";
B004 / B005 the same test-time-compute sentence -> "Scaling LLM Test-Time Compute ..." and "DeepSeek-R1";
B006 StarCoder [98] -> "StarCoder: may the source be with you!";
**B007 "(Gururangan et al., 2020)" -> "Plug and Play Language Models" (looks wrong: please check)**;
B008 FLAN [67] -> "Finetuned Language Models Are Zero-Shot Learners";
B009 planning [432] -> "Least-to-Most Prompting ...";
B010 GLaM [112] -> "GLaM: Efficient Scaling of Language Models ...".
8 of these 10 come from the survey 2303.18223 (it has by far the most citations).

### 5 retraction examples

- Set C: 10.1109/icnc.2011.6021910, 10.1155/2022/9570900, 10.1109/ssme.2009.29 (retracted);
  10.1159/000298911, 10.1007/s10955-014-1050-7 (not retracted). The checker got all 60 right,
  which is expected (same data).
- Live (Part 0e): *Going Deeper with Convolutions* (arXiv DOI) is now checked through
  10.1109/cvpr.2015.7298594 -> not retracted.

### 5 Matcher cases that changed in Part 0

1. Joulin [25] "...stackaugmented recurrent nets" -> **now matched** via the split title (arXiv, 1.0).
2. *ImageNet Classification with Deep CNNs* (no DOI) -> retraction checked via 10.1145/3065386.
3. *ImageNet Large Scale Visual Recognition Challenge* (arXiv DOI) -> via 10.1007/s11263-015-0816-y.
4. *Going Deeper with Convolutions* (arXiv DOI) -> via 10.1109/cvpr.2015.7298594.
5. Semantic Scholar now comes LAST without a real key (before: third), so plain
   "not found" cases no longer hit its rate limit first.

## Limits found

1. **Set A labels are often too strong:** many single-citation sentences describe the
   citing authors' own use of a method ("We used beam search ... [38]"); "cannot tell"
   is then a fair answer. In the smoke run all model systems said "cannot tell" on all 3 rows.
2. **Set A overlaps the Gate 2 pilot** (some 2005.11401 sentences were pilot rows).
3. **Set B is dominated by one long survey** (2303.18223).
4. **Set C is circular** (labels from the same Crossref data).
5. OpenAlex and Semantic Scholar rate-limited us during bulk work; bulk builds need slower pacing or keys.
6. The full `npm run lint` fails on 2 old files.
7. The browser tab title (frontend/index.html) and the sidebar brand still show the old name.
8. Jobs live in memory; one job at a time.
9. The glued-word fix knows only 19 second parts.
10. Benchmark CSVs hold abstracts and passages (about 500 KB in total).

## NOT verified

- Groq limits for this account; any price.
- Crossref `sample` together with `filter` (worked in a real request; not in the docs pages read).
- That matched papers, passages, Set A labels or any verdict are right (no human check).
- The page's look (no screenshot).
- A real student draft or Word file end to end through the page.

## What you must do by hand

1. **Label Set B** with two people (benchmark/LABELLING_GUIDE.md), then run benchmark/load.py.
2. **Choose an evaluation option** in EVALUATION_PLAN.md (paid model with a cap and your
   own key / free tier over several days / a reduced set of 100). Nothing is chosen.
3. **Semantic Scholar key:** backend/.env holds the placeholder text. Put a real free key
   there, or leave the value empty (both are safe now).
4. **Old files** (nothing deleted):
   - `benchmark.json` (old 3-question benchmark): delete or move to an `old/` folder.
   - `backend/agents/`, `backend/pipeline/`, `backend/api/`, `backend/main.py`,
     `backend/core/state.py`, `backend/core/session_store.py`: the earlier app; keep only
     if you still want to demo it, otherwise move to `old/`.
   - Old frontend pages (ResearchPage, HistoryPage, EvaluationPage and their components):
     remove from the navigation or move away; fix or remove the 2 lint errors there.
   - **Old project name** still appears in: frontend/index.html (browser tab title),
     frontend/src/components/Layout.jsx (sidebar brand), QueryInput.jsx,
     EvaluationPage.jsx/.css, ResearchPage.jsx, backend/main.py, backend/api/routes.py,
     backend/api/websocket.py, backend/agents/* (8 files), backend/pipeline/* (2 files),
     backend/core/config.py (file header comment), state.py, session_store.py, and
     Claude.md (internal notes). Suggestion: change index.html and the sidebar brand
     first, because users of the new page see them.

## What to check first

1. Rows B007 and A0001-A0002 (wrong match? too-strong label?).
2. Open the page with `CITECHECK_FAKE_SERVICES=1` and look at the cards yourself.
3. Decide on Set A filtering (method-use sentences) before any full run.
