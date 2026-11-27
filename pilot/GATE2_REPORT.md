# Gate 2 report: accuracy pilot

Date of run: 2026-11-26. Model: `openai/gpt-oss-120b` (name reported by Groq).

**What we tested:** can a language model tell whether an abstract supports a
citing sentence? Each sentence was given once with the abstract of the paper it
cites (expected: *supported*) and once with the abstract of another paper
(*swapped*). A swapped pair counts as correct if the model answers anything
except *supported*.

## 1. Result

| Measure | Result |
|---|---|
| **Overall accuracy** | **29 of 31 = 93.5%** |
| Supported pairs | 15 of 16 = 93.8% |
| Swapped pairs | 14 of 15 = 93.3% |
| "cannot tell" rate, supported pairs | 1 of 16 = 6.2% |
| "cannot tell" rate, swapped pairs | 14 of 15 = 93.3% |
| Rows ending in "error" | 0 |

**Decision: GO**, as a rough signal only.

The threshold is **our own**, not a published standard: 75% or more means go,
65% to 75% means tune the prompt, below 65% means check only existence and
retraction.

## 2. Caveats

- **31 pairs, not the 40 we aimed for.** Only 16 sentences were labelled "y", so
  32 pairs were built. The run then stopped at our limit of 50 model calls, before
  pair 32 (a swapped pair) was saved. With that pair the result would have been
  90.6% (if wrong) or 93.8% (if right).
- **Small sample.** One mistake moves the accuracy by about 3 points.
- **Labels were proposed by Claude (an AI). No human has checked them.**
- **Supported pairs are easy.** For the newer sentences, "y" was given only when
  the abstract states the claim explicitly.
- **Swapped pairs are easy.** The model gets an abstract from a different paper.
- **Labels changed before the run:** lines 2, 7, 22 and 47 of `review.csv` were
  changed from "y" to "n" because they failed our labelling rule 3 (the claim
  must be about the cited paper) or rule 4 (the abstract must state every key
  part of the claim). Lines 16 and 19 had already been changed to "n" as
  doubtful.

## 3. The two wrong rows

### Result row 4 (`review.csv` line 37)

> We also compare to “Closed-Book QA” approaches [52], which, like RAG, generate
> answers, but which do not exploit retrieval, instead relying purely on
> parametric knowledge.

- Expected: swapped. Model answered: **supported** (structured output).
- Abstract given: the Self-RAG paper, which is not the cited paper.
- Model's quote: "sole reliance on the parametric knowledge they encapsulate"

**Our reading: a real model error.** The quoted words are about language models in
general. The abstract does not mention "Closed-Book QA" approaches. The two share
a topic, and one matching phrase seems to have been enough. The sentence also
starts with "We also compare", so part of it is about the citing authors' work.

### Result row 7 (`review.csv` line 46)

> Concurrent work [14] learns to retrieve a trained embedding for each entity in
> the input, rather than to retrieve raw text as in our work.

- Expected: supported. Model answered: **cannot tell** (structured output).
- Abstract given: Entities as Experts, the cited paper.
- Model's quote: none.

**Our reading: probably a label problem.** The abstract says the model can access
distinct memories of the entities mentioned in a text. It says nothing about
retrieving raw text. This label was already marked as medium confidence.

If this row were removed, the result would be **29 of 30 = 96.7%**. We did not
change any label after seeing the results, so the reported result stays
**93.5%**.

## 4. What we learned

- **Structured output often failed: on 18 of the 31 saved rows.** On 16 rows the
  request was rejected (HTTP 400), and on 2 rows the answer could not be parsed.
  (There were 17 HTTP 400 replies in total, including one for the unsaved pair.)
- **The plain-text fallback gave a label on all 18.** The real Judge needs this
  fallback.
- Failures were far more common on swapped pairs (14 of 15) than on supported
  pairs (4 of 16). We have not checked why.
- A fallback costs a second call: 50 calls produced 31 saved rows. The real Judge
  should plan for up to 2 calls per citation.
- In fallback rows the "quote" field holds the whole reply, not a clean quote.
  The real Judge needs better handling here.

## 5. What this does NOT prove

- **Not the accuracy on real drafts.** The 16 sentences come from only 3
  published papers (arXiv 2005.11401, 2312.10997 and 2303.18223), all with
  numbered citations.
- **"Contradicted" was not tested.** No pair expected it, and the model never
  answered it.
- **Hard cases were not tested**, for example the right paper where one detail of
  the claim is missing from the abstract. We labelled such sentences "n" and left
  them out.
- **Only the judging step was tested.** Finding citations, matching papers,
  retrieving passages, full text and the retraction check were not.
- **One run with one model.** We did not check whether answers stay the same on a
  second run.

## Files

All in `pilot/`: `review.csv` and `review_2.csv` (labels), `pilot_data.csv`
(32 pairs), `pilot_results.csv` (31 answers), `pilot.py` (run), `score.py`
(scores: `python pilot/score.py`).
