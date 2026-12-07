# Final evaluation summary (eval-final = 26d1c0a)

- All labels are AI labels. Hand-labelling was skipped for now.
- Set A was SKIPPED. The noise repeat on Set B was SKIPPED.
- Set B was used while building the system; Set B2 is the test set.
- The system flags citations for a person to review. It accuses nobody.

## 1. Headline: Set B2, the full system

'cannot tell' counts as a flag; pass-1 labels. The never-flag baseline calls every citation fine.

**all rows** (50 rows, 50 scored)
- full system: 29 of 50 = 58.0% (95% interval 44.2% to 70.6%)
- never-flag baseline: 31 of 50 = 62.0% (95% interval 48.2% to 74.1%)
- the full system is WORSE than the baseline (29 against 31)
- flags: precision 0.474, recall 0.947 (the baseline flags nothing, so it has recall 0)

**rows where both label passes agree** (45 rows, 45 scored)
- full system: 24 of 45 = 53.3% (95% interval 39.1% to 67.1%)
- never-flag baseline: 31 of 45 = 68.9% (95% interval 54.3% to 80.5%)
- the full system is WORSE than the baseline (24 against 31)
- flags: precision 0.394, recall 0.929 (the baseline flags nothing, so it has recall 0)

Source: backend/data/cache/eval_b2/full/ (50 records). Code: eval-final = 26d1c0a.
Labels: benchmark/to_label_b2_labelled.csv.

## 2. When the system says Supported, how often do the labels agree?

- Pilot (Judge only): 16 of 17 = 94.1% (95% interval 73.0% to 99.0%)
- Set B2, full system: 11 of 12 = 91.7% (95% interval 64.6% to 98.5%)
- Set B, full system: 19 of 22 = 86.4% (95% interval 66.7% to 95.3%)

Source: pilot/judge_regression_final.csv; backend/data/cache/eval_b2/full/ (50 records); backend/data/cache/eval/full/ (59 records). Code: eval-final = 26d1c0a.

## 3. All systems: Retriever variants and the Critic

no_critic ranks passages by keywords AND meaning (hybrid); meaning_only and keyword_only use one of the two. full = no_critic plus the Critic's second look. In this test every row that qualifies gets the second look; the app allows it for at most 25% of citations.

### Set B2 ('cannot tell' = flag, pass-1 labels)

| system | scored | accuracy (95% interval) | precision | recall | F1 | errors |
|---|---|---|---|---|---|---|
| existence | 50 | 31 of 50 = 62.0% (95% interval 48.2% to 74.1%) | n/a | 0.0 | n/a | 0 |
| abstract_only | 50 | 31 of 50 = 62.0% (95% interval 48.2% to 74.1%) | 0.5 | 0.947 | 0.654 | 0 |
| no_critic | 50 | 28 of 50 = 56.0% (95% interval 42.3% to 68.8%) | 0.463 | 1.0 | 0.633 | 0 |
| full | 50 | 29 of 50 = 58.0% (95% interval 44.2% to 70.6%) | 0.474 | 0.947 | 0.632 | 0 |
| meaning_only | 50 | 30 of 50 = 60.0% (95% interval 46.2% to 72.4%) | 0.487 | 1.0 | 0.655 | 0 |
| keyword_only | 50 | 32 of 50 = 64.0% (95% interval 50.1% to 75.9%) | 0.514 | 0.947 | 0.666 | 0 |

Critic: 26 of 50 rows got a second look; it changed 3 verdicts; against no_critic it won 2 rows and lost 1.

Source: backend/data/cache/eval_b2/ (300 records). Code: eval-final = 26d1c0a.

### Set B ('cannot tell' = flag, pass-1 labels)

| system | scored | accuracy (95% interval) | precision | recall | F1 | errors |
|---|---|---|---|---|---|---|
| existence | 60 | 34 of 60 = 56.7% (95% interval 44.1% to 68.4%) | n/a | 0.0 | n/a | 0 |
| abstract_only | 50 | 32 of 50 = 64.0% (95% interval 50.1% to 75.9%) | 0.543 | 0.905 | 0.679 | 0 |
| no_critic | 50 | 38 of 50 = 76.0% (95% interval 62.6% to 85.7%) | 0.655 | 0.905 | 0.76 | 0 |
| full | 50 | 37 of 50 = 74.0% (95% interval 60.4% to 84.1%) | 0.643 | 0.857 | 0.735 | 0 |
| meaning_only | 50 | 34 of 50 = 68.0% (95% interval 54.2% to 79.2%) | 0.568 | 1.0 | 0.724 | 0 |
| keyword_only | 50 | 35 of 50 = 70.0% (95% interval 56.2% to 80.9%) | 0.607 | 0.81 | 0.694 | 0 |

Critic: 31 of 50 rows got a second look; it changed 1 verdicts; against no_critic it won 0 rows and lost 1.

Source: backend/data/cache/eval/ (355 records). Code: eval-final = 26d1c0a.

## 4. Judge on the 31 pilot rows (repeat on this version)

- all rows: 30 of 31 = 96.8% (95% interval 83.8% to 99.4%)
- 'supported' rows: 16 of 16
- 'swapped' rows: 14 of 15
- errors: 0

Source: pilot/judge_regression_final.csv. Code: eval-final = 26d1c0a.

## 5. Quote check and accuracy by the model's confidence (full system)

### Set B2
- answers with a quote that IS in the paper: 18 of 50
- answers where our check dropped a quote (not in the paper): 2
- second looks not used because they had no real quote: 21

| confidence | right / answers |
|---|---|
| high | 23 / 33 |
| medium | 5 / 16 |
| low | 1 / 1 |

Source: backend/data/cache/eval_b2/full/ (50 records). Code: eval-final = 26d1c0a.

### Set B
- answers with a quote that IS in the paper: 29 of 50
- answers where our check dropped a quote (not in the paper): 5
- second looks not used because they had no real quote: 22

| confidence | right / answers |
|---|---|
| high | 26 / 31 |
| medium | 9 / 17 |
| low | 2 / 2 |

Source: backend/data/cache/eval/full/ (59 records). Code: eval-final = 26d1c0a.

## 6. Matcher

SYNTHETIC references (30 real, 30 invented titles, 30 wrong author and year):
- REAL: matched 30 of 30; a source did not answer in 0
- FABRICATED: matched 0 of 30; a source did not answer in 0
- WRONG_DETAILS: matched 1 of 30; a source did not answer in 0

Source: benchmark/results/synthetic_matcher.csv. Code: eval-final = 26d1c0a.

Held-out reference list:
- matched: 60 of 60 = 100.0% (95% interval 94.0% to 100.0%)
- matched the right paper: 60 of 60 = 100.0% (95% interval 94.0% to 100.0%)

Source: benchmark/analysis/out/u5_heldout_evalfinal.csv. Code: eval-final = 26d1c0a.

## 7. Retraction Checker

Set C (labels come from the same Crossref data the checker uses, so this only shows that the lookup works):
- examples 60, checked 60, not checked 0
- accuracy 1.0, precision 1.0, recall 1.0, F1 1.0 (positive = retracted)

Source: benchmark/results/set_c_retraction.md. Code: eval-final = 26d1c0a.

15 papers PubMed marks as retracted and 15 normal papers, references with a DOI (a repeat of an earlier test, so not fresh any more):
- RETRACTED: flagged 15 of 15, not retracted 0, not checked 0
- NORMAL: flagged 0 of 15, not retracted 15, not checked 0

Source: benchmark/results/retraction_doi.csv. Code: eval-final = 26d1c0a.

## 8. Whole pipeline: stamps, cost and time

### Sleep paper, main run
- citations: 33
- stamps: SUPPORTED 19, NEEDS A LOOK 9, CONTRADICTED 3, COULD NOT VERIFY 2
- requests: {'groq': 9, 'external': 10}
- model tokens: 11672 (None = no model answer was needed)
- seconds: 72.7

Source: backend/data/runs/35766df781f94ed7afde911651c32b86.json. Code: eval-final = 26d1c0a.

### Repeat check (the same draft again, answers from the cache)
- stamps in the two runs: 33 and 33
- identical: yes

Source: backend/data/runs/35766df781f94ed7afde911651c32b86.json; backend/data/runs/21d7e150a3354c489384cfd459ace668.json. Code: eval-final = 26d1c0a.

### Cost of a first run with fewer saved answers (an OLDER version: cost only)
- requests: {'groq': 21, 'external': 66}
- model tokens: 25693
- seconds: 101.1

Source: backend/data/runs/8196cb1b506845959f8fa50f72fafcf2.json (made before eval-final, so its verdicts are not reported).

### Demo draft (made-up TEST references)
NOT FOUND

Source: backend/data/runs/demo_run_not_found.json (MISSING). Code: eval-final = 26d1c0a.

### Seconds per agent step (demo run, from the server log)
NOT RUN

Source: backend/data/server_log_demo.txt (MISSING). Code: eval-final = 26d1c0a.

## 9. Finder: the rule that skips table text and fragments (development data)

- Set B: 60 rows, flagged 9
- table ids flagged: 9 of 9
- Set A claims (v2): 98 rows, flagged 0
- Set A all pairs: 200 rows, flagged 0
- All citing sentences of the development papers (papers.json, cache only)

Source: benchmark/analysis/out/u1_evalfinal.txt. Code: eval-final = 26d1c0a.

## 10. Model tokens in the saved evaluation records (totals)

| set | system | examples | input tokens | output tokens | estimated only |
|---|---|---|---|---|---|
| Set B2 | abstract_only | 50 | 36941 | 16997 | 0 |
| Set B2 | no_critic | 50 | 40537 | 19373 | 0 |
| Set B2 | full | 50 | 63177 | 29790 | 0 |
| Set B | abstract_only | 50 | 37129 | 18126 | 0 |
| Set B | no_critic | 50 | 43059 | 23008 | 0 |
| Set B | full | 50 | 70929 | 34808 | 0 |

'full' includes the tokens of no_critic (the same first answer).

Source: backend/data/cache/eval_b2/ (300 records); backend/data/cache/eval/ (355 records). Code: eval-final = 26d1c0a.

## Known limits

- All labels (pilot, Set B, Set B2) are AI labels. No person has checked them.
- Contradicted accuracy is not measured: there are no 'contradicted' labels.
- A quote joined with "..." can come from two different sentences.
- A sentence with citations in separate brackets is judged as a whole.
- Papers without any abstract or open text stay 'Needs a look'.
- Books are mostly not recognised: only some publisher words, an edition or an ISBN mark a book; other books come out as 'could not verify'.
