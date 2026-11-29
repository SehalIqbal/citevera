# Error analysis of the citation verification system

Date: 2026-11-30. All numbers come from saved results and caches, plus one small
diagnostic run with a different model (section 9). The scripts are in
`benchmark/analysis/` (`phase1.py`, `claim_scope.py`, `retraction_reasons.py`,
`phase2_model.py`, `phase2_compare.py`), and their outputs are in `benchmark/analysis/out/`.

**Labels:**

- **Set B:** AI labels (one blind AI pass, compared with a second AI pass, 90%
  agreement). No human has checked them.
- **Set A:** automatic labels ("by construction"), not checked by a human.
- "Accuracy" uses the main table's rule: "cannot tell" counts as a flag, for both
  the gold label and the verdict.

Every statement is marked:

- **[M] measured:** counted by a script, or read directly from code.
- **[R] my reading:** judged by reading text; not a verified label.
- **[I] inferred:** a conclusion drawn from measured facts.
- **not verified:** not measured at all.

## 1. Summary

| Agent | Status | Main evidence |
|---|---|---|
| Finder | weak | Table/fragment rows: 4/9 correct vs 43/51 for the rest [M]. 42/60 claims still hold other works' citation markers [M]. |
| Matcher | working on Set B (circular check) | Same paper as the labellers on 60/60 [M]. Never tested on made-up references [M]. |
| Retriever | not independently tested | The labellers saw no_critic's exact passages (60/60) [M], so Set B cannot score it fairly [I]. |
| Judge | weak (main error source) | 13 errors on Set B (47/60 = 0.783) [M]. All 32 "cannot tell" verdicts are the model's own; no safety rule fired [M]. |
| Critic | weak (net harm on Set B, small n) | Set B: 4 changes, 1 right, 3 wrong [M]. Set A: 3 changes, 2 right, 1 wrong [M]. |
| Retraction Checker | lookup works; coverage not verified | Set C 60/60, but circular [M]. Not part of the evaluated systems; the cache replay could check only 2/74 Set A rows and 0/60 Set B rows [M]. |
| Reporter | not tested on the benchmark | Unit check with fake records only ([check_api.py:104](../backend/citecheck/check_api.py#L104)) [M]. |

## 2. Finder

| Measure (Set B, 60 rows) | Value |
|---|---|
| Claim narrowed (claim_checked differs from the sentence) | 26 rows [M] |
| Table/fragment rows (TABLE_FRAGMENT_IDS) | 9 rows; 5 of them also narrowed (B028, B029, B032, B033, B060) [M] |
| no_critic accuracy, table/fragment rows | 4/9 = 0.444 [M] |
| no_critic accuracy, other rows | 43/51 = 0.843 [M] |
| no_critic accuracy, narrowed rows | 21/26 = 0.808 [M] |
| no_critic accuracy, whole sentence | 26/34 = 0.765 [M] |
| Claim still holds markers of OTHER works | 42/60 rows; errors 10/42 = 24% [M] |
| Claim holds only its own marker | 16/60 rows; errors 3/16 = 19% [M] |
| Claim has no numbered marker (author-year) | 2 rows, 0 errors [M] |

**Why narrowing misses many cases [M, code]:** the clause is cut only at "," and ";"
outside brackets ([judge.py:50-63](../backend/citecheck/judge.py#L50-L63)).

- A sentence such as "multimodal [525] and multilingual tasks [526]" (B045) has no
  comma, so the whole sentence is checked.
- A group citation such as [957–960] (B048) stays in one clause by design.

The gap of 24% vs 19% is small and n = 16 is small: the narrowing gap is a weak
signal, not proof [I].

**Not verified:** whether the Finder pairs each sentence with the right reference.
Set B has no gold for that, and the Finder has only unit checks (check_finder,
check_finder_backup).

## 3. Matcher

- **Same paper as the labellers [M]:** the matched title equals the labellers'
  matched_title on 60/60 rows.
- **Title fits the reference text [M]:** the matched title is a substring of the
  cited_reference on 58/60 rows, after lower case with letters and digits only. The
  2 others (B016, B029) have title word overlap 1.0. They fail only because the
  matched title contains HTML tags (`<i>Did Aristotle Use a Laptop?</i>`).
  So the title fits on 60/60.
- **No DOI [M]:** 49/60 matched papers have no DOI in the saved record, and 2 have
  an arXiv DOI. The Set B CSV has matched_doi filled on 11/60.
- **Circular check [I]:** Set B was built from this same Matcher's output. "60/60
  same paper" shows the Matcher is consistent; it does not show it is accurate.
- **Not tested [M]:** Set B has 0 "paper not found" rows, and every system's
  "could not verify" rate is 0.0. The rejection path (threshold 0.80 on score and on
  title similarity, [matcher.py:10](../backend/citecheck/matcher.py#L10)) is tested
  only with fake search results
  ([check_matcher.py:82-110](../backend/citecheck/check_matcher.py#L82-L110)).

## 4. Retriever

no_critic saw exactly the labellers' passages on 60/60 rows [M]. This means:

- The Set B labels were made on no_critic's own evidence. For no_critic, Set B
  measures only the Judge, not the Retriever [I].
- The comparison below is **biased in favour of no_critic** [I]. A gold label says
  what the labeller saw in no_critic's passages. Another system with different
  passages can be right about its own passages and still "disagree with gold".

Rows where a system's verdict differs from no_critic (Set B) [M]:

| System | Differs | Only the system matches gold | Only no_critic matches gold |
|---|---|---|---|
| abstract_only | 12 | 3 (B005, B033, B044) | 9 |
| full | 4 | 1 (B033) | 3 (B006, B036, B040) |
| meaning_only | 16 | 3 (B005, B033, B050) | 13 |
| keyword_only | 13 | 3 (B005, B015, B050) | 10 |

**Not verified:** whether hybrid ranking really finds better passages than meaning-only
or keyword-only ranking. A fair test needs labels made on each system's own passages,
or a gold "evidence passage" per row.

## 5. Judge

### 5.1 The 13 no_critic errors on Set B [M]

The Judge has **no "reason" field**: its schema is label, quote and confidence only
([judge.py:137-141](../backend/citecheck/judge.py#L137-L141)). The "labeller note"
column is the AI labeller's note, not the Judge's reason.

| id | gold | verdict | conf. | Judge quote (short) | labeller note | table | narrowed |
|---|---|---|---|---|---|---|---|
| B005 | cannot tell | supported | high | "Unlike conventional test-time computation scaling approaches ... uses fewer tokens ..." | Token efficiency mentioned; performance gain not stated | no | no |
| B015 | supported | cannot tell | high | "Auto-CoT leverages LLMs with the "Let's think step by step" prompt ..." | Auto-CoT uses "Let's think step by step" | no | no |
| B018 | supported | cannot tell | medium | none | Table 5: PReLU 24.27 / 7.38 | yes | no |
| B023 | supported | cannot tell | medium | none | token efficiency compared with test-time scaling | no | no |
| B028 | supported | cannot tell | low | none | NIN with dropout: 8.81% | yes | yes |
| B029 | cannot tell | supported | high | "StrategyQA, a question answering (QA) benchmark ..." | Table row; sub-task cell unclear | yes | yes |
| B030 | supported | cannot tell | medium | none | new initialization, faster convergence | no | yes |
| B033 | supported | cannot tell | high | none | complexity as selection criterion | yes | yes |
| B044 | supported | cannot tell | medium | "We release the HumanEval dataset ..." | Table row; HumanEval | yes | no |
| B045 | supported | cannot tell | high | none | CoT applied to multilingual reasoning | no | no |
| B048 | cannot tell | supported | high | "Other works leveraged iterative prompting ... Re3 ... RecurrentGPT" | iterative prompting described; "proven viable" not shown | no | yes |
| B050 | supported | cannot tell | medium | "We introduce Codex, a GPT language model fine-tuned on ... GitHub" | Codex fine-tuned on GitHub, July 2021 | no | no |
| B059 | supported | cannot tell | high | "825.18 GiB English text dataset ... 22 diverse ... datasets" | 825 GiB, 22 subsets; source types not all shown | no | no |

Error direction [M]: 10 rows are gold "supported" but flagged, and 3 are gold "cannot
tell" but "supported" (B005, B029, B048).

### 5.2 Cause counts for the 13 errors

Each error gets one main cause. The table and narrowing columns are measured; the
grouping is **my reading [R]**.

| Cause | Count | Rows |
|---|---|---|
| Claim is a table/fragment, not a sentence | 5 | B018, B028, B029, B033, B044 |
| Judge stricter than the labeller on partial or detailed support | 4 | B023, B030, B050, B059 |
| Claim also covers another work's part (not narrowed: no comma) | 2 | B015, B045 |
| Judge more lenient than the labeller | 2 | B005, B048 |

Two labels look arguable to me [R]:

- **B059:** the labeller's own note says the source types are "not all shown".
- **B050:** "July 2021" is not in the Judge's quote.

So some of the "Judge stricter" errors may be label errors. **Not verified:** no human
check has been done.

### 5.3 Where a verdict can change after the model answers [M, code]

- [judge.py:268-271](../backend/citecheck/judge.py#L268-L271): no passages → "cannot
  tell" without asking the model.
- [judge.py:168-184](../backend/citecheck/judge.py#L168-L184): the plain-text fallback
  reads the label from free text when structured output fails.
- [judge.py:248-250](../backend/citecheck/judge.py#L248-L250): an unreadable label →
  no verdict (an error).
- [judge.py:253-255](../backend/citecheck/judge.py#L253-L255): a quote that is not
  found in the passages ([quote_is_real, 219-236](../backend/citecheck/judge.py#L219-L236))
  is dropped, and the confidence goes down one step.
- [judge.py:256-258](../backend/citecheck/judge.py#L256-L258): "contradicted" without a
  real quote → "cannot tell". This is the **only rule that changes the label**.
- [judge.py:259-261](../backend/citecheck/judge.py#L259-L261): "supported" without a
  quote keeps its label, but the confidence goes down.
- [critic.py:88-99](../backend/citecheck/critic.py#L88-L99): the Critic replaces the
  verdict only when its second answer has a real quote.

### 5.4 Where "cannot tell" comes from [M]

The eval cache **does not keep the raw model output**. It keeps the checked verdict,
quote, confidence and notes, and each rule above writes a note. abstract_only keeps
no record at all, so the source of its verdicts is not kept.

| Set, system | "cannot tell" | From the rule | From "no passages" | From the model | Quotes dropped | Fallback used |
|---|---|---|---|---|---|---|
| B no_critic | 32 | 0 | 0 | 32 | 0 | 0 |
| B full | 30 | 0 | 0 | 30 | 0 | 0 |
| B meaning_only | 43 | 0 | 0 | 43 | 0 | 0 |
| B keyword_only | 35 | 0 | 0 | 35 | 0 | 0 |
| A no_critic | 58 | 0 | 0 | 58 | 0 | 0 |
| A full | 55 | 0 | 0 | 55 | 0 | 0 |
| A meaning_only | 59 | 0 | 0 | 59 | 0 | 0 |
| A keyword_only | 56 | 0 | 0 | 56 | 0 | 0 |

The high "cannot tell" rate is the model's own choice, not a side effect of the safety
rules [I, from the zero note counts].

## 6. Critic (full vs no_critic) [M]

| Set | Second rounds | Verdict changed | Changed to correct | Changed to wrong | Kinds |
|---|---|---|---|---|---|
| B (60) | 34 | 4 | 1 (B033) | 3 (B006, B036, B040) | cannot tell → supported 3; supported → cannot tell 1 |
| A (74) | 45 | 3 | 2 (A0133, A0199) | 1 (A0023) | cannot tell → supported 2; cannot tell → contradicted 1 |

- **Cost [M]:** on Set B, full used 82,843 input tokens against 51,295 for no_critic
  (+61%) (set_b.md).
- **Net effect [M]:** −2 correct on Set B and +1 on Set A. With 7 changes in total, the
  sign of the effect is not reliable [I].
- **Bias [I]:** the Set B "changed to wrong" count is biased against the Critic too,
  because the Critic's new passages are not the passages the labellers saw (section 4).

## 7. Retraction Checker

- **Set C [M]:** 60/60 checked; accuracy, precision, recall and F1 all 1.0. The gold
  labels come from the same Crossref data, so this shows the lookup works, not that
  the data is complete.
- **Not in the evaluation [M]:** the evaluated systems never call the Retraction
  Checker. I replayed it from the Crossref cache only, with real web requests blocked
  (`retraction_reasons.py`).

| | Set A (74) | Set B (60) |
|---|---|---|
| Matched paper has a normal DOI | 18 | 9 |
| arXiv DOI | 27 | 2 |
| No DOI | 29 | 49 |
| Checked from the cache (all "not retracted") | 2 | 0 |
| Not checked: no DOI | 29 | 3 |
| Not checked: DOI not registered with Crossref | 13 | 1 |
| Not checked: answer not in the cache (ConnectionError raised by the replay) | 30 | 56 |
| "could not verify" verdicts, all systems | 0 | 0 |

On Set B, 49 papers have no DOI, but only 3 end as "no DOI". The checker first searches
Crossref by title for a published version
([retraction_checker.py:88-93](../backend/citecheck/retraction_checker.py#L88-L93)), and
those title searches were never cached [M].

So the 56 Set B and 30 Set A "not checked" rows are cache-only ConnectionErrors, not
real results. **Retraction coverage on real citations is not verified.**

## 8. Slices and Set A false alarms

### 8.1 no_critic accuracy by slice (Set B) [M]

| Slice | Accuracy |
|---|---|
| Source 2303.18223 (the survey) | 38/47 = 0.809 |
| Other 5 source papers | 9/13 = 0.692 |
| Claim ≤ 24.5 words (median) | 25/30 = 0.833 |
| Claim > 24.5 words | 22/30 = 0.733 |
| Multi-citation (narrowed) | 21/26 = 0.808 |
| Single citation (whole sentence) | 26/34 = 0.765 |
| Gold "supported" | 24/34 = 0.706 |
| Gold "cannot tell" | 23/26 = 0.885 |

- Claim length runs from 5 to 1000 words. The longest claims are table rows [M].
- 47/60 rows come from one survey. Results may not generalize to other drafts [I].

### 8.2 Set A: 10 no_critic false alarms, read by me [R, not verified]

no_critic has 23 false alarms on Set A a_claims_both: gold "supported (assumed)" but
flagged, all as "cannot tell" [M]. I sampled 10 with `random.Random(0)`: A0027, A0061,
A0069, A0077, A0085, A0113, A0121, A0133, A0137 and A0199 [M].

I read each sentence against the passages the system saw:

| id | My reading |
|---|---|
| A0061 | "hallucinations" not in the passages: the assumed label looks too strong |
| A0085 | residual-vector encoding not in the passages (abstract only): too strong |
| A0113 | "shortcut branch" not mentioned: too strong |
| A0121 | the sentence describes the citing paper's own network: too strong |
| A0137 | background citation ("attempts to improve" Krizhevsky): too strong |
| A0027 | dilation and sublinear paths shown, O(log_k n) not stated: partial |
| A0077 | SOTA on generation shown, "outperforms T5" not stated: partial |
| A0199 | the method fits, but "UEOP" and "significant advancement" are not stated: partial (the Critic later turned it into "supported") |
| A0069 | passage 4 states the periodic MIPS index refresh during pre-training: system wrong |
| A0133 | passages 1-3 state standardization on the output and sparser activations: system wrong (the Critic later fixed it) |

**Tally [R]:** in 5/10 the assumed label looks wrong, in 3/10 it is partial or
arguable, and in 2/10 the system looks wrong. This supports the earlier note that Set A
labels are often too strong [I]. It is one reader's judgement, not a verified label.

## 9. Model effect (diagnostic, Judge only)

**What was run:**

- The same Judge prompt and safety rules (`judge.ask` + `judge.check_answer`), the
  same claim (claim_checked) and the labellers' fixed passages, on all 60 Set B rows.
- The model was `openai/gpt-oss-20b`, set as a process environment variable;
  backend/.env was not touched.
- The baseline is gpt-oss-120b's no_critic answers, which used exactly these
  passages (60/60).
- This is a diagnostic, not an evaluation result. Nothing in benchmark/results/ was
  written.

**Groq calls [M]:** 64 in total (721 → 785). That is 1 availability probe plus 63 Judge
requests; one row needed the plain-text fallback. The first run stopped at row 16 on a
network error (APIConnectionError) and was resumed with the same command.

| Model (Judge only, same passages) | n | Accuracy | Precision | Recall | F1 | "cannot tell" |
|---|---|---|---|---|---|---|
| gpt-oss-120b | 60 | 0.783 | 0.697 | 0.885 | 0.78 | 32 |
| gpt-oss-20b | 60 | 0.733 | 0.632 | 0.923 | 0.75 | 36 |
| gpt-oss-120b, no table rows | 51 | 0.843 | 0.769 | 0.909 | 0.833 | 25 |
| gpt-oss-20b, no table rows | 51 | 0.765 | 0.667 | 0.909 | 0.769 | 29 |

How the 13 errors change [M]:

- **Errors in both models (8):** B015, B018, B023, B028, B030, B044, B045, B059.
- **Fixed by 20b (5):** B005, B029, B033, B048, B050.
- **New errors with 20b (8):** B002, B010, B017, B032, B038, B040, B043, B054.
- The two models give the same verdict on 46/60 rows.
- With 20b, a safety rule changed the raw label on 0 rows. Quotes were dropped on 5
  rows (B026, B027, B028, B047, B059).
- 20b gave one "contradicted" (B044, a table row) with a quote that is really in the
  passages.

**Reading [I]:**

- The smaller model is worse overall (−0.05 accuracy).
- The 8 errors that persist are mostly table rows and partial-support or arguable
  labels. This suggests that part of the error comes from the inputs and the labels,
  not from model size.
- Only two models were compared on 60 rows. Other models were not tried, and
  qwen/qwen3.8-27b was not tested.

## 10. Not tested

- **Made-up citations:** Set B has 0 "paper not found" rows, Set A has none, and every
  system's "could not verify" rate is 0.0. The Matcher's rejection path has unit checks
  only [M].
- **Contradictions:** Set B has 0 gold "contradicted" rows [M]. Set A's only
  "contradicted" verdicts are few: A0174 in no_critic and full, and A0023, A0027 or
  A0045 in some other systems [M]. Set B has 3 "contradicted" verdicts over all
  systems, with no gold "contradicted" row to match [M]. Contradiction detection is
  not verified.
- **Finder pairing accuracy** (right sentence ↔ right reference): not verified.
- **Retriever quality on its own:** not verified (section 4).
- **Retraction coverage on real drafts:** not verified (section 7).
- **Reporter and dashboard on benchmark output:** not verified (unit checks only).
- **Set B labels:** AI labels, no human check. Not verified.
- **Non-numbered (author-year) drafts:** only 2 Set B rows [M].

## 11. Improvement options (ranked; none implemented)

Ranking: strongest evidence and lowest cost first. "Effect" is unknown unless measured.

1. **Detect table rows and text fragments in the Finder**, and report them as "not a
   sentence, not checked" instead of judging them.
   - Evidence: 5/13 errors; accuracy 4/9 vs 43/51 on the other rows [M].
   - Expected effect: on the 51 non-table rows, no_critic is at 0.843 [M]. The effect
     on new drafts is unknown.
   - Risk: a rule built on Set B's 9 rows may overfit, and it may skip real claims. It
     must be tested on rows not used to design it.
   - Cost: small code, no Groq calls to build; a re-run to measure.
2. **Human check of the Set B labels**, at least the 13 error rows and the 11 "unsure"
   rows.
   - Evidence: labels are AI only; B050 and B059 look arguable [R].
   - Expected effect on the score: unknown.
   - Risk: none to the system. It must be reported as a separate human-labelled
     result, because DECISIONS.md fixes "no label change after results".
   - Cost: about 1-2 hours of human time (estimate).
3. **Narrow the claim at more points** (for example "and", "while", or around each
   marker).
   - Evidence: 42/60 claims hold other works' markers, with error rate 10/42 = 24% vs
     3/16 = 19% [M]; B015 and B045 are direct cases [R].
   - Expected effect: unknown (the gap is small).
   - Risk: a clause cut too short loses its meaning.
   - Cost: small code; a re-run of about 60-120 Groq calls per system.
4. **Turn the Critic off by default, or make it stricter.**
   - Evidence: Set B net −2, Set A net +1, +61% input tokens on Set B [M].
   - Expected effect: unknown (7 changes in total).
   - Risk: losing real fixes such as A0133.
   - Cost: a setting, no new code.
5. **Model choice for the Judge: keep gpt-oss-120b.**
   - Evidence: gpt-oss-20b scored 0.733 vs 0.783 on the same passages, and 8 of the 13
     errors stay with both models [M].
   - Expected effect of a bigger or different model: unknown (not tested).
   - Risk: model names and limits change (not verified).
   - Cost: one setting plus a re-run.
6. **Build missing test sets:** made-up references, real contradicted citations, and
   real retracted papers cited in drafts.
   - Evidence: section 10.
   - Expected effect: measures what is untested today; does not change the score.
   - Risk: building them by hand takes care.
   - Cost: medium (human work); few Groq calls.
7. **Run the Retraction Checker inside the evaluation**, so that the coverage is
   measured.
   - Evidence: section 7.
   - Expected effect: coverage becomes known.
   - Risk: Crossref rate limits.
   - Cost: small code; external calls only.
8. **Save the raw model answer in the eval cache.**
   - Evidence: section 5.4 had to rely on notes.
   - Expected effect: better debugging.
   - Risk: none.
   - Cost: small.
9. **Give the Judge a "partially supported" outcome**, or clearer rules for partial
   support.
   - Evidence: 6/13 errors are about partial support (4 strict, 2 lenient) [R].
   - Expected effect: unknown.
   - Risk: high: tuning the prompt on Set B overfits to these labels. It needs a fresh
     test set.
   - Cost: a prompt change plus a full re-run.
10. **Strip HTML tags from matched titles** (B016, B029).
    - Evidence: section 3.
    - Expected effect: display only.
    - Risk: none.
    - Cost: tiny.
