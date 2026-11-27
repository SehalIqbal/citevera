"""
Matcher (build step 5): find the real paper behind a reference entry.

Steps for one record:
  1. Guess the title, first author and year from the reference text.
  2. Ask the sources in order (OpenAlex, Crossref, Semantic Scholar, arXiv):
     first by the DOI written in the entry, then by title; stop at the first match.
  3. Score each candidate (0 to 1):
       0.6 x title similarity + 0.25 x first author found + 0.15 x year fits
  4. Accept the best one only if score >= 0.80 AND title similarity >= 0.80.
     Two different papers that both pass and score within 0.05 = "ambiguous".
Not accepted = verdict "could not verify" with a note. We never guess.
"""
import difflib
import re
import unicodedata

import requests

from citecheck import author_year, budget, openalex
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp
from citecheck.record import CitationRecord, MatchedPaper

logger = get_logger("matcher")

MIN_SCORE = 0.80        # our own starting value, see DECISIONS.md
MIN_TITLE = 0.80        # the title alone must also be this similar
AMBIGUOUS_GAP = 0.05    # two different papers closer than this = ambiguous
WEIGHTS = {"title": 0.6, "author": 0.25, "year": 0.15}

YEAR = r"(?:19|20)\d\d"
DOI = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)
# "Authors, “Title,” venue" (IEEE style)
QUOTED_TITLE = re.compile(r"[“\"]([^“”\"]{10,300}?)[,.?!]?[”\"]")
# "Surname, A., Surname, B. Title" : the authors end at the last initial.
INITIALS_AUTHORS = re.compile(r"^.*?[A-Z]\.(?:\s*[A-Z]\.)*(?=\s+[A-Z0-9][a-z0-9])")
# Split after . ? ! but not after a one-letter initial like "N."
PIECE_END = re.compile(r"(?<=[.?!])(?<!\b[A-Z]\.)\s+")


# ---------------------------------------------------------------------------
# Reading the reference entry
# ---------------------------------------------------------------------------

def words(text: str) -> list[str]:
    """Small letters and digits only, without accents: "Täckström" -> "tackstrom"."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", plain.lower())


def strip_number(entry: str) -> str:
    """Remove a leading "[12]" or "12." from a numbered entry."""
    return re.sub(r"^\s*(?:\[\d+\]|\d+\.)\s*", "", entry)


def guess_title(entry: str) -> str:
    """Guess the title of the cited work. Returns "" if nothing fits."""
    entry = strip_number(entry)
    quoted = QUOTED_TITLE.search(entry)
    if quoted:
        return quoted.group(1).strip()
    year_in_brackets = re.search(rf"\({YEAR}[a-z]?\)\.?\s*", entry[:300])
    if year_in_brackets:                         # "Smith, A. (2020). Title. ..."
        rest = entry[year_in_brackets.end():]
    elif author_year.SURNAME_INITIAL.match(entry) and INITIALS_AUTHORS.match(entry):
        rest = entry[INITIALS_AUTHORS.match(entry).end():]   # "Bell, S., and Bala, K. Title"
    else:                                        # "Fabio Petroni, ... Miller. Title"
        pieces = PIECE_END.split(entry, maxsplit=1)
        rest = pieces[1] if len(pieces) == 2 else ""
    title = PIECE_END.split(rest.strip(), maxsplit=1)[0]
    title = re.sub(rf",\s*{YEAR}[a-z]?\.?$", "", title).strip(" .")
    return title if len(title.split()) >= 2 else ""


def first_author(entry: str) -> str:
    """The first author's surname as a simple key ("" if unknown)."""
    name = author_year.entry_surname(strip_number(entry))
    return author_year.name_key(name)


def entry_year(entry: str) -> int | None:
    years = author_year.entry_years(strip_number(entry))
    return int(years[0][:4]) if years else None


def find_doi(entry: str) -> str:
    """A DOI written in the entry ("" if none). Trailing dots are removed.
    PDF text can break a DOI after a "/" ("10.18653/v1/ D19-1250"): join it first."""
    entry = re.sub(r"(\b10\.\d{4,9}/\S*/)\s+", r"\1", entry)
    match = DOI.search(entry)
    return match.group().rstrip(".,;") if match else ""


# ---------------------------------------------------------------------------
# Scoring candidates
# ---------------------------------------------------------------------------

def title_similarity(a: str, b: str) -> float:
    """How alike two titles are, from 0 to 1 (Python's difflib on the words)."""
    left, right = " ".join(words(a)), " ".join(words(b))
    if not left or not right:
        return 0.0
    return round(difflib.SequenceMatcher(None, left, right).ratio(), 2)


def author_found(surname: str, work: dict) -> bool:
    """Is the surname among the first 3 authors of the work?"""
    names = [a.get("author", {}).get("display_name") or "" for a in work.get("authorships", [])]
    return bool(surname) and surname in {author_year.name_key(n) for n in names[:3]}


def year_fits(year: int | None, work: dict) -> bool:
    """Within one year: a preprint and its published version often differ by one."""
    found = work.get("publication_year")
    return year is not None and found is not None and abs(found - year) <= 1


def score(entry: str, title: str, work: dict) -> dict:
    """The scores of one candidate work."""
    parts = {"title": title_similarity(title, work.get("display_name") or ""),
             "author": float(author_found(first_author(entry), work)),
             "year": float(year_fits(entry_year(entry), work))}
    total = round(sum(WEIGHTS[name] * value for name, value in parts.items()), 2)
    return {"work": work, "score": total, **parts}


def accepted(candidate: dict) -> bool:
    return candidate["score"] >= MIN_SCORE and candidate["title"] >= MIN_TITLE


def same_paper(a: dict, b: dict) -> bool:
    """Two OpenAlex records of ONE paper (for example preprint and published)."""
    title_a, title_b = a["work"].get("display_name") or "", b["work"].get("display_name") or ""
    return title_similarity(title_a, title_b) >= 0.95 and a["author"] and b["author"]


def to_paper(work: dict, source: str) -> MatchedPaper:
    doi = (work.get("doi") or "").replace("https://doi.org/", "") or None
    work_id = work.get("id") or None
    return MatchedPaper(
        title=work.get("display_name") or "",
        authors=[a.get("author", {}).get("display_name") or ""
                 for a in work.get("authorships", [])],
        year=work.get("publication_year"),
        doi=doi,
        openalex_id=work_id if str(work_id).startswith("https://openalex.org/") else None,
        source=source,
        source_id=work_id,
        arxiv_id=work.get("arxiv_id") or None,
        pdf_url=work.get("pdf_url") or None,
        abstract=work.get("abstract") or openalex.abstract_text(work))


# ---------------------------------------------------------------------------
# Matching one record
# ---------------------------------------------------------------------------

def could_not_verify(record: CitationRecord, why: str) -> CitationRecord:
    record.verdict = "could not verify"
    record.notes.append(why)
    return record


def choose(entry: str, title: str, works: list[dict]) -> dict:
    """Pick the best work of ONE source. Returns {"kind": "match" | "ambiguous" |
    "none", ...}. The rules are the same for every source."""
    # With a DOI hit but no guessed title, compare with the work's own title.
    candidates = [score(entry, title or w.get("display_name") or "", w) for w in works]
    candidates.sort(key=lambda c: c["score"], reverse=True)
    good = [c for c in candidates if accepted(c)]
    if not good:
        return {"kind": "none", "best": candidates[0]["score"] if candidates else 0}

    best, others = good[0], good[1:]
    versions = [c for c in others if same_paper(best, c)]
    rivals = [c for c in others if not same_paper(best, c)
              and best["score"] - c["score"] < AMBIGUOUS_GAP]
    if rivals:
        names = " | ".join(c["work"].get("display_name", "")[:60] for c in [best] + rivals)
        return {"kind": "ambiguous", "note": f"ambiguous: {len(rivals) + 1} different papers "
                                             f"match about equally well: {names}"}
    notes = []
    if versions:
        # Prefer the version whose year is the reference's year, then one with an abstract.
        year = entry_year(entry)
        group = [best] + versions
        group.sort(key=lambda c: (c["work"].get("publication_year") == year,
                                  bool(c["work"].get("abstract") or
                                       c["work"].get("abstract_inverted_index")),
                                  c["score"]), reverse=True)
        best = group[0]
        notes.append(f"{{source}} has {len(group)} versions of this paper; "
                     "used the one that fits the reference best")
    return {"kind": "match", "best": best, "notes": notes}


def ask_source(search: dict, kind: str, value: str):
    """One question to one source. Returns (answer, problem): problem is "" when
    the source answered, else a short reason. Never raises for network trouble."""
    try:
        return search[kind](value), ""
    except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
        return None, f"NOT RUN ({error})"
    except RateLimitGiveUp:
        return None, "rate limit, gave up after retries"
    except (requests.RequestException, openalex.HttpStatusError, ValueError, KeyError) as error:
        return None, f"network or server error ({type(error).__name__})"


def default_sources() -> list:
    """The cascade, see sources.py. Imported here, on first use, so offline
    checks never load network code."""
    from citecheck import sources
    return sources.cascade()


# ---------------------------------------------------------------------------
# Titles with a word glued by a lost hyphen ("stackaugmented")
# ---------------------------------------------------------------------------

# Common second parts of hyphenated words in paper titles. A long word that
# ends with one of them is probably two words glued together by the PDF.
SECOND_PARTS = ["augmented", "based", "aware", "driven", "free", "level", "scale", "wise",
                "shot", "supervised", "trained", "guided", "specific", "agnostic",
                "oriented", "dependent", "independent", "efficient", "sensitive"]


def title_variants(title: str) -> list[str]:
    """A second version of the title with glued words split again, or [] if
    nothing looks glued. "stackaugmented" -> "stack-augmented",
    "state-of-theart" -> "state-of-the-art"."""
    fixed = re.sub(r"\btheart\b", "the-art", title, flags=re.IGNORECASE)

    def split(match: re.Match) -> str:
        word = match.group()
        for second in SECOND_PARTS:
            first = word[:-len(second)]
            if word.lower().endswith(second) and len(first) >= 3:
                return f"{first}-{word[-len(second):]}"
        return word
    fixed = re.sub(r"\b[A-Za-z]{9,}\b", split, fixed)
    return [fixed] if fixed != title else []


# ---------------------------------------------------------------------------
# Matching one record
# ---------------------------------------------------------------------------

def search_titles(record, entry: str, title: str, sources: list, doi_hit, state: dict):
    """Title search, source by source; stops at the first match. Returns the
    finished record, or None when nothing was found (state is updated)."""
    for name, search_one in sources:
        works, problem = ask_source(search_one, "title", title)
        if problem:
            state["problems"].append(f"{name}: {problem}")
            continue
        state["answered"].append(name)
        result = choose(entry, title, works or [])
        if result["kind"] == "ambiguous":
            return could_not_verify(record, f"{result['note']} ({name})")
        if result["kind"] == "match":
            found_doi = (result["best"]["work"].get("doi") or "").lower()
            if doi_hit and (doi_hit[1].get("doi") or "").lower() != found_doi:
                return could_not_verify(
                    record, f"sources disagree: the DOI points to one paper ({doi_hit[0]}), "
                            f"the title search finds another ({name}); none was taken")
            return accept(record, result, name, state["real"])
        state["best"] = max(state["best"], result["best"])
    return None


def match_record(record: CitationRecord, search: dict | None = None,
                 sources: list | None = None) -> CitationRecord:
    """Fill record.matched_paper and match_score, or set "could not verify".
    "search" (one source) or "sources" (a cascade) can be fakes in tests."""
    real = search is None and sources is None
    if sources is None:
        sources = [("openalex", search)] if search else default_sources()
    entry = record.reference_text
    if not entry:
        return could_not_verify(record, "no reference entry to look up")
    title = guess_title(entry)
    doi = find_doi(entry)
    if not title and not doi:
        return could_not_verify(record, "could not find a title in the reference entry")

    state = {"problems": [], "answered": [], "best": 0.0, "real": real}
    doi_hit = None   # (source, work) found through the DOI written in the entry

    # 1. The DOI written in the entry, in the first source that knows it.
    if doi:
        for name, search_one in sources:
            if "doi" not in search_one:
                continue
            work, problem = ask_source(search_one, "doi", doi)
            if problem:
                state["problems"].append(f"{name}: {problem}")
                continue
            state["answered"].append(name)
            if work:
                doi_hit = (name, work)
                break
    if doi_hit:
        result = choose(entry, title, [doi_hit[1]])
        if result["kind"] == "match":
            return accept(record, result, doi_hit[0], real)
        record.notes.append(f"the DOI in the entry points to a paper that does not match "
                            f"the reference well ({doi_hit[0]}, score {result.get('best')})")

    # 2. Title search; if nothing is found, once more with glued words split.
    if title:
        for attempt in [title] + title_variants(title):
            finished = search_titles(record, entry, attempt, sources, doi_hit, state)
            if finished is not None:
                if attempt != title and finished.matched_paper:
                    finished.notes.append(f"matched after splitting a glued word in the "
                                          f"title: {attempt!r}")
                return finished

    for problem in state["problems"]:
        record.notes.append(f"matcher: {problem}")
    if not state["answered"]:
        record.status = "error"
        record.notes.append("matcher failed: no source could be asked")
        return record
    searched = ", ".join(dict.fromkeys(state["answered"]))
    return could_not_verify(
        record, f"no paper in {searched} matches well enough (best score {state['best']}, "
                f"needed {MIN_SCORE}; searched for: {title[:80]!r})")


def accept(record: CitationRecord, result: dict, source: str, real: bool) -> CitationRecord:
    best = result["best"]
    record.notes.extend(note.replace("{source}", source) for note in result["notes"])
    if real and source == "openalex" and best["work"].get("id"):
        openalex.save_work(best["work"])   # keep the work for the Retriever
    record.matched_paper = to_paper(best["work"], source)
    record.match_score = best["score"]
    record.status = "matched"
    if not best["author"]:
        record.notes.append("matched paper: first author not found among its first 3 authors")
    if not best["year"]:
        record.notes.append("matched paper: year differs by more than one, or is unknown")
    return record
