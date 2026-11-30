# Retraction Checker on real retracted papers

Positive set: 15 papers PubMed marks as 'Retracted Publication' (NCBI E-utilities, query '"Retracted Publication"[pt] AND 2016:2019[dp]', seed 34). The checker uses Crossref (which includes Retraction Watch), NOT PubMed; both go back to publisher notices, so the test is partly circular. Negative set: 15 Set B papers. Only the Matcher and the Retraction Checker ran (no Judge, no Groq). No code was changed after the run.

External lookups in this run: 108.

| kind | n | matched | right paper | flagged retracted | not retracted | not checked |
|---|---|---|---|---|---|---|
| RETRACTED | 15 | 10 | 6 | 10 | 0 | 5 |
| NORMAL | 15 | 15 | 14 | 0 | 7 | 8 |

**Pass rule (fixed before the run):** retracted flagged >= 12/15 and normal wrongly flagged <= 1/15. Result: flagged 10/15, wrongly flagged 0/15 -> **FAIL**.

## Retracted papers that were NOT flagged

- R01 (PMID 31272696, DOI in reference: yes): matched no (right paper no), not checked; notes: 'the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.68) | matcher: openalex: rate limit, gave up after retries | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in openalex, crossref, arxiv matches wel'
- R02 (PMID 28151028, DOI in reference: no): matched no (right paper no), not checked; notes: "matcher: openalex: rate limit, gave up after retries | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | found a paper with this title in crossref ('RETRACTED ARTICLE: The Association of Interleukin-16 Gene Polymorphisms with IL-16 Serum Levels and Risk of "
- R06 (PMID 31382841, DOI in reference: no): matched no (right paper no), not checked; notes: "matcher: openalex: rate limit, gave up after retries | matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits) | no paper in crossref, arxiv matches well enough (best score 0.13, needed 0.8; searched for: 'Kivlighan DM')"
- R07 (PMID 27852510, DOI in reference: yes): matched no (right paper no), not checked; notes: 'the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.75) | sources disagree: the DOI points to one paper (openalex), the title search finds another (crossref); none was taken'
- R09 (PMID 27913892, DOI in reference: yes): matched no (right paper no), not checked; notes: 'the DOI in the entry points to a paper that does not match the reference well (openalex, score 0.72) | sources disagree: the DOI points to one paper (openalex), the title search finds another (crossref); none was taken'

## Normal papers wrongly flagged

- none

## Normal papers not checked

- N08 (B049): matched yes; 'retraction not checked: the DOI 10.48550/arxiv.2210.11416 is not registered with Crossref (for example an arXiv DOI)'
- N09 (B039): matched yes; 'retraction not checked: the DOI 10.48550/arxiv.2201.08239 is not registered with Crossref (for example an arXiv DOI)'
- N10 (B059): matched yes; 'retraction not checked: the DOI 10.48550/arxiv.2101.00027 is not registered with Crossref (for example an arXiv DOI)'
- N11 (B056): matched yes; 'retraction not checked: the matched paper has no DOI'
- N12 (B058): matched yes; 'retraction not checked: the DOI 10.48550/arxiv.2103.14659 is not registered with Crossref (for example an arXiv DOI)'
- N13 (B009): matched yes; 'retraction not checked: the DOI 10.48550/arxiv.2205.10625 is not registered with Crossref (for example an arXiv DOI)'
- N14 (B030): matched yes; 'retraction not checked: the matched paper has no DOI'
- N15 (B044): matched yes; 'retraction not checked: the DOI 10.48550/arxiv.2107.03374 is not registered with Crossref (for example an arXiv DOI)'
