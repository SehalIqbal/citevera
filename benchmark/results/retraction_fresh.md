# FRESH retraction retest (section 11, after the Matcher fixes)

The 15 retracted papers are the NEXT qualifying ones in the same seed-34 PubMed list (none from section 10). Positive set: 15 papers PubMed marks as 'Retracted Publication' (NCBI E-utilities, query '"Retracted Publication"[pt] AND 2016:2019[dp]', seed 34). The checker uses Crossref (which includes Retraction Watch), NOT PubMed; both go back to publisher notices, so the test is partly circular. Negative set: 15 Set B2 papers with a non-arXiv DOI. Only the Matcher and the Retraction Checker ran (no Judge, no Groq). No code was changed after the run.

External lookups in this run: 113. Rows with an OpenAlex rate-limit stop: 3; rows where Semantic Scholar was not asked or gave up: 3.

| kind | n | matched | right paper (title) | right paper (DOI) | flagged retracted | not retracted | not checked |
|---|---|---|---|---|---|---|---|
| RETRACTED | 15 | 11 | 6 | 11 | 11 | 0 | 4 |
| NORMAL | 15 | 15 | 15 | 15 | 0 | 15 | 0 |

**Pass rule (fixed before the run):** retracted flagged >= 12/15 and normal wrongly flagged <= 1/15. Result: flagged 11/15, wrongly flagged 0/15 -> **FAIL**.

## Retracted papers that were NOT flagged

- F11 (PMID 31613169, DOI in reference: yes): matched no (right paper no), not checked; notes: "the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.78) | matcher: openalex: rate limit, gave up after retries | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | found a paper with this title in crossref ('Tempo"
- F13 (PMID 30966761, DOI in reference: yes): matched no (right paper no), not checked; notes: 'the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.53) | matcher: openalex: rate limit, gave up after retries | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches wel'
- F14 (PMID 31525149, DOI in reference: no): matched no (right paper no), not checked; notes: "matcher: openalex: rate limit, gave up after retries | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | found a paper with this title in crossref ('Retraction: Dynamic changes in arterial pressure following high cervical transection in the decerebrate rat'"
- F15 (PMID 31415720, DOI in reference: yes): matched no (right paper no), not checked; notes: 'the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.59) | sources disagree: the DOI points to one paper (openalex), the title search finds another (crossref); none was taken'

## Normal papers wrongly flagged

- none

## Normal papers not checked

- none
