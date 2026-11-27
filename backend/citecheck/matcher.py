"""
Matcher (build step 5): find the real paper behind a reference entry.

Steps for one record:
  1. Guess the title, first author and year from the reference text.
  2. Ask OpenAlex: by DOI if the entry has one, else by title.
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


def to_paper(work: dict) -> MatchedPaper:
    doi = (work.get("doi") or "").replace("https://doi.org/", "") or None
    return MatchedPaper(
        title=work.get("display_name") or "",
        authors=[a.get("author", {}).get("display_name") or ""
                 for a in work.get("authorships", [])],
        year=work.get("publication_year"),
        doi=doi,
        openalex_id=work.get("id"))


# ---------------------------------------------------------------------------
# Matching one record
# ---------------------------------------------------------------------------

def could_not_verify(record: CitationRecord, why: str) -> CitationRecord:
    record.verdict = "could not verify"
    record.notes.append(why)
    return record


def find_candidates(entry: str, title: str, search) -> list[dict]:
    """Ask OpenAlex. A DOI written in the entry is tried first."""
    doi = find_doi(entry)
    if doi:
        work = search["doi"](doi)
        if work:
            return [work]
    return search["title"](title) if title else []


DEFAULT_SEARCH = {"doi": openalex.work_by_doi, "title": openalex.search_works}


def match_record(record: CitationRecord, search: dict | None = None) -> CitationRecord:
    """Fill record.matched_paper and match_score, or set "could not verify".
    "search" can be replaced by fake functions in tests (no network)."""
    search = search or DEFAULT_SEARCH
    entry = record.reference_text
    if not entry:
        return could_not_verify(record, "no reference entry to look up")
    title = guess_title(entry)
    if not title and not find_doi(entry):
        return could_not_verify(record, "could not find a title in the reference entry")

    try:
        works = find_candidates(entry, title, search)
    except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
        record.status = "error"
        record.notes.append(f"matcher NOT RUN: {error}")
        return record
    except RateLimitGiveUp:
        record.status = "error"
        record.notes.append("matcher failed: OpenAlex rate limit, gave up after retries")
        return record
    except (requests.RequestException, openalex.HttpStatusError, ValueError) as error:
        record.status = "error"
        record.notes.append(f"matcher failed: network or server error ({type(error).__name__})")
        return record

    # With a DOI hit but no guessed title, compare with the work's own title.
    candidates = [score(entry, title or w.get("display_name") or "", w) for w in works]
    candidates.sort(key=lambda c: c["score"], reverse=True)
    good = [c for c in candidates if accepted(c)]
    if not good:
        best = candidates[0]["score"] if candidates else 0
        return could_not_verify(
            record, f"no paper in OpenAlex matches well enough (best score {best}, "
                    f"needed {MIN_SCORE}; searched for: {title[:80]!r})")

    best, others = good[0], good[1:]
    versions = [c for c in others if same_paper(best, c)]
    rivals = [c for c in others if not same_paper(best, c)
              and best["score"] - c["score"] < AMBIGUOUS_GAP]
    if rivals:
        names = " | ".join(c["work"].get("display_name", "")[:60] for c in [best] + rivals)
        return could_not_verify(record, f"ambiguous: {len(rivals) + 1} different papers "
                                        f"match about equally well: {names}")
    if versions:
        # Prefer the version whose year is the reference's year, then one with an abstract.
        year = entry_year(entry)
        group = [best] + versions
        group.sort(key=lambda c: (c["work"].get("publication_year") == year,
                                  bool(c["work"].get("abstract_inverted_index")),
                                  c["score"]), reverse=True)
        best = group[0]
        record.notes.append(f"OpenAlex has {len(group)} versions of this paper; "
                            "used the one that fits the reference best")

    if search is DEFAULT_SEARCH:  # real run: keep the work for the Retriever
        openalex.save_work(best["work"])
    record.matched_paper = to_paper(best["work"])
    record.match_score = best["score"]
    record.status = "matched"
    if not best["author"]:
        record.notes.append("matched paper: first author not found among its first 3 authors")
    if not best["year"]:
        record.notes.append("matched paper: year differs by more than one, or is unknown")
    return record
