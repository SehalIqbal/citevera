"""
Collector, steps 1-3: read arXiv IDs, get the text of each paper's PDF,
find the sentences that cite exactly one numbered reference [n], and find
the matching entry [n] in the reference list.
Step 4: look up each cited paper on arXiv and write candidates.csv.
Every arXiv answer is saved in cache/arxiv_answers.json, so the same lookup
is not requested twice.
Run with the backend venv Python (see the command in the chat).
"""
import csv
import json
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path

import arxiv
import requests
from pypdf import PdfReader

from make_review_file import claim_style  # make_review_file.py is in this folder

HERE = Path(__file__).resolve().parent
IDS_FILE = HERE / "arxiv_ids.txt"
CACHE_DIR = HERE / "cache"  # downloaded PDFs and arXiv answers; ignored by git
ANSWERS_FILE = CACHE_DIR / "arxiv_answers.json"

# arXiv asks scripts to use export.arxiv.org, and to make at most
# one request every 3 seconds.
PDF_URL = "https://export.arxiv.org/pdf/{arxiv_id}"
PAUSE_SECONDS = 3
# A generic client name. It has no personal details.
HEADERS = {"User-Agent": "citation-pilot-collector"}


def read_ids(path: Path) -> list[str]:
    """Read arXiv IDs from a text file, one per line.
    Blank lines and lines starting with # are ignored."""
    ids = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                ids.append(line)
    return ids


def download_pdf(arxiv_id: str) -> Path | None:
    """Save the paper's PDF in cache/ and return its path.
    If the file is already in cache/, reuse it (no request, no waiting).
    Returns None if the download fails."""
    CACHE_DIR.mkdir(exist_ok=True)
    # Old-style IDs contain "/" (for example hep-th/9901001). Replace it
    # so the ID can be used as a file name.
    pdf_path = CACHE_DIR / (arxiv_id.replace("/", "_") + ".pdf")
    if pdf_path.exists():
        return pdf_path

    time.sleep(PAUSE_SECONDS)  # be polite to arXiv: wait before each request
    try:
        response = requests.get(
            PDF_URL.format(arxiv_id=arxiv_id), headers=HEADERS, timeout=60
        )
    except requests.RequestException as err:
        print(f"  download failed for {arxiv_id}: {type(err).__name__}")
        return None

    # A real PDF file starts with the bytes "%PDF". Anything else (for example
    # an error page) is not saved.
    if response.status_code != 200 or not response.content.startswith(b"%PDF"):
        print(f"  download failed for {arxiv_id}: HTTP {response.status_code}, not a PDF")
        return None

    pdf_path.write_bytes(response.content)
    return pdf_path


# PDFs often store "fi", "fl" ... as ONE special character (a ligature).
# We turn them back into plain letters so the text matches normal search text.
LIGATURES = {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"}


def fix_ligatures(text: str) -> str:
    """Replace ligature characters (like the single character for "fi")
    with plain letters."""
    for ligature, plain in LIGATURES.items():
        text = text.replace(ligature, plain)
    return text


def get_paper_text(pdf_path: Path) -> str:
    """Extract the text of every page with pypdf and join it into one string.
    Returns "" if the PDF cannot be read. The text can be messy
    (columns mixed up, words split by hyphens); we only fix the ligatures."""
    try:
        reader = PdfReader(pdf_path)
        pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as err:
        print(f"  could not read {pdf_path.name}: {type(err).__name__}")
        return ""
    return fix_ligatures("\n".join(pages))


def split_body_and_references(text: str) -> tuple[str, str]:
    """Cut the paper text in two at the LAST line that says only "References".
    Returns (body, reference_list). If there is no such heading, returns
    (whole text, "") and prints a warning."""
    headings = list(re.finditer(r"^\s*references\s*$", text, flags=re.IGNORECASE | re.MULTILINE))
    if not headings:
        print("  warning: no 'References' heading found")
        return text, ""
    cut = headings[-1].start()
    return text[:cut], text[cut:]


# Short forms that end with a "." but do NOT end a sentence.
ABBREVIATIONS = ["et al.", "e.g.", "i.e.", "Fig.", "Figs.", "Eq.", "Eqs.", "Sec.", "vs.", "cf."]


def split_sentences(body: str) -> list[str]:
    """Turn the messy PDF text into a list of sentences.
    Steps: remove lines that are only a page number, join words that were
    split by a hyphen at a line end, join lines into one string, then split
    after . ! or ? when a new sentence seems to start.
    Note: joining lines and hyphens changes the text slightly. A human must
    check every sentence against the paper before it is used."""
    text = re.sub(r"^\s*\d+\s*$", "", body, flags=re.MULTILINE)  # page numbers
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)                  # knowl-\nedge -> knowledge
    text = re.sub(r"\s+", " ", text).strip()                       # lines -> one string

    # Hide the dots in abbreviations so they are not treated as sentence ends.
    for abbr in ABBREVIATIONS:
        text = text.replace(abbr, abbr.replace(".", "<DOT>"))

    # Split after . ! ? followed by a space and a capital letter, digit, quote or bracket.
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(\[])", text)
    return [p.replace("<DOT>", ".").strip() for p in pieces if p.strip()]


# One bracket group made only of numbers, like [13] or [35, 2, 5] or [3-5].
BRACKET_GROUP = re.compile(r"\[(\d+(?:\s*[,\-–]\s*\d+)*)\]")


def find_single_citation_sentences(body: str) -> list[tuple[str, int]]:
    """Return (sentence, reference number) for every sentence that has
    exactly ONE bracket group and that group holds exactly ONE number, like [7].
    Skipped: [1, 2], [3-5], and sentences with two or more bracket groups."""
    found = []
    for sentence in split_sentences(body):
        groups = BRACKET_GROUP.findall(sentence)
        if len(groups) == 1 and groups[0].strip().isdigit():
            found.append((sentence, int(groups[0])))
    return found


def get_reference_entry(references: str, number: int) -> str:
    """Return the text of entry [number] from the reference list.
    The entry starts at a line that begins with [number] and ends where the
    next line beginning with [something] starts. Returns "" if not found
    (we never guess)."""
    start = re.search(rf"^\[{number}\]", references, flags=re.MULTILINE)
    if start is None:
        return ""
    # The next entry starts at the next line that begins with [digits].
    nxt = re.search(r"^\[\d+\]", references[start.end():], flags=re.MULTILINE)
    end = start.end() + nxt.start() if nxt else len(references)
    entry = references[start.end():end]

    # Clean it the same way as the sentences: drop page-number lines,
    # join words split by a hyphen at a line end, join the lines.
    entry = re.sub(r"^\s*\d+\s*$", "", entry, flags=re.MULTILINE)
    entry = re.sub(r"(\w)-\n(\w)", r"\1\2", entry)
    return re.sub(r"\s+", " ", entry).strip()


MAX_LOOKUPS_PER_PAPER = None  # None = ALL sentences; a number (like 10) = only the first ones
MIN_TITLE_SCORE = 0.8        # our own starting value; for title searches only
CANDIDATES_FILE = HERE / "candidates.csv"
CANDIDATE_COLUMNS = ["citing_paper_id", "sentence", "reference_text",
                     "matched_title", "similarity", "abstract", "lookup_method"]


def clean_spaces(text: str) -> str:
    """Turn line breaks and repeated spaces into single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def find_arxiv_id(entry: str) -> str:
    """Look for an arXiv ID like 1607.06450 in a reference entry, written as
    "arXiv:1607.06450", "arXiv: 1607.06450" or "abs/1607.06450" (this also
    covers arxiv.org/abs/...). Returns "" if there is none.
    Old-style IDs (like hep-th/9901001) are not handled."""
    match = re.search(r"(?:arxiv:\s*|abs/)(\d{4}\.\d{4,5})", entry, flags=re.IGNORECASE)
    return match.group(1) if match else ""


# IEEE style: Authors, “Title,” venue  (a comma before the quote, and a
# punctuation mark just inside the closing quote)
IEEE_TITLE = re.compile(r",\s*“([^“”]+?)[,.?!]\s*”")


def guess_title(entry: str) -> str:
    """Guess the title of the cited paper from a reference entry.
    If the entry has a title in quotation marks (IEEE style), use that.
    Otherwise most entries look like: "Authors. Title. Venue, year." so the
    title is the piece right after the authors. This is only a guess; the title
    score and the author check test it. Returns "" if nothing fits."""
    quoted = IEEE_TITLE.search(entry)
    if quoted:
        title = quoted.group(1).rstrip(",.?! ")
        return title if len(title.split()) >= 2 else ""

    # Split after . ? ! but NOT after a one-letter initial like "C." or "V.".
    pieces = re.split(r"(?<=[.?!])(?<!\b[A-Z]\.)\s+", entry)
    if len(pieces) < 2:
        return ""
    # pieces[0] is the author names, so pieces[1] is the title.
    title = re.sub(r",\s*(19|20)\d\d\.?$", "", pieces[1])  # drop ", 2001." at the end
    title = title.rstrip(".?! ")
    if len(title.split()) < 2:
        return ""
    return title


def split_words(text: str) -> list[str]:
    """Lower-case words without accents, for example "Täckström" -> "tackstrom"."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", plain.lower())


def title_score(found_title: str, guessed_title: str) -> float:
    """Share of the SHORTER title's words that also appear in the longer title
    (0 to 1). A reference often gives only the first part of a long title."""
    shorter, longer = sorted([split_words(found_title), split_words(guessed_title)], key=len)
    if not shorter:
        return 0.0
    return round(sum(1 for word in shorter if word in longer) / len(shorter), 2)


def first_author_in_entry(authors: list[str], entry: str) -> bool:
    """True if the last name of the paper's first author is in the entry."""
    if not authors:
        return False
    name = split_words(authors[0])
    return bool(name) and name[-1] in split_words(entry)


def load_answers() -> dict:
    """Read the saved arXiv answers. Empty if there is no cache file yet."""
    if not ANSWERS_FILE.exists():
        return {}
    return json.loads(ANSWERS_FILE.read_text(encoding="utf-8"))


def ask_arxiv(client: arxiv.Client, key: str, search: arxiv.Search) -> list[dict] | None:
    """Return the papers arXiv gives for this search.
    "key" is a short label for the question. If an answer for that key is
    already in the cache file, no request is made.
    Returns None if the request fails. A failure is NOT saved, so it can be
    tried again. An empty answer ("no results") is a real answer and is saved."""
    answers = load_answers()
    if key in answers:
        print(f"    from cache: {key}")
        return answers[key]

    try:
        found = list(client.results(search))  # this is the arXiv request
    except Exception as err:
        print(f"    lookup failed: {type(err).__name__}")
        return None

    answers[key] = [{"title": paper.title,
                     "abstract": paper.summary,
                     "authors": [author.name for author in paper.authors]}
                    for paper in found]
    ANSWERS_FILE.parent.mkdir(exist_ok=True)
    ANSWERS_FILE.write_text(json.dumps(answers, indent=2, ensure_ascii=False), encoding="utf-8")
    return answers[key]


def make_search(entry: str) -> tuple[str, str, arxiv.Search | None]:
    """Decide how to look up one reference entry. NO network use.
    Returns (method, cache key, search). The search is None if there is
    no arXiv ID and no title guess."""
    arxiv_id = find_arxiv_id(entry)
    if arxiv_id:
        return "arxiv_id", f"id:{arxiv_id}", arxiv.Search(id_list=[arxiv_id])
    title = guess_title(entry)
    if not title:
        return "", "", None
    # Keep only letters and digits so the search query cannot be broken.
    query = 'ti:"' + " ".join(re.findall(r"[A-Za-z0-9]+", title)) + '"'
    return "title_search", f"query:{query}", arxiv.Search(query=query, max_results=3)


def lookup_paper(client: arxiv.Client, entry: str) -> dict:
    """Look up the cited paper on arXiv. Returns a dict with the keys
    matched_title, similarity, abstract, lookup_method.
    Method A: if the entry contains an arXiv ID, ask arXiv for exactly that ID.
    Method B: otherwise search arXiv by the guessed title (top 3 results).
    Any failure leaves the fields empty. Nothing is ever filled in by guessing.
    For a title search the abstract is kept only if the title score is at least
    MIN_TITLE_SCORE AND the first author's last name is in the entry. If not,
    we keep the title and score so a person can see why, but leave the
    abstract empty."""
    result = {"matched_title": "", "similarity": "", "abstract": "", "lookup_method": ""}
    guessed = guess_title(entry)

    method, key, search = make_search(entry)
    if search is None:
        return result  # no ID and no title guess: nothing to look up
    result["lookup_method"] = method

    found = ask_arxiv(client, key, search)
    if not found:  # the request failed (None) or arXiv had no results ([])
        return result

    # Best result: first prefer a matching author, then the higher title score.
    best = max(found, key=lambda paper: (first_author_in_entry(paper["authors"], entry),
                                         title_score(paper["title"], guessed)))
    result["matched_title"] = clean_spaces(best["title"])
    result["similarity"] = title_score(best["title"], guessed)
    if method == "title_search":
        if result["similarity"] < MIN_TITLE_SCORE:
            return result  # probably the wrong paper: no abstract
        if not first_author_in_entry(best["authors"], entry):
            print("    rejected: first author is not in the reference entry")
            return result
    result["abstract"] = clean_spaces(best["abstract"])
    return result


def pick_rows(arxiv_id: str) -> list[dict]:
    """Get the single-citation sentences of a paper (see MAX_LOOKUPS_PER_PAPER),
    each with its reference entry. The PDF comes from cache/ if it is there."""
    pdf_path = download_pdf(arxiv_id)
    if pdf_path is None:
        return []
    body, references = split_body_and_references(get_paper_text(pdf_path))
    singles = find_single_citation_sentences(body)[:MAX_LOOKUPS_PER_PAPER]
    return [{"sentence": s, "number": n, "entry": get_reference_entry(references, n)}
            for s, n in singles]


def count_requests() -> None:
    """Show how many arXiv requests a real run would make. NO network use."""
    total = 0
    for arxiv_id in read_ids(IDS_FILE):
        rows = pick_rows(arxiv_id)
        # Sentences that cite the same reference share one lookup.
        entries = {r["number"]: r["entry"] for r in rows}
        by_id = sum(1 for e in entries.values() if find_arxiv_id(e))
        by_title = sum(1 for e in entries.values()
                       if e and not find_arxiv_id(e) and guess_title(e))
        none = len(entries) - by_id - by_title
        print(f"Paper {arxiv_id}: {len(rows)} sentences, {len(entries)} different references")
        print(f"  lookup by arXiv ID: {by_id}, by title search: {by_title}, no lookup possible: {none}")
        total += by_id + by_title
    print(f"Total arXiv requests: {total} (at least {total * PAUSE_SECONDS} seconds of waiting)")


def run_collector() -> None:
    """Look up the cited paper for each picked sentence and write candidates.csv.
    THIS MAKES ARXIV REQUESTS (one every 3 seconds, one connection)."""
    # delay_seconds=3 makes the library wait 3 seconds between requests.
    # num_retries=1: if a request fails, try at most one more time.
    client = arxiv.Client(delay_seconds=PAUSE_SECONDS, num_retries=1)

    with open(CANDIDATES_FILE, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=CANDIDATE_COLUMNS)
        writer.writeheader()

        for arxiv_id in read_ids(IDS_FILE):
            print(f"Paper {arxiv_id}")
            lookups = {}  # reference number -> result, so we ask arXiv only once
            for row in pick_rows(arxiv_id):
                number = row["number"]
                if number not in lookups:
                    print(f"  looking up reference [{number}] ...")
                    # An empty entry has no ID and no title, so lookup_paper
                    # returns empty fields without making a request.
                    lookups[number] = lookup_paper(client, row["entry"])
                found = lookups[number]
                writer.writerow({
                    "citing_paper_id": arxiv_id,
                    "sentence": row["sentence"],
                    "reference_text": row["entry"],
                    "matched_title": found["matched_title"],
                    "similarity": found["similarity"],
                    "abstract": found["abstract"],
                    "lookup_method": found["lookup_method"],
                })
                out.flush()
    print(f"Saved {CANDIDATES_FILE.name}")


BACKUP_FILE = HERE / "candidates_backup.csv"


def read_candidates() -> tuple[list[str], list[dict]]:
    """Read candidates.csv. Returns (column names, rows)."""
    with open(CANDIDATES_FILE, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames), list(reader)


def group_failed_rows(rows: list[dict]) -> dict:
    """Group the rows with no abstract by cache key, so rows that cite the
    same paper share one lookup. NO network use."""
    groups = {}
    for row in rows:
        if row["abstract"]:
            continue  # this row already worked
        method, key, search = make_search(row["reference_text"])
        if search is not None:
            groups.setdefault(key, []).append(row)
    return groups


def retry_count() -> None:
    """Show how many arXiv requests "retry" would make. NO network use."""
    columns, rows = read_candidates()
    saved = load_answers()
    total = 0
    for key, same_rows in group_failed_rows(rows).items():
        needed = key not in saved
        total += needed
        print(f"  {len(same_rows)} row(s), {'1 request' if needed else 'from cache'}: {key}")
    print(f"Total arXiv requests: {total}")


def retry_failed() -> None:
    """Look up only the rows with no abstract and update candidates.csv.
    THIS MAKES ARXIV REQUESTS: one per lookup not in the cache, no retries.
    Stops at the first failed request. The old file is copied to
    candidates_backup.csv before saving."""
    columns, rows = read_candidates()
    client = arxiv.Client(delay_seconds=PAUSE_SECONDS, num_retries=0)
    for key, same_rows in group_failed_rows(rows).items():
        print(f"  looking up {len(same_rows)} row(s): {key}")
        found = lookup_paper(client, same_rows[0]["reference_text"])
        if key not in load_answers():  # nothing was saved: the request failed
            print("Stopping. Rows without an answer are left as they were.")
            break
        for row in same_rows:
            row.update(found)
        print(f"    abstract found: {'yes' if found['abstract'] else 'no'}")

    shutil.copy(CANDIDATES_FILE, BACKUP_FILE)  # keep the old file
    with open(CANDIDATES_FILE, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {CANDIDATES_FILE.name} (old copy: {BACKUP_FILE.name})")


MAX_REQUESTS_PER_ADD = 60  # hard limit for one "add" run (downloads + lookups)
RESULT_COLUMNS = ["matched_title", "similarity", "abstract", "lookup_method"]


def add_new_rows(count_only: bool = False) -> None:
    """Add the sentences that are not in candidates.csv yet, at the END of the
    file. Old rows are not touched. THIS MAKES ARXIV REQUESTS (3-second pause,
    no retries). It stops before looking anything up if more than
    MAX_REQUESTS_PER_ADD requests would be needed, and it stops at the first
    failed lookup.
    count_only=True only shows the number of requests (NO network use)."""
    columns, old_rows = read_candidates()
    done = {(row["citing_paper_id"], row["sentence"]) for row in old_rows}
    # Abstracts we already have, by reference text: no need to ask arXiv again.
    known = {row["reference_text"]: {c: row[c] for c in RESULT_COLUMNS}
             for row in old_rows if row["abstract"]}

    # 1) Get the PDFs (from cache/ if possible) and pick the new sentences.
    ids = read_ids(IDS_FILE)
    downloads = sum(1 for i in ids
                    if not (CACHE_DIR / (i.replace("/", "_") + ".pdf")).exists())
    if count_only and downloads:
        print(f"{downloads} PDFs are not downloaded yet, so lookups cannot be counted.")
        return
    if downloads > MAX_REQUESTS_PER_ADD:
        print(f"Stopping: {downloads} PDF downloads are more than {MAX_REQUESTS_PER_ADD}.")
        return
    picked = {}
    for arxiv_id in ids:
        picked[arxiv_id] = []
        for row in pick_rows(arxiv_id):
            if (arxiv_id, row["sentence"]) not in done:
                done.add((arxiv_id, row["sentence"]))  # skips repeated sentences too
                picked[arxiv_id].append(row)

    # 2) Count the lookups that are not already known or in the cache.
    saved = load_answers()
    needed = set()
    for rows in picked.values():
        for row in rows:
            method, key, search = make_search(row["entry"])
            if row["entry"] not in known and search is not None and key not in saved:
                needed.add(key)
    total = downloads + len(needed)
    print(f"New sentences: {sum(len(rows) for rows in picked.values())}")
    print(f"Requests: {downloads} PDF downloads + {len(needed)} lookups = {total}")
    if total > MAX_REQUESTS_PER_ADD:
        print(f"Stopping: that is more than {MAX_REQUESTS_PER_ADD}. Nothing was looked up.")
        return
    if count_only:
        return

    # 3) Look up the cited papers, one citing paper at a time.
    client = arxiv.Client(delay_seconds=PAUSE_SECONDS, num_retries=0)
    time.sleep(PAUSE_SECONDS)  # a PDF may have been downloaded just now
    for arxiv_id, rows in picked.items():
        print(f"Paper {arxiv_id}: {len(rows)} sentences")
        new_rows = []
        for row in rows:
            if row["entry"] in known:
                found = known[row["entry"]]
            else:
                found = lookup_paper(client, row["entry"])  # repeats come from the cache
                method, key, search = make_search(row["entry"])
                if search is not None and key not in load_answers():
                    print("Stopping: a lookup failed. This paper was not added.")
                    return
            new_rows.append({"citing_paper_id": arxiv_id,
                             "sentence": row["sentence"],
                             "reference_text": row["entry"],
                             **found})
        # "a" means append: add at the end, keep what is already there.
        with open(CANDIDATES_FILE, "a", encoding="utf-8", newline="") as out:
            csv.DictWriter(out, fieldnames=columns).writerows(new_rows)
        print(f"  added {len(new_rows)} rows, "
              f"{sum(1 for r in new_rows if r['abstract'])} with an abstract")


# --- Second round: only "claim-style" sentences, saved to a SEPARATE file ---

CANDIDATES_2_FILE = HERE / "candidates_2.csv"
MAX_CLAIM_ROWS_PER_PAPER = 40               # the usual cap
CLAIM_ROW_CAPS = {"2303.18223": 60}         # papers with a different cap
MAX_REQUESTS_CLAIMS = 150    # hard limit for one "claims-add" run
MAX_FAILURES_IN_A_ROW = 2    # stop after this many failed requests in a row


def pick_claim_rows(arxiv_id: str) -> tuple[int, list[dict]]:
    """Get the sentences that have a claim word and no we/our (see claim_style),
    up to the cap for this paper. Returns (number of all single-citation
    sentences, chosen rows). Downloads the PDF only if it is not in cache/."""
    all_rows = pick_rows(arxiv_id)
    chosen, seen = [], set()
    for row in all_rows:
        if claim_style(row["sentence"]) == "likely" and row["sentence"] not in seen:
            seen.add(row["sentence"])
            chosen.append(row)
    cap = CLAIM_ROW_CAPS.get(arxiv_id, MAX_CLAIM_ROWS_PER_PAPER)
    return len(all_rows), chosen[:cap]


def known_results() -> dict:
    """Abstracts we already have in candidates.csv, by reference text."""
    _, old_rows = read_candidates()
    return {row["reference_text"]: {c: row[c] for c in RESULT_COLUMNS}
            for row in old_rows if row["abstract"]}


def lookups_needed(picked: dict) -> dict:
    """Which lookups need a new request? Returns {cache key: reference entry}."""
    known, saved = known_results(), load_answers()
    needed = {}
    for rows in picked.values():
        for row in rows:
            method, key, search = make_search(row["entry"])
            if search is not None and row["entry"] not in known and key not in saved:
                needed[key] = row["entry"]
    return needed


def preview_claims(ids: list[str]) -> None:
    """Show how many lookups "claims-add" would make, and 10 guessed titles.
    No lookups. The only possible network use is downloading a missing PDF."""
    picked = {}
    for arxiv_id in ids:
        total, picked[arxiv_id] = pick_claim_rows(arxiv_id)
        empty = sum(1 for row in picked[arxiv_id] if not row["entry"])
        print(f"Paper {arxiv_id}: {total} single-[n] sentences, "
              f"{len(picked[arxiv_id])} chosen, {empty} without a reference entry")
    print(f"Lookups needed: {len(lookups_needed(picked))}")

    # 10 different reference entries, spread evenly over all chosen rows.
    entries = list(dict.fromkeys(row["entry"] for rows in picked.values()
                                 for row in rows if row["entry"]))
    step = max(1, len(entries) // 10)
    print("\nPREVIEW of guessed titles")
    for number, entry in enumerate(entries[::step][:10], start=1):
        method = make_search(entry)[0] or "no lookup possible"
        print(f"{number}. [{method}]")
        print(f"   entry: {entry[:200]}")
        print(f"   guess: {guess_title(entry)[:150]}")


def add_claim_rows(ids: list[str]) -> None:
    """Look up the chosen sentences of the given papers and write
    candidates_2.csv. THIS MAKES ARXIV REQUESTS: 3-second pause, no automatic
    retries, at most MAX_REQUESTS_CLAIMS, and it stops after
    MAX_FAILURES_IN_A_ROW failed requests in a row."""
    if CANDIDATES_2_FILE.exists():
        print(f"Stopping: {CANDIDATES_2_FILE.name} already exists.")
        return
    picked = {arxiv_id: pick_claim_rows(arxiv_id)[1] for arxiv_id in ids}
    needed = len(lookups_needed(picked))
    print(f"Lookups needed: {needed}")
    if needed > MAX_REQUESTS_CLAIMS:
        print(f"Stopping: that is more than {MAX_REQUESTS_CLAIMS}.")
        return

    known = known_results()
    client = arxiv.Client(delay_seconds=PAUSE_SECONDS, num_retries=0)
    time.sleep(PAUSE_SECONDS)  # a PDF may have been downloaded just now
    requests_made, failures_in_a_row, failed_keys = 0, 0, set()

    with open(CANDIDATES_2_FILE, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=CANDIDATE_COLUMNS)
        writer.writeheader()
        for arxiv_id, rows in picked.items():
            print(f"Paper {arxiv_id}: {len(rows)} sentences")
            for row in rows:
                method, key, search = make_search(row["entry"])
                if row["entry"] in known:
                    found = known[row["entry"]]
                elif key in failed_keys:  # do not ask again (no retries)
                    found = {**dict.fromkeys(RESULT_COLUMNS, ""), "lookup_method": method}
                else:
                    is_request = search is not None and key not in load_answers()
                    found = lookup_paper(client, row["entry"])
                    if is_request:
                        requests_made += 1
                        if key in load_answers():  # an answer was saved
                            failures_in_a_row = 0
                        else:
                            failures_in_a_row += 1
                            failed_keys.add(key)
                writer.writerow({"citing_paper_id": arxiv_id,
                                 "sentence": row["sentence"],
                                 "reference_text": row["entry"],
                                 **found})
                out.flush()
                if failures_in_a_row >= MAX_FAILURES_IN_A_ROW:
                    print(f"STOPPING: {failures_in_a_row} requests failed in a row. "
                          f"Requests made: {requests_made}")
                    return
    print(f"Saved {CANDIDATES_2_FILE.name}. Requests made: {requests_made}, "
          f"failed: {len(failed_keys)}")


def show_step3_test() -> None:
    """Step 3 test (no network): for each single-citation sentence, show its
    reference entry. download_pdf() reuses cache/, so no request is made."""
    for arxiv_id in read_ids(IDS_FILE):
        print(f"Paper {arxiv_id}")
        pdf_path = download_pdf(arxiv_id)
        if pdf_path is None:
            continue
        body, references = split_body_and_references(get_paper_text(pdf_path))
        singles = find_single_citation_sentences(body)
        entries = [get_reference_entry(references, number) for _, number in singles]
        found = sum(1 for e in entries if e)
        print(f"  sentences with exactly one [n]: {len(singles)}")
        print(f"  reference entry found for: {found} of {len(singles)}")
        for (sentence, number), entry in list(zip(singles, entries))[:2]:
            print(f"  SENTENCE: {sentence}")
            print(f"  REFERENCE [{number}]: {entry}")
            print()


if __name__ == "__main__":
    # Choose what to do from the command line:
    #   python collect.py step3   -> show sentences + reference entries (no network)
    #   python collect.py count   -> count the arXiv requests a run would make (no network)
    #   python collect.py run     -> look up papers on arXiv and write candidates.csv (NETWORK)
    #   python collect.py retry-count -> count the requests "retry" would make (no network)
    #   python collect.py retry   -> look up only the rows with no abstract (NETWORK)
    #   python collect.py add-count -> count the requests "add" would make (no network)
    #   python collect.py add     -> append the sentences not in candidates.csv yet (NETWORK)
    #   python collect.py claims-preview ID ... -> count lookups, show 10 title guesses
    #                                      (network only to download a missing PDF)
    #   python collect.py claims-add ID ...     -> write candidates_2.csv (NETWORK)
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "step3":
        show_step3_test()
    elif action == "count":
        count_requests()
    elif action == "run":
        run_collector()
    elif action == "retry-count":
        retry_count()
    elif action == "retry":
        retry_failed()
    elif action == "add-count":
        add_new_rows(count_only=True)
    elif action == "add":
        add_new_rows()
    elif action == "claims-preview" and len(sys.argv) > 2:
        preview_claims(sys.argv[2:])
    elif action == "claims-add" and len(sys.argv) > 2:
        add_claim_rows(sys.argv[2:])
    else:
        print("Usage: python collect.py step3 | count | run | retry-count | retry | "
              "add-count | add | claims-preview ID ... | claims-add ID ...")
