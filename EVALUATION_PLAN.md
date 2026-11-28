# Evaluation plan (step 14): what a full run needs

**All numbers below are ESTIMATES** computed from one small smoke run
(3 Set A examples, 6 systems, 2026-11-27, model from `GROQ_MODEL`). Three
examples are far too few for reliable averages; treat these as rough sizes.

## What the smoke run measured

| system | Groq calls per example | tokens per example (input + output, from the API's usage fields) |
|---|---|---|
| existence (Matcher only) | 0 | 0 |
| abstract_only | 1 | about 830 |
| no_critic | 1 | about 1,060 |
| full (no_critic + Critic round) | +1 when the Critic acts (3 of 3 here) | about 2,150 in total |
| meaning_only | 1 | about 1,030 |
| keyword_only | 1 | about 1,040 |

No structured-output fallback happened in the smoke run; if it happens, one
example needs one more call.

## A full run

| | Set A (200 auto pairs) | Set B (60 rows, AI-labelled) |
|---|---|---|
| Groq calls (5 model systems, Critic on every example in the worst case) | about 1,000 | about 300 |
| tokens | about 1.0 million | about 0.3 million |

**Claim-only Set A** (`--set a_claims`, 2026-11-28; 47 sentences = 94 rows,
made by `benchmark/filter_set_a.py`). ESTIMATE from the same smoke numbers:
about 6,100 tokens per example over the 5 model systems, so about 0.57 million
tokens, and at most about 560 Groq calls (Critic on every example). With the
unverified free-tier numbers below, that is about 3 days instead of about 5.
Its labels are still automatic and not checked by a human.

**PRIMARY Set A subset "both agree"** (`--set a_claims_both`, 2026-11-28;
37 sentences = 74 rows; 64 rows with `--no-pilot`). ESTIMATE from the same
smoke numbers: about 74 x 6,100 = about 0.45 million tokens and at most about
440 Groq calls (Critic on every example); without the pilot rows about 0.39
million tokens. With the unverified free-tier numbers below, about 2 to 3
days. The extended set (`--set a_claims_v2`, 98 rows) is about 0.6 million
tokens. Labels still automatic and not checked by a human.

Set A and Set B results must be reported **separately** (Set A labels are
automatic; Set B labels are AI-labelled (one blind AI pass, compared with a
second AI pass, 90% agreement). No human check has been done.) The retraction
set (Set C) needs no model calls.

**Set B reporting rule (decided by the team, 2026-11-28):** Set B is reported
with and without the 9 table-fragment rows, and no label is changed after
results. Labels are in `benchmark/to_label_labelled.csv` (`to_label.csv` stays
the blank original).

Free-tier limits from Groq's docs table (NOT verified for our account; the
table may belong to another tier): 30 requests/minute, 1,000 requests/day,
8,000 tokens/minute, 200,000 tokens/day for the model we use. With these
numbers the **daily token cap** is the limit: about 5 days for Set A and
about 2 more days for Set B.

## Three options (the team decides; nothing is chosen here)

1. **A cheap paid model with a spending cap.** You create the key yourself, set
   a spending limit in the provider's console, put the key in `backend/.env`
   (never in code), and fill in the official prices in `benchmark/prices.json`
   so the script prints the cost per example. Fast (hours), but costs money and
   changes the model compared with the pilot.
2. **The free tier over several days, with resume.** Run
   `benchmark\evaluate.py --set a --max-calls 150` once a day; answers are
   cached per (system, example), so each day continues where the last one
   stopped, and the report says "run is partial: N of M" until it is complete.
   Free, but about a week, and the daily cap may also be used by other work.
3. **A reduced benchmark of 100 examples** (for example 50 Set A pairs + 50 Set B
   rows). About half the calls and tokens; still enough for a first table, but
   wider uncertainty, and say so in the report.

## Before a full run

- Set B labels: done. AI-labelled (one blind AI pass, compared with a second
  AI pass, 90% agreement). No human check has been done, so there is no
  human-labelled number at all.
- Look at Set A: many single-citation sentences describe the citing authors'
  OWN use of a method ("We used beam search ... [38]"). For those, "cannot tell"
  is a fair answer, so the automatic "supported (assumed)" label is often too
  strong. Done for a claim-only version (see above and DECISIONS.md,
  "Claim-only Set A"); the full 200-row Set A is kept unchanged.
- Decide how "cannot tell" is counted; the script prints both versions.
