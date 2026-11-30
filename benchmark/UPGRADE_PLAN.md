# Upgrade plan (after v1-baseline)

The code before any upgrade is tagged `v1-baseline` (commit b2fa1e1, local tag).
The evidence for each upgrade is in [ERROR_ANALYSIS.md](ERROR_ANALYSIS.md).

## 1. Rules: development set and test set

| Set | Role | Rule |
|---|---|---|
| Set B (60 rows, to_label_labelled.csv) | **DEVELOPMENT** | May be used to design, debug and compare upgrades, as often as needed. |
| Set B2 (to_label_b2.csv) | **TEST** | Must **not** be used for any design decision: no reading its rows to tune rules, prompts, thresholds or passage counts. |

Rules for the test set:

1. **Labels first.** B2 is labelled before any system is run on it. Labels are
   frozen after that; no label is changed after results.
2. **Version first.** Each final system version is fixed (git tag) before it is
   run on B2.
3. **Each final version is run on B2 once.** That includes v1-baseline itself, so
   the comparison is on the same rows. A version that crashes may be re-run only
   to finish the run, never to get better numbers.
4. **Report every B2 run**, good or bad, with the version tag.
5. **Scoring is the same as for Set B.** "cannot tell" is counted both ways, plus a
   "same passages as the labellers" subset.
6. **Set A** stays a secondary set (automatic labels, often too strong; see
   ERROR_ANALYSIS.md section 8.2).

## 2. How Set B2 was built

The rules below were fixed before any B2 row was seen
([build_set_b2.py](build_set_b2.py)):

- **Papers:** 5 NEW arXiv papers, none of them in papers.json. They come from a
  fixed query (cs.CL, July–December 2023; Set B used January–June 2023), in a
  shuffled order with a fixed seed.
- **arXiv check:** every arXiv id was checked with the arXiv API (id_list) before
  use.
- **Citation style:** only papers that the Finder reads as numbered style.
- **Natural sentences:** at most 400 characters and no long-sentence note. These
  are the same two rules as `single_citation_records` in build_benchmark.py.
- **At most 10 rows per paper.** Set B had 47 of 60 rows from one survey.
- **Same building method as Set B:** Finder → Matcher → Retriever (v1-baseline
  code), and the labels are left empty. No Judge or other system was run on B2.

**What the build did (2026-11-30, three runs, logs in analysis/out/b2_build*.log):**

- **Papers used:**

  | arXiv id | Title | Rows |
  |---|---|---|
  | 2307.00920 | Node-weighted Graph Convolutional Network for Depression Detection in Transcribed Clinical Interviews | 10 |
  | 2307.00759 | Multilingual Contextual Adapters To Improve Custom Word Recognition In Low-resource Languages | 10 |
  | 2307.00381 | Effective Matching of Patients to Clinical Trials using Entity Extraction and Neural Re-ranking | 10 |
  | 2307.01214 | Automatic Counterfactual Augmentation for Robust Text Classification Based on Word-Group Search | 10 |
  | 2307.00453 | Don't Stop Self-Supervision: Accent Adaptation of Speech Representations via Residual Adapters | 10 |

  That gives 50 rows. All ids were confirmed by the arXiv API, none is in papers.json,
  and 48 of the 50 rows have a DOI.
- **Runs 1 and 2** used 2307.00610 in place of 2307.00453 and gave only 41 rows,
  because 2307.00610 yielded 1 row.
  - On 9 of its 15 references, the Matcher said "could not find a title in the
    reference entry". These include very well-known papers (BERT, Adam). The paper
    uses a reference format without quotes around titles.
  - This is a **Matcher weakness for that reference format**. It is not tested
    anywhere, and B2 cannot test it either, because unmatched references are left
    out by the build method.
- **Rule added after run 1:** "a paper with fewer than 8 rows is skipped". It is a
  count rule only; no row content was used. Run 3 then took the next paper in the
  fixed order (2307.00453). The 40 rows of the other 4 papers are the same in run 1
  and run 3.
- **Query window:** the query returns its first 100 results in date order, so all 5
  papers are from early July 2023 (cs.CL).
- **Of the 20 papers tried:** 17 were skipped because the Finder did not read them as
  numbered style (0 usable sentences). 2 had too few usable sentences (2307.02377: 13,
  2307.05329: 7), and 1 had too few rows (2307.00610).

**Known limits of B2:**

- **Passages:** the evidence passages come from the v1 Retriever. A labeller who
  sees them gives labels that fit v1's passages best, the same bias as Set B
  (ERROR_ANALYSIS.md section 4). This favours v1-baseline and any version that keeps
  the same passages. U4 (more or other passages) must therefore also be reported on
  the "same passages" subset, and that bias must be stated.
- **Few table rows:** because of the 400-character rule, B2 has few or no table
  rows. U1's gain on B2 will be small by design. U1 is mainly checked by its effect
  on Set B and by a check that it does not drop real B2 sentences.
- **Labels:** whoever labels B2 (AI or human) must be reported. A human check is
  preferred (ERROR_ANALYSIS.md section 11, option 2).

### Set B2 labels

- **File:** [to_label_b2_labelled.csv](to_label_b2_labelled.csv), a copy of
  to_label_b2.csv:
  - label_person_1 = pass 1 ([labels_b2_pass1.csv](labels_b2_pass1.csv));
  - label_person_2 = pass 2 ([labels_b2_pass2.csv](labels_b2_pass2.csv));
  - notes = the pass 1 notes.
- **Who labelled:** both passes are **AI labels**, from two separate Claude
  sessions. Neither pass is a human label. Both were made blind, before any system
  was run on B2.
- **Working label:** pass 1 is the working (gold) label.
- **Pass 2 bias:** the pass 2 prompt favoured "supported" for partial support.
- **Agreement:**
  - 45/50 = 90.0%, Cohen's kappa 0.776.
  - The 5 rows that differ are B2-004, B2-025, B2-039, B2-043 and B2-047. In each
    of them, pass 1 says "cannot tell" and pass 2 says "supported".
  - Label counts: pass 1 has 31 supported and 19 cannot tell; pass 2 has 36
    supported and 14 cannot tell. Neither pass has any "contradicted" or "paper
    not found".
- **Reporting:** B2 results are reported on all 50 rows **and** on the 45 rows where
  both passes agree.
- **Frozen:** no label is changed after results.

## 3. The upgrades

Each upgrade is a separate change with its own check. Each is measured on Set B
(development) first. Only the final combination is tagged and run on B2.

### U1. Table and fragment detection (Finder)

- **Change:** recognise table rows and text fragments (for example many numbers,
  "Table N", no verb or sentence end). Report them as "not a sentence, not checked"
  instead of judging them.
- **Evidence:**
  - 5 of the 13 no_critic errors are table/fragment rows (B018, B028, B029, B033,
    B044).
  - no_critic accuracy is 4/9 on those rows vs 43/51 on the others.
  - Without the 9 rows, no_critic scores 0.843 (ERROR_ANALYSIS.md sections 2 and 5.2).
- **Expected effect:** fewer flags on rows that are not real claims. The effect on
  new drafts is unknown.
- **Risk:** the rule is designed on 9 Set B rows and may overfit, or it may skip
  real claims. How skipped rows are scored must be decided **before** running: count
  them as "not checked" and report them separately, not as correct.
- **Cost:** code only, no Groq calls to build.

### U2. Claim cutting (Finder / Judge clause)

- **Change:** cut the claim around this citation at more points than "," and ";".
  For example: "and", "while", "whereas", or the words between this marker and the
  next one.
- **Evidence:**
  - 42/60 Set B claims still hold other works' markers; error rate 10/42 = 24% vs
    3/16 = 19% for claims with only their own marker.
  - B015 and B045 are direct cases (ERROR_ANALYSIS.md sections 2 and 5.2).
  - Today the cut is made only at "," and ";"
    ([judge.py:50-63](../backend/citecheck/judge.py#L50-L63)).
- **Expected effect:** unknown; the measured gap is small.
- **Risk:** a cut that is too short loses meaning ("[525] and multilingual tasks").
  Set B's claim_checked is fixed in the file, so U2 needs a Set B run that re-cuts
  the claim, and the labels may then fit less well.
- **Cost:** small code; one Set B run (about 60–120 Groq calls per system).

### U3. "Partly supported" answer (Judge), counted as a flag

- **Change:** add the Judge label "partly supported": the passages support part of
  the claim but not all of it. **In scoring it counts as a flag (positive)**, like
  "cannot tell" in the main table. The dashboard shows it as "please check".
- **Evidence:**
  - 6 of the 13 errors are about partial support: 4 where the Judge is stricter
    than the label (B023, B030, B050, B059) and 2 where it is more lenient (B005,
    B048). This grouping is my reading, not verified (section 5.2).
  - In the Set A reading, 3/10 false alarms were "partial" (A0027, A0077, A0199;
    section 8.2, a reading only).
- **Expected effect:** unknown. Because it counts as a flag, it can only reduce
  errors where the Judge said "supported" on partial evidence (B005, B048). It
  cannot fix the "stricter" errors unless their gold label is also "partly
  supported".
- **Risk:**
  - High: a prompt change tuned on Set B overfits to Set B's AI labels.
  - Set B's gold labels have no "partly supported" value; adding it to gold would
    be a label change, which is not allowed. On Set B, "partly supported" is scored
    as a flag against the existing labels.
  - B2 labelling must decide before labelling whether "partly supported" is a
    label value.
- **Cost:** a prompt and schema change (judge.py Verdict, reporter, dashboard), plus
  a full Set B run.

### U4. Reasoning effort and number of passages (Judge input)

- **Change:**
  - try the model's reasoning effort setting (low / medium / high);
  - try the number of passages sent to the Judge: today TOP_PASSAGES = 5, at most
    70 words each, prompt limit 1200 tokens
    ([retriever.py:159-161](../backend/citecheck/retriever.py#L159-L161)).
- **Evidence:**
  - The model effect is real but limited: gpt-oss-20b scored 0.733 vs 0.783 for
    gpt-oss-120b on the same passages, and 8 of the 13 errors stay with both models
    (section 9).
  - The Critic, which adds 5 more passages, changed only 4 Set B verdicts (1 right,
    3 wrong) for +61% input tokens (section 6).
  - Whether more passages help is **not measured**.
- **Expected effect:** unknown.
- **Risk:**
  - The reasoning effort setting for gpt-oss on Groq, its token cost and its rate
    limits were **not verified**; the code does not pass such a setting today.
  - More passages means more tokens per call. The free tier is small (about 8K
    tokens per minute, not verified for our account).
  - More passages also means passages the labellers did not see (bias, section 2).
- **Cost:** a setting plus Set B runs per setting (about 60–120 Groq calls each).
  Test at most 2–3 settings, to keep Set B from being overfitted too.

### U5. Title extraction for references without quotes (Matcher)

- **Change:** find the title in a reference entry even when the title is not in
  quotes (for example "Authors. Title. Venue, year."). Today the Matcher can say
  "could not find a title in the reference entry" for such entries.
- **Evidence:**
  - 9 of the 15 references of 2307.00610 had no title found, including very
    well-known papers (BERT, Adam). That paper gave only 1 B2 row and was skipped
    (section 2, build logs in analysis/out/b2_build*.log).
  - This weakness is not measured anywhere else.
- **Where it is tested:** on 2307.00610's references and on Set B (to check that
  nothing that matched before now fails). **Never on B2:** B2 left out unmatched
  references by design, so it cannot show this effect, and it stays the test set.
- **Expected effect:** fewer "could not verify" results on drafts with this
  reference format. The size is unknown.
- **Risk:** a looser title rule may pick the wrong text as the title and match the
  wrong paper. The similarity threshold must stay unchanged.
- **Cost:** code only; Matcher lookups (external calls), no Groq calls.

## 4. Order of work (updated 2026-11-30)

Done:

- B2 labelled (labels frozen).
- U1, Parts 1 and 2 (table/fragment rows "not checked").
- U4a (Judge reasoning effort "high"): result in section 5, **not adopted**.

Next, in this order:

1. **U5** (title extraction for references without quotes). It is checked on
   2307.00610 and Set B, never on B2.
2. Choose the final combination using Set B only, and tag it (for example
   `v2-final`).
3. **B2, old vs new, each once:** run v1-baseline on B2 once and the final version
   on B2 once. Report both side by side, on all 50 rows and on the 45 rows where
   both label passes agree.

Optional (only if time allows):

- **U2** (claim cutting) and **U3** ("partly supported").
- Both are weak to measure on Set B:
  - the gold labels were made on the v1 claim cuts (claim_checked), so a new cut
    no longer fits them;
  - the gold labels have no "partly supported" value, and adding one would be a
    label change.

The order changed from the earlier plan (U1 → U2 → U3 → U4, with v1 on B2 as
step 2). The B2 runs are now at the end, and the v1 run stays exactly once.

## 5. U4a: Judge reasoning effort "high" (rule fixed BEFORE the run, 2026-11-30)

- **Setup:**
  - only no_critic, on Set B (development);
  - the SAME matched paper and passages as the v1 no_critic answers, so only the
    Judge setting changes;
  - the 9 "not checked" rows are not judged (U1).
- **Decision rule (fixed now, not changed after the results):** adopt "high" only
  if, on the 51 checked rows, **wins − losses ≥ 4** AND **cost per row ≤ 2× v1**.
  Otherwise keep the default.
  - win = high right and v1 wrong; loss = v1 right and high wrong;
  - "cannot tell" counts as a flag.
- **Cost measure (fixed now):** total tokens per row (input + output, as reported by
  the API), on the same rows. prices.json has no prices, so tokens stand in for
  cost. Time per row is reported, but it is not part of the rule.

**Result (2026-11-30, Set B only):**

- **Run:**
  - `evaluate.py --set b --systems no_critic --judge-effort high --multi-key --max-calls 150`;
  - 52 Groq requests, 523 s, no 429 stops;
  - 51 rows judged, and 51 of 51 had the same passages as v1 and the labellers.
- **Scores** (`cannot tell` = flag; [analysis/u4a_compare.py](analysis/u4a_compare.py),
  output in analysis/out/u4a_compare.txt):

  | system | rows | n | accuracy | precision | recall | F1 |
  |---|---|---|---|---|---|---|
  | v1 no_critic | checked | 51 | 0.843 | 0.769 | 0.909 | 0.833 |
  | effort high | checked | 51 | 0.784 | 0.667 | 1.0 | 0.8 |
  | v1 no_critic | all 60 | 60 | 0.783 | 0.697 | 0.885 | 0.78 |
  | effort high | all 60 (the 9 not-checked rows keep the v1 answer) | 60 | 0.733 | 0.625 | 0.962 | 0.758 |

- **Paired, checked rows:** high wins 3 (B005, B048, B050) and loses 6 (B002, B034,
  B047, B049, B051, B054), so the net is −3. B014 changes from contradicted to
  cannot tell, which gives the same score.
  - 9 of the 10 changes are "→ cannot tell": high is stricter.
- **Cost:**
  - tokens per row 1913 vs 1129 (1.69×); output tokens 1120 vs 334;
  - Judge time 10.2 s per row on average (v1 time not saved).
- **Decision (rule fixed before the run):** net −3 < 4, so **keep the default**
  (no reasoning_effort sent). The 1.69× cost would have been allowed.
- **Limits:**
  - Set B gold labels are AI labels made on v1's passages.
  - One run only, so the run-to-run spread is not measured.

## 6. U3b: Judge scope rule, prompt variant J2 (rule fixed BEFORE the run, 2026-11-30)

- **J2 = the v1 prompt plus ONE rule** (written before any row was looked at; no
  second variant, no edits after the run):
  > Judge only the part of the sentence that the citation is for. If the cited
  > paper's passages support that part, answer supported, even if other parts of
  > the sentence are the citing paper's own work or are cited elsewhere. Answer
  > cannot tell only if the passages do not show the cited part.
- **Setup:**
  - process setting JUDGE_PROMPT=scope; the default prompt is unchanged;
  - only no_critic, on the 51 checked Set B rows;
  - the same paper and passages as v1;
  - separate cache and results name.
- **Noise first:** re-run v1 (default prompt and settings) on the same 51 rows into
  a separate cache. The number of verdicts that differ from the saved v1 answers
  is the run-to-run noise.
- **Decision rule (fixed now, not changed after the results):** adopt J2 only if,
  on the 51 checked rows:
  - wins − losses ≥ 4 (win = J2 right and v1 wrong; loss = the other way round);
  - AND recall ≥ 0.85 (gold flag, "cannot tell" = flag);
  - AND tokens per row ≤ 1.5× v1.
  - Otherwise keep the default prompt.

**Result (2026-11-30, Set B only, 51 checked rows):**

- **Runs:**
  - `evaluate.py --set b --systems no_critic --rerun-v1 --multi-key` and the same with
    `--judge-prompt scope`;
  - 51 Groq requests each, about 510 s each, no 429 stops;
  - same passages as v1: 51 of 51.
- **Scores** (`cannot tell` = flag; [analysis/u3b_compare.py](analysis/u3b_compare.py),
  output in analysis/out/u3b_compare.txt):

  | system | n | accuracy | precision | recall | F1 |
  |---|---|---|---|---|---|
  | v1 no_critic (saved) | 51 | 0.843 | 0.769 | 0.909 | 0.833 |
  | v1 re-run (noise) | 51 | 0.843 | 0.769 | 0.909 | 0.833 |
  | J2 scope | 51 | 0.843 | 0.818 | 0.818 | 0.818 |

- **Noise:** with the same prompt, passages and settings, **4 of 51 verdicts
  differ** (B002, B005, B014, B050): 2 better, 2 worse, so the accuracy is the same.
- **J2 against v1:** 6 rows changed.
  - wins 3 (B015, B045, B050), losses 3 (B002, B006, B021), net 0;
  - B002 and B050 also change in the noise run.
- **Cost:** tokens per row 1227 vs 1129 (1.09×).
- **Decision (rule fixed before the run):** net 0 < 4 and recall 0.818 < 0.85, so
  **keep the default prompt.** The cost would have been allowed.
- **What the noise means for earlier results:** a change of a few rows is within
  run-to-run noise on this set. The U4a result (net −3) is also of that size, so
  "high is worse" is not proven either; only "high is not clearly better" is.

## 7. Made-up citation test for the Matcher (SYNTHETIC; expectations fixed BEFORE the run, 2026-11-30)

- **Data:** benchmark/synthetic_refs.csv, 90 rows, all SYNTHETIC tests and not natural
  data.
  - 30 unique cited references are taken from the Set B rows (development set),
    seed **31**.
  - Only references whose text holds the matched title and a year can be used:
    50 of the 53 unique ones.
- **Kinds:**
  - **REAL:** the reference unchanged (control).
  - **FABRICATED:** the same authors, year and venue style, but a title I invented
    (realistic, not a real paper as far as I know; written by hand, no Groq). Any
    DOI or URL is removed, because it would point to the real paper.
  - **WRONG_DETAILS:** the real title, but the first author's surname is changed to
    another name and every year outside the title is shifted by −4. Any DOI or URL
    is removed.
- **Expected outcomes:**
  - REAL should match.
  - FABRICATED should give "could not verify".
  - WRONG_DETAILS should either not match, or match with a visible warning about the
    author or year.
  - From the scoring rule (0.6 title + 0.25 author + 0.15 year, accept at ≥ 0.80):
    a wrong author and a wrong year give at most 0.60, so we expect
    "could not verify" for WRONG_DETAILS.
- **Only the Matcher runs** (matcher.match_record, the same code the app uses): no
  Retriever, no Judge, no Groq. The Matcher is NOT changed for this test.

**Result (2026-11-30, SYNTHETIC; [results/synthetic_matcher.md](results/synthetic_matcher.md)):**

| kind | rows | matched | could not verify | errors | a source skipped |
|---|---|---|---|---|---|
| REAL | 30 | 29 | 1 | 0 | 0 |
| FABRICATED | 30 | 0 | 30 | 0 | 30 |
| WRONG_DETAILS | 30 | 0 | 30 | 0 | 30 |

- **FABRICATED:** 0 of 30 matched, as expected.
  - OpenAlex, Crossref and arXiv answered for every row.
  - Best scores ranged from 0.27 to 0.77. The closest was S089 (0.77), because the
    real authors and year add 0.40 by themselves; the title rule (similarity ≥ 0.80)
    is what stops it.
- **WRONG_DETAILS:** 0 of 30 matched, as expected. The best score was always 0.60:
  the title was found, but the author and year did not fit.
  - The app shows **no** author or year warning. The note only says "no paper in
    openalex, crossref, arxiv matches well enough (best score 0.6, needed 0.8; …)".
    A reader cannot tell that the title was found and the details were wrong.
- **REAL:** 29 of 30 matched. S022 (StarCoder, arXiv DOI 10.48550/arXiv.2305.06161)
  gave "could not verify": the DOI paper scored 0.75, and then "sources disagree"
  (OpenAlex vs arXiv). This is a real Matcher weakness for arXiv DOIs (1 case).
- **Limit:** Semantic Scholar was rate limited at the start (we have no key) and then
  stopped. So "could not verify" for FABRICATED and WRONG_DETAILS rests on 3 of 4
  sources, and no Semantic Scholar result is tested here.
- **Possible upgrade (not done, the Matcher was not changed):** when the title
  matches well but the author or year does not, say so in the note.

## 8. U5: finding the title in references without quotes (plan fixed BEFORE code changes, 2026-11-30)

- **Development data (used to design the fix):**
  - (a) the 15 references of arXiv 2307.00610: natural data, and today a title is
    found in only 6 of 15. These are the references of its usable numbered
    sentences (`build_set_b2.candidates`). The paper was skipped for B2, so it is not
    B2 data.
  - (b) the 30 REAL references of the synthetic test (seed 31), each rewritten in 3
    other styles = 90 references:
    - unquoted "Authors. Title. Venue, Year.";
    - APA "Authors (Year). Title. Venue.";
    - Springer "Authors: Title. In: Venue (Year)".
- **Held-out data** (run ONCE, after the fix, and not used to design it): the
  OTHER 20 unique Set B references.
  - These are the 50 usable references (title and year in the text) minus the 30
    synthetic ones; that leaves exactly 20, so all 20 are used. They are taken in the
    order of a shuffle with seed **32**.
  - Each is written in the same 3 styles = 60 references.
- **Metrics:**
  - title found = the share of references where guess_title gives a title;
  - right match = the share whose matched paper has exactly the same title (letters
    and digits) as the Set B matched title (for 2307.00610: the title written in the
    reference).
- **Rules for the fix:**
  - simple, readable rules in matcher.guess_title, with a comment for each style;
  - the 0.80 thresholds are NOT changed;
  - the held-out references and the 2307.00610 titles are not used in the rules.
- **Pass rule (fixed now):** on the held-out data, the right-match rate must rise by
  **at least 15 points** over the current Matcher, AND no held-out reference that
  matched before may stop matching.
- **Safety checks (all must hold):**
  - the synthetic test again: FABRICATED 0/30 matched, WRONG_DETAILS 0/30, REAL at
    least 29/30;
  - every Set B row that matched before keeps the same matched title;
  - all checks and pytest pass.
- **Separate product step (not about accuracy):** when the title fits well (≥ 0.80)
  but the author or year does not, add a clear note. The verdicts do not change.

**U5 result (2026-11-30). PASSED. Details in analysis/out/u5_final_runs.log and u5_*.csv.**

- **Note on the plan:** the natural 2307.00610 references give 5 of 15 titles today,
  not 6 as the plan said. The B2 build counted citing sentences; here I count the 15
  unique references.

| data | style | n | title found before → after | right match before → after |
|---|---|---|---|---|
| dev | natural (2307.00610) | 15 | 5 → 15 | 1 → 11 |
| dev | unquoted | 30 | 30 → 30 | 28 → 28 |
| dev | APA | 30 | 28 → 28 | 26 → 28 |
| dev | Springer | 30 | 10 → 30 | 0 → 26 |
| dev | all | 105 | 73 → 103 | 55 (52%) → 93 (89%) |
| **held-out** (run once) | unquoted / APA / Springer | 20 / 20 / 20 | 20/20/3 → 20/20/20 | 20/20/0 → 20/20/20 |
| **held-out** | all | 60 | 43 → 60 | **40 (67%) → 60 (100%)** |

- **Pass rule:** the held-out right-match rate rose by **+33 points** (needed +15),
  and 0 references that matched before stopped matching. **PASS.**
  - The held-out baseline table was seen before the fix (it is needed for the
    rule), but no held-out row was used to design the rules.
- **Safety checks (all hold):**
  - synthetic: REAL 29/30, FABRICATED 0/30, WRONG_DETAILS 0/30 matched (the same as
    before);
  - Set B: 51/53 matched, 0 lost, 0 changed to another paper; no guessed Set B title
    changed;
  - all checks 152/152 and pytest 24 passed.
- **Development references that still fail (12):**
  - N005: the right paper WAS found ("Check-Worthiness" vs "checkworthiness"); the
    metric is strict about letters.
  - N006, N008: CEUR workshop papers that the sources do not have well (best scores
    0.34 and 0.54).
  - N009: the index title and year differ ("Opinion Mining …", 2023).
  - D001, D003, D049, D051: the author is an organisation (DeepSeek-AI, OpenAI) and
    does not match the paper's author list (score 0.75).
  - D023, D024, D029, D030: errors in MY style rewriting ("H. d." for "de Vries",
    "al, e." for "et al.", a left-over "!”"), not in the Matcher.
- **Product note:** when a title fits (≥ 0.80) but is not accepted, the note now says
  "found a paper with this title in <source> ('<title>', <year>), but the first
  author [and the year] in the reference do[es] not fit; please check the
  reference". This appears on all 30 WRONG_DETAILS rows, and the verdicts did not
  change.
  - A first version named a different paper once (S003, title similarity 0.80). It
    was fixed by taking the best-fitting title; all 30 notes now name a paper with
    title similarity 1.0.

## 9. v2-final and the ONE run on B2 (written BEFORE any B2 run, 2026-11-30)

- **v2-final** = the current code:
  - U1 (table/fragment rows "not checked") and U5 (titles without quotes, plus the
    title-found note);
  - Judge defaults: no reasoning_effort sent, the default prompt;
  - the Critic as it is.
  - The Judge effort and prompt variants (U4a, U3b) are NOT part of it; they were
    not adopted.
- **No code change after the B2 run.** Any bug found is reported, not fixed silently.
- **B2 headline:**
  - "cannot tell" = flag; the six systems as for Set B; working labels = pass 1
    (label_person_1).
  - Reported on all 50 rows and on the 45 rows where both label passes agree.
  - Also reported: paired wins and losses between systems, and a 95% Wilson
    interval for accuracy.
  - This is ONE run. The run-to-run noise measured on Set B is about 4 of 51
    verdicts (section 6).
- **Why old vs new is not run on B2:**
  - B2 holds only references that the v1 Matcher matched (the build left out
    unmatched ones), so U5 cannot change anything there.
  - Because of the 400-character rule, B2 has almost no table rows, so U1 cannot
    change much either.
  - Instead, an offline check compares v1-baseline and v2 on all 50 B2 rows: the
    guessed title of each reference and the table/fragment flag. If none differ,
    v1 and v2 give the same inputs on B2, and one run stands for both. If any
    differ, we stop.

**B2 result (one run, 2026-11-30; v2-final = tag at 1362c44).**

- **Inputs:** the offline check found 0 of 50 rows where v1-baseline and v2 differ in
  the guessed title or the table flag, so this run stands for v1 and v2 alike on B2.
- **Run:** `evaluate.py --set b2 --multi-key --max-calls 330`, all six systems.
  - 225 Groq requests (940 → 1165; cap 1300, not raised) and 6 external lookups;
  - 3076 s, no 429 stops, no errors, no partial run.
- **Tables:** [results/set_b2.md](results/set_b2.md) and
  [analysis/out/b2_compare.txt](analysis/out/b2_compare.txt). "cannot tell" = flag,
  pass-1 labels:

  | system | B2 all 50: accuracy (95% Wilson) | B2 45 agreed: accuracy (95% Wilson) | B2 F1 (50) | Set B 51 checked: accuracy (95% Wilson) |
  |---|---|---|---|---|
  | existence | 0.62 (0.48–0.74) | 0.689 (0.54–0.81) | n/a | 0.569 (0.43–0.70) |
  | abstract_only | 0.68 (0.54–0.79) | 0.644 (0.50–0.77) | 0.704 | 0.706 (0.57–0.81) |
  | no_critic | 0.62 (0.48–0.74) | 0.60 (0.46–0.73) | 0.654 | 0.843 (0.72–0.92) |
  | full | 0.60 (0.46–0.72) | 0.578 (0.43–0.71) | 0.63 | 0.784 (0.65–0.88) |
  | meaning_only | 0.58 (0.44–0.71) | 0.556 (0.41–0.69) | 0.632 | 0.647 (0.51–0.76) |
  | keyword_only | 0.62 (0.48–0.74) | 0.60 (0.46–0.73) | 0.642 | 0.725 (0.59–0.83) |

- **What it shows (measured):**
  - On B2, no_critic is NOT better than "existence", which never flags: 0.62 vs
    0.62, with 18 wins and 18 losses between them.
  - Its "cannot tell" rate is 72%, while the pass-1 labels have 38% "cannot tell".
    No_critic has 19 wrong rows; 18 of them are "cannot tell" where BOTH label
    passes say "supported". Recall is high (0.947) and precision low (0.50).
  - Against no_critic: abstract_only wins 4 and loses 1, full wins 0 and loses 1,
    meaning_only 0 and 2, keyword_only 3 and 3. All are within the noise of about
    4/51.
  - Same passages as the labellers: no_critic 50/50, full 24/50, meaning_only 11/50,
    abstract_only 5/50, keyword_only 5/50.
  - The Set B and B2 intervals for no_critic do not overlap (0.72–0.92 vs
    0.48–0.74). The Set B score did not carry over.
- **A reading, not verified:**
  - 7 of the 18 misses are tool, method or component citations by their pass-1 note
    (AdamW, Optuna, ESPnet, TF-IDF, BERT, HuBERT, Whisper). There the labeller judged
    only the cited part, while the Judge judged the whole sentence. 10 of the 18 are
    marked unsure in pass 1.
  - This is the scope problem that J2 (U3b) was meant to address. J2 was not adopted
    on Set B (net 0), and nothing is changed after this run.
  - The labels are AI labels on B2, and the same AI wrote the system's design notes,
    so a human check is the next honest step.
- **One run only;** the Set B noise is about 4/51 verdicts.

## 10. Retraction Checker on real retracted papers (plan fixed BEFORE the run, 2026-11-30)

- **What the checker uses:** Crossref's REST API (`/works/{doi}` and
  `filter=updates:{doi}`), which INCLUDES the Retraction Watch database. So a test
  built from Retraction Watch would be circular.
- **Positive set, 15 retracted papers:**
  - Source: **PubMed**, publication type "Retracted Publication", fetched with the
    NCBI E-utilities (esearch + esummary). NLM indexers assign that type; it does not
    come from Crossref's data.
  - The test is still **partly circular**: both PubMed and Crossref go back to the
    publisher's retraction notice.
  - Fixed query: `"Retracted Publication"[pt] AND 2016:2019[dp]`, first 100 PMIDs,
    shuffled with seed **34**. The first 15 that have a DOI, a title and at least one
    author are taken.
  - Every title, author list, year, journal and DOI is copied from the PubMed record;
    nothing is invented.
- **Negative set, 15 normal papers:** unique Set B references (development set) with
  a non-arXiv DOI in the labellers' match, shuffled with seed 34; the first 15 are
  taken.
  - The reference is used as written in the paper (natural). Arxiv DOIs are left out
    because the checker cannot check them, so "not flagged" would mean nothing.
- **References for the 15 retracted papers:** normal style
  "A. Surname, B. Surname, and C. Surname. Title. Journal, Year." The 8 with an even
  position in the sample also get "doi: <DOI>"; the other 7 are title-only.
- **Run:** ONLY the Matcher and the Retraction Checker (the same code as the app); no
  Retriever, no Judge, no Groq. No code change after the run.
- **Pass rule:** retracted papers flagged ≥ 12 of 15 (80%) AND normal papers wrongly
  flagged ≤ 1 of 15.
  - A retracted paper that is not matched, or not checked, counts as missed.
- **Amendment (before any checker run, after building the data):**
  - Set B has only 8 unique references with a non-arXiv DOI (of 53: 43 have no DOI
    in the labellers' match, 2 have an arXiv DOI).
  - The negative set is therefore those 8 plus 7 more Set B references (seed 34)
    from the other 45.
  - For those 7, the checker may still find a DOI through the Matcher or through its
    published-version search, or it may answer "not checked".
  - "Not checked" negatives are reported on their own: they cannot be wrongly
    flagged, but they do not test the checker either.
  - The pass rule is unchanged.

**Result (one run, 2026-11-30): FAIL.** [results/retraction_real.md](results/retraction_real.md)

| kind | n | matched | matched to the exact PubMed / Set B DOI | flagged retracted | checked, not retracted | not checked |
|---|---|---|---|---|---|---|
| RETRACTED | 15 | 10 | 10 | **10** | 0 | 5 |
| NORMAL | 15 | 15 | 15 | **0** | 7 | 8 |

- **Pass rule:** retracted flagged 10/15 < 12 → **FAIL**. Normal papers wrongly
  flagged: 0/15, but only 7 normal papers could really be checked; 8 have an arXiv
  DOI or no DOI.
- **The checker itself:** it flagged 10 of the 10 retracted papers that were matched,
  each with a publisher / Retraction Watch notice from Crossref. All 5 misses happen
  BEFORE the checker: the Matcher did not match the reference.
- **"Right paper"** in the results file counts exact titles: 6/10 and 14/15. The
  index titles carry "RETRACTED:" labels and `<i>` tags. By DOI, all 25 matches are
  the right paper.
- **Why the 5 were missed** (from the notes):
  - **R02, R07, R09: wrong year in MY reference.** I copied PubMed's `pubdate` (the
    print date), not the online date that authors cite: 2023 vs 2017, 2025 vs 2016,
    2020 vs 2016. The value was copied from PubMed, not invented, but it was the
    wrong field.
  - **R01:** the Matcher cut the title at "vs." ("A test of the variability vs"), a
    title-guess weakness.
  - **R02:** the guessed title starts with "et al. The Association …", a title-guess
    weakness in "…, et al. Title." references.
  - **R06:** my formatting of "Kivlighan DM Jr" gave "J. r. Kivlighan DM", and the
    title guess became "Kivlighan DM" (my data error).
  - **R07, R09:** the index titles carry "WITHDRAWN:" / "RETRACTED ARTICLE:", which
    lowers the title score; then "sources disagree" (OpenAlex DOI vs Crossref title
    search).
  - **R01, R02, R06:** OpenAlex was rate limited ("gave up after retries");
    Semantic Scholar was stopped.
- **Not done** (no code change after the run):
  - a fix for the "vs." and "et al." title cuts;
  - removing "RETRACTED:"-style labels before comparing titles;
  - a second, separately planned run that uses PubMed's online date.

## 11. Three Matcher fixes, then a FRESH retraction retest (plan fixed BEFORE any code change, 2026-11-30)

- **Section 10 stays recorded as FAIL (10/15).** This is a new, separate test.
- **Fixes (nothing else; no threshold changes):**
  - a) `guess_title` must not cut a title at "vs." or "v.", and must not start a title
    with "et al.".
  - b) When titles are COMPARED, leading labels are ignored ("RETRACTED:",
    "RETRACTED ARTICLE:", "WITHDRAWN:", "Retracted:") and so are `<i>` tags. This is
    for the comparison only; the original title stays in the output.
- **Safety checks (pass rules; if one fails, stop before the retest):**
  - Set B (53 unique references) and B2 (41 unique references): the same matched or
    not, and the same matched title, as before the fixes;
  - U5 dev and held-out: right matches not fewer, per style, and no reference lost;
  - synthetic: FABRICATED 0/30 and WRONG_DETAILS 0/30 still not matched, REAL at
    least 29/30;
  - all offline checks and pytest pass.
- **Fresh retest:**
  - 15 NEW retracted papers: the next qualifying papers (a DOI, a title, an author)
    in the same seed-34 shuffle of the same PubMed list, after the 15 used in
    section 10. None of those 15 is used again.
  - The year in the reference: PubMed **epubdate** for positions 1–8, **pubdate**
    for positions 9–15 (declared now, chosen by position). If a paper has no
    epubdate, its pubdate is used and this is reported.
  - DOI in the reference for odd positions (1, 3, …, 15 = 8 papers); title-only for
    the other 7.
  - The author formatting bug is fixed in the test builder: a suffix such as "Jr"
    must not become an initial.
  - Normals: 15 references with a non-arXiv DOI from Set B2 (35 qualify; seed 34).
    "Not checked" is reported separately.
- **Run:** Matcher + Retraction Checker only, once. No code change after the run.
  The OpenAlex and Semantic Scholar rate-limit counts are reported.
- **Pass rule:** retracted flagged ≥ 12/15 AND normal wrongly flagged ≤ 1/15.

**Section 11 result (2026-11-30). Fixes made; safety checks PASSED; fresh retest FAIL (11/15).**

- **Safety checks** (before the retest, all held; analysis/out/s11_safety.log):
  - Set B 51/53 matched, B2 41/41: none lost, none changed to another paper;
  - U5 dev 93/105 and held-out 60/60 right, the same per style;
  - synthetic: FABRICATED 0/30, WRONG_DETAILS 0/30, REAL 29/30;
  - offline checks 154/154, pytest 24 passed.
- **Fresh retest** ([results/retraction_fresh.md](results/retraction_fresh.md)): 113
  external lookups, 1962 s, no Groq. OpenAlex rate-limit stops on 3 rows; Semantic
  Scholar was stopped (not asked) on 3 rows.

  | kind | n | matched (right paper by DOI) | flagged retracted | checked, not retracted | not checked |
  |---|---|---|---|---|---|
  | RETRACTED | 15 | 11 (11) | **11** | 0 | 4 |
  | NORMAL (B2) | 15 | 15 (15) | **0** | 15 | 0 |

- **Pass rule:** flagged 11/15 < 12 → **FAIL**. Normal wrongly flagged 0/15, and all 15
  normals were really checked.
- **The checker:** again it flagged 11 of 11 matched retracted papers. All 4 misses
  are Matcher misses.
- **The year field decides it:**
  - positions 1–8 (year = PubMed epubdate): **8/8 flagged**;
  - positions 9–15 (year = pubdate, the print date): 3/7 flagged. The 3 flagged ones
    are 1 year off, which the Matcher allows; the 4 misses are 2–3 years off, or have
    the title cut.
- **Why each was missed:**
  - **F11:** year 2022 vs online 2019; OpenAlex rate limit; best score 0.78 (needed
    0.80). The new note says the author and year do not fit.
  - **F13:** title cut at "sp." ("… Lyngbya sp"; the full title is "… Lyngbya sp.
    TAS07"). This is another abbreviation cut, not covered by fix (a). OpenAlex rate
    limit.
  - **F14:** year 2021 vs 2019; OpenAlex rate limit. Crossref found only the
    retraction NOTICE ("Retraction: Dynamic changes …"; the author does not fit). The
    label "Retraction:" is not in fix (b)'s list.
  - **F15:** year 2021 vs 2019; DOI score 0.59, then "sources disagree".
- **Not done** (no code change after the run):
  - "sp." and other abbreviations in titles;
  - the label "Retraction:";
  - a rule for print-date years.
  - Whether drafts cite the print year or the online year is not measured. The
    retest shows that a 2–3-year gap together with one more problem is enough to
    lose the match.

## 12. DOI-first retraction check, then one fresh test (plan fixed BEFORE any code change, 2026-11-30)

- **Change** (retraction_checker.check_record; no threshold change; the Matcher and
  the Judge are untouched):
  - when the Matcher did NOT match the reference but the reference text holds a DOI,
    the Retraction Checker still checks that DOI in Crossref.
  - **Retracted:** `retracted = True`, the usual "RETRACTED: retraction notice …" note
    (so the report shows the notice DOI), and the note "the DOI in your reference
    belongs to a retracted paper '<Crossref title>'; the reference details did not
    match, please check it is the paper you mean".
  - **Not retracted:** `retracted` stays empty ("not checked"), because the cited paper
    itself was not verified. A note gives the title Crossref has for that DOI, so a
    title mismatch is visible.
  - **DOI not in Crossref:** "not checked", with a note.
  - The verdict stays "could not verify" (not matched).
- **Safety checks (pass rules; if one fails, stop before the fresh test):**
  - Set B and B2: matched titles and retraction results the same as before (cache);
  - all offline checks and pytest pass;
  - **swapped DOIs:** 10 Set B2 normal references, each given the DOI of ANOTHER of
    the 10 (rotated by one). None may be shown as retracted, and each must show the
    title mismatch (a note with the other paper's title), or be matched to its own
    paper without a retraction flag.
  - **made-up DOIs:** 10 references with an invented title (the synthetic FABRICATED
    references S002, S005, …, the first 10) and a made-up DOI `10.99999/citecheck-test-N`.
    Each must give "not checked", never "not retracted". (A made-up DOI on a REAL
    title would be matched by title and checked with the real DOI, which is correct
    behaviour, so the made-up DOI test uses made-up titles.)
- **Fresh test:**
  - 15 NEW retracted papers: the next qualifying papers (positions 31–45) in the same
    seed-34 list, after the 30 used in sections 10 and 11. All with a DOI in the
    reference, and year = PubMed pubdate for all (the hard case). Same builder rules
    as section 11 (labels removed in any letter case, "Jr" kept as a suffix).
  - 15 normals: Set B2 papers with a non-arXiv DOI, a new seed **35**. The reference
    as written, plus "doi: <the matched DOI>" when the text has no DOI (so the DOI
    path is tested on normals too).
  - Matcher + Retraction Checker only, once. No code change after the run.
- **Pass rule:** retracted flagged ≥ 12/15 AND normals wrongly flagged ≤ 1/15.
- **Amendment (before the fresh run):** two more PubMed title forms appear in this
  list. "Retraction: X" (D03) and 'Retraction of "X"' (D07) are turned into the
  original title X in the reference text, like the other labels. Builder only.
- **Amendment to the safety rule "Set B and B2 unchanged" (2026-11-30, before the fresh test):**
  - **Why:** the rule "… and the notes" was the user's wording and did not allow for
    the new section-12 note. B003 and B006 (Set B, not matched, an arXiv DOI in the
    reference) got that note: "retraction not checked: the DOI … in the reference is
    not registered with Crossref".
  - **Amended rule:** the matched paper and the retracted value are unchanged for all
    94 references; the notes are unchanged except for the new section-12 note on
    unmatched references that hold a DOI.
  - **Result of the redo:** met. Both code versions were run now, on the same cache;
    2 notes were added (B003, B006) and nothing else changed
    (analysis/out/s12_safety_redo.log, s12_head_now.csv, s12_new_now.csv).
  - **The first snapshot's 2 differences** (B2-021, B2-041: "not checked" → "not
    retracted") were a failed lookup in that first snapshot. Running the code from
    before the change and the code after it, both now, gives "not retracted" for
    both. The snapshots now save the notes, so a failed lookup can be seen.

**Section 12 result (2026-11-30): PASS (15/15 flagged, 0/15 wrongly flagged).** [results/retraction_doi.md](results/retraction_doi.md)

- **Safety checks:**
  - swapped DOIs 10/10 OK (none flagged, all show the other paper's title);
  - made-up DOIs 10/10 "not checked";
  - Set B + B2: the amended rule is met (above);
  - offline checks 155/155, pytest 24 passed.
- **Run:** 67 external lookups, 539 s, no Groq. OpenAlex rate-limit stops on 2 rows;
  Semantic Scholar was stopped (not asked) on 2 rows.

  | kind | n | matched (right paper by DOI) | flagged retracted | checked, not retracted | not checked |
  |---|---|---|---|---|---|
  | RETRACTED | 15 | 13 (13) | **15** | 0 | 0 |
  | NORMAL (B2, seed 35) | 15 | 15 (15) | **0** | 15 | 0 |

- **How the 15 were flagged:**
  - 13 through the match (the DOI in every reference helps the Matcher even with the
    print year);
  - **2 only through the new DOI-first step** (D01, D11). Without the change the
    result would have been 13/15, which also passes the rule.
- **Seen in the 2 DOI-only rows (not fixed; no code change after the run):**
  - **D01:** the Matcher's title guess was the author list ("Sen, S. Yilmaz, …"),
    because the first author "Ö. Sen" has a non-A–Z initial. A title-guess weakness.
  - **D11:** the note shows Crossref's CURRENT title for the DOI, which is the word
    "Withdrawal" (the publisher replaced the title). The flag is right, but the title
    in the note does not help the reader.
- The results file has an empty "not flagged" list without the word "none" (the
  report script prints nothing for an empty list there); this is cosmetic and was
  not changed after the run.
