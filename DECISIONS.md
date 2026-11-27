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
