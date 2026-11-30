# Section 12 fresh test: DOI-first retraction check (all references with a DOI, year = pubdate)

The 15 retracted papers are qualifying papers 31-45 of the same seed-34 PubMed list (none used before). Positive set: 15 papers PubMed marks as 'Retracted Publication' (NCBI E-utilities, query '"Retracted Publication"[pt] AND 2016:2019[dp]', seed 34). The checker uses Crossref (which includes Retraction Watch), NOT PubMed; both go back to publisher notices, so the test is partly circular. Negative set: 15 Set B2 papers with a non-arXiv DOI, seed 35, DOI added to the reference when missing. Only the Matcher and the Retraction Checker ran (no Judge, no Groq). No code was changed after the run.

External lookups in this run: 67. Rows with an OpenAlex rate-limit stop: 2; rows where Semantic Scholar was not asked or gave up: 2.

| kind | n | matched | right paper (title) | right paper (DOI) | flagged retracted | not retracted | not checked |
|---|---|---|---|---|---|---|---|
| RETRACTED | 15 | 13 | 11 | 13 | 15 | 0 | 0 |
| NORMAL | 15 | 15 | 15 | 15 | 0 | 15 | 0 |

**Pass rule (fixed before the run):** retracted flagged >= 12/15 and normal wrongly flagged <= 1/15. Result: flagged 15/15, wrongly flagged 0/15 -> **PASS**.

## Retracted papers that were NOT flagged


## Normal papers wrongly flagged

- none

## Normal papers not checked

- none
