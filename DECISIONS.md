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

---------------------------------------------------------------------------
# LONG RUN 2 (2026-11-27)

## CONFLICTS (run 2)

7. **Matcher: "stop at the first match" vs. "two sources return different
   papers = sources disagree".** Both cannot fully hold: if the cascade stops
   at the first match, a second source is never asked. Resolution (fewer
   requests, still honest): the cascade stops at the first title match, and
   "sources disagree" is detected when the DOI written in the entry points to
   one paper and the title search finds a different one. Ids from other
   sources are NOT collected for a matched paper (that would need extra
   requests); only the matching source's ids are saved.
8. **API file upload.** Claude.md says "no new libraries without asking";
   FastAPI file uploads (multipart) need the extra package python-multipart.
   The run only allowed python-docx. Safer option: files are sent as base64
   text inside JSON, so python-multipart is NOT installed.
9. **Earlier report said "OpenAlex only" was safer** (run 1, CONFLICTS 2).
   Run 2 follows PROJECT_CONTEXT.md and builds the four-source cascade.

## Part 0: preflight

- all-mpnet-base-v2 was already in the local Hugging Face cache; it loads
  with HF_HUB_OFFLINE=1 (no download; about 56 s the first time, mostly
  imports). sentence-transformers 6.3.0 and rank-bm25 were already installed.
- The run's own budget is written into run_budget.json ("limits": Groq 114 =
  34 + 80, external 627 = 27 + 600; "run2_start" keeps the starting counts).
- CITECHECK_CONTACT_EMAIL is NOT set, so no email is sent to Crossref (it
  is optional there; the docs "strongly recommend" it). Set it to join
  Crossref's polite pool; it is never written in the cache key or code.

## Part 1: Matcher cascade

**Verified in official docs (read through a web-fetch helper):**
- Crossref (crossref.org/documentation/retrieve-metadata/rest-api/...): no
  key; public pool 1 request/second and 1 at a time for searches, 5/s for DOI
  lookups; polite pool (mailto) 3/s and 10/s; HTTP 429 when over. `rows` up
  to 1000. One work: /works/{doi}. `query.bibliographic` is named as a query
  parameter, but its meaning is not explained on the pages read.
- Semantic Scholar (semanticscholar.org/product/api and /tutorial): no key
  needed; keyless users share "1000 requests per second ... among all
  unauthenticated users" and "may be further throttled"; a free key gives
  1 request/second. Search: /graph/v1/paper/search?query=...&limit=...&fields=...
- arXiv (info.arxiv.org/help/api/tou.html, user-manual.html): "no more than
  one request every three seconds", one connection at a time; base URL
  export.arxiv.org/api/query; title search `ti:"..."`; Atom XML answer;
  "Please cache your results."
**NOT verified in docs (the API reference pages were not readable):**
Semantic Scholar's `DOI:` lookup form and the `externalIds` field; Crossref's
`select` field list and the abstract format (seen as JATS XML in real answers).
**Seen in real answers:** Crossref title search returns unrelated papers first
for MS MARCO and ResNet; the score rules reject them.

**Choices:**
- Order OpenAlex -> Crossref -> Semantic Scholar -> arXiv, as in
  PROJECT_CONTEXT.md. A DOI in the entry is looked up first (OpenAlex, then
  Crossref, then Semantic Scholar; arXiv has no DOI lookup).
- Same score and thresholds as before (>= 0.80 and title >= 0.80), applied
  to every source in the same way. A source that fails (network, rate limit,
  budget, stopped) is skipped with a note; if no source could be asked at
  all, status is "error" (not "could not verify").
- Pauses between requests: OpenAlex 1.0 s, Crossref 1.1 s (public pool 1/s),
  Semantic Scholar 1.1 s, arXiv 3.1 s (docs: 3 s), other PDF hosts 1.0 s.
- New optional MatchedPaper fields: source, source_id, arxiv_id, pdf_url,
  abstract (so the Retriever can use the abstract of whichever source matched).
- **Semantic Scholar was stopped in this run** after 3 rate-limit give-ups in
  a row (the shared keyless pool; we sent about one request per second). Its
  live checks and a real saved sample are "NOT RUN (rate limited)". A free key
  (1 request/second, own quota) would likely fix this; not requested.
- The OpenAlex field list now includes `open_access` (for PDF links). This
  changed the cached URLs, so the earlier OpenAlex answers were asked again
  once (about 40 extra requests).

## Part 2: Retriever, hybrid and full text

**Verified:** arXiv terms allow retrieving and storing e-prints "for your own
personal use, or for research purposes" and ask for 3 s between requests
(info.arxiv.org/help/api/tou.html). The arXiv PDF URL form
https://arxiv.org/pdf/<id> was seen working in real downloads (13 of 13).
**Not verified:** licence terms of other open-access PDF hosts (we only read
them, we do not share them); that pypdf reads every PDF correctly.

**Choices:**
- Full text only from an arXiv PDF (arXiv ID from the source or the DOI
  10.48550/arxiv.*) or a link that looks like a PDF from OpenAlex
  (`open_access.oa_url`) or Semantic Scholar (`openAccessPdf.url`). Crossref
  links are not used (often publisher pages, not open access).
- Size limit 20 MB; a file that is not a PDF, too large, or gives less than
  1,500 characters (or under 60% letters) is skipped with a note. The text
  before the reference list is used (the Finder's split_draft); at most 300
  passages of 60 words per paper.
- Full-text passages that share 80% or more words with an abstract passage
  are dropped (the full text usually repeats the abstract; seen live).
- Ranking: BM25 (rank-bm25, already installed) on topic words + cosine
  similarity of all-mpnet-base-v2 vectors, fused by reciprocal rank fusion
  (k = 60). Ties share a rank, so a ranking that sees no difference does not
  push the first passage up (a bug found by the checks and fixed).
- Top 5 passages, each cut to 70 words; the best abstract passage is always
  kept; passages are dropped from the end while the estimated prompt is over
  1,200 tokens (1.35 tokens per word + 330 for the instructions, a rough
  estimate, not measured with Groq's tokenizer). The next 10 passages are
  kept as `extra_passages` for the Critic.
- The query is the clause around this citation (judge.claim_for).
- Row 23 / pilot rows were NOT used to design or test this.

## Part 3: Finder LLM backup

- Used ONLY for citations noted "could not read this citation clearly" (they
  have a name next to a year but in a form the rules do not read). Other
  unmatched forms (no year, no reference entry) are not sent: the rules read
  them correctly, so an LLM cannot add anything safe.
- The answer is accepted only if every returned surname appears in the
  citation text as a whole word (case-sensitive) and the year appears there
  too. Then the normal first-author-and-year matching runs. The backup never
  adds a citation or a reference.
- Strict JSON-schema output first, plain-text JSON as fallback; same pause,
  budget and rate-limit rules as the Judge (shared code).
- The backup is optional in find_citations(text, backup=...); the graph
  passes it, offline checks pass a fake or nothing.

## Part 4: Judge regression after the upgrades

- Same 31 pilot rows, same Judge code and prompt as run 1, labels unchanged.
  Only the passage choice changed (hybrid ranking on the abstract; the pilot
  rows have no full text). Results: pilot/judge_regression_2_results.csv.
- 31/31 correct (run 1: 30/31, pilot: 29/31), 31 Groq calls, 0 fallbacks.
  The one changed row (23) went from "cannot tell" to "supported (low)".
- Finding NOT acted on: in 5 of 31 rows the model joined pieces of text with
  "..." in its quote, so the quote check rejected the quote. Accepting
  "..."-joined quotes (each piece must be in the passages) is a sensible
  change, but it was found on the pilot rows, so it is left for the team.

## Part 5: Retraction Checker (step 9)

**Verified in Crossref docs** (crossref.org/documentation/retrieve-metadata/
retraction-watch/ and rest-api-filters/): "Retractions are included in the
`update-to` field"; a `source` field is "publisher" or "retraction-watch";
filters `update-type:retraction` and `updates:{doi}` ("is an update to the
given DOI") exist; free and keyless.
**Verified with real answers (not in the docs pages read):** a retracted work
also carries an `updated-by` list on its own record (type "retraction",
sources retraction-watch and publisher); the type string is "retraction".
**Not verified:** the exact type strings for corrections and expressions of
concern (the code uses whatever string Crossref sends and writes it in a note).

**Method:** GET /works/{doi} (is the DOI in Crossref?), then
GET /works?filter=updates:{doi}&rows=20; retracted = any update-to for this
DOI with type "retraction". The real retracted example was found with
/works?filter=update-type:retraction&rows=5 (notice 10.1177/17588359211061903
retracts 10.1177/1758835919874651), not invented.
**Choices:** None (not checked) with a note for: no DOI, DOI not in Crossref
(arXiv DOIs are DataCite DOIs), or a failed lookup. False only when Crossref
knows the DOI and lists no retraction. A retracted record keeps its verdict.
The check runs right after matching in each citation's branch.
**Limit found live:** 13 of 19 papers were "not checked", mostly because the
Matcher picked the arXiv version (arXiv DOI). Preferring a publisher DOI when
both versions exist would help; not done.

## Part 6: Critic loop (step 10)

- Wired as a LangGraph conditional edge after "collect": the Critic chooses
  records, sends each one ("Send") to a "recheck" node once, then "merge".
  A record that already had 2 rounds is never chosen again.
- Reasons for a second round (from the run request): "cannot tell" with
  unused passages; low confidence; "supported" without a real quote.
- Second round: the next-best passages (`extra_passages`, never the same
  ones) ranked again with a short keyword query made from the claim (topic
  words, at most 12; no LLM, because the rule needs none).
- The second answer is kept only if it has a real quote (the same quote
  check as the Judge); otherwise the first answer stays, with a note. So the
  Critic cannot make "supported" or "contradicted" without a real quote.
- Cap: floor(25% x first-round Judge calls), and never more than the Groq
  budget allows (2 requests per round). With fewer than 4 judged citations
  this is 0, so small drafts get no second round (honest, but worth knowing).
- `rounds` is stored in the record (1 = judged once, 2 = Critic round).

## Part 7: Reporter and API (step 11)

- Reporter: counts (incl. "retraction not checked"), "cannot tell" rate over
  supported + contradicted + cannot tell, requests used, a warning when a
  rate limit or the budget stopped a step, and all records sorted for human
  review: retracted, contradicted, could not verify, error, low confidence,
  cannot tell, supported. A fixed notice says the results are flags for a
  human and not a judgement about any author.
- API: a NEW router (backend/citecheck/api.py) in a NEW small app
  (backend/citecheck_app.py, run with `uvicorn citecheck_app:app --port 8001`),
  so the old main.py and its endpoints are untouched. Other option: two lines
  in main.py to include the router; left for the team (step 12).
- Upload: JSON with "text", or "filename" + "file_base64" (.txt/.docx only),
  see CONFLICTS 8. python-docx 1.2.0 installed and added to requirements.txt.
- Limits: 200,000 characters of text, 2 MB per file, 50 jobs kept in memory
  (the oldest finished job is forgotten). One job runs at a time (rate limits).
- Progress: polling (GET /jobs/{id} gives done/total and one event per
  citation). The old WebSocket code is tied to the old pipeline's agent
  names; polling needs no new code on the server and is easy to test.
- Errors: short messages only ("the check failed (KeyError)"); no tracebacks,
  no settings, no keys. A failing citation is an "error" record, the job
  still finishes.
- Jobs are kept in memory, like the old app's sessions: a restart loses them.

---------------------------------------------------------------------------
# LONG RUN 3 (2026-11-27)

## Part 0 fixes

- **a) Run state:** `budget.reset_run(name, new_groq, new_external)` clears
  "stopped" and the give-up counters and writes this run's limits; run 3
  started at Groq 77 / external 131 with limits 117 / 1,031. The report's
  rate-limit warning now counts only notes containing "NOT RUN" or "gave up".
- **SEMANTIC_SCHOLAR_API_KEY present at the start of run 3: no.
  CITECHECK_CONTACT_EMAIL present: no.** (checked as yes/no only)
- **b) Semantic Scholar key:** read from SEMANTIC_SCHOLAR_API_KEY and sent in
  the `x-api-key` header (as in the Semantic Scholar tutorial, verified in
  run 2); with a key the pause is 1.0 s and it keeps its place (3rd). Without
  a key it is asked LAST, so only when OpenAlex, Crossref and arXiv found no
  match ("failed" read as "found nothing"; other reading: "all had network
  errors", which would almost never ask it). The key is never logged, printed
  or written to the cache (headers are not part of the cache key).
- **c) Glued words:** if the title search finds nothing, the title is tried
  once more with glued words split: "theart" -> "the-art", and a word of 9+
  letters ending in one of 19 common second parts ("augmented", "based",
  "aware", "driven", ...) gets a hyphen. Same score rules; thresholds
  unchanged. Live: the Joulin entry now matches (arXiv, score 1.0).
  Limit: only these second parts are known; other glued words still fail.
- **d) Quotes with "...":** accepted only if every piece of 4 or more words
  is found in the passages in the same order; shorter pieces are ignored
  (not evidence); at least one long piece is needed. Designed and tested
  only with made-up passages, not with pilot rows.
- **e) Retraction coverage:** for an arXiv DOI or no DOI, Crossref is
  searched by title; a result must pass the Matcher's score rules with an
  entry built from the paper's first author, year and title, and must not
  be another arXiv DOI. Live (same 19 papers): not checked 13 -> 10,
  3 papers now checked through the published version (all not retracted).
- **f) Critic cap:** min(max(floor(25% x first-round calls), 1 if any
  citation qualifies), Groq rounds left). Small drafts now get one round.
- **g) Upload:** python-multipart 0.0.34 installed (FastAPI docs: "To receive
  uploaded files, first install python-multipart"). New endpoint
  POST /api/citecheck/jobs/upload (form field "file"); the JSON endpoint stays.
  Both share the file reading and the limits. A plain `def` endpoint reads
  `file.file.read(limit + 1)` (FastAPI docs: allowed in normal def functions).
  CORS: only http://localhost:5173 and http://127.0.0.1:5173 (now tested).
- pytest 9.2.0 installed for Part 4 (docs read: install, test_*.py discovery,
  -q, parametrize); listed in backend/requirements-dev.txt.

## CONFLICTS (run 3)

10. **`npm run lint` must pass vs. "touch old files only for the route and
    the navigation link".** The OLD frontend already had 2 lint errors
    (CritiquePanel.jsx: a useless escape; HistoryPage.jsx: a function used
    before it is declared). Safer option: old files NOT fixed; all NEW and
    changed frontend files lint clean (`npx eslint` on them); the full
    `npm run lint` still reports exactly those 2 old errors. Fixing them is
    two small edits, left for the team.
11. **Sidebar brand text.** The old Layout.jsx still shows the old project
    name. Changing it is outside "route and navigation link only"; listed in
    RUN_REPORT_3.md.

## Part 1: dashboard (step 12)

- New files only: pages/CheckPage.jsx(+css), components/citecheck/
  (ResultCard, SummaryPanel, verdicts.js), services/citecheck.js; old files
  changed: App.jsx (route /check) and Layout.jsx (nav link). No new library.
- API address from VITE_CITECHECK_API, default http://localhost:8001.
- Progress by polling every 1.5 s (no WebSocket, see run 2 decisions).
- Verdict = coloured left border + coloured badge WITH a text label.
- Long lists: 20 cards first, "Show more" adds 20.
- Errors: only the server's short "detail" message, or a "server not
  running, start it with ..." message; no tracebacks.
- Reporter items now also give `links` (DOI, OpenAlex, arXiv when known)
  and `retraction_notice` (the notice DOI read from the Retraction note).
- Test mode: CITECHECK_FAKE_SERVICES=1 makes citecheck_app use the made-up
  services in backend/citecheck/fakes.py; the report then has
  test_mode=true and the page shows a "FAKE services" banner.
- No browser tool was available in this session: NO screenshot was taken.

## Part B (after the resume): placeholder key bug

- The optional SEMANTIC_SCHOLAR_API_KEY and CITECHECK_CONTACT_EMAIL are now
  read through the settings (backend/.env) as well as the environment; before,
  a value in .env was silently ignored.
- backend/.env holds the env.example placeholder for the Semantic Scholar key
  (checked as yes/no, never printed). `config.real_value()` treats an empty
  value, a value containing "your_" or "_here", or a value shorter than 10
  characters as NO value; an email must also contain "@". So the placeholder
  is never sent as a key. **Real Semantic Scholar key present: no. Real
  contact email present: no.**
- env.example: the key and the email are now empty (no placeholder text).

## Part C: benchmark (step 13)

- **Papers:** the 7 pilot papers + 8 drawn with seed 42 from the arXiv answer
  to `cat:cs.CL AND submittedDate:[202301010000 TO 202306302359]` (100 results,
  oldest first). List in benchmark/papers.json. PDFs stay in the Git-ignored cache.
- **Set A (200 rows = 100 sentences x 2, target reached):** only sentences
  that cite exactly ONE work (and are under 400 characters), at most 20 per
  paper, matched with an abstract. The "wrong" row uses the abstract of a
  random OTHER cited paper from the pool (never the same paper; checked).
  Labels marked "auto, not checked by a human". The sentences come from
  published papers; we cannot prove that no author used an AI tool.
- **Set B (60 rows, target reached):** a seed-43 random sample of all
  citation records (also multi-citation sentences) that matched and got
  passages; two empty label columns (two people) and a notes column; no
  verdict, confidence or quote from the system. (Later: the labels were
  filled in by AI, not by people; see "Set B labels" at the end.)
- **Set C (30 + 30, target reached):** retracted = the `update-to` targets
  of type "retraction" in /works?filter=update-type:retraction&rows=100;
  not retracted = /works?sample=100&filter=type:journal-article, keeping only
  records without `updated-by` / `update-to`. **The retracted label comes
  from the SAME Crossref data the checker uses**, so Set C shows that the
  lookup works, not that the retraction data is complete. (`sample` together
  with `filter` was not in the docs pages read; it worked in a real request.)
- **Rate limits while building:** OpenAlex and Semantic Scholar each had 3
  rate-limit give-ups in a row during Set A and were stopped for the rest of
  run 3 (cached answers still used). Crossref and arXiv carried the rest.
- File sizes: set_a_auto_pairs.csv about 330 KB (abstracts), to_label.csv
  about 170 KB (passages); committed as small text data. No PDFs.

## Part D: evaluation scripts (step 14)

- Systems use the real components with switches: `retriever` has
  `mode` = hybrid / keyword / meaning; "abstract_only" sends the abstract
  passages in their original order (no ranking, no Critic); "full" = the
  cached "no_critic" answer plus the Critic's second round (no duplicate first
  round); "existence" = the Matcher only.
- Positive class: "does not support". contradicted and could not verify are
  flags; "cannot tell" is reported BOTH ways (two tables).
- Tokens come from the API's usage fields through LangChain's
  `get_usage_metadata_callback` (verified in the installed langchain-core
  1.8.4); the rough estimate is used only when no usage is reported, and the
  report says "estimated". A bug found in the smoke run (Critic tokens not
  counted) was fixed and the 3 "full" answers were run again (3 calls).
- Prices: benchmark/prices.json is blank; the script prints "price not set".
- Cache per (system, example) in backend/data/cache/eval/ (Git-ignored);
  `--max-calls` reserves 4 calls per example and stops cleanly; a partial run
  prints "run is partial: N of M examples" as its first line.
- Smoke run: 3 examples, 6 systems, 18 Groq calls in total; every model system
  said "cannot tell" on all 3 (two are method-use sentences, see
  EVALUATION_PLAN.md). Retraction set: 60 of 60 checked, all correct, which
  is expected because the labels come from the same Crossref data.

## Part E: step 15

- pytest suite (backend/tests/test_checks.py) runs every check script plus 9
  direct tests; `python run_all_checks.py` prints one line per script. Both offline.
- README.md replaced (no old project name, variable names only, limits and AI-use note).
- requirements.txt: python-docx, python-multipart, httpx (used directly) listed;
  requirements-dev.txt: pytest. `pip check` clean. env.example: optional values empty.
- No old file deleted; see RUN_REPORT_3.md for the list and suggestions.

## Claim-only Set A (2026-11-28)

- Why: many Set A sentences describe the citing authors' OWN use of a method
  ("We used beam search ... [38]"); the cited abstract need not say anything
  about that, so "supported (assumed)" is too strong for them.
- benchmark/filter_set_a.py keeps a sentence if it makes a factual or
  background claim and is NOT method use. It drops: first-person method use
  (we/our/us + use/adopt/follow/set/train/evaluate/compare ...), passive use
  ("is used", "was adopted", "were trained with"), "as in [x]" / "following
  [x]" / "similar to [x]" / "is based on [x]", citation-only fragments
  ("See [28]."), sentences under 8 words, mostly-formula sentences, and other
  first-person sentences unless the cited work is their subject.
- New column about_cited_work (yes/no) = the strict rule: the cited work is
  the subject of a claim or description verb ("Self-RAG [25] introduces ...").
  A citation right after "in/by/of/described ..." is not the subject (the
  A0121 case: "the network described in (Szegedy et al., 2014) is ...").
- Both rows of a pair are kept or dropped together. The labels are still
  AUTOMATIC and not checked by a human. set_a_auto_pairs.csv is unchanged.
- Result: 47 of 100 sentences kept (94 rows in set_a_claims.csv); 12 of the
  47 have about_cited_work = yes. 13 of the 47 come from one survey (2312.10997).
- HONEST NOTE: the rules were shaped by reading these same 100 sentences (no
  model calls, no verdicts or results used). They are fixed now and will NOT
  be changed after seeing any verdicts. Known misses (method sentences still
  kept, for example A0093, A0139, A0161) are listed in the step report, not fixed.
- evaluate.py: --set a_claims (results go to results/set_a_claims*.md/.csv).
  Check: python -m citecheck.check_filter_set_a (fake sentences).

## Model-based claim filter for Set A (2026-11-28)

- Decision of the team: the MODEL's sentence-type classification is now the
  filter for Set A (no human step). The old rule filter (filter_set_a.py,
  set_a_claims.csv) is kept ONLY for comparison.
- benchmark/classify_set_a.py sends ONLY the sentence text of the 100 Set A
  sentences to the Groq model (GROQ_MODEL), 10 per call, strict JSON schema:
  type = method_use / own_results / claim_about_cited_work /
  background_claim / other, plus a reason (cut to 12 words). Kept only if
  claim_about_cited_work or background_claim. No abstracts, labels or
  verdicts are sent. A batch that cannot be read is retried once, then
  "model failed" and left out (none failed in the real run).
- Cache: backend/data/cache/classify/ (Git-ignored), keyed by prompt version,
  model name and the 10 sentences; a re-run cost 0 calls (checked).
- NOTE ON BIAS: the same model family that will later judge the citations
  decides which sentences are in this test set. It never sees abstracts or
  verdicts, but its idea of "a claim" may match the Judge's, which can make
  the test easier for it. Report this next to any Set A result.
- Output benchmark/set_a_claims_v2.csv: set_a_claims.csv columns plus
  model_type, model_reason, rule_decision (old rules), agree, in_gate2_pilot.
  Both rows of a pair stay together. Labels still AUTOMATIC, unchecked.
- in_gate2_pilot: sentence text matched against pilot/pilot_data.csv (the 31
  pilot rows) after lower-casing and keeping only letters and digits; a match
  is equal text or one text containing the other. 6 of the 100 sentences
  match, all 6 are kept.
- Result: model keeps 49 of 100 (98 rows), rules kept 47, both 37, they
  disagree on 22. 12 Groq requests (10 batches + 2 rate-limit retries).
- FROZEN NOW: prompt (PROMPT_VERSION 1), model answers and keep rule will not
  be changed after seeing any verdicts.

## Primary Set A subset: "both agree" (2026-11-28)

- PRIMARY Set A subset = sentences kept by BOTH the model filter and the old
  rule filter: agree = yes in set_a_claims_v2.csv, 37 sentences = 74 rows
  (64 rows without the 5 Gate 2 pilot sentences). The 49-sentence model set
  (98 rows) is the EXTENDED set.
- Chosen BEFORE any verdicts (no evaluation has been run on any subset),
  because neither filter alone was clean: the model kept some own-work
  sentences (for example A0031, A0087, A0127, A0129, A0155, A0171) and
  dropped some survey descriptions (for example A0189); the rules missed
  method-use sentences (A0093, A0139, A0161 and others).
- evaluate.py: --set a_claims_both (primary), --set a_claims_v2 (extended),
  --no-pilot leaves out rows with in_gate2_pilot = yes. Results go to
  separate files: results/set_a_claims_both[_no_pilot][_smoke].md/.csv and
  results/set_a_claims_v2[...]. Report with and without the pilot rows.
- No filter output or label was changed. Labels still automatic, unchecked.

## Set B labels (2026-11-28)

- Set B is AI-labelled (one blind AI pass, compared with a second AI pass,
  90% agreement). No human check has been done.
- The blind pass (Claude Code) used only LABELLING_GUIDE.md and to_label.csv,
  no system verdicts: benchmark/labels_claude_code.csv, 34 supported and
  26 cannot tell. Copied into benchmark/to_label_labelled.csv
  (label_person_1 + notes; label_person_2 empty). to_label.csv is unchanged.
  load.py reads the labelled copy.
- Reporting rule (decided by the team): Set B is reported with and without
  the 9 table-fragment rows, and no label is changed after results.
- The 9 table-fragment rows (fixed by the team before any Set B result):
  B013, B018, B025, B028, B029, B032, B033, B044, B060. `evaluate.py --set b
  --no-table-fragments` leaves out exactly these ids; the other fragments stay in.

## Set B in evaluate.py (2026-11-28)

- `--set b` reads benchmark/to_label_labelled.csv; label_person_1 is the gold
  label and is used ONLY for scoring (never to choose, filter or run anything).
- Positive class as for Set A: "the citation does not support its sentence".
  Gold "contradicted" and "paper not found" are positive, "supported" is
  negative, and "cannot tell" is counted both ways, with the SAME rule for the
  gold label and the system's verdict in each table. With "cannot tell" = ok,
  Set B has 0 gold positives (no "contradicted" rows), so only accuracy means
  something in that table.
- Passages: the labellers saw passages from an earlier pipeline run (Matcher +
  hybrid Retriever). A Set B row keeps only title, year and DOI, so each
  system matches the reference again with the real Matcher (web answers come
  from the cache when the same request was made before) and gets its own
  passages. A row whose new match has a different title is an error (not
  scored). The report shows, per system, in how many rows the passages were
  the same as the labellers saw. Limitation: for other passages (for example
  abstract_only, meaning_only, keyword_only, or the Critic's second round) the
  gold label may not fit, because it judged only the labellers' passages.
- The Set B report also scores each system on ONLY the rows where its passages equal the labellers' passages (row count per system shown). For "full", a row with a Critic round counts as different passages. These subset scores are the fairest comparison with the gold labels, but on fewer rows.

## U1: table and fragment detection in the Finder (2026-11-30, Part 1)

- New: `finder.table_or_fragment(sentence)` returns a reason, or "" for a normal
  sentence. Four general rules, checked in this order:
  1. at least 2 check or cross marks (✓ ✔ ✗ ✘);
  2. at least 10 citation brackets in one sentence;
  3. at least 10 numbers outside the brackets, and they are at least 30% of the words;
  4. more than 150 words.
- Limits were set by looking at DEVELOPMENT data only: Set B, its 9 table ids and Set A.
  Set B2 (the test set) was not opened. There is no list of ids and no exact words in
  the code.
- Signs NOT used, because normal sentences have them too:
  - bullets "•" (normal rows B035, B043, B058);
  - "Table N" / "Fig. N" (normal B007, B037, A0015, A0097);
  - starting with a lowercase letter (no row did).
- A flagged record has `checkable = False` and `not_checkable_reason`, plus a note.
  - In the graph it is still matched and checked for retraction. It is not retrieved
    or judged, so there is no Groq call. Its verdict is "not checked: table or
    fragment".
  - A "could not verify" from the Matcher is kept.
  - judge_record also skips the model for such a record.
- Reporter:
  - The new verdict has its own count. It is never counted as supported or
    contradicted, and it is not in the "cannot tell" rate.
  - The review reason shows the rule's reason.
  - The dashboard has a label for it.
- Measured with no model calls (benchmark/analysis/u1_measure.py):
  - Set B: 9 rows flagged, all 9 table ids;
  - Set A claims (98 rows) and all Set A pairs (200 rows): 0 flagged;
  - all 1,747 citing sentences of the development papers (cache only): 22 flagged,
    all table or figure text by my reading (not checked by a person).
- Known limits:
  - When a real sentence is glued to a table (for example B028, "On this dataset we
    use identity shortcuts ..."), the whole piece is skipped, so that real part is
    not checked.
  - Table text below the limits is not caught, and how much of it exists is not
    measured.
  - The limits may overfit to these papers.
- How skipped rows are scored in evaluate.py: not decided yet (Part 2).
  evaluate.py is NOT changed. UPGRADE_PLAN.md says to count them as "not checked"
  and report them separately, never as correct.

## U1 Part 2: scoring "not checked" rows in evaluate.py (2026-11-30)

- **Who decides.** For Set B, `evaluate.not_checked_reasons(rows)` decides which
  rows are "not checked: table or fragment". It runs
  `finder.table_or_fragment(sentence)` on each row.
  - `--no-table-fragments` now leaves out these rows.
  - TABLE_FRAGMENT_IDS stays ONLY as a cross-check line ("the rule flags exactly
    the 9 old table ids", or the differences). On Set B the rule flags exactly
    the same 9 ids.
- **How they are scored.** A "not checked" row is never counted as correct or wrong.
  - The Set B report keeps the full 60-row tables unchanged, for comparison with
    v1-baseline.
  - It adds a "checked rows only" section: rows total / checked / not checked, the
    cross-check line, and both "cannot tell" tables on the checked rows.
  - The report says that the checked-rows score uses the SAME saved answers on
    fewer rows, equals the old --no-table-fragments result, and is NOT a model
    improvement.
- **Run.**
  - `--set b` and `--set b --no-table-fragments` were run with `--max-calls 0`.
    All 6 x 60 answers came from backend/data/cache/eval/, so there were 0 Groq
    requests (785 before and after).
  - In both results .md files the old lines are unchanged; only the new section
    was added. The 51-row tables are identical to the old
    set_b_no_table_fragments.md tables.
- **Not changed.** The cached answers of the 9 rows are still Judge answers from
  v1. A NEW (uncached) system run would still call the Judge on such a row,
  because evaluate.py's Set B path does not use the graph. Making evaluate.py skip
  the Judge there is not done; it is not needed for scoring.

## U4a: Judge reasoning effort (2026-11-30)

- **Probe:** one real Groq call (785 → 786) showed that `ChatGroq(reasoning_effort="high")`
  (langchain-groq 1.2.1) is accepted by openai/gpt-oss-120b on Groq. The reply
  reported 42 reasoning tokens. That shows the setting is accepted; it does not show
  that it changes answers.
- **Setting:** a process setting, environment variable JUDGE_REASONING_EFFORT, set
  by `evaluate.py --judge-effort`. `groq_keys.effort_options()` gives `{}` when it is
  not set, so judge.py's default is unchanged: no setting is sent, exactly as in v1.
- **A --judge-effort run:**
  - is Set B only;
  - writes to backend/data/cache/eval_effort_<x>/ and set_b_effort_<x>.md/.csv, and
    never to the v1 folder;
  - for no_critic, reuses the v1 answer's matched paper and passages (no Matcher, no
    Retriever), so only the Judge setting changes; same_passages is copied from v1.
- **Rule fixed before the run:** adopt only if wins − losses ≥ 4 on the 51 checked
  rows AND tokens per row ≤ 2× v1 (prices.json has no prices).
- **Result:** wins 3, losses 6, net −3; tokens 1.69×. **Not adopted:** the default
  stays. Details are in UPGRADE_PLAN.md section 5.
- **U1 in the Set B path:** run_system_b now returns "not checked: table or
  fragment" for rows flagged by finder.table_or_fragment, before the Matcher and
  the Judge (no Groq call). score() leaves these rows out and does not count them
  as errors. The saved v1 answers are still read from the cache, so the v1 reports
  do not change.

## U3b: Judge scope rule, prompt variant J2 (2026-11-30)

- **J2:**
  - the v1 prompt plus ONE scope rule (judge.SCOPE_RULE), as a process setting:
    JUDGE_PROMPT=scope, set by `evaluate.py --judge-prompt scope`;
  - `judge.current_prompt()` gives the default prompt when the setting is not set,
    so the default is unchanged;
  - written before any row was looked at; no second variant, no edits after the run.
- **Noise measure:** `evaluate.py --rerun-v1` runs the default Judge again on v1's
  passages, into eval_rerun_v1/.
  - Each variant has its own cache (eval_<variant>/) and results name
    (set_b_<variant>); the saved v1 answers are only read.
  - `evaluate.variant_name` allows one variant at a time.
- **Rule fixed before the run:** adopt J2 only if, on the 51 checked rows,
  wins − losses ≥ 4 AND recall ≥ 0.85 AND tokens per row ≤ 1.5× v1.
- **Result:** wins 3, losses 3, net 0; recall 0.818; tokens 1.09×. **Not adopted.**
- **Noise:** 4 of 51 verdicts differ between two v1 runs, so changes of a few rows
  are within noise.
- Groq cap raised 1000 → 1300 for this test.

## Made-up citation test for the Matcher (SYNTHETIC, 2026-11-30)

- **Data:**
  - benchmark/build_synthetic_refs.py writes benchmark/synthetic_refs.csv: 90 rows
    marked synthetic = yes.
  - 30 unique Set B references were taken with seed 31 (only those whose text holds
    the matched title and a year: 50 of 53).
  - REAL = unchanged. FABRICATED = an invented title written by hand (no model),
    DOI and URLs removed. WRONG_DETAILS = the real title, another first author,
    every year outside the title −4, DOI and URLs removed.
- **Expectations** were written in UPGRADE_PLAN.md section 7 before the run.
- **Run:** benchmark/analysis/synthetic_matcher.py runs ONLY matcher.match_record (no
  Retriever, no Judge, no Groq): 149 external lookups, 614 s. The Matcher is not
  changed.
- **Reporting fix after the first run:** the script first counted every row with a
  skipped source (Semantic Scholar NOT RUN) as "error". The app's verdict for these
  rows is "could not verify", so the report now shows the app's verdict and a
  separate "source skipped" column. It was rebuilt from the saved CSV
  (`--report-only`), with no new lookups. The expectations were not changed.
- **Result:**
  - REAL 29/30 matched (S022: arXiv DOI and "sources disagree");
  - FABRICATED 0/30 matched (best 0.77);
  - WRONG_DETAILS 0/30 matched (always 0.60), with no author or year warning shown.
- **Budget:** the stopped flags of semanticscholar and openalex were cleared (only
  semanticscholar was stopped, give-ups 3). The external cap was raised 1331 → 1700.
  External use went 928 → 1077. Semantic Scholar was stopped again during the run
  (rate limit, no key).

## U5: titles in references without quotes (2026-11-30)

- **New rules in matcher.guess_title**, tried after the quoted-title rule and before
  the older rules, each with a comment:
  - `springer_title`: "Authors: Title. In: Venue (Year)". The authors must end with
    an initial or be one short name.
  - `name_list_title`: CEUR / Elsevier "A. Name, B. Name, Title, in: …". The title
    ends at ", in:", a venue word or a year after a comma. The lookahead stops the
    name list from ending one name early: the next text may not be "and", "&", an
    initial, or a "First Last," name.
  - an APA year in brackets right after an initial, at any position: long author
    lists.
- The thresholds (0.80) are unchanged. The held-out references and the 2307.00610
  titles are not in the rules.
- **Plan and pass rule** were fixed before the code change (UPGRADE_PLAN.md
  section 8).
- **Data:** benchmark/build_u5_refs.py writes benchmark/u5_dev.csv (15 natural
  2307.00610 references + 30 synthetic REAL references × 3 styles) and
  benchmark/u5_heldout.csv (the other 20 usable Set B references, seed 32, × 3
  styles). Measured with benchmark/analysis/u5_measure.py (Matcher only).
- **Result:** held-out right match 67% → 100% (+33 points; rule ≥ +15), 0 lost →
  PASSED. Dev 52% → 89%. The safety checks hold: synthetic unchanged, Set B
  unchanged, all checks pass.
- **Product note** (verdicts unchanged): when the best-fitting title is ≥ 0.80 but
  the match is not accepted, add "found a paper with this title in <source>
  ('<title>', <year>), but the first author [and the year] … does not fit; please
  check the reference".
  - `choose` returns that candidate as "near" (the highest title similarity), and
    `search_titles` keeps the best one over all sources.
  - Note: a wrong YEAR alone with the right author scores 0.85 and is still accepted,
    with the older "year differs" note.
- **Budget:** the semanticscholar stop flag was cleared, and it was stopped again
  during the baseline (rate limit, no key). The external cap stayed at 1700;
  external use went 1077 → 1174.

## v2-final and the one B2 run (2026-11-30)

- **Tag:** `git tag v2-final` (local) on 1362c44: U1 + U5 + Judge defaults + Critic.
  The U4a and U3b variants are not part of it.
- **Plan:** written in UPGRADE_PLAN.md section 9 before the run.
- **Offline input check:** for all 50 B2 rows, v1-baseline (code from the tag in a
  scratch folder) and v2 give the same guessed title and the same table flag (0
  differ). So one run stands for both.
- **evaluate.py `--set b2`:**
  - reads benchmark/to_label_b2_labelled.csv exactly like Set B;
  - has its own cache folder (eval_b2/) and results names (set_b2*);
  - its label note says two AI passes, the agreement (45/50) and no human check;
  - adds a table on the rows where both passes agree.
  - This is an evaluation-script change made after the tag; no system code changed.
  - Offline check: check_set_b2_report.
- **Run:** six systems, --multi-key: 225 Groq requests (940 → 1165, cap 1300 not
  raised), 3076 s, no 429 stops, no errors.
- **Result:** no_critic 0.62 on 50 rows (95% Wilson 0.48–0.74) vs 0.843 on Set B's 51
  checked rows; 18 of 19 errors are "cannot tell" where both passes say "supported".
  Details are in UPGRADE_PLAN.md section 9. No code change after the run.

## Retraction Checker on real retracted papers (2026-11-30)

- **Positive source:** PubMed "Retracted Publication" (NCBI E-utilities), not the
  Crossref / Retraction Watch data the checker uses. Partly circular: both go back
  to publisher notices.
  - benchmark/build_retraction_real.py asks PubMed itself (counted in the budget as
    "pubmed", plain user agent, raw answers saved in
    benchmark/retraction_real_pubmed.json), because webcache has a fixed list of
    services and system code was not to be changed.
  - Query `"Retracted Publication"[pt] AND 2016:2019[dp]`, first 100 PMIDs, seed 34,
    the first 15 with a DOI, a title and an author. 8 references with DOI, 7
    title-only. PubMed's "RETRACTED…:" title labels are left out of the reference
    text, which cites the original title.
- **Negatives:** 15 Set B papers, one per paper. Plan amendment before the run: only
  8 unique Set B references have a non-arXiv DOI, so 7 more Set B references were
  added (seed 34).
- **Run:** Matcher + Retraction Checker only (analysis/retraction_real.py): 108
  external lookups, 1674 s, no Groq. No code change after the run.
- **Result:** FAIL. Retracted flagged 10/15 (rule ≥ 12); normal wrongly flagged 0/15
  (only 7 checkable). The checker flagged all 10 matched retracted papers. The misses
  come from the Matcher (title cut at "vs." and after "et al.", labelled index
  titles, sources disagree), from OpenAlex rate limits, and from my test data (PubMed
  print date used as the year; one author-formatting error).

## Section 11: three Matcher fixes and a fresh retraction retest (2026-11-30)

- **Fixes in matcher.py** (thresholds unchanged), each with a comment:
  - PIECE_END no longer splits after "vs.", "Vs." or "v.";
  - the CEUR name-list rule rejects "et al." without a comma, and guess_title (now
    a wrapper around read_title) removes a leading "et al.";
  - title_similarity compares `comparable_title()`: no HTML tags and no leading
    "RETRACTED ARTICLE:" / "RETRACTED:" / "Retracted:" / "WITHDRAWN:". Comparison
    only; the stored title is unchanged.
  - Offline check: check_vs_et_al_and_labels.
- **Safety checks:** all held (Set B, B2, U5 dev and held-out, synthetic, all checks).
  analysis/u5_measure.py got a `b2` mode for them.
- **Fresh retest:** benchmark/build_retraction_fresh.py takes the next 15 qualifying
  papers of the saved PubMed list (no new PubMed request); year = epubdate for
  positions 1–8 and pubdate for 9–15.
  - Builder fixes made before the run: a "Jr" suffix stays a suffix, and title labels
    are removed in any letter case.
  - Normals: 15 B2 references with a non-arXiv DOI.
  - analysis/retraction_real.py got `--fresh`, a DOI-based "right paper" column and
    the rate-limit counts.
- **Result:** FAIL, 11/15 flagged (rule ≥ 12); 0/15 normals wrongly flagged. The
  epubdate rows went 8/8, the pubdate rows 3/7. The misses: title cut at "sp.", the
  retraction-notice label "Retraction:", print-year gaps, OpenAlex rate limits.
  No code change after the run.

## Section 12: DOI-first retraction check (2026-11-30)

- **Change in retraction_checker.check_record:** when nothing was matched,
  `check_reference_doi` checks a DOI written in the reference. The Matcher, the Judge
  and the thresholds are untouched.
  - Retracted → `retracted = True`, the usual notice note, plus "the DOI in your
    reference belongs to a retracted paper '<Crossref title>'; the reference details
    did not match, please check it is the paper you mean".
  - Not retracted → `retracted` stays None, with a note giving the Crossref title.
  - DOI unknown → "not checked".
  - The verdict stays "could not verify". The notice notes now come from the shared
    helper `add_update_notes`.
  - Offline check: check_unmatched_reference_doi (saved real Crossref answers).
- **Safety:**
  - swapped DOIs 10/10 and made-up DOIs 10/10 OK (analysis/s12_safety.py `dois`);
  - Set B + B2 compared between the code from before the change (git archive HEAD in
    a scratch folder, with a fresh copy of the cache) and the code after it, both run
    now. The matched paper and the retracted value are equal for all 94; 2 intended
    notes were added (B003, B006).
  - The rule was amended by the user to allow that note.
  - The first snapshot's 2 differences were a failed lookup; the snapshots now save
    the notes.
- **Fresh test:** papers 31–45 of the PubMed list, all with a DOI and the print year;
  15 B2 normals (seed 35) with their DOI. **PASS, 15/15** (2 of them only through the
  new step), 0/15 wrongly flagged.
  - Seen: the title guess fails on a non-A–Z initial ("Ö. Sen"), and a Crossref title
    can be just "Withdrawal".
- **The run script** (analysis/retraction_real.py) now always calls the Retraction
  Checker after the Matcher, like the app's graph. This was changed before the run.
- **Budget:** the external cap was raised 1700 → 2000; external use went 1408 → 1625.

## F1: Stamp Desk frontend and names (2026-12-01)

- **Design:** "Stamp Desk", chosen by the team, specified in docs/FRONTEND_DESIGN.md
  (fonts, colors, stamps, page order, card, rules). All spec color pairs were checked:
  every text and background pair is at least 4.5:1; the lowest is 5.1:1 (RETRACTED red
  on its tint).
- **Name:** "citevera" is a working name, kept in frontend/src/brand.js. index.html
  holds the same name as plain text for the browser tab (it cannot read brand.js);
  rename both together. Backend strings were not touched in this step.
- **Home page:** the check page is "/" (and still "/check"). The Research, History and
  Evaluation pages are no longer in the menu or the routes; their files are kept.
- **Words on screen:**
  - "cannot tell" → "Needs a look" (stamp, summary tile, filter, the rate line);
  - "could not verify" → "No match"; "not checked: table or fragment" → "Skipped".
  - The internal verdict values are unchanged (frontend/src/components/citecheck/verdicts.js).
  - A retracted paper gets the RETRACTED stamp first; its support verdict is shown next
    to it as "Support check: …".
- **Retraction text on the card:** the note box shows "Retracted." plus the Retraction
  Checker's note "the DOI in your reference belongs to a retracted paper …" when it
  exists (else "The cited paper was retracted."), and the notice DOI link. The full
  notes stay under "Show notes".
- **Kept behaviour:**
  - the same API calls, paste and .txt / .docx upload, the progress line, the filters,
    the order, the links, "Show notes", the warnings and the TEST MODE banner;
  - the file input is a hidden real `<input type=file>` opened by a real `<button>`.
    A chosen file can now be removed again (new small "Remove file" button).
- **Accessibility:** a visible keyboard focus ring (the old global CSS had removed it),
  links underlined, buttons and links at least 44px, filter buttons with
  `aria-pressed`, the progress area with `aria-live`.
- **Not done or not checked:**
  - the page was not looked at in a browser by Claude Code (no browser here); only the
    build, the API check script and a demo run through the API were checked;
  - the ERROR style and the section-12 DOI note cannot be produced by the fake services;
  - 2 old lint errors remain in unlinked old files (CritiquePanel.jsx, HistoryPage.jsx).

## CORS fix for the check page (2026-12-01)

- **Bug:** the page said "server is not running" while the backend was up; the backend
  log showed `OPTIONS /api/citecheck/jobs 400`.
- **Cause:** citecheck_app.py allowed only http://localhost:5173 and
  http://127.0.0.1:5173. vite.config.js asks for port 5173 but without strictPort, so
  when 5173 is busy Vite moves to 5174 without warning, and that origin was refused.
  Real preflights: 5173 → 200, localhost:5174 → 400 "Disallowed CORS origin".
- **Fix (one setting):** `CITECHECK_ALLOWED_ORIGINS` (comma-separated) in
  citecheck_app.py.
  - The default is localhost and 127.0.0.1 on ports 5173 and 5174.
  - No "*", and no credentials.
  - The methods (GET, POST) and headers are unchanged.
  - The old main.py and the pipeline are not touched.
- **Frontend (services/citecheck.js):** when a fetch fails, a "no-cors" request to
  /api/citecheck/health tells the cases apart.
  - It succeeds → "running, but it refused this page (CORS): the page address … is not
    allowed; add it to CITECHECK_ALLOWED_ORIGINS and restart".
  - It fails → "could not reach the server … start it with …".
  - Outside a browser it cannot be asked, so the message names both causes.
- **Checks:** check_cors_only_local (preflight 200 for the 4 default origins, 400 and
  no allow header for a random origin) and check_cors_setting (the setting replaces
  the default list). Real preflights against the fixed app on a test port gave the
  same results.

## F2: trust and safety in the app (2026-12-01)

No change to the Judge, Critic, Matcher thresholds or benchmark code. Internal verdict
values are unchanged; only words on screen changed.

1. **Zero citations:** reporter.ZERO_CITATIONS goes in `report["message"]`; the page
   shows it instead of empty tiles.
2. **COULD NOT VERIFY** replaces NO MATCH (same style), with the fixed note.
3. **Named sources:** `reporter.source_problems` reads the real note texts in three
   forms (rate limited / stopped after earlier rate limits / request budget used up).
   Each source counts once per citation. `report["warning"]` lists them ("Semantic
   Scholar was not asked (stopped after earlier rate limits) for 2 citations."); the
   old general warning stays only when no source can be named.
4. **Counted once:** `report["summary_counts"]` puts each citation in one category:
   Retracted > Contradicted > Could not verify > Error > Needs a look > Supported >
   Skipped. Error is not in the team's list; it was placed after Could not verify
   because it needs a human.
   - Plus `need_attention` / `look_fine` / `skipped`.
   - The old `counts` stay in the report (used by checks and the Node script) but are
     not shown.
   - The API adds `seconds`, `model_tokens` (LangChain usage callback; None when the
     model reported nothing) and `cost: "price not set"`.
   - The token count was shown to work inside LangGraph branches with a model that
     names itself (ChatGroq does); it has not been measured in a real Groq run of the
     app.
5. **Low confidence**, 6. **retraction not checked in plain words**, 7. **"How to read
   this"**: display rules in verdicts.js, checked by frontend/scripts/check_display.mjs.
8. **Per-run limit:** `CITECHECK_MAX_CITATIONS` (default 30), read once in graph.py.
   - Records over the limit get `over_limit = True` (a new record field) and skip
     EVERY step (no lookups, no model calls); the verdict is "not checked", with the
     reason "over the limit of N per run".
   - `report["limit_message"]` is shown at the top of the results.
   - The Finder's LLM backup (author-year citations it cannot read) still runs before
     the limit is applied.
9. **TEST fakes:** [6] makes the fake Matcher fail (an ERROR card); [7] is unmatched,
   with a DOI that is "retracted" (the same two notes as the real section-12 checker).
   The fake papers take their author and year from the reference. docs/demo_draft.txt
   equals fakes.DEMO_DRAFT (checked).
10. **File into the box:** new route `POST /api/citecheck/extract` (it only reads a
    .txt or .docx file and starts no check; same limits). The page puts the text in
    the box and always checks the box text.
    - "Clear" (was "Remove file") empties the box and the file label and removes the
      previous results and error message. It is shown whenever the box has text or a
      file label (2026-12-01).
    - The button is disabled when the box is empty (and while a check runs or a file is
      being read).
    - The old upload route stays.
    - This behaviour inside the React page has no automatic test (no browser test
      setup); the route and the service function are tested.

## Summary counting and review reason fixes (2026-12-01)

- **Low confidence in the summary:** a "supported" verdict with confidence "low" (and
  not retracted) is counted under "Needs a look" in `summary_counts` and in the "N need
  attention, M look fine" line (reporter.category).
  - The verdict and confidence in the data do not change.
  - The card still shows SUPPORTED (LOW CONFIDENCE). It first stayed in the Supported
    filter; since F5 it is in the "Needs a look" filter (see F5 below).
  - A retracted paper is still counted as Retracted.
- **Retracted only through the reference's DOI** (retracted, no matched paper): the
  review reason, shown on the card as "Why a human should look", is "The DOI in your
  reference belongs to a retracted paper. Please check that it is the paper you mean."
  (reporter.DOI_RETRACTED_REASON).
  - The note box text is unchanged.
  - A normal retracted card keeps "the cited paper was retracted".
- **TEST demo** (docs/demo_draft.txt, unchanged text): the summary is now "7 need
  attention, 1 look fine, 1 skipped" (checked in check_fake_demo_draft).

## F3: simpler check page (2026-12-02)

Friends found the Stamp Desk page too fancy and its output too complicated. No change
to the Judge, Critic, Matcher, Retriever, benchmark code, API fields or verdict values.

1. **Plain look** (docs/FRONTEND_DESIGN.md):
   - the system sans-serif font; no web fonts, tilt, offset shadows or dashed borders;
   - light neutral page, white cards, 1px borders, 8px corners;
   - verdict colors as plain solid badges with white text (at least 6.3:1);
   - the name plus a small "Beta"; the logo was dropped.
   - Checked: all text at least 4.5:1; control borders were changed from #9CA3AF
     (2.5:1, too low) to #6B7280 (4.8:1).
2. **Input:**
   - one large textarea, `max(360px, 50vh)` high, scrolling inside, vertical resize,
     16px text;
   - under it Upload (secondary), Clear (text button), a word count, and the primary
     "Check citations" on the right;
   - the hero headline, pills and draft card are gone.
3. **/extract keeps the layout:** a new `api.formatted_text`, used ONLY by /extract
   (the upload routes still use text_from_file).
   - .docx: a blank line between body paragraphs, the Finder's own heading pattern
     ends the body, then one reference per line. Empty paragraphs are left out.
   - .txt: Windows line ends made plain, no byte-order mark.
   - The Finder is unchanged. Check: check_extract_keeps_layout (the same 3 citations
     as the pasted text). The point-10 check now expects the trailing line break.
4. **Output:**
   - one summary sentence (verdicts.summarySentence, from summary_counts);
   - the time, tokens and cost in a small grey line;
   - one row of filter buttons with counts, **by badge kind** (verdicts.filterKey), so
     each card is in exactly one filter. The count tiles were removed;
   - compact cards with a "Why:" line from the review reason; everything else under
     "Show details";
   - "How to read this" in simpler words, closed at first.
   - A low-confidence SUPPORTED was in the Supported filter while the summary
     sentence counted it as needing attention. Changed in F5: it is now in the
     "Needs a look" filter, so the filter counts match the sentence.
5. **Checks:** frontend/scripts/check_display.mjs adds the badge filters, filter counts,
   the summary sentence and the Why line (18 checks).
   - The page itself was not looked at in a browser by Claude Code.

## F4: Stamp Desk colours on the F3 layout (2026-12-02)

Friends said the first Stamp Desk page was hard to read but its colours were good,
and the plain F3 look was too plain. Frontend only; the F3 structure is unchanged.
Spec: docs/FRONTEND_DESIGN.md.

1. **Colours:** the Stamp Desk palette from Git history (431e9d0) is back: cream page,
   cream cards and text box, navy ink, the secondary and label colours, and the six
   stamp colours with their tints.
2. **Badges:** stamp-style (tint, 2px border, bold text in the stamp colour), 14px,
   not rotated, no offset shadow.
3. **Fonts:** Bricolage Grotesque only for the title, headings and name. Body text stays
   the system sans-serif, because it was not checked in a browser how Bricolage reads
   at 16px. No Space Mono. Smallest sizes raised to 14px (badges, detail labels, the
   grey summary line, the beta pill).
4. **Header:** the old logo and a plain "Friends beta" pill.
5. **Boxes:** 2px navy borders, 12px corners, soft shadow on cards only.
6. **Choices made by Claude Code (not in the task):**
   - the primary button is navy, not the old red, so red only means RETRACTED;
   - the focus outline is red, so it is different from the navy borders. It sits 2px
     outside the border, on the cream page, because red right against navy is only
     2.1:1.
7. **Contrast:** every text pair passes 4.5:1 (lowest: the RETRACTED badge, 5.1:1),
   and borders and the focus outline pass 3:1. No colour had to be darkened.
   - The page was not looked at in a browser by Claude Code.

## F5: low-confidence support in the "Needs a look" filter (2026-12-02)

1. **Filter:** a low-confidence SUPPORTED (verdict supported, confidence low, not
   retracted) is now filtered under "Needs a look" (verdicts.filterKey), the same way
   the summary sentence already counts it. With the demo draft: Needs a look (2),
   Supported (1), matching "7 need attention, 1 look fine".
   - The card keeps its SUPPORTED (LOW CONFIDENCE) badge and its note. The data, the
     verdict values and the backend summary counts are unchanged.
2. **"Show details" starts closed:** checked in the code, no change needed.
   - Each card keeps its own open/closed state, which starts as closed.
   - A new check or Clear first removes the old report, so every card is new and
     starts closed again.
   - Cards added by "Show more" are also new, so they start closed.
   - Not tested in a browser.

## K1: OpenAlex key and Crossref email sent in headers (2026-12-02)

1. **Settings** (backend/.env or the environment, never in code), all optional:
   - `OPENALEX_API_KEY` (new);
   - `CROSSREF_MAILTO` (new; the older `CITECHECK_CONTACT_EMAIL` still works);
   - `SEMANTIC_SCHOLAR_API_KEY` (already there).
   A placeholder or empty value counts as not set (config.real_value).
2. **Only in headers**, added in one place (webcache.service_headers, used by every request):
   - OpenAlex: `Authorization: Bearer <key>`;
   - Crossref: the email inside the User-Agent as `mailto:<email>`. Before K1 it was a
     `mailto` query parameter, so it was part of the request URL. That URL can appear
     in network error messages, so moving it into a header removes that risk;
   - Semantic Scholar: `x-api-key`, unchanged.
   - Not set: no extra header, the request is exactly as before.
3. **Cache unchanged:** cache file names come from the URL and query only, which hold
   no key or email. check_keys proves it:
   - with fake values set, all 1,011 saved OpenAlex, Crossref and Semantic Scholar
     answers are found again with no request;
   - the fake values appear in no log line, error message, saved file or status line.
4. **Startup:** citecheck_app logs once "OpenAlex key: set / not set", "Crossref email:
   ...", "Semantic Scholar key: ..." (sources.key_status), never a value.
5. **Not verified:** whether OpenAlex accepts the key in an `Authorization: Bearer`
   header. The header format was given in the task; Claude Code did not check
   OpenAlex's documentation. Test it with one real request (see the K1 report).

## R1: OpenAlex lookup by DOI when a matched paper has no text (2026-12-02)

Cause (BERT diagnosis): a paper matched by Crossref has no abstract, no OpenAlex ID
and no PDF link, so the Retriever had no text and the Judge had to say "cannot tell".

1. **The change (Retriever only):** when a matched paper has NO abstract, NO OpenAlex
   ID and a DOI (retriever.needs_doi_lookup), the Retriever asks OpenAlex for it by
   DOI once. It uses the Matcher's own function (sources.openalex_doi), which goes
   through the cache and the budget.
   - Only the missing fields are filled: abstract, openalex_id, arxiv_id, pdf_url.
   - Note when text is found: "text found through OpenAlex by DOI".
   - Note when the lookup fails or finds no text, and there is still no evidence:
     "the paper was found, but its text could not be fetched (a source may be rate
     limited)".
   - After the lookup it does not ask OpenAlex again by ID (at most one request).
   - get_abstract is unchanged, because evaluate.py calls it for Set B.
2. **Rule (a), written before the run:** passages identical before (f5fc3cd) and
   after, for every cached benchmark answer, with no new requests
   (benchmark/analysis/r1_cache_compare.py, out/r1_cache_compare.txt).
   - Result: PASS, 0 differences, over 901 answers (561 different inputs).
   - **But rule (a) did NOT exercise the new DOI step:** it ran on 0 of the 561
     inputs, because every cached benchmark paper already had an abstract or an
     OpenAlex ID. So rule (a) only shows that nothing else changed.
3. **The only evidence that the new step works is ONE live paper** (BERT, Devlin et
   al. 2019).
   - Matched through Crossref with OpenAlex left out of the Matcher cascade.
   - Then 1 OpenAlex request by DOI (external budget 1637 -> 1638) filled the
     abstract: 3 passages, note "text found through OpenAlex by DOI".
   - No open PDF link was found.
   - Before R1 the same case gave 0 passages.
   - One paper is not a measurement.
4. **Offline checks:** 3 new checks in check_retriever, using fake lookups:
   - the passages are filled;
   - the step does not run when the paper has an abstract or an OpenAlex ID, or no DOI;
   - a failed lookup gives the new note and no crash.
5. **OpenAlex is_retracted (no code change):** one request for W2626778328 returned
   the field, `is_retracted: false` (external budget 1636 -> 1637).

## A3: the HTTP status number in error notes; arXiv 403 (2026-12-02)
1. **Notes:** a new helper, webcache.short_error, gives "HTTP <number>" for an error
   status and the error type name for anything else (as before). It is used in the
   Matcher note ("network or server error (HTTP 403)") and the two Retriever notes
   (the abstract error and "full text could not be downloaded"). Only the number is
   shown, never the URL, key or email. There are 2 offline checks (check_matcher,
   check_retriever) with fake errors whose text holds fake secrets.
2. **arXiv PDFs:** when the arXiv ID is known, they use the service name "arxiv", so they
   share the 3.1 s pause and the lock with arXiv searches. The pause is per process, so
   two processes at once are not spaced apart. Other open PDFs use "pdf" (1.0 s).
3. **Worst case for 30 citations:** about 90 arXiv requests (2 title searches + 1 PDF per
   citation), at least 3.1 s apart, so about 4.7 minutes of steady arXiv traffic. This is
   counted from the code, not measured.
4. **arXiv 403 tests:** 2 real requests with no retry (external budget 1722 -> 1724):
   - https with the current User-Agent gave 403;
   - https with a more descriptive project User-Agent (no personal data) gave 403.
   - Together with A2 (plain http, 403), neither http/https nor the User-Agent
     changed the answer. The cause is not verified (an IP or client block is possible).
   - The app's behaviour was not changed because of these results.
5. **Proposed, not made:** stop asking arXiv for the rest of a run after 3 errors in a
   row. The rule "3.1 s for arXiv PDFs" is not needed (point 2).

## A4 Fix A: "et al" after the first author (2026-12-02)
1. **Change:** matcher.first_author removes a trailing "et al" / "et al." (any case)
   before name_key, so "T. B. Brown et al., ..." gives "brown", not "al".
   author_year.entry_surname (used by the Finder) is not changed. Thresholds and
   weights are not changed.
2. **Pass rules** were written by the user before any run. Results:
   - rule 1: 5 of the 6 test references match with score 1.0. Brown still does not,
     because OpenAlex writes "Brown, Tom B." (Fix B).
   - rule 2: all forms give "brown".
   - rule 3: an invented title is not matched; a wrong first author stays at 0.75
     and is rejected.
   - rule 4: FABRICATED 0 of 30 and WRONG_DETAILS 0 of 30 matched.
   - rule 5: PASS, 0 different keys over 420 references (counted per file; 388
     unique across files). Saved in benchmark/analysis/out/a4_keys.txt.
3. **The 6 test references were built by Claude Code** (real titles, IEEE form). They
   are not the user's exact text. Their OpenAlex works are copied from the cache.
4. **Known limit:** "Brown et al" with NO comma after it still gives a wrong key,
   because entry_surname cuts at the first comma.
5. **Cache-only match run** (a4_compare.py matches): 0 results changed over 349
   references. 70 of them had a request blocked (not in the cache), the same in
   both runs. Saved in out/a4_matches_fixA.txt.

## A4 Fix B: "Surname, Given" author names from an index (2026-12-02)
1. **Change:** matcher.work_author_key, used by author_found. It drops a suffix
   (Jr., Sr., II, III, IV) and then keeps the part before a comma. So "Surname, Given"
   names (OpenAlex sometimes writes them) give the surname. Names without a comma
   are read as before. Thresholds and weights are not changed. One new offline check.
2. **Rule 1 now:** all 6 test references (built by Claude Code, not the user's text)
   match their cached OpenAlex work with score 1.0, Brown included. Rules 2-5 still pass.
3. **Rule 6 (cache only, before = the Fix A commit):** 3 distinct references
   changed out of 349 (StarCoder, Set B B003 Constitutional AI, and a Set B row
   with the same StarCoder reference). All went from "no paper" to the correct
   paper; none went the other way. The user accepted them. Saved in
   benchmark/analysis/out/a4_matches_fixB.txt.
4. **Not a full re-measurement:** 70 of the 349 references had a blocked request
   (not in the cache). Their results come only from the cached sources.
5. **Check sample changed** (samples/openalex_author_mismatch.json, MS MARCO):
   - The expected value changed from "could not verify" to the MS MARCO title,
     with the user's approval.
   - The old value was saved at step 5 while the comma-name bug existed, so it
     was not independent truth.
   - The new value is justified: the first 3 authors of the matched record
     (Bajaj, Campos, Craswell) are the ones written in the reference.
6. **Known limit (from Fix A):** "Brown et al" with no comma after it still gives a
   wrong first-author key.

## Long drafts, Part B: a safer cap and a clean budget stop (2026-12-03)
1. **CITECHECK_MAX_CITATIONS default is now 100** (was 30). No reason for 30 was ever
   written down. The setting still works, so a run can set it LOWER.
2. **Why the budget file is the real safety:**
   - every Groq and external request is counted in backend/data/run_budget.json
     BEFORE it is sent, and no request can pass the cap;
   - the citation limit only says how many citations a run may start. It does not
     say how many requests they cost, because cached answers are free.
   - **The budget is not daily.** It is a running total until it is reset.
3. **Where the line is (graph.check_node):**
   - before the first step of a citation, the graph asks budget.used_up() (read
     only, no request);
   - if the Groq OR the external budget is already at its cap, the citation is
     SKIPPED with the reason "request budget reached" (skip_reason "budget") and no
     step runs;
   - a citation that already started when the budget ran out stays an error card
     with its NOT RUN note.
   - **Trade-off:** when only Groq is used up, a citation that needed only cached
     lookups is skipped too, because a hit cannot be known in advance.
4. **New record field `skip_reason`** ("cap", "budget" or ""), sent in each report item.
   `limit_message` adds one sentence for budget skips; the cap text is unchanged.
5. **The job report has `budget`:** Groq and external, used and cap, numbers only.
   It is not shown on the page yet (Part C). `requests_used` (this run) was already
   in the report but is not shown on the page either.
6. **Card text:** ResultCard uses skip_reason, so a budget-skipped card says
   "request budget reached. It was not checked at all." instead of the table-text sentence.
7. **"Daily":** no page or doc text calls this budget daily. The only "daily" words are
   about OpenAlex's and Groq's own limits.
8. **Checks** (fake services, no real request):
   - the cap gives "cap";
   - the budget running out during citation 2 gives error for 2 and "budget" for 3-5,
     and no service is called for them;
   - a normal run skips nothing;
   - the API report has the budget numbers.

## Long drafts, Part C: "where the check stopped" and the run's cost (2026-12-03)
1. **Backend:** reporter.stop_summary sends `stop_summary` in the report. It is null
   when no citation was skipped by "cap" or "budget". It holds:
   - the last checked number, the first skipped number, the total and the count;
   - the skipped numbers and whether they form ONE block at the end;
   - the reasons;
   - the last checked citation (its number and its first 8 words).
   It is backward compatible: a new key, and nothing else changed.
2. **Page:** a block at the top of the results (StopSummary.jsx; words in verdicts.js):
   - "Checked citations 1 to N. Not checked: N+1 to M (K citations)."
   - "Reason: per-run limit." or "Reason: request budget reached." (from skip_reason)
   - "Last checked: citation N, "first eight words…""
   Citation numbers only, no page numbers. Table and fragment skips are not part of it:
   those citations were processed.
3. **A gap is possible:** with 3 branches in parallel, a budget stop can leave a gap.
   The block then lists the numbers instead of a range, so it never claims a range
   that is not true.
4. **The block replaces the one-line limit_message** on the page. A report without
   stop_summary still shows the old line. The SKIPPED cards and stamps are unchanged.
5. **Cost line:** "This run used X AI requests and Y lookup requests. Budget left: Z AI,
   W lookup.", from requests_used and budget. A plain warning appears when less than
   10% of a budget is left.
6. **Checks:**
   - 4 additions in check_graph (cap, budget, normal run, and a gap or nothing-checked case);
   - 7 in check_display.mjs.
   - check_citecheck_api.mjs passed with the app running on fake services.
7. **Known, not fixed:** `npx eslint src` reports 2 errors in old files that are not part
   of this work (CritiquePanel.jsx, HistoryPage.jsx). The changed files lint clean.

## Long drafts, Part D: "start from citation N" (2026-12-03)
1. **Why not a plain "run again":** the Judge has no cache, so re-checking the earlier
   citations would cost Groq calls again. This was approved by the user. No Judge
   cache was added.
2. **Request:** an optional `start_from` in POST /jobs (JSON).
   - Missing means 1, the same as before.
   - api.checked_start refuses a value that is not a whole number, is below 1, or is
     more than the citations found, with a short 400 message (never the draft).
   - The count is the rules-only Finder count, so no request is made. The file upload
     route has no start_from.
3. **Pipeline (graph.find_node):** citations before the start get skip_reason
   "earlier", the verdict "not checked" and the reason "already checked in an earlier
   run". check_node runs NO step for them: no lookup and no model call. Their numbers
   stay as in the draft. The per-run cap counts only the citations from the start on.
   The budget stop is the same as in Part B.
4. **Report:**
   - stop_summary has `started_at` (1 when not used) and `earlier_count`;
   - `skipped_from` is null when nothing was cut at the end;
   - "earlier" skips are never in skipped_numbers;
   - summary_counts keeps them in "skipped" and also gives `skipped_earlier`, so the
     summary sentence names them apart;
   - review_reason is "skipped: already checked in an earlier run" with order 7, so
     they are listed last;
   - limit_message counts from the start ("Only citations S to E of M ...").
5. **Page:**
   - The block starts with "Citations 1 to N-1 were skipped on purpose (already
     checked in an earlier run).", then what this run checked and did not check.
   - When citations were cut at the end (cap or budget), it has a "Check the rest (from
     citation N+1)" button with the warning text.
   - The button uses the stored text of the last run (runText), never the box, so the
     numbers cannot shift.
   - It is disabled while a check runs and shows "Checking…". A ref (busy) also blocks
     a second start before React updates.
   - The old results stay on screen until the new ones arrive. A normal "Check
     citations" still clears them at once.
   - "Earlier" cards say "Skipped: already checked in an earlier run." The words are
     in verdicts.js (skippedText).
6. **Finder LLM backup (not changed, needs the user's decision):** graph.find_node calls
   finder.find_citations on the WHOLE draft. For author-year drafts, finder.py (around
   line 406) calls use_backup once for each citation the rules cannot read, including
   ones before start_from. That is 1 Groq call each, 2 when the plain-text fallback is
   used. Numbered drafts make 0 calls. The skip is applied after the Finder, so the
   numbering stays the same as in the earlier run.
7. **Checks** (fake services):
   - check_graph: start_from 3; start_from with the cap; start_from 1 is the same as none;
     start_from with the budget stop;
   - check_api: bad values refused with a short message, and a good value works;
   - 7 checks in check_display.mjs.

## Agent panel (Part E), step 2A: live agent data, backend only (2026-12-04)
1. **How it reports:**
   - graph.py has an optional services["step"] callback (graph.tell). It is called
     around the Finder, before and after each per-citation step in check_node, in
     critic_edge ("chosen") and in recheck_node.
   - No callback means nothing happens. A callback that breaks is logged and never
     changes a result (checked).
   - No Judge, Critic or Matcher code changed.
2. **The board:**
   - The new file citecheck/agent_board.py keeps the state of the 7 agents for one job,
     under one lock (citations run in threads).
   - GET /jobs/{id} adds the key "agents"; the older keys are the same.
   - Each agent has state, now, done, total and detail.
3. **States:**
   - waiting, working, done, skipped (no work in this run, or the service is missing),
     error (at least one citation failed in this agent).
   - Between two citations an agent shows "waiting".
   - Finder and Reporter run once per job, so their done and total are None.
4. **Counting:**
   - Matcher, Retraction Checker, Retriever and Judge share the same total: the
     citations that are not skipped on purpose.
   - A budget skip lowers that total by one.
   - A citation where a step did not run counts as done for that agent ("pass"): table
     text (no Retriever or Judge), or the steps after an error.
   - A Matcher "could not verify" counts as done for the Judge, with "nothing to judge"
     (user's decision).
5. **Details:**
   - Only text the code already has: the reference (draft), the matched title and the
     source that matched, the DOI, "kept N parts", the first 8 words of the sentence,
     the Critic's citation numbers and reason, then "new answer" or "kept the first
     answer", and the number of results.
   - "Sources asked" is not shown: the Matcher does not keep that list on the record.
   - A "start" always replaces the detail (also with ""), so a tip never shows another
     citation's detail as the current one.
   - clean_detail removes links, emails and key-like text, and cuts to about 60
     characters.
6. **Reporter:** "working" only while make_report runs in api.run_job (it is not a graph node).
7. **CITECHECK_FAKE_PAUSE:**
   - Seconds each FAKE step waits (default 0, at most 5), read when the app starts.
   - Only fakes.services() reads it, so the real services are never slowed.
   - The app's fake services have no Critic, so the Critic shows "skipped" in fake mode.
8. **Checks:** check_agents.py (9 checks, fake services), added to run_all_checks.py.

## Agent panel (Part E), step 2B-1: two backend fixes (2026-12-04)
1. **Error state:** an agent shows "error" only when EVERY citation it really worked on
   failed (a "pass" is not work). Otherwise it shows "done", and the new field
   "problems" counts the citations that failed in it (0 when none). A job that fails
   while an agent works still shows "error" for that agent.
2. **DOIs in details:** the cleaning now works word by word. A word that starts with
   "10." and contains "/" (also inside brackets) is kept, even when it is long; the
   detail is still cut to about 60 characters. Other key-like words are still removed.
3. **Checks:** check_agents (a new check for "error" vs "done + problems", and long
   DOI cases in the cleaning check).

## Agent panel (Part E), step 2B-2: the panel on the results page (2026-12-04)
1. **Files:**
   - Text rules in agents.js, so check_display.mjs can test them.
   - AgentPanel.jsx is the panel; AgentStep.jsx is one agent with its tip;
     AgentPanel.css holds their styles.
   - CheckPage keeps status.agents from each poll, also after the run ends.
2. **Layout:**
   - A grid in CheckPage.css: the form at the top left, the panel on the right
     (sticky), the results under the form.
   - Below 900px: form, then panel, then results.
   - The JSX moved into two wrapper divs, so most of CheckPage's diff is indentation
     (git diff -w shows the real change).
   - No "agents" from the server (an older server): no panel, one column as before.
3. **Each agent:**
   - An icon AND a word for the state; "done · N problem(s)" when problems > 0.
   - The count ("5 of 15") and the citations it works on now.
   - An "AI model" tag on Judge and Critic only. The Finder's tip says "AI model only
     as a backup."
4. **Tip:**
   - A button per agent, so it opens on hover, keyboard focus and tap; Escape closes it
     (also when opened by hover).
   - role="tooltip" with aria-describedby.
   - Left part: the fixed words. Right part: the backend detail, "No detail available"
     when empty, and "Latest update: …" when several citations are active.
5. **Motion:** the pulse runs only on "working" agents while the check runs. It is off
   after the run, and off with prefers-reduced-motion.
6. **Wording fixes:**
   - whyLine drops a leading "skipped:" (the badge already says SKIPPED).
   - The stop block says "Checked citation N ("…")." once, instead of a second
     "Last checked" line, when only one citation was checked.
7. **Checks:**
   - 11 new checks in check_display.mjs.
   - One in check_citecheck_api.mjs: the agents data comes through the service module,
     with nothing left working at the end.
   - Not tried in a real browser (no headless browser installed).

## Plain words on the result cards (2026-12-05)
1. **Where:**
   - The notes, the "Why" reasons and the skip reasons are written by the backend.
   - The plain sentences are made in the frontend only (new file plainNotes.js, pure
     functions), so no backend text, verdict, score or rule changed.
2. **Card:**
   - "Notes" shows one plain sentence per known note; the two Judge quote notes become
     one line; a sentence is never shown twice (also not when it is already the
     retraction line).
   - EVERY original note stays, unchanged and in order, under a closed "Technical
     details" section, with the number of Judge rounds (moved there from the card).
   - A note the rules do not know gets no plain sentence; it is only in Technical
     details.
3. **No counts or scores in plain view:**
   - "best score ..., needed ..." and the Finder's table counts ("N numbers (P% of
     the words)", marks, brackets, words) are replaced by plain sentences in the notes,
     the Why line and the Skipped text.
   - The original text stays in Technical details.
4. **arXiv vs other DOIs:** the backend writes "(for example an arXiv DOI)" for every
   DOI that Crossref does not know. The arXiv preprint sentence is now used only when
   the DOI itself is an arXiv DOI (10.48550/arxiv...); other DOIs get their own
   sentence. The retraction line uses the same sentences.
5. **Confidence:** shown only on Supported and Contradicted cards.
6. **Low confidence:**
   - The badge says PROBABLY SUPPORTED, with the agreed sentence.
   - When the card does have a quote, "we could not show an exact quote" would be
     wrong, so it says the AI was not fully sure instead.
   - The filter is not changed (still under Needs a look).
7. **"What the words mean"** (was "How to read this"): eight lines, in this order:
   Supported, Probably supported, Needs a look, Could not verify, Contradicted, Retracted,
   Skipped, Retraction "not checked".
8. **Why line:** the backend reason "the verdict has low confidence" is shown as "We could
   not fully confirm it." (frontend only; the backend text is unchanged).
9. **Checks:** check_display.mjs (one check per rewrite; unknown notes unchanged under
   Technical details); the two old checks for the old wording were updated.

## Timing logs: seconds per step and 429 waits (2026-12-05)
1. **Before:**
   - No per-step time was stored anywhere: jobs live only in memory, and the logs go
     only to the terminal.
   - Each 429 wait was logged as a WARNING line, but with no total per call and no time
     per step.
2. **Added (logging only, no behaviour change):**
   - rate_limit.call_with_retry writes one INFO line per Groq call: the number of 429
     answers and the seconds waited after them ("(gave up)" when it stops).
   - graph.py writes one INFO line per agent step per citation (Matcher, Retraction
     Checker, Retriever, Judge, and the Critic's second look): "citation N: judge took
     X s", with "(failed)" when the step raised.
3. **What the step time includes:** everything inside the step: network time, the Judge's
   fixed pause between Groq calls (judge.PAUSE_SECONDS, one lock for all citations) and
   waits after 429 answers.
4. **Where:** the terminal only (CITECHECK_LOG_LEVEL INFO or DEBUG), like the other log
   lines. Nothing is saved to a file.
5. **Checks:**
   - check_skeleton: 0, 2 and 4 answers 429, with the waits unchanged.
   - check_graph: a line per step and citation, the Critic, a failed step, and the same
     results.
6. **Retriever sub-steps (added later the same day, logging only):**
   - One more INFO line per citation, written by graph.py after the Retriever step, e.g.
     "citation 3: retriever: abstract 0.0 s; full text from cache 0.4 s; 41 passages
     (cut 0.0 s); model loaded 19.6 s (first use); embeddings for 41 passages 0.8 s
     (no saved copy: computed now); ranking 0.0 s".
   - Full text: "from cache" (saved text), "downloaded (download X s, PDF read Y s)" or
     "PDF file from cache (...)"; "none (no open PDF known)" when there is no PDF link.
   - Embeddings: there is NO saved copy of embeddings in the code; they are computed
     every time, and the line says so. "embeddings not used" in keyword-only mode.
   - The embeddings time leaves out the model load; the ranking time leaves out the
     embeddings.
   - How: retriever.retrieve() keeps the numbers per thread (each citation runs in its
     own thread) and the old body is now fill_passages(); nothing chosen changes.
   - Checks: check_retriever (line format with a fake embedder, same passages as
     choose_passages alone, keyword mode, cache vs download with fakes in a temp folder)
     and check_graph (one line per citation). The real model load was seen by eye only
     (19.6 s on this laptop), not in a check.

## All Groq keys used together (2026-12-05)
1. **Problem:**
   - The app used only GROQ_API_KEY; the rotation in groq_keys.py was on only for
     evaluation runs (EVAL_MULTI_KEY=1).
   - judge.one_call had ONE 10-second pause shared by every Groq call, so even with
     rotation at most one call was sent every 10 seconds.
2. **Change:**
   - Several keys are used whenever 2 or more real keys are set (the app too).
     CITECHECK_SINGLE_KEY=1 switches back to GROQ_API_KEY only. EVAL_MULTI_KEY=1
     still works.
   - Each key has its own 10-second pause (groq_keys.KEY_PAUSE_SECONDS). A request
     takes the key that is free soonest; the wait is outside the lock, so up to
     3 requests (one per key) are sent at the same time.
   - judge.one_call skips its shared pause only for a model that keeps its own
     (RotatingLLM.paces_itself); one key works exactly as before.
3. **Unchanged:**
   - Judge prompt, decision and checks; Critic; Matcher; pass rules.
   - 429 handling (skip that key, then the normal retry), and the one request budget
     (every call counts, retries on another key too).
   - Logs and the budget file name keys only as "key 1/2/3".
   - The Finder's LLM backup uses the same path. benchmark/classify_set_a.py does not
     pass the model, so it keeps the shared pause (slower, as before).
4. **Assumption:** the 3 keys belong to 3 different Groq accounts (the user's answer),
   so each has its own limit. If keys shared one account, this would give more 429s.
5. **Checks:**
   - check_multi_key: one key or CITECHECK_SINGLE_KEY=1 means the first key only;
     2+ keys means all keys; each key has its own pause; 3 requests at once go to 3
     keys at the same time.
   - check_judge: every per-key model has the library retries off.
6. **Request log line (logging only):**
   - In the several-key path, one INFO line per Groq request: "groq request: key N
     (waited X s)", with the key number only and the seconds that request waited for its
     key's own pause.
   - A retry on another key after a 429 is a new request, so it gets its own line.
   - check_multi_key h): one line per request, order 1, 2, 3, no key text.

## Groq cap raised 1300 → 1900 for test runs (2026-12-06)
- **What:** in backend/data/run_budget.json (Git-ignored) only `limits.groq` was changed,
  from 1300 to 1900. The counts (groq 1300, external 1754), by_key, stopped and the lookup
  cap (2000) were not touched. No code change.
- **Why:** two full runs of the 30-citation draft used the last 60 Groq calls (the cap was
  reached during the second run), and we want many test runs before the demo.
- **Backup:** backend/data/run_budget_backup.json (the file as it was, cap 1300).
- **How to switch back:** copy the backup over run_budget.json, or set `limits.groq` back to
  1300. Note: the counts then go back to the backup's counts too if the backup is copied.
- **Safety:** the cap still works: the app stops at 1900 Groq requests. (Updated 2026-12-07: the
  old line "246 requests left (1754 of 2000)" is out of date; the lookup cap was raised to
  3000 on 2026-12-06, see AI_LOG.md. The current counts are in backend/data/run_budget.json.)

## Fix batch 1 (2026-12-06)
General rules only: no paper name, title, author or quote is in the code. Real run
text appears only as test text in the offline checks.

### 1. Semantic Scholar off by default
- **What:** sources.cascade() leaves Semantic Scholar out unless the environment
  variable CITECHECK_USE_SEMANTIC_SCHOLAR is "1" (read on every call). No Semantic
  Scholar code was deleted. ON keeps the old order (third with a key, last without).
- **Why:** with no key it was rate limited or stopped in almost every run, so it only
  added "NOT RUN" notes and a "Not every data source answered" line on the page.
- **Effect:** OFF = never asked, no note, no page line. A source that is ON and does not
  answer still gets its note. The fake demo's source warning now uses Crossref.

### 2. Quote check: both sides normalised, words never relaxed
- **What:** judge.plain() (used for the quote AND the passages) now does Unicode NFKC
  (ligatures, "…" -> "..."), every dash U+2010-U+2015 and the minus U+2212 -> "-",
  smart quotes -> plain quotes, single spaces, lower case.
- **"..." rule (stricter):** EVERY piece must have 4 or more words and be found in
  order; one short piece fails the whole quote (before, short pieces were ignored).
  Empty pieces from dots at the very start or end are not pieces.
- **Why:** a real quote was dropped only because the PDF text and the quote used
  different hyphen characters.
- The card shows the quote as the Judge wrote it; a dropped quote is reported as before.

### 3. Greek letters in title matching: NOT BUILT
- The requested check showed the premise was wrong: "tau-bench: ..." against
  "τ-bench: ..." already scored 0.97 with the old code (above 0.8), so Greek letters
  were not why that citation failed. The edit was undone.
- **What the cache shows:** the OpenAlex search for that citation was for the text
  "arXiv preprint arXiv 2406 12045", so the Matcher guessed the venue line as the title.
  Two made-up entry formats did not reproduce this; the real reference line is needed.

### 4. Wording for budget skips
- **What:** record.BUDGET_SKIPPED = "not checked: the request budget was used up",
  used by reporter.review_reason (card "Why" line) and the graph's per-citation log line
  when skip_reason is "budget". The verdict itself is unchanged.
- **Why:** budget skips were shown as "Not a checkable claim: request budget reached"
  and logged as "not checked: table or fragment", which blamed the user's text.
- Real table text or a fragment keeps its own wording.

## Step A: title guess after a "Surname, Initials" author list (2026-12-06)
- **Problem:** for "Surname, A., ..., and Surname, K. Title. Venue, year." the old
  pattern only accepted a title starting with a capital then a small letter or digit.
  Titles starting with "A ...", an all-capital word or a small letter failed, and the
  fallback then took the venue or the arXiv line as the title (5 of 6 lines in a
  user's 24-reference draft).
- **Change (matcher.py, general rules only):**
  - AUTHOR_CHAIN: the authors are a chain of units "Surname, Initials" (initials like
    "K.", "H. A. A. K.", "J.-R.", maybe a short lowercase particle "L. v."), joined by
    ", ", ", and ", " and " or "&", maybe ending with "et al.". The title starts right
    after the chain, with no rule about its first letter. The chain may end before a
    space or ":", but never inside a name (before another initial or particle).
    A "(2023)." right after the chain is skipped. The old pattern is kept as a backup.
  - Safety net (looks_like_venue): a guessed piece that starts like a venue or an
    arXiv line is not a title, and then there is NO guess (the piece after a venue is
    a year, volume or ID, never the title). Always a venue: "in:", "In:",
    "Proceedings", "Proc.", "arXiv", "CoRR", "Journal", "Transactions", "Advances in".
    "In " counts as a venue only if a venue word follows (Proceedings, Advances,
    International, Conference, Workshop, Annual, Symposium, ...) or the piece has a
    four-digit year or an acronym in brackets such as "(ICLR)"; so "In Defense of ..."
    and "In-Context ..." stay titles.
  - Unchanged and still first: the quoted, Springer, name-list, APA and
    year-in-brackets rules.
- **Measured (benchmark/analysis/stepA_title_compare.py, guess_title only, no network):**
  388 saved reference entries, 3 titles changed: 2 better (a long author list with
  "Werra, L. v." in two formats: '' and "In: !” CoRR, vol" -> "Starcoder: may the source
  be with you") and 1 venue line no longer searched ("In: CoRR, vol" -> no guess; the
  real title is still not found there: a garbled "al, e." author list).
- **Checks:** check_matcher "Step A" (the six real lines as test text, four made-up
  lines of the same shape, two safety-net cases).
- **Known limits:** a real title that starts with "Journal", "Proceedings" or "arXiv"
  is dropped by the safety net (none in the 388 saved entries). A title that starts
  like initials ("A. I. in ...", "S. Something") after "Surname, M." is read as more
  initials of that author ("Petrova, M. A. I." is a valid name), so its first letters
  are lost ("in TEST Medicine", similarity 0.89 to the full title). Not fixed: the text
  alone cannot tell them apart; before Step A the venue line was taken instead.
  The matches themselves were not re-run (titles only).

## Step B: direct lookup by the arXiv ID written in the reference (2026-12-06)
- **Why:** in a live run, reference [24] (tau-bench) still failed after Step A: the
  title guess was right, but the title search found nothing close (best 0.53).
  **Cache finding:** the real tau-bench paper was in NO saved title-search answer.
  OpenAlex and Crossref returned only other benchmark papers (best: a different paper,
  0.6 x 0.64 title + 0.15 year within one year + 0 author = 0.53), and the arXiv title
  search returned 0 entries. The entry contains arXiv:2406.12045, which was ignored.
- **Built (general rules only, no paper names in the code):**
  - sources.py: an "arxiv_id" lookup for OpenAlex (by the arXiv DOI
    10.48550/arXiv.<id>) and for arXiv itself (the arXiv API's id_list). Crossref has
    none, and a 10.48550 DOI is never sent to Crossref (our cache: 64 lookups, 0 found).
  - matcher.py: when the entry has an arXiv ID and no DOI, the ID is looked up before
    the title search. Accepted = no title search (saves lookups).
  - Acceptance for a record found by an ID or DOI (id_hit_fits): at least 80% of the
    record title's words are in the WHOLE entry (not the guessed title), the record
    title has at least 3 words, and the author test passes. The year is not used.
  - Author test (option 2): the record's FIRST author's surname is among the first 4
    words of the entry (after its number), or the entry's first_author() is among the
    record's authors. Works for "Okafor N, Brandt K." and "Firstname Surname and ...";
    rejects a reference with another first author (the A4 WRONG_DETAILS case S024).
  - Word fold for this rule (fold_words): NFKC, lower case, Greek letters as their names
    ("τ-bench" = "tau-bench"), accents removed. title_similarity is unchanged.
  - Notes: "matched by the arXiv ID in the reference"; "the arXiv ID in your reference
    belongs to a different paper (...)"; or, when the title fits but the first author
    does not, "the arXiv ID in your reference points to this paper, but the first
    author in your reference does not fit (...); please check the reference".
  - A DOI hit rejected by the old rule is also tried with the whole-entry rule.
  - An ID lookup that cannot be asked (error, rate limit, network) does not stop the
    Matcher: the title path runs. With no title to search, the result is the same as
    before Step B ("could not find a title in the reference entry"), plus the lookup
    problems as notes. With a title and every source failing, the result is the
    existing one ("matcher failed: no source could be asked").
- **Measured (benchmark/analysis/stepB_id_compare.py, cache only, network blocked,
  before = 8666936):** 388 entries, 216 with an arXiv ID, 214 now looked up by ID.
  Only 8 ID lookups were answered from the cache (OpenAlex); 206 OpenAlex and 206 arXiv
  lookups are not saved, so most entries could not be tested offline. Changed results:
  0. Matched by ID: 6 (same papers as before). Rejected by ID: 2 (S023, invented title
  -> "different paper"; S024, wrong first author -> "first author does not fit").
- **Checks (check_matcher, fakes only):** right ID with a wrong or missing title guess;
  wrong ID; the [24] line with a Greek-letter record title; no ID = old behaviour; no
  10.48550 DOI to Crossref; author test (S024-like rejected, Okafor N and full-name
  styles accepted); a failing ID lookup falls through to the title path.
- **Known risks:** a record title of common words could reach 80% by chance (the author
  test is the main guard); old-style arXiv IDs ("cs/0123456") are not detected; an ID
  that is not accepted costs 1-2 more lookups before the title search.

### OPEN (not built)
1. References written initials first, such as "P. Budzianowski, T.-H. Wen, ... and
   M. Gasic. Title" (also "S.-w. Hwang"), get "could not find a title" (seen for
   MultiWOZ and Kim in a real draft).
2. Suspected, NOT verified: the "year differs" note appears for a reference with no
   year (page numbers such as 20744 may be read as a year).

## Step C part 1: reliability fixes (2026-12-06)
All rules are general: no paper names, venues or IDs in the code (real lines only
as test text in the checks). C8 (housekeeping) and the Phase 4 regression on the
24-reference draft are NOT done yet.

- **C1 Judge and Critic answers:**
  - Temperature 0 (as before) plus a fixed seed (7) in every Groq model (one key or
    several). CITECHECK_JUDGE_SEED=off sends no seed. The installed Groq client accepts
    "seed" (checked offline in its code). **NOT verified:** that Groq's servers really
    return identical answers for the same seed.
  - Saved answers in backend/data/cache/judge/ (Git-ignored), keyed by a hash of the
    claim, the matched paper's ID, the passages sent (in order), the model name,
    PROMPT_VERSION, the prompt variant and the prompt text. A repeat makes no request
    and uses no budget; the card's technical details say "reused from the saved copy".
    The safety rules (quote check and so on) still run on a saved answer.
  - Only used when the paper ID and the model name are known (the pipeline and the
    Critic). The evaluation scripts call the Judge without a paper ID, so their
    behaviour (including the run-to-run noise rerun) is unchanged. Errors are not saved.
- **C2 Quote check:**
  - Both sides normalised: NFKC (ligatures, the ellipsis character), soft hyphens
    removed, every dash and the non-breaking hyphen to "-", curly quotes to straight,
    spaces collapsed, lower case, and a hyphen inside a word or at a line end removed
    ("multi- agent", "multi-agent", "multiagent" compare the same).
  - The quote is split at "...", the ellipsis character and "[...]". Parts shorter than
    15 characters are NOT checked (replaces the Fix batch 1 rule "every piece needs 4
    words"). At least one part of 15+ characters must exist; every such part must be
    inside ONE passage, in the same order. A dropped quote is logged and noted with
    the part that failed and why ("not found" or "out of order").
  - **Known limit:** a made-up SHORT part is not checked. "Given a codebase ... we prove
    that ... a language model is tasked with editing the codebase" is ACCEPTED ("we
    prove that" is 13 characters). A made-up part of 15+ characters is caught.
  - Saved data (317 evaluation quotes): 0 quotes lost; 29 that the 062e3a6 rule dropped
    are now kept (all real text from their own passages; 18 have a short part that is
    no longer checked). The saved records hold no dropped-quote notes, so that side
    could not be tested.
- **C3 arXiv ID confirmed by arXiv:** when OpenAlex's record for an arXiv ID does not
  fit the reference, arXiv itself is asked (1 extra lookup only in that case). If
  arXiv's record fits (title share and first author), it is used and OpenAlex's record
  is only a "data-source note" (no user warning). If arXiv's record also differs, or
  arXiv cannot be asked, the warning stays.
- **C4 Full text:** every path with 0 full-text passages gives a note with a reason code
  (no_pdf_link, too_large, not_run, download_failed, not_a_pdf, parse_failed,
  too_little_text), shown in the technical details. Cause found in the cache for
  2304.03442, 2404.07972 and 2305.10601: OpenAlex answers the arXiv DOI with the
  published version (another DOI, no PDF link), so no arXiv PDF was tried. Fix: a
  record found BY an arXiv ID (or an arXiv DOI in the entry) keeps that ID, so the
  Retriever reads the open arXiv PDF. Cost: more PDF downloads and embedding time.
- **C5 Year:** matched by the DOI or arXiv ID in the reference AND title and first
  author fit: a different (or missing) year is a "year note" in the technical details,
  not the "year differs" flag. Title-only matches are unchanged.
- **C6 Books:** edition markers (", 4th edition", "(4th Edition)", "Second ed.") are
  ignored when titles are compared. A reference with an ISBN, an edition marker or a
  publisher word (Press, Publishing, Publishers, Publications, Verlag, Books, & Sons),
  NO conference/journal/arXiv word, and no DOI or arXiv ID, that no index matched,
  gets its own result: "book or non-paper source, not checkable in paper databases"
  (shown as SKIPPED, counted as skipped, never as verified). A book that IS found keeps
  its match. The venue veto was added after a check showed a NeurIPS paper ("... MIT
  Press") being labelled a book. Risk: a made-up book reference is labelled "book",
  not flagged.
- **C7 Reason labels:** record.unverified_reason = unreadable, not_found,
  details_mismatch, ambiguous, rate_limited (busy or could not be reached) or book.
  The reporter's "Why" line and the card note depend on it; a busy Judge has its own
  line. Only "not found" says "no matching paper was found".
- **arXiv-ID weakness (found in Step C, not changed):** a made-up arXiv ID that no
  source knows falls through to the title search, and the old title rule can accept a
  different paper with a close title by the same first author in the same year (test:
  0.89). No rule was changed; instead the matched record now gets the warning note
  "the arXiv ID in your reference was not found in any source; the paper was matched
  by title only, please check the reference" (plain note and technical details). It
  is only added when every ID lookup answered and none knew the ID.
- **Measured (benchmark/analysis/stepC_compare.py, cache only, before = 062e3a6):**
  8 changed Matcher results: 6 "year differs" flags became year notes (4 references),
  2 matches now keep their arXiv ID, the Russell and Norvig line became a book; none
  moved from matched to unmatched or back. 69 more got only a reason code (43 of them
  "rate_limited" only because their lookups are not in the cache offline).
- **Not verified offline:** the WebArena case (arXiv's own record is not in the cache),
  the three PDFs (not downloaded), and every Judge verdict (no saved Judge answers).

## Judge reason for the card (2026-12-07, branch card-explain)
- **What:** the Judge answer has a fourth field, `reason`: one or two plain sentences from
  the AI saying which part of the claim the passages confirm and which part they do not
  show. The prompt got one rule line ("reason: ...") and the JSON answer line got
  `"reason": "..."`; nothing else in the prompt changed. `Verdict.reason` is required (no
  default), because strict JSON-schema mode makes every field required.
- **Cleaning:** strip, one line, at most 400 characters (judge.clean_reason, in
  check_answer). Missing reason, or the plain-text fallback (also its JSON branch) =
  "". No reason is ever made up in code.
- **Rules unchanged:** the reason never changes the label, the quote check or the
  confidence; check_answer only passes it through (checked with and without a reason
  for every rule).
- **ai_label:** the AI's own label, before our rules, is kept for every judged answer
  (so the card can say "the AI first said contradicted" when our rules changed it, for
  example contradicted without a real quote -> cannot tell). "" = no AI answer.
- **judge_passages:** the exact passages the Judge saw for the FINAL answer. When the
  Critic's second answer is used, reason, ai_label and judge_passages come from that
  second answer; when the first answer is kept, they stay from round 1. Today
  judge_passages equals `passages`; the new field keeps that explicit for the card.
- **Report:** each item gains `reason`, `ai_label`, `judge_passages` (fields only added;
  the API shape is unchanged). The frontend does not read them yet, so old saved
  reports without them still show as before.
- **Evaluation:** benchmark/evaluate.py saves reason, ai_label and judge_passages in each
  record (all three places that fill a record from the Judge).
- **Cache:** PROMPT_VERSION 1 -> 2, so no saved version-1 answer (no reason) is reused.
- **Consequence:** every earlier Judge result was made with the old prompt. The Judge
  must be re-run for every citation (app runs, Set B, Set B2, and the evaluation records
  in data/cache/eval*, which still hold old answers), and the pilot (pilot/; 31 pairs per
  pilot/GATE2_REPORT.md, not the 40 first aimed for) must be repeated before the
  evaluation freeze, because the extra field may change the model's labels. Not yet
  measured: no Groq call was made for this change.

## Card explanation in four parts (2026-12-07, branch card-explain)
- **What:** a judged card (supported / contradicted / cannot tell) explains itself in four
  labelled parts: "What we read", "Does the meaning match? (the AI's view)", "Is the
  evidence verified? (our check)" and "What to do". "What to do" is the visible line under
  the sentence (it replaces the Why line and the old next-step sentence on judged cards);
  the other three are under Show details, with a closed "Passages we gave the AI" list
  (judge_passages; older reports: passages). Cards that were not judged keep their Why line.
- **Rule:** parts 1, 3 and 4 state only facts from the report (notes and fields, with the
  real numbers). Part 2 is the only part about meaning, and it shows the AI's own reason
  as its words. No stamp rule changed (stampOf is untouched).
- **Numbers:** "N pieces in all" = abstract + full-text pieces from the Retriever's note
  "kept the K best of A abstract and F full-text passages" (before repeats are removed).
  F = 300 is the Retriever's cap, so the card then says "the first 300 pieces of the full
  text". Without that note (nothing left out) the abstract count is the number shown.
- **Choices beyond the request (for accuracy):**
  - "The AI said it was not sure" is shown only when the AI itself gave low confidence.
    When our rules lowered it (dropped or missing quote, changed answer) part 3 or the
    "first answered" line says why; after the plain-text fallback the card says the
    answer was read from plain text.
  - No text at all: part 2 says the AI was not asked (it was not).
  - Full text read but no abstract, a second look used or not, and a sentence with several
    citations each have their own sentence in part 1.
  - SUPPORTED without a quote (medium/high) and RETRACTED have their own "What to do".
- **D1-D9 (vague texts found earlier):** D1/D2/D3 are replaced by the four parts on judged
  cards and new reporter texts; D4 (no entry vs no title), D5 (several papers vs sources
  disagree), D6 (some sources busy while others answered; ERROR vs COULD NOT VERIFY
  wording), D7 (DOI, arXiv ID other paper, arXiv ID author, near title) get their own
  card notes from the Matcher's notes; D8 splits "too little text" from "could not be
  read"; D9 gives the per-run limit its own Why line ("Not checked: over the limit ...").
- **Words:** no "settle"; "check" is no longer a noun in card text, except the requested
  part title "(our check)" and "our quote check" on the How-to-read line.
- **How to read:** one plain line per stamp, ERROR added.
- **Not verified:** the page was not looked at in a browser (lint, build and
  check_display.mjs only). "Cited as" for author-year references uses the first surname
  of the entry; a marker it cannot find is not shown.

## Request caps, Groq keys and two small fixes (2026-12-07, branch card-explain)
- **The Groq cap is our own safety limit.** `limits.groq` in backend/data/run_budget.json
  (Git-ignored; code default in budget.py) counts every Groq request of the whole project,
  over all keys. It is NOT tied to the number of keys and is not a Groq limit.
- **Why it exists:** protection against a bug or loop that keeps calling Groq and burns a
  day's tokens (or a whole account) before anyone notices. The app stops cleanly instead.
- **Groq's own limits (user-reported, not verified by Claude Code):** the 3 keys belong to 3
  separate Groq accounts; each account allows 200K tokens a day on openai/gpt-oss-120b
  (from the Groq Limits page). The user's own usage chart showed about 52K tokens a day.
  Groq can change these limits.
- **Before the final evaluation:** set the cap for that run with budget.reset_run(name,
  new_groq, new_external), which sets the limit to the current count + the run's need + a
  margin (the margin is part of new_groq). Do not raise it by hand without a note here.
- **README:** the line about GROQ_API_KEY_2/_3 now says the app uses all keys when 2 or more
  are set (CITECHECK_SINGLE_KEY=1 switches back to one key), as the code has done since
  2026-12-05.
- **tau quote check (commit a23341e):** judge.plain() drops "$" around a short LaTeX math
  piece and a space before a word hyphen, so "$τ$-bench", "τ -bench" and "τ-bench" compare the
  same; a real quote is no longer dropped for it.
- **Saved runs (commit 720d06b):** each finished app run is saved as
  backend/data/runs/<job_id>.json (draft text, start_from and the report the API returns);
  the folder is Git-ignored. A failed save is only logged.

## "Our model" wording, How-to-read intro, card layout (2026-12-07, branch card-explain)
- **Wording:** user-facing texts say "our model" (first use on a card) and "the model"
  after it, instead of "the AI", so no one reads it as the AI tool they used to write the
  draft. This replaces the "the AI" texts in the two entries above (part 2 is now "Does the
  meaning match? (our model's reading)"; the budget line says "model requests"). Changed in
  verdicts.js, plainNotes.js, ResultCard.jsx and the reporter's Why texts. The "AI model"
  tags in the pipeline panel stay as they are.
- **How-to-read box:** a first line says what "our model" is: the AI language model that
  Citevera uses to read the paper, unrelated to any AI tool used to write the draft.
- **Layout of a judged card:** part 2 (the meaning, with the model's reason) and part 4 (what
  to do) are always visible; part 3 (evidence) is visible unless it is "Not applicable".
  Part 1, "Passages we gave the model" and the paper details stay under Show details. The
  rule is one function, partsLayout in verdicts.js, tested in check_display.mjs.
- **Not changed:** judge.py, its prompt, stampOf and every stamp rule.

## Tab icon and status dot (2026-12-07, branch card-explain)
- **Icon:** the team picture (citevera.jfif at the repo root, a JPEG, 1024x1024, not
  committed) was resized with Windows' built-in System.Drawing (no new library) to
  frontend/public/favicon-32.png (32x32) and apple-touch-icon.png (180x180); index.html uses
  them. The old favicon.svg stays in public/ but is no longer linked.
- **Status dot:** favicon.js draws the icon on a canvas with a dot in the bottom-right
  corner (about 35% of the icon, thin white ring): amber = queued or running, blue = done,
  red = failed, none = idle (faviconDot, checked offline). CheckPage reads its existing
  `phase` state; no new polling. The blue dot goes when the tab gets focus after the run,
  or when a new run starts (then it is amber). If the image or canvas fails, the plain icon
  stays and nothing is thrown.
- **Not looked at in a browser yet.**

## Transparent tab icon, green running dot (2026-12-07, branch card-explain)
- Commit 93142dc (new TODO.supported text) was reverted (46cef64), as asked.
- **Icons** are made from the logo (citevera.jfif at the root, 1024x1024 JPEG, not
  committed) with Pillow in a scratch virtual environment outside the repo (Pillow is NOT a
  project dependency). The cream background (246, 245, 240, the median of the four
  corners) is flood-filled from the border with a tolerance of 30 per channel and made
  transparent (75.1% of the pixels); pixels inside the dark outline are never reached, so
  the white pages stay opaque (86,149 light pixels kept). The edge is eroded 1 px (removes
  the light fringe) and blurred 1 px (soft edge, in the outline colour). Cropped to the
  artwork, 3% padding, square: the artwork fills 94% of the icon width (was 60%). PNGs:
  favicon-32/48/64/192.png and apple-touch-icon.png (180) in frontend/public/.
- **Status dot:** green (#22c55e) = queued or running (was amber), blue = done, red =
  failed; about 38% of the icon with a white ring of about 6%. It is drawn on a 64 px
  canvas from favicon-64.png and set on every rel="icon" link (index.html has 32 and 48).
- **Not looked at in a browser yet.** The preview (citevera_preview.png, root, excluded in
  .git/info/exclude) was checked as an image only.
- **Bigger tab icon (same day):** the tab icons (favicon-32/48/64.png) now have no padding
  and the book is stretched 20% taller, so the full logo fills 100% of the width and 93% of
  the height (was 94% and about 73%). The proportions change a little; the 180/192 icons
  keep the normal logo. A badge-only version was tried and dropped (the user wants the
  full logo).

## A 20-author reference was not paired (2026-12-07, main, after tag eval-final)
- **Seen** in a saved 33-citation run: two citations of one source got "no reference entry
  matches", although the entry was in the list.
- **Cause:** author_year.entry_years looked for "(year)" only in the first 300 characters.
  With 20 authors the "(2015)" starts at character 296 and its ")" falls outside, so the
  entry had no year. The Matcher's year score uses the same function.
- **Fix:** if there is no "(year)" in the first 300 characters, take one anywhere in the
  entry only when it comes right after an initial ("J. (2015)"). Entries with a year in the
  first 300 characters read exactly as before.
- **Safety (offline, old tree vs new tree, network blocked):** Set B (60) and B2 (50):
  guessed titles, table flags, entry years, pairings and cache-only matches all unchanged.
  Saved drafts: only citations 7 and 28 of that run changed (now paired). 388 reference
  entries: 0 titles and 0 first-author keys changed. 242 of 242 checks, 24 pytest.
- **Not run:** a real lookup of the newly paired entry (no live run).
- **Note:** the tag eval-final stays on the commit before this fix.

## Europe PMC as a last-resort abstract (2026-12-07, main)
- **Why:** in a 33-citation run, 8 citations had a matched paper but no text at all. In a
  probe, Europe PMC had an abstract for 5 of those 6 papers (7 of the 8 citations).
- **Trigger:** the paper has a DOI and the Retriever ended with NO abstract and NO full-text
  passage. A paper with any text is not touched.
- **Rules:** abstract only; accepted only if the DOI in the answer equals the paper's DOI
  (capital letters ignored); at least 1 s between requests (1.1); cached; counted in the
  budget as "europepmc"; not used in fake mode or in offline checks. A failed lookup or a
  used-up budget only adds a note. The card says "We read the abstract (from Europe PMC)."
- **Not a Matcher source:** matching and retraction checking are unchanged.
- **Limits and terms:** the 10 requests per second (500 a minute) limit comes from forum
  posts and is NOT verified in the official docs (the Europe PMC pages refused automated
  reading). EMBL-EBI's terms expect attribution (added to the README); abstracts may be
  copyrighted by publishers or authors.
- **PubMed was not added:** same abstracts in the probe, two requests instead of one, and
  its policy asks for an email and a visible disclaimer.
- evaluate.py's abstract_only system gets abstracts its own way and does not use this.
- **Safety (offline, old tree vs new tree, network blocked):** all 60 Set B and 50 B2 rows
  unchanged (titles, table flags, pairings, matches, passages, notes); none reached the
  backup. 249 of 249 checks, 24 pytest; no real Europe PMC request during the checks.
- The tag eval-final was not moved.

## Three card changes (2026-12-07, main, frontend only)
- **"Only partly shown":** part 2 starts with "Only partly shown in what the model read" when
  the verdict is "cannot tell" AND a verified quote exists; else "Not shown" as before. The
  model has no "partly shown" answer of its own: this is our display rule (chosen by the
  user), and the quote could be only loosely related. No verdict or stamp changes.
- **Part 3 title:** "Is the quoted evidence really in the paper? (our check)".
- **Several citations in one sentence:** the visible top line also names the matched paper
  shortly ("Paper: Watson et al. (2015)").
- Not looked at in a browser.

## Final evaluation plan and scoring script (2026-12-07, main)
- Evaluated version: tag eval-final = 26d1c0a. The headline is Set B2, full system, reported
  even if it does not beat the never-flag baseline.
- Skipped: Set A, the noise repeat on Set B, and hand-labelling (all labels are AI labels).
- Old saved answers are renamed (not deleted) and old result files are copied to
  benchmark/results/earlier_version/.
- New benchmark/final_scores.py only reads saved files and writes
  benchmark/results/final_summary.md. It marks any file written before eval-final as OLD.
