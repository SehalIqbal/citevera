# DECISIONS.md: choices made during the long run (steps 4 to 8)

Written by Claude Code during one long unattended run (2026-11-27). Each entry:
what was chosen, why, and what else was possible. Nothing here was checked by
a human yet.

## CONFLICTS (between the run request and PROJECT_CONTEXT.md / Claude.md)

1. **Working style.** PROJECT_CONTEXT.md section 13 and Claude.md section 7 say
   "one small step at a time, wait for OK". The run request says "work alone,
   do not ask". Safer option used: follow the run request (it is the newest,
   explicit instruction), but keep every step small, tested and committed
   separately, so each one can be reviewed and undone on its own.
2. **Matcher sources.** PROJECT_CONTEXT.md section 5 says "cascading over
   Crossref, OpenAlex, Semantic Scholar and arXiv". The run request says "use
   the index named". Safer option used: ONE index (OpenAlex) only. Fewer
   services means fewer requests, fewer rate limits and less code. The cascade
   is NOT built; it is open work.
3. **Retriever method.** PROJECT_CONTEXT.md says "meaning-based plus keyword
   search". The run request says "cut the abstract into short passages".
   Safer option used: keyword overlap only (no embedding model is loaded, so
   no extra download or memory). Meaning-based ranking is open work.
4. **Judge output.** PROJECT_CONTEXT.md says "as structured output". The run
   request adds a plain-text fallback. Both are done: structured first, plain
   text if that fails.
5. **PROJECT_CONTEXT.md location.** The run request says to read
   PROJECT_CONTEXT.md, but it is not in the project folder. The only copy
   found is in the user's Downloads folder. It was read from there and NOT
   copied into the project.
6. **The run request was cut off once.** The first copy stopped in Part 3. The
   second, complete copy was used.

## Part 0: Finder (step 4)

- **Name-first and organisation entries without a final full stop:** a new
  entry starts at "Name ... (year)" when the entry before already has a year
  and does not end with ",", "&", "and", "-" or "In". Risk: a wrapped title
  line that starts with a capital and contains "(2019)" would be split wrongly.
- **Two years in brackets in one entry:** note only, no automatic split.
- **"[Smith, 2020]":** read and matched like parentheses, with a note. Other
  option: refuse to match. Chosen because the reference is still useful.
- **"matched by first author and year only":** added when the citation names
  one author and the entry's author part has "&", "and" or "et al". An entry
  listing authors only with commas ("Smith, A., Jones, B.") is not detected.
- **Commit 1 content:** the earlier steps (folder rename, pilot, skeleton) were
  never committed, so commit 1 also contains them. Other option: several
  commits, but only the named checkpoints were allowed.
- **Git author:** `git config user.name` is not set on this computer. Each
  commit passes the name of the existing commit's author (`git -c user.name=...`)
  instead of changing the user's git settings.

## Part 1: Matcher (step 5)

**Verified in the official OpenAlex docs (help.openalex.org, which docs.openalex.org
now redirects to; read 2026-11-27 through a web-fetch helper):**
- No API key is needed for basic use; a free key raises the daily budget.
- No key: 10 requests per second per IP. Search costs $1 per 1,000 calls from a
  daily budget; single-work lookups (by ID or DOI) are free.
- Search: `/works?search=...`; per-page up to 100; `select=` takes root fields
  (id, doi, display_name, publication_year, authorships, abstract_inverted_index).
- DOI lookup: `/works/doi:<doi>`.
- Abstracts come as an "inverted index" and are missing for many works
  (docs: over 60% of 2022 works have one, about 45% of pre-2000 works).
- Data is CC0 (public domain), so saving answers as test samples is allowed.

**NOT verified:** the daily dollar budget without a key (not stated); any
"polite pool" or contact-email rule (not found on the current pages). So no
email is sent at all, only a generic User-Agent
("citecheck-course-project/0.1 (student project)"). The run request allowed an
email from an environment variable; not done because the docs no longer ask
for one. The 429 reply's `retry-after` header is not documented by OpenAlex;
the helper waits 20 seconds when it is missing.

**Choices:**
- One index only (OpenAlex), see CONFLICTS 2. Chosen because it has no
  key, gives abstracts (needed by the Retriever) and has a free DOI lookup.
- A DOI written in the entry is looked up first (free), then a title search.
- Score = 0.6 x title similarity + 0.25 x first author among the first 3
  authors + 0.15 x year within one year. Accept only if score >= 0.80 AND
  title similarity >= 0.80. Why: the title must carry the match; author and
  year only confirm it. A perfect title with a wrong author and year scores
  0.60 and is rejected. A perfect title and author but a year more than one
  off scores 0.85 and is accepted, with a note (preprint vs. final version).
  These values are our own starting point, not tuned on data.
- Title similarity = Python's difflib ratio on lower-case words without accents.
- Two records with almost the same title (>= 0.95) and the same first author
  are treated as versions of ONE paper (preprint and published), not as
  "ambiguous"; the one whose year equals the reference year is used, with a
  note. Different papers within 0.05 of each other = "ambiguous", none taken.
- Network errors, rate limits and used-up budgets set status "error" with a
  note, not "could not verify" (that verdict means "no such paper found").
- A new optional field `openalex_id` was added to MatchedPaper so the
  Retriever can fetch the abstract.
- Requests: at least 1 second apart (the run's rule; the docs allow 10/s).

## Part 2: Retriever (step 6)

- **Source:** the OpenAlex abstract only. The Matcher saves the work it found
  in the cache, so the Retriever usually needs no new request.
- **Open-access full text: NOT done.** It would mean downloading and parsing
  PDFs of unknown layout, which PROJECT_CONTEXT.md puts out of scope
  ("arbitrary PDF layout parsing"). Not simple, so left out.
- **Passages:** whole sentences grouped up to 60 words; at most 4 passages
  (about 240 words) per citation, to keep each Judge prompt small (Groq's
  8K tokens per minute, see Part 3). Longer abstracts keep the 4 passages that
  share the most topic words with the citing sentence, in their original order.
- **Ranking:** shared-word count only (keyword overlap), see CONFLICTS 3. The
  citing SENTENCE is used, not the clause (the clause function belongs to the
  Judge); with only 4 passages kept, this rarely changes the result.
- **Missing abstract:** a note "no abstract available: the Judge must answer
  cannot tell"; the Judge answers "cannot tell" without a Groq call.

## Part 3: Judge (step 7)

**Verified in Groq's official docs (console.groq.com/docs/rate-limits and
/structured-outputs, read 2026-11-27 through a web-fetch helper):**
- The rate-limit table lists `openai/gpt-oss-120b` with 30 requests/minute,
  1,000 requests/day, 8,000 tokens/minute, 200,000 tokens/day. **Not verified
  for our account:** the page has Free and Developer tabs and the helper could
  not tell which tab the numbers belong to.
- Rate limit = HTTP 429; the `retry-after` header (seconds) is set only then.
- `openai/gpt-oss-120b` is listed for strict JSON-schema mode ("constrained
  decoding", "never errors or produces invalid JSON"); all fields must be
  required and `additionalProperties: false`.
- Structured outputs cannot be combined with tool use or streaming.
**Verified in the installed code:** langchain_groq's `with_structured_output`
accepts `method="json_schema", strict=True` for this model; `max_retries=0` on
ChatGroq also sets the inner Groq client to 0 retries (check_judge tests this).

**Choices:**
- Structured output uses `method="json_schema", strict=True`. The pilot used
  the default (tool calling), which failed with HTTP 400 on 16 rows. Strict
  mode is the documented way for this model; the plain-text fallback stays in
  case it still fails. This is a technical choice made BEFORE the regression
  run, not tuned on the pilot rows.
- The prompt is new (adds confidence and the "contradicted needs a quote"
  rule). It was written once, before the regression, and not changed after.
- 10 seconds between Groq calls (same as the pilot), to stay under 8K tokens
  per minute with prompts of about 400-900 tokens.
- Quote check: the quote must be a substring of one passage after lower-casing,
  joining spaces and straightening quote marks. "Exact" otherwise.
- Confidence goes down one step for a dropped quote and for "supported"
  without a quote. "contradicted" without a real quote becomes "cannot tell".
- No passages: "cannot tell", low confidence, no Groq call (saves budget).
- Rate-limit give-up: verdict "could not verify" and status "error" (as the
  run request asked). An unreadable answer: status "error", no verdict (no guess).
- Clause cutting: split at "," and ";" outside brackets; keep the clause with
  this citation's marker; if it has fewer than 6 words, put the sentence's
  first clause in front ("A ... B"). Only for records with the
  "several citations" note.
- Regression scoring: anything without a real verdict is written as "error",
  which the pilot's rules never count as correct. Results go to a NEW file
  pilot/judge_regression_results.csv; pilot_results.csv is not touched.

## Part 4: graph (step 8)

- LangGraph `Send`: one "check" branch per citation; `max_concurrency=3` in
  the run config limits parallel branches. Each branch runs Matcher ->
  Retriever -> Judge in order and catches every error.
- Groq calls stay at least 10 seconds apart even in parallel (a shared lock),
  and OpenAlex requests at least 1 second apart.
- Known gap: two parallel branches citing the SAME reference can both miss
  the cache and make the same request twice.
- Services (Matcher, Retriever, Judge) are passed in, so checks can use fakes.
