# RUN_REPORT_2.md: long run 2 (2026-11-27)

Written by Claude Code at the end of one unattended run. Every choice, every
conflict and what was checked in the official docs is in DECISIONS.md
(section "LONG RUN 2"). **No result here was checked by a human.**

## Status per part

| Part | What | Status | Checks |
|---|---|---|---|
| 0 | Preflight (embedding model) | DONE | all-mpnet-base-v2 loads offline from the local cache, no download |
| 1 | Matcher cascade | DONE WITH PROBLEMS | check_matcher 14/14; live 39 of 40 matched. **Semantic Scholar was stopped** (3 rate-limit give-ups in a row): its live use and a real saved sample are NOT RUN (rate limited) |
| 2 | Retriever hybrid + full text | DONE | check_retriever 16/16 (1 fix round: tie ranking); live 15 papers: 15 abstract, 13 full text, 0 neither |
| 3 | Finder LLM backup | DONE | check_finder_backup 6/6; live 4 of 4 hard cases matched |
| 4 | Judge regression after upgrades | DONE | 31/31 (run 1: 30/31, pilot: 29/31) |
| 5 | Step 9 Retraction Checker | DONE WITH PROBLEMS | check_retraction 6/6; live 19 papers: 1 retracted, 5 not, **13 not checked** (mostly arXiv DOIs) |
| 6 | Step 10 Critic loop | DONE | check_critic 7/7; live: 1 second round in a 6-citation draft |
| 7 | Step 11 Reporter + API | DONE | check_api 7/7; live API run done; the real server answers (health 200, empty draft 400, unknown job 404) |

### Final check counts (all from backend/, `python -m citecheck.<name>`)

check_skeleton 8/8, check_finder 31/31, check_matcher 14/14, check_retriever
16/16, check_judge 9/9, check_graph 4/4, check_finder_backup 6/6,
check_retraction 6/6, check_critic 7/7, check_api 7/7: **108 of 108**.
The old app still starts (/api/health 200) and pilot/score.py still gives 29/31.

## Requests used in this run (backend/data/run_budget.json)

| | Start | End | Used | Limit for this run |
|---|---|---|---|---|
| Groq | 34 | 77 | **43** | 80 |
| External | 27 | 131 | **104** | 600 |

External by service (whole project): OpenAlex 72, Crossref 29, Semantic
Scholar 12 (stopped), arXiv 12, other PDF hosts 6. Groq in this run:
regression 31, Critic live run 6, Finder backup 4, API live run 2.

## Commits of this run (local only, nothing pushed)

`upgrade: matcher cascade`, `upgrade: retriever hybrid and full text`,
`upgrade: finder backup`, `upgrade: judge regression after upgrades`,
`step 9: retraction checker`, `step 10: critic loop`, `step 11: reporter and api`.

## Samples to read by hand

### 10 Matcher examples (reference -> title [source, score])

| # | Reference (start) | Matched |
|---|---|---|
| 1 | [1] Bajaj et al. MS MARCO: A Human Generated MAchine Reading COmprehension Dataset | MS MARCO: A Human Generated MAchine Reading COmprehension Dataset [**arxiv**, 1.0] (failed in run 1) |
| 2 | [25] Joulin and Mikolov. Inferring algorithmic patterns with stackaugmented recurrent nets | **could not verify** (best 0.38 in OpenAlex, Crossref, arXiv) |
| 3 | [47] Petroni et al. Language models as knowledge bases? | Language Models as Knowledge Bases? [openalex, 1.0] |
| 4 | [23] Johnson et al. Billion-scale similarity search with gpus | Billion-Scale Similarity Search with GPUs [openalex, 0.85; year differs] |
| 5 | [37] Malkov and Yashunin. Efficient and robust approximate nearest neighbor search ... | ... Hierarchical Navigable Small World Graphs [openalex, 0.85; year differs] |
| 6 | Krizhevsky, A., Sutskever, I., and Hinton, G. E. ImageNet classification ... | ImageNet Classification with Deep Convolutional Neural Networks [openalex, 1.0; 3 versions] |
| 7 | Perronnin, F., S´anchez, J., and Mensink, T. Improving the Fisher kernel ... | Improving the Fisher Kernel for Large-Scale Image Classification [openalex, 1.0] |
| 8 | LeCun, Y., Boser, B., ... Backpropagation applied to handwritten zip code ... | Backpropagation Applied to Handwritten Zip Code Recognition [openalex, 1.0] |
| 9 | Lin, M., Chen, Q., and Yan, S. Network in network. | Network In Network [openalex, 1.0] |
| 10 | Szegedy, C., Liu, W., ... Going deeper with convolutions. | Going Deeper with Convolutions [openalex, 1.0; 2 versions] |

**The 2 entries that failed in run 1:**
- **MS MARCO [1]:** OpenAlex and Crossref returned it with a different first
  author, or not at all (best scores 0.75 and 0.41). **arXiv found it** with
  a perfect score. The cascade fixed this one.
- **Joulin [25]:** the PDF text says "stackaugmented" (the real title has
  "Stack-Augmented"; the hyphen was lost when the PDF line was joined). No
  source found a title close enough. This is a **bad title guess caused by
  PDF text**, not a missing paper. Semantic Scholar was not reached
  (stopped), so it is unknown whether it would have helped.

### 5 Retriever examples (2005.11401, live; passages shortened)

1. "Pre-trained neural language models have been shown to learn ... knowledge
   from data [47]" -> *Language Models as Knowledge Bases?*: 5 passages from
   4 abstract and 125 full-text passages, for example "Language models have
   many advantages over structured knowledge bases ..." and "...language
   models trained on ever growing corpora might become a viable alternative
   to traditional knowledge bases ...". **This run still showed the abstract
   twice**; that was then fixed (copies are dropped), but not re-run live.
2. "They can do so without any access to an external memory, as a
   parameterized implicit knowledge base [51, 52]" -> *How Much Knowledge Can
   You Pack Into the Parameters of a Language Model?*: "...models can
   internalize a sort of implicit 'knowledge base' after pre-training ..."
   (full text) and "...answer questions without access to any external
   context or knowledge" (abstract). Good evidence, from both sources.
3. The same sentence -> *Exploring the Limits of Transfer Learning (T5)*:
   the passages are about text-to-text tasks and word vectors; **none is
   about an implicit knowledge base**. A likely "cannot tell".
4. "...cannot easily expand or revise their memory ..." -> *The Next Decade in
   AI*: passages about computer memory and symbolic systems; weak evidence.
5. "Hybrid models that combine parametric memory with non-parametric ...
   memories [20, 26, 48]" -> *REALM*: "...memories are grounded—each memory is
   associated with a document..." and "...models that store knowledge in their
   parameters ... decide what knowledge to retrieve". Relevant.

Estimated Judge prompts: 586 to 822 tokens (limit 1,200).

### 5 Judge examples (labels proposed by Claude, not checked by a human)

| Row / case | Expected | Judge (run 2) | Comment |
|---|---|---|---|
| pilot row 23 | supported | supported (**low**) | Was "cannot tell" in run 1. The new ranking kept the evidence passage, but the model's quote "Data-Juicer features ... with over 50 built-in operators" joins two pieces with "...", so it was dropped and confidence lowered. |
| pilot row 21 | supported | supported (low) | Same "..." quote problem (Chinchilla). |
| pilot row 4 | swapped | cannot tell (high) | Right (the pilot got this one wrong). |
| live, citation 6 | (made-up false claim) | **contradicted** (high) | "The Transformer is slower to train than recurrent models" vs. quote "requiring significantly less time to train". The first real "contradicted". |
| live, citation 4 | (made-up claim) | cannot tell (high) | "Transformers were first trained on an English-German translation task": even with the full text, no clear quote. Arguably right. |

### 3 Retraction examples (live, real Crossref data)

1. DOI 10.1177/1758835919874651 -> **retracted = True**, note "retraction
   notice 10.1177/17588359211061903 (source: publisher, retraction-watch)".
   Found through Crossref's own `filter=update-type:retraction`.
2. *Deep Residual Learning for Image Recognition*, DOI 10.1109/cvpr.2016.90
   -> retracted = False (Crossref knows the DOI, no update notices).
3. *Going Deeper with Convolutions*, DOI 10.48550/arxiv.1409.4842 ->
   retracted = None, "not registered with Crossref (for example an arXiv DOI)".

### 3 Critic examples

1. Live, citation 4 (above): chosen ("cannot tell, and unused passages exist"),
   second round with 5 new full-text passages, still no real quote ->
   **first answer kept**, rounds = 2.
2. Live, the other 5 citations: not sent back (cap: 25% of 6 judged = 1).
3. Offline (fakes): a second round with a real quote replaces "cannot tell"
   by "supported"; without a quote the first answer stays; a record is never
   sent back twice (check_critic). **Only one real second round happened in
   this run**, so the Critic's real effect is not measured.

## Limits found

1. **Semantic Scholar is unusable without a key** in our runs (shared pool,
   3 give-ups in a row). A free key (1 request/second) is the likely fix.
2. **"..." in Judge quotes**: in 5 of 31 regression rows a correct quote was
   rejected because the model joined pieces with "...". This lowers
   confidence and will trigger many Critic rounds. Not changed (found on pilot rows).
3. **Retraction coverage**: 13 of 19 papers not checked, mostly because the
   Matcher chose the arXiv version (arXiv DOI). Preferring a publisher DOI
   when versions exist would help.
4. **The Critic cap rounds down**: with fewer than 4 judged citations it
   allows 0 second rounds.
5. **Full text can add noise**: some kept passages are related words, not
   evidence (example 3 above). The Judge must still say "cannot tell".
6. **PDF text errors** still break some title guesses (Joulin).
7. **Jobs live in memory**; one job runs at a time; restarting the server
   loses jobs.
8. **The duplicate-abstract fix was not re-run live**; the offline check passes.
9. Embedding model load takes about a minute the first time per process.
10. The Finder backup only handles author-year citations the rules flag as
    unclear; numbered drafts never use it.

## NOT verified

- Semantic Scholar's DOI lookup form and fields (docs pages not readable; no
  successful answer in this run).
- Crossref's type strings for corrections and expressions of concern.
- Licence terms of the open-access PDF hosts other than arXiv.
- Groq's limits for this account (only the docs table, which may be another tier).
- That any matched paper, passage or verdict is right (no human check).
- Behaviour on a real student draft or a real .docx from Word (only made-up text).

## What to check first

1. Get a free Semantic Scholar API key and decide whether to use it (it would
   be read from an environment variable; not built yet).
2. Decide on the "..." quote rule for the Judge (limit 2).
3. Read the 10 Matcher and 5 Retriever examples above.
4. Run one real draft of your own through the API and read the report.
5. Hand-check the 16 pilot "y" labels (still open since Gate 2).
