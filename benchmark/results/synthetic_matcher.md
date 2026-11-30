# Matcher test with made-up references (SYNTHETIC)

**These are SYNTHETIC tests, not natural data.** 30 real references from Set B (seed 31), each also with an invented title (FABRICATED) and with a changed first author and year (WRONG_DETAILS). Only the Matcher ran (no Retriever, no Judge, no Groq). Expectations were fixed before the run (UPGRADE_PLAN.md section 7). The Matcher was not changed.

External lookups: 149 in the one real run (see analysis/out/synthetic_matcher.log).

'source skipped' = at least one of the 4 sources was not asked or did not answer (here: Semantic Scholar was rate limited and then stopped; once an arXiv timeout). Then 'could not verify' rests on the sources that answered.

| kind | rows | matched | could not verify | errors | source skipped |
|---|---|---|---|---|---|
| REAL | 30 | 29 | 1 | 0 | 0 |
| FABRICATED | 30 | 0 | 30 | 0 | 30 |
| WRONG_DETAILS | 30 | 0 | 30 | 0 | 30 |

## FABRICATED references that got a match

- none

## WRONG_DETAILS: outcome and the notes the app shows

- S003 (from B005): could not verify; no author/year warning; note: "matcher: semanticscholar: rate limit, gave up after retries | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Deepseek-r1: Incentivizing reasoning capability in llms "
- S006 (from B037): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Scaling laws of rope-base"
- S009 (from B015): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Automatic chain of though"
- S012 (from B034): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Scaling laws for neural l"
- S015 (from B020): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Diverse beam search for i"
- S018 (from B042): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'The flan collection: Desi"
- S021 (from B002): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Multitask prompted traini"
- S024 (from B006): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Starcoder: may the source"
- S027 (from B040): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Lora: Low-rank adaptation"
- S030 (from B024): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'BLOOM: A 176b-parameter o"
- S033 (from B039): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Lamda: Language models fo"
- S036 (from B049): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Scaling instruction-finet"
- S039 (from B026): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Big bird: Transformers fo"
- S042 (from B046): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Training compute-optimal "
- S045 (from B018): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Delving deep into rectifi"
- S048 (from B019): could not verify; no author/year warning; note: 'matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, ar'
- S051 (from B027): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Gpt-4 technical report')"
- S054 (from B051): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'End-to-end memory network"
- S057 (from B013): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Kola: Carefully benchmark"
- S060 (from B057): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Teaching language models "
- S063 (from B030): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Understanding the difficu"
- S066 (from B028): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Network in network')"
- S069 (from B059): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'The pile: An 800gb datase"
- S072 (from B012): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Take a step back: Evoking"
- S075 (from B014): could not verify; no author/year warning; note: 'matcher: arxiv: network or server error (ReadTimeout) | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref matches well enough (best score 0.6, nee'
- S078 (from B031): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Webgpt: Browser-assisted "
- S081 (from B060): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Instructretro: Instructio"
- S084 (from B044): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Evaluating large language"
- S087 (from B045): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Language models are multi"
- S090 (from B021): could not verify; no author/year warning; note: "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; searched for: 'Dense passage retrieval f"

## REAL references that did not match

- S022 (from B006): could not verify; 'the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.75) | sources disagree: the DOI points to one paper (openalex), the title search finds another (arxiv); none was taken'
