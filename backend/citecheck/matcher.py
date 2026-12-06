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

from citecheck import author_year, budget, openalex, webcache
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
# Split after . ? ! but not after a one-letter initial like "N.", and not after
# "vs." or "v." (as in "variability vs. specificity": section 11, fix a).
PIECE_END = re.compile(r"(?<=[.?!])(?<!\b[A-Z]\.)(?<!\bvs\.)(?<!\bVs\.)(?<!\bv\.)\s+")
# Section 11, fix b: what title COMPARISON ignores (the stored title is not changed):
# HTML tags like <i>...</i>, and a leading retraction label such as "RETRACTED:",
# "RETRACTED ARTICLE:", "Retracted:" or "WITHDRAWN:".
HTML_TAG = re.compile(r"<[^>]+>")
TITLE_LABEL = re.compile(r"^\s*(?:RETRACTED ARTICLE|RETRACTED|Retracted|WITHDRAWN)\s*:\s*")
# A guessed title must not start with "et al." (section 11, fix a).
LEADING_ET_AL = re.compile(r"^et al\.?,?\s*")
# A4 Fix A: "Brown et al." / "Brown et al" at the END of the first author.
TRAILING_ET_AL = re.compile(r"\s+et\.?\s+al\.?\s*$", re.IGNORECASE)
# A4 Fix B: a name suffix in an index's author name ("Brown Jr., Tom", "Tom Brown III").
# Case-sensitive, and only before a comma or at the end, so "Ivanov" is safe.
NAME_SUFFIX = re.compile(r"(?:,\s*|\s+)(?:Jr|Sr|II|III|IV)\.?(?=\s*,|\s*$)")

# U5 patterns for references written WITHOUT quotes around the title.
# Springer: "Liu, X., Lin, D.: Title. In: Venue (2023)": ends with the year in brackets.
SPRINGER_END = re.compile(rf"\({YEAR}[a-z]?\)\.?\s*$")
# APA: "... Lin, D. (2023). Title. Venue." : the year in brackets comes right after
# an initial (the end of the author list), however long the author list is.
APA_YEAR = re.compile(rf"(?<=[A-Z]\.)\s*\({YEAR}[a-z]?\)\.\s+")
# One name written initials first: "A. Barrón-Cedeño", "J. M. Struss", "M.-W. Chang",
# "G. Da San Martino". Initials, then one to three capitalised words.
INITIALS_FIRST_NAME = r"(?:[A-Z]\.(?:-[A-Z]\.)?\s*)+[A-ZÀ-Ý][^\s,]*(?:\s+[A-ZÀ-Ý][^\s,]*){0,2}"
# CEUR / Elsevier: "A. Name, B. Name, Title, in: Venue": a list of such names, each
# followed by a comma, and then text that is NOT another name. The title must
# start right there ((?=\S): the list may not give back a space), and it may not
# be "and", "&", an initial like "D. " or a full name like "Michael Cogswell,".
# This stops the list from ending one name early in the unquoted style
# "A. Name, B. Name, and C. Name. Title" or in "A. Name, Bob Name, ...".
# "et al." WITHOUT a comma after it ("…, M. Name, et al. Title.") is the unquoted
# style, not this one, so the list may not end there (section 11, fix a).
NAME_LIST_COMMA = re.compile(rf"^(?:{INITIALS_FIRST_NAME},\s*)+(?:et al\.,\s*)?"
                             rf"(?=\S)(?!and\b|&|et al\.(?!,)|[A-Z]\.(?:-[A-Z]\.)?\s"
                             rf"|[A-Z][a-z]+\s+[A-Z][\w'’-]+,)")
# Where the title of such a reference ends: ", in:" or ", In " or a typical venue
# word or a year after a comma ("..., Title, Proceedings of ...", "..., Title, 2019.").
VENUE_WORDS = r"in:|In\s|Proceedings|Proc\.|arXiv|CoRR|Journal|Transactions|Advances in"
TITLE_END_COMMA = re.compile(rf",\s+(?:{VENUE_WORDS}|{YEAR}\b)")

# Step A: the author list "Surname, A., Surname, B. C., and Surname, D.-E. Title".
# One unit = a surname (one or two words, particles such as "van" allowed) and its
# initials ("K.", "H. A. A. K.", "J.-R."), maybe with a short lowercase particle
# ("Werra, L. v." for "von Werra"). Units are joined by ", ", ", and ", " and " or
# "&"; "et al." may end the list. The list ends before a space or a ":". The title
# starts right after it, whatever its first letter or word looks like ("A Survey",
# "CAMEL", "tau-"); a "(2023)." right after the list is skipped.
INITIALS = rf"{author_year._CAPITAL}\.(?:-{author_year._CAPITAL}\.)?"
AUTHOR_UNIT = (rf"{author_year._PARTICLES}{author_year._CAPITAL}{author_year._REST}"
               rf"(?:\s+{author_year._CAPITAL}{author_year._REST})?,\s+{INITIALS}(?:\s*{INITIALS})*"
               r"(?:\s+[a-z]\.)?")
AUTHOR_CHAIN = re.compile(rf"^{AUTHOR_UNIT}(?:(?:,\s+(?:and\s+|&\s+)?|\s+(?:and|&)\s+){AUTHOR_UNIT})*"
                          rf"(?:,?\s+et al\.)?(?=:|\s(?!\s*(?:{INITIALS}|[a-z]\.)))")   # never inside a name
# Step A safety net: a guessed title that starts like a venue or an arXiv line is
# not a title. These starts are always a venue:
VENUE_START = re.compile(r"^(?:in:|In:|Proceedings|Proc\.|arXiv|CoRR|Journal|Transactions|"
                         r"Advances in)")
# A start with "In " is a venue only if it also looks like one (so "In Defense of
# ..." stays a title): a venue word follows, or there is a year or an "(ICLR)".
IN_VENUE_WORD = re.compile(r"^In\s+(?:the\s+)?(?:Proceedings|Proc\.|arXiv|CoRR|Journal|"
                           r"Transactions|Advances|International|Conference|Workshop|Annual|"
                           r"Symposium)\b")
YEAR_OR_ACRONYM = re.compile(rf"\b{YEAR}\b|\([A-Z][A-Za-z0-9&-]*[A-Z][A-Za-z0-9&-]*\)")


# C6: signs that a reference is a book (or another non-paper source): an ISBN,
# an edition marker, or a publisher word. General words only, no publisher names.
ISBN = re.compile(r"\bISBN(?:-1[03])?:?\s*[0-9][0-9 -]{8,16}[0-9Xx]\b")
PUBLISHER_WORD = re.compile(r"\b(?:Press|Publishing|Publishers|Publications|Verlag|Books)\b|"
                            r"&\s+Sons\b")
BOOK_NOTE = "book or non-paper source, not checkable in paper databases"
# A paper in a conference or journal can also name a publisher ("... Proceedings
# of ..., 2015. MIT Press."): any of these words means it is NOT a book.
PAPER_VENUE = re.compile(r"\bIn:|\bIn\s+(?:the\s+)?(?:Proc|Advances)|\b(?:Proceedings|Proc\.|"
                         r"Conference|Workshop|Symposium|Journal|Transactions|arXiv|CoRR)\b")


def looks_like_book(entry: str) -> bool:
    """C6: True if the entry has an ISBN, an edition marker or a publisher word,
    and NO conference, journal or arXiv word. Only used AFTER the search found no
    paper, and only when the entry has no DOI and no arXiv ID: a book that IS
    found keeps its match."""
    sign = ISBN.search(entry) or EDITION.search(entry) or PUBLISHER_WORD.search(entry)
    return bool(sign) and not PAPER_VENUE.search(entry)


def looks_like_venue(piece: str) -> bool:
    """Step A: True if this piece is a venue or an arXiv line, not a title."""
    if VENUE_START.match(piece):
        return True
    if piece.startswith("In "):
        return bool(IN_VENUE_WORD.match(piece) or YEAR_OR_ACRONYM.search(piece))
    return False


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


def springer_title(entry: str) -> str:
    """U5, Springer style "Authors: Title. In: Venue (Year)". The authors end at the
    first ": " and must look like authors: they END with an initial ("Lin, D.:"),
    or they are one short name such as an organisation ("OpenAI:"). The title
    ends at ". In: " or, without "In:", at the first sentence end."""
    if not SPRINGER_END.search(entry) or ": " not in entry:
        return ""
    authors, rest = entry.split(": ", 1)
    if not (re.search(r"\b[A-Z]\.$", authors.strip())
            or (len(authors) <= 40 and " " not in authors.strip())):
        return ""
    title = rest.split(". In: ", 1)[0] if ". In: " in rest else PIECE_END.split(rest, maxsplit=1)[0]
    return title.strip(" .")


def name_list_title(entry: str) -> str:
    """U5, CEUR / Elsevier style "A. Name, B. Name, Title, in: Venue" (names with
    the initials first, all followed by commas). The title is the text after the
    last name, up to ", in:", a venue word or a year after a comma."""
    names = NAME_LIST_COMMA.match(entry)
    if not names:
        return ""
    rest = entry[names.end():]
    end = TITLE_END_COMMA.search(rest)
    title = rest[:end.start()] if end else PIECE_END.split(rest, maxsplit=1)[0]
    return title.strip(" .,")


def guess_title(entry: str) -> str:
    """Guess the title of the cited work. Returns "" if nothing fits.
    A leading "et al." is never part of a title (section 11, fix a)."""
    title = LEADING_ET_AL.sub("", read_title(entry))
    return title if len(title.split()) >= 2 else ""


def read_title(entry: str) -> str:
    """The rules that read the title from one reference entry (see guess_title)."""
    entry = strip_number(entry)
    quoted = QUOTED_TITLE.search(entry)
    if quoted:
        return quoted.group(1).strip()
    # U5: styles without quotes, tried before the older rules below.
    for rule in (springer_title, name_list_title):
        title = rule(entry)
        if len(title.split()) >= 2:
            return title
    apa = APA_YEAR.search(entry)           # U5: APA, also with very long author lists
    if apa:
        title = PIECE_END.split(entry[apa.end():].strip(), maxsplit=1)[0].strip(" .")
        if len(title.split()) >= 2:
            return title
    year_in_brackets = re.search(rf"\({YEAR}[a-z]?\)\.?\s*", entry[:300])
    # Step A: the whole author chain first; the older pattern only if the chain does not fit.
    authors = (AUTHOR_CHAIN.match(entry) or INITIALS_AUTHORS.match(entry)
               if author_year.SURNAME_INITIAL.match(entry) else None)
    if year_in_brackets:                         # "Smith, A. (2020). Title. ..."
        rest = entry[year_in_brackets.end():]
    elif authors:                                # "Bell, S., and Bala, K. Title"
        rest = re.sub(rf"^:?\s*(?:\({YEAR}[a-z]?\)\.?\s*)?", "", entry[authors.end():])
    else:                                        # "Fabio Petroni, ... Miller. Title"
        pieces = PIECE_END.split(entry, maxsplit=1)
        rest = pieces[1] if len(pieces) == 2 else ""
    title = PIECE_END.split(rest.strip(), maxsplit=1)[0]
    title = re.sub(rf",\s*{YEAR}[a-z]?\.?$", "", title).strip(" .")
    # Step A safety net: a piece that starts like a venue or an arXiv line is not
    # the title. Then there is no guess (the piece after it is a year, a volume or
    # an ID, never the title, so it is not tried).
    if looks_like_venue(title):
        return ""
    return title if len(title.split()) >= 2 else ""


def first_author(entry: str) -> str:
    """The first author's surname as a simple key ("" if unknown)."""
    name = author_year.entry_surname(strip_number(entry))
    # A4 Fix A: IEEE style "T. B. Brown et al., ..." keeps "et al" before the
    # first comma; remove it, or the key would be "al". Only here: the Finder's
    # entry_surname is not changed.
    name = TRAILING_ET_AL.sub("", name)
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

# C6: an edition marker in a book title (", 4th edition", "(4th Edition)",
# "Second ed."). Not part of the title when titles are COMPARED.
EDITION = re.compile(r"[,(]?\s*\b(?:\d+(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|"
                     r"seventh|eighth|ninth|tenth)\s+(?:edition\b|ed\.)\)?", re.IGNORECASE)


def comparable_title(title: str) -> str:
    """The title as it is COMPARED: without HTML tags, without a leading
    retraction label (section 11, fix b) and without an edition marker (C6).
    Only for comparing; never stored. (Case and punctuation are ignored later,
    by words().)"""
    return EDITION.sub(" ", TITLE_LABEL.sub("", HTML_TAG.sub(" ", title or "")))


def title_similarity(a: str, b: str) -> float:
    """How alike two titles are, from 0 to 1 (Python's difflib on the words),
    ignoring HTML tags and a leading "RETRACTED:"-style label."""
    left, right = " ".join(words(comparable_title(a))), " ".join(words(comparable_title(b)))
    if not left or not right:
        return 0.0
    return round(difflib.SequenceMatcher(None, left, right).ratio(), 2)


def work_author_key(name: str) -> str:
    """A4 Fix B: the key of one author name from an index. Indexes write
    "Given Surname" ("Tom B. Brown") or sometimes "Surname, Given" ("Brown, Tom B.").
    First drop a suffix (Jr., Sr., II, III, IV), then, if there is a comma, keep
    the part before it: "Brown Jr., Tom" -> brown, "van den Oord, Aäron" -> oord,
    "OpenAI, Inc." -> openai. Without a comma: the last word, as before."""
    name = NAME_SUFFIX.sub("", name)
    if "," in name:
        name = name.split(",", 1)[0]
    return author_year.name_key(name)


def author_found(surname: str, work: dict) -> bool:
    """Is the surname among the first 3 authors of the work?"""
    names = [a.get("author", {}).get("display_name") or "" for a in work.get("authorships", [])]
    return bool(surname) and surname in {work_author_key(n) for n in names[:3]}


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


# ---------------------------------------------------------------------------
# Step B: a paper found by the arXiv ID or DOI written in the reference
# ---------------------------------------------------------------------------

ID_MIN_SHARE = 0.80        # this share of the record title's words must be in the entry
ID_MIN_TITLE_WORDS = 3     # a shorter record title could fit any entry by chance
# The Latin names of the Greek small letters (final sigma too), for fold_words.
GREEK_NAMES = dict(zip(
    "αβγδεζηθικλμνξοπρσςτυφχψω",
    ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa",
     "lambda", "mu", "nu", "xi", "omicron", "pi", "rho", "sigma", "sigma", "tau", "upsilon",
     "phi", "chi", "psi", "omega"]))


def fold_words(text: str) -> list[str]:
    """The words of a text, written the same way on both sides: NFKC, lower case,
    Greek letters as their names ("τ" -> "tau"), accents removed, letters and
    digits only. So "τ-bench" and "tau-bench" give the same words."""
    text = unicodedata.normalize("NFKC", text or "").lower()
    text = unicodedata.normalize("NFD", text)   # "ά" -> "α" + accent mark
    text = "".join(GREEK_NAMES.get(letter, letter) for letter in text)
    return words(text)


def title_share_in_entry(work: dict, entry: str) -> float:
    """The share (0 to 1) of the record title's words that appear anywhere in the
    whole reference entry. 0 for a title shorter than ID_MIN_TITLE_WORDS."""
    title_words = fold_words(comparable_title(work.get("display_name") or ""))
    if len(title_words) < ID_MIN_TITLE_WORDS:
        return 0.0
    in_entry = set(fold_words(entry))
    return round(sum(word in in_entry for word in title_words) / len(title_words), 2)


ENTRY_START_WORDS = 4   # the record's first author must be among these first words


def author_fits_entry(entry: str, work: dict) -> bool:
    """Step B author test, robust to author styles the first_author() rule cannot
    read ("Okafor N, Brandt K.", "Anna Example and Bob Test."): True if the
    surname of the record's FIRST author is among the first 4 words of the entry
    (after its number, same fold), or if the entry's first author (first_author)
    is among ALL the record's authors. A reference with another first author
    (the right ID, wrong details) does not fit."""
    names = [a.get("author", {}).get("display_name") or "" for a in work.get("authorships", [])]
    keys = [work_author_key(name) for name in names]
    start = fold_words(strip_number(entry))[:ENTRY_START_WORDS]
    if keys and keys[0] and keys[0] in start:
        return True
    surname = first_author(entry)
    return bool(surname) and surname in set(keys)


def id_hit_fits(entry: str, work: dict) -> bool:
    """Step B acceptance for a record found by an ID or DOI: its title is in the
    WHOLE entry (not compared with the guessed title) and an author fits.
    The year is not used: arXiv versions and published versions differ by year."""
    return title_share_in_entry(work, entry) >= ID_MIN_SHARE and author_fits_entry(entry, work)


def id_hit_result(entry: str, work: dict) -> dict:
    """The result dict accept() expects, for a record accepted by id_hit_fits."""
    share = title_share_in_entry(work, entry)
    # "author" and "year" are only for accept()'s notes ("first author not found
    # among its first 3 authors", "year differs"): they do not decide anything here.
    best = {"work": work, "score": share, "title": share,
            "author": float(author_found(first_author(entry), work)),
            "year": float(year_fits(entry_year(entry), work))}
    return {"kind": "match", "best": best, "notes": []}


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

def could_not_verify(record: CitationRecord, why: str, reason: str = "not_found") -> CitationRecord:
    """C7: "reason" says WHY, so the card can say it plainly (see record.py)."""
    record.verdict = "could not verify"
    record.unverified_reason = reason
    record.notes.append(why)
    return record


def book_result(record: CitationRecord) -> CitationRecord:
    """C6: a book or other non-paper source that no paper index has. Not a
    failure: it is shown as SKIPPED with its own reason, never as "no matching
    paper was found"."""
    from citecheck.record import NOT_CHECKED   # the "skipped" verdict
    record.verdict = NOT_CHECKED
    record.unverified_reason = "book"
    record.not_checkable_reason = BOOK_NOTE
    record.notes.append(f"{BOOK_NOTE} (it has a publisher, an edition or an ISBN, no DOI and no "
                        "arXiv ID, and no paper index has it)")
    return record


def choose(entry: str, title: str, works: list[dict]) -> dict:
    """Pick the best work of ONE source. Returns {"kind": "match" | "ambiguous" |
    "none", ...}. The rules are the same for every source."""
    # With a DOI hit but no guessed title, compare with the work's own title.
    candidates = [score(entry, title or w.get("display_name") or "", w) for w in works]
    candidates.sort(key=lambda c: c["score"], reverse=True)
    good = [c for c in candidates if accepted(c)]
    if not good:
        # The candidate whose TITLE fits best (at least MIN_TITLE), kept for a
        # clearer note (it was not accepted, so the author or the year is wrong).
        fitting = [c for c in candidates if c["title"] >= MIN_TITLE]
        near = max(fitting, key=lambda c: c["title"]) if fitting else None
        return {"kind": "none", "best": candidates[0]["score"] if candidates else 0,
                "near": near}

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
        return None, f"network or server error ({webcache.short_error(error)})"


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
            return could_not_verify(record, f"{result['note']} ({name})", "ambiguous")
        if result["kind"] == "match":
            found_doi = (result["best"]["work"].get("doi") or "").lower()
            if doi_hit and (doi_hit[1].get("doi") or "").lower() != found_doi:
                return could_not_verify(
                    record, f"sources disagree: the DOI points to one paper ({doi_hit[0]}), "
                            f"the title search finds another ({name}); none was taken",
                    "ambiguous")
            return accept(record, result, name, state["real"])
        state["best"] = max(state["best"], result["best"])
        # Keep the best-fitting title over all sources (for the note only).
        if result.get("near") and (not state.get("near")
                                   or result["near"]["title"] > state["near"][1]["title"]):
            state["near"] = (name, result["near"])
    return None


def title_found_note(source: str, near: dict) -> str:
    """The note for a paper whose title fits but whose first author or year does
    not (the verdict stays "could not verify"; this only explains why)."""
    work = near["work"]
    wrong = [part for part, fits in (("first author", near["author"]), ("year", near["year"]))
             if not fits]
    return (f"found a paper with this title in {source} ({work.get('display_name', '')!r}, "
            f"{work.get('publication_year') or 'year unknown'}), but the "
            f"{' and the '.join(wrong)} in the reference {'do' if len(wrong) > 1 else 'does'} "
            "not fit; please check the reference")


ARXIV_DOI_PREFIX = "10.48550/"   # the DOIs arXiv gives its papers (DataCite)


def arxiv_id_in(entry: str) -> str:
    """Step B: an arXiv ID written in the entry ("arXiv:2406.12045"), or ""."""
    from citecheck.sources import find_arxiv_id   # on first use, like default_sources
    return find_arxiv_id(entry)


def with_arxiv_id(work: dict, arxiv_id: str) -> dict:
    """C4: a record found BY an arXiv ID keeps that ID, so the Retriever can read
    the open arXiv PDF. (OpenAlex often answers an arXiv DOI with the published
    version, whose record has another DOI and no PDF link.)"""
    return work if work.get("arxiv_id") else {**work, "arxiv_id": arxiv_id}


def id_warning(entry: str, arxiv_id: str, name: str, work: dict) -> str:
    """Step B: the note for a record found by the ID that does not fit the reference."""
    found = f"{arxiv_id} is {(work.get('display_name') or '')[:80]!r} in {name}"
    if title_share_in_entry(work, entry) >= ID_MIN_SHARE:
        # The title fits, so it is the same paper: the author is what differs.
        return (f"the arXiv ID in your reference points to this paper, but the first author in "
                f"your reference does not fit ({found}); please check the reference")
    return f"the arXiv ID in your reference belongs to a different paper ({found})"


def lookup_arxiv_id(record, entry: str, arxiv_id: str, sources: list, state: dict):
    """Step B: ask each source that can look up an arXiv ID ("arxiv_id"), in order.
    Accepted (id_hit_fits) = the finished record. C3: a record that does NOT fit
    is not the last word: the next source (arXiv itself) is asked too. If arXiv's
    own record fits the reference, it is used, and the other source's record is
    only a data-source note (no warning for the user). If no record fits, the
    warning stays (from arXiv's own record when there is one) and None is
    returned, so the title search runs as before."""
    rejected = []   # (source, work) of records found by the ID that did not fit
    asked, problems_before = 0, len(state["problems"])
    for name, search_one in sources:
        if "arxiv_id" not in search_one:
            continue
        work, problem = ask_source(search_one, "arxiv_id", arxiv_id)
        if problem:
            state["problems"].append(f"{name}: {problem}")
            continue
        state["answered"].append(name)
        asked += 1
        if not work:
            continue
        work = with_arxiv_id(work, arxiv_id)
        if id_hit_fits(entry, work):
            record = accept(record, id_hit_result(entry, work), name, state["real"], by_id=True)
            for other, wrong in rejected:
                record.notes.append(
                    f"data-source note: {other} lists another record under this arXiv ID "
                    f"({(wrong.get('display_name') or '')[:80]!r}), but {name}'s own record "
                    f"fits your reference, so the {other} record was not used")
            record.notes.append(f"matched by the arXiv ID in the reference ({arxiv_id}, {name})")
            return record
        rejected.append((name, work))
    # Every source that can look up an ID answered, and none knew it (no record at
    # all, no failed lookup): remembered for ID_UNKNOWN_NOTE.
    state["id_unknown"] = (asked > 0 and not rejected
                           and len(state["problems"]) == problems_before)
    if rejected:
        # arXiv's own record is the one to trust for "what is this ID"; else the first.
        name, work = next(((n, w) for n, w in rejected if n == "arxiv"), rejected[0])
        record.notes.append(id_warning(entry, arxiv_id, name, work))
        state["id_rejected"] = True
    return None


# A warning only: it changes no rule and no verdict.
ID_UNKNOWN_NOTE = ("the arXiv ID in your reference was not found in any source; the paper was "
                   "matched by title only, please check the reference")


def unverified_reason(state: dict, otherwise: str) -> str:
    """C7: why nothing was accepted. A source that was busy or unreachable comes
    first (the search did not finish, so "not found" could be wrong); then a
    paper that was found but whose author, year or ID does not fit."""
    if state["problems"]:
        return "rate_limited"
    if state.get("near") or state.get("id_rejected"):
        return "details_mismatch"
    return otherwise


def match_record(record: CitationRecord, search: dict | None = None,
                 sources: list | None = None) -> CitationRecord:
    """Fill record.matched_paper and match_score, or set "could not verify".
    "search" (one source) or "sources" (a cascade) can be fakes in tests."""
    real = search is None and sources is None
    if sources is None:
        sources = [("openalex", search)] if search else default_sources()
    entry = record.reference_text
    if not entry:
        return could_not_verify(record, "no reference entry to look up", "unreadable")
    title = guess_title(entry)
    doi = find_doi(entry)
    arxiv_id = "" if doi else arxiv_id_in(entry)   # Step B: only when there is no DOI
    if not title and not doi and not arxiv_id:
        return could_not_verify(record, "could not find a title in the reference entry",
                                "unreadable")

    state = {"problems": [], "answered": [], "best": 0.0, "real": real}
    doi_hit = None   # (source, work) found through the DOI written in the entry

    # 1. The DOI written in the entry, in the first source that knows it.
    if doi:
        for name, search_one in sources:
            if "doi" not in search_one:
                continue
            if name == "crossref" and doi.lower().startswith(ARXIV_DOI_PREFIX):
                continue   # Step B: Crossref does not know arXiv DOIs (0 of 64 in our cache)
            work, problem = ask_source(search_one, "doi", doi)
            if problem:
                state["problems"].append(f"{name}: {problem}")
                continue
            state["answered"].append(name)
            if work:
                doi_hit = (name, work)
                break
    if doi_hit:
        if arxiv_id_in(doi):   # C4: an arXiv DOI (10.48550/arXiv.<id>): keep the arXiv ID
            doi_hit = (doi_hit[0], with_arxiv_id(doi_hit[1], arxiv_id_in(doi)))
        result = choose(entry, title, [doi_hit[1]])
        if result["kind"] == "match":
            return accept(record, result, doi_hit[0], real, by_id=True)
        if id_hit_fits(entry, doi_hit[1]):   # Step B: compared with the WHOLE entry
            return accept(record, id_hit_result(entry, doi_hit[1]), doi_hit[0], real, by_id=True)
        record.notes.append(f"the DOI in the entry points to a paper that does not match "
                            f"the reference well ({doi_hit[0]}, score {result.get('best')})")
        state["id_rejected"] = True

    # 1b. Step B: the arXiv ID written in the entry. Accepted = no title search.
    if arxiv_id:
        finished = lookup_arxiv_id(record, entry, arxiv_id, sources, state)
        if finished is not None:
            return finished
        if not title:
            # Not accepted (or not answered) and no title to search: the same
            # result as before Step B, with the lookup problems as notes.
            for problem in state["problems"]:
                record.notes.append(f"matcher: {problem}")
            return could_not_verify(record, "could not find a title in the reference entry",
                                    unverified_reason(state, "unreadable"))

    # 2. Title search; if nothing is found, once more with glued words split.
    if title:
        for attempt in [title] + title_variants(title):
            finished = search_titles(record, entry, attempt, sources, doi_hit, state)
            if finished is not None:
                if attempt != title and finished.matched_paper:
                    finished.notes.append(f"matched after splitting a glued word in the "
                                          f"title: {attempt!r}")
                if finished.matched_paper and state.get("id_unknown"):
                    finished.notes.append(ID_UNKNOWN_NOTE)   # the ID itself was not confirmed
                return finished

    for problem in state["problems"]:
        record.notes.append(f"matcher: {problem}")
    if not state["answered"]:
        record.status = "error"
        record.unverified_reason = "rate_limited"   # C7: every source was busy or unreachable
        record.notes.append("matcher failed: no source could be asked")
        return record
    searched = ", ".join(dict.fromkeys(state["answered"]))
    if state.get("near"):   # product note only: the verdict is the same
        record.notes.append(title_found_note(*state["near"]))
    if not doi and not arxiv_id and looks_like_book(entry):
        return book_result(record)   # C6: its own result, not "no matching paper"
    return could_not_verify(
        record, f"no paper in {searched} matches well enough (best score {state['best']}, "
                f"needed {MIN_SCORE}; searched for: {title[:80]!r})",
        unverified_reason(state, "not_found"))


def accept(record: CitationRecord, result: dict, source: str, real: bool,
           by_id: bool = False) -> CitationRecord:
    """Fill the record with the accepted work. by_id: found through the DOI or
    arXiv ID written in the reference (C5: then a year difference is only a note)."""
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
        work = best["work"]
        # C5: found by the ID in the reference AND its title and first author fit:
        # the year is only a note (a preprint and its published version often
        # differ). Found by title only: the old flag, unchanged.
        fits = id_hit_fits(record.reference_text, work) or (best["title"] >= MIN_TITLE
                                                             and best["author"])
        if by_id and fits:
            record.notes.append(f"year note: the paper found by the ID in your reference has the "
                                f"year {work.get('publication_year') or 'unknown'}, your reference "
                                "has another or none; its title and first author fit, so this is "
                                "not a problem (often a preprint and its published version)")
        else:
            record.notes.append("matched paper: year differs by more than one, or is unknown")
    return record
