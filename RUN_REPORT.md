# RUN_REPORT.md: long run, steps 4 to 8 (2026-11-27)

Written by Claude Code at the end of one unattended run. Choices and the
documentation that was checked are in DECISIONS.md. **No result here was
checked by a human.**

## Status per part

| Part | Step | Status | Checks |
|---|---|---|---|
| 0 | 4 Finder | DONE | check_finder 31/31, check_skeleton 8/8; 4 real papers identical to before |
| 1 | 5 Matcher | DONE | check_matcher 9/9 offline; live: 23 of 25 matched, 2 could not verify, 0 errors |
| 2 | 6 Retriever | DONE WITH PROBLEMS | check_retriever 7/7 offline; live: 15 of 15 had an abstract. Problem: passage trimming lost the evidence in 1 regression row (see below) |
| 3 | 7 Judge | DONE | check_judge 9/9 offline (fake model); regression 30/31 = 96.8% (pilot: 29/31) |
| 4 | 8 Graph | DONE | check_graph 4/4 offline (all fakes); live 3-citation draft gave the expected results |

No step needed more than one fix round. Nothing was marked NEEDS REVIEW or FAILED.

## Budget used (from backend/data/run_budget.json)

| | Used | Limit |
|---|---|---|
| Groq requests (every request counted, incl. retries) | 34 (regression 32, end-to-end run 2) | 150 |
| External requests (OpenAlex) | 27 (Matcher live 25, end-to-end run 2; Retriever 0, all cached) | 400 |
| Rate-limit give-ups | 0 | 3 in a row stops a service |

No service was stopped. The offline checks use a separate temporary budget file.

## Commits of this run (local only, nothing pushed)

`step 4: finder`, `step 5: matcher`, `step 6: retriever`, `step 7: judge`,
`step 8: graph`. Commit 1 also contains the earlier uncommitted work (folder
rename, pilot, skeleton), because it was never committed before.

## Read these by hand first

### 10 Matcher examples (2005.11401, reference text -> OpenAlex title)

| # | Reference (start) | Matched title | Score |
|---|---|---|---|
| 1 | [47] Petroni et al. Language models as knowledge bases? | Language Models as Knowledge Bases? | 1.0 |
| 2 | [51] Raffel et al. Exploring the limits of transfer learning ... | Exploring the Limits of Transfer Learning with a Unified Text-to-Text Transformer | 1.0 |
| 3 | [20] Guu et al. REALM: Retrieval-augmented language model pre-training | REALM: Retrieval-Augmented Language Model Pre-Training | 1.0 |
| 4 | [64] Weston et al. Memory networks | Memory Networks | 1.0 |
| 5 | [55] Sukhbaatar et al. End-to-end memory networks | End-To-End Memory Networks | 1.0 |
| 6 | [25] Joulin and Mikolov. Inferring algorithmic patterns with stackaugmented recurrent nets | could not verify (best score 0.38) | - |
| 7 | [1] Bajaj et al. MS MARCO: A Human Generated MAchine Reading COmprehension Dataset | could not verify (best score 0.75) | - |
| 8 | [23] Johnson et al. Billion-scale similarity search with gpus (2017) | Billion-Scale Similarity Search with GPUs (note: year differs by more than one) | 0.85 |
| 9 | [28] Kingma and Ba. Adam: A method for stochastic optimization | Adam: A Method for Stochastic Optimization (2 versions found) | 1.0 |
| 10 | [37] Malkov and Yashunin. Efficient and robust approximate nearest neighbor search ... | Efficient and Robust Approximate Nearest Neighbor Search Using Hierarchical Navigable Small World Graphs (note: year differs) | 0.85 |

The titles in 1-5 and 9 agree with the reference text word for word (case
aside). Rows 8 and 10 agree in title but not in year: please check that the
right version was chosen. Rows 6 and 7 are real papers that the Matcher could
not confirm. Row 6 is probably a PDF word-join ("stackaugmented") or the paper
is missing from OpenAlex; row 7 probably has a different first author in
OpenAlex. Neither was checked.

### 5 Judge examples from the regression (pilot rows, labels by Claude, not checked)

| Row | Expected | Judge | Comment |
|---|---|---|---|
| 23 | supported | **cannot tell (high)** | WRONG. The Data-Juicer abstract does say "over 50 built-in operators", but the Retriever kept 4 of 5 passages and dropped exactly that one. A Retriever problem, not a Judge problem. |
| 4 | swapped | cannot tell (high) | Right now; wrong in the pilot (model said supported). |
| 7 | supported | supported (high) | Counted right, but the quote "EAE's entity representations are learned directly from text." is weak evidence. GATE2_REPORT.md already called this label doubtful. |
| 19 | supported | supported (low) | The model's quote was not found in the passages, so it was dropped and the confidence lowered. The dropped quote was not saved in this run (later runs show it in the note). |
| 2 | swapped | cannot tell (high) | A typical swapped pair: the wrong abstract does not mention the claim. |

Results file: pilot/judge_regression_results.csv. Score with the pilot's rules:
the pilot's `score_results` was used. Structured output failed on 1 of 31 rows
(pilot: 18 of 31), probably because of strict JSON-schema mode.

### End-to-end run (made-up draft, backend/citecheck/check_graph.py)

1. Transformer sentence -> "Attention Is All You Need" (arXiv DOI version),
   supported, high, quote "based solely on attention mechanisms, dispensing
   with recurrence and convolutions entirely".
2. Residual learning sentence -> "Deep Residual Learning for Image
   Recognition" (DOI 10.1109/cvpr.2016.90), supported, high.
3. Made-up TEST reference -> could not verify (best score 0.3).

## Limits found

1. **Retriever trimming can drop the evidence** (regression row 23). At most 4
   passages are kept, ranked by shared words. Simple fix to consider: send the
   whole abstract when it is short (most are under 300 words).
2. **Confidence says little.** 28 of 31 answers were "high", including the
   wrong one. A Critic that only re-checks "low" cases would not catch row 23.
3. **"contradicted" was never produced or tested on real data.**
4. **Matcher uses OpenAlex only**; papers missing there, or with a different
   first author, become "could not verify" (2 of 25 in the live check).
5. **Matcher ignores the venue**, and "within one year" can pick a different
   version of a paper (preprint vs. journal).
6. **The abstract is the only evidence**; no open full text.
7. **Abstracts can be missing** in OpenAlex (docs: about 40-55% of works lack
   one). All 15 tested papers had one, but they are famous CS papers.
8. **The regression is the same 31 easy pilot rows**, with labels proposed by
   Claude; 96.8% is not the accuracy on real drafts.
9. **Parallel branches can repeat a request** when two cite the same reference.
10. Finder limits from step 4 still apply (PDF table text in sentences, some
    citation forms only noted, numbered drafts with two reference lists only noted).

## NOT verified

- Groq's limits for THIS account (the docs table may be the Developer tier).
- OpenAlex's daily budget without a key, and whether `retry-after` is sent on 429.
- That every "matched" paper is the right one (no human check).
- That the pilot labels are right (proposed by Claude).
- Behaviour on a real student draft pasted from Word (only made-up test text).

## What to check first

1. Read the 10 Matcher examples above, especially rows 8 and 10 (year differs).
2. Decide on the Retriever trimming (limit 1) before building the Critic.
3. Hand-check the 16 "y" pilot labels (still open from Gate 2).
4. Run one real draft of your own through `run_pipeline` and read every record.
