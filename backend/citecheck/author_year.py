"""
Finder, part 2: the author-year style, such as (Smith, 2020) or
Smith et al. (2020). Rules only, no LLM.

This file reads text. finder.py uses it to build the records:
  citations_in(text)        -> the citations written in the text
  parse_entries(ref_text)   -> the entries of the reference list
  match_entries(cite, all)  -> the entries with that first author and year
"""
import re
import unicodedata
from typing import NamedTuple


class Citation(NamedTuple):
    """One citation as written in the draft."""
    authors: str   # for example "Smith & Jones" or "Smith et al."
    year: str      # for example "2020" or "2020a"; "" if none was written
    problem: str = ""  # why it must not be matched; used as the record's note
    remark: str = ""   # a note that does not stop matching
    raw: str = ""      # the text of a citation the rules could not read (for the LLM backup)

    @property
    def surname(self) -> str:
        """The first author."""
        return re.split(r"\s+et al\b|\s*[,&]|\s+and\s+", self.authors)[0]


class Entry(NamedTuple):
    """One entry of the reference list."""
    surname: str   # first author, as used for matching
    years: tuple   # the year or years found in the entry
    text: str      # the entry as written


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

YEAR = r"(?:19|20)\d\d[a-z]?(?![\w])"
# One or more years of the same authors: "2019, 2020 and 2021", "2019; 2020".
YEARS = rf"{YEAR}(?:\s*(?:[,;&]|,?\s*\band\b)\s*{YEAR})*"

# A name: a capital letter, then letters, apostrophes, hyphens, and the loose
# accent marks that PDF text sometimes contains (as in "Hyv¨arinen").
_CAPITAL = r"[^\W\d_a-z]"
_REST = r"(?:[^\W\d_]|[’'\-´¨`¸˜ˆ̀-ͯ])*"
_PARTICLES = r"(?:(?:van|von|de|der|den|da|di|du|le|la)\s+)*"
NAME = rf"\b{_PARTICLES}{_CAPITAL}{_REST}"
LONG_NAME = rf"{NAME}(?:\s+{NAME}){{0,5}}"   # "Van Gool", "World Health Organization"

# Capitalised words that are never an author.
NOT_NAMES = {
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December", "Jan", "Feb", "Mar", "Apr",
    "Jun", "Jul", "Aug", "Sep", "Sept", "Oct", "Nov", "Dec",
    "Spring", "Summer", "Autumn", "Fall", "Winter",
    "In", "Since", "From", "Until", "By", "Before", "After", "During", "The",
    "Table", "Figure", "Fig", "Section", "Equation", "Appendix", "Version",
}

# Words allowed before the first author inside parentheses.
LEAD_IN = re.compile(
    r"^\s*(?:(?:see|also|cf\.|e\.g\.|i\.e\.|for example|and|&)(?=[\s,])[\s,]*)+",
    re.IGNORECASE)

# The authors inside parentheses: one name, "A & B", "A, B, & C" or "A et al."
AUTHORS = re.compile(
    rf"{LONG_NAME}(?:(?:\s*,\s*{LONG_NAME})*\s*,?\s*(?:and|&)\s+{LONG_NAME}|\s+et al\.?)?"
)

# Where one citation ends and more text follows: after a year, at a comma or a
# colon or at "and", but not when another year comes next.
# "Smith, 2020, and Lee, 2019"
NEXT_PART = re.compile(
    r"(?:(?<=\d{4})|(?<=\d{4}[a-z]))"
    r"(?:\s*[,:]\s*(?!\s|\d|(?:and|&)\s+\d)|\s+(?=(?:and|&)\s+(?!\d)))"
)

# One part of a parenthesis: authors, then one or more years.
PART = re.compile(
    rf"^(?P<authors>.+?)(?P<comma>\s*,)?\s+(?P<years>{YEARS})(?:\s+for\s.*)?$"
)

# Words that stand in place of a year.
NO_YEAR = r"(?:n\.\s?d\.|in press|forthcoming|to appear)"
PART_WITHOUT_YEAR = re.compile(rf"^(?P<authors>.+?)\s*,?\s+(?i:{NO_YEAR})$")

# Signs of a citation that cannot be read: "Name, 2020", "Name et al. 2020",
# or a name directly before a year at the end ("the work of Smith 2020").
NAMED_YEAR = re.compile(
    rf"(?P<name>{NAME})(?:\s*,|\s+et al\.?\s*,?|(?=\s+{YEAR}$))\s*{YEAR}"
)

# Parentheses that start with years, as in "Smith (2020)".
STARTS_WITH_YEARS = re.compile(
    rf"^\s*(?P<years>{YEARS})(?P<rest>(?:\s*[,;:]|\s+(?:and|&)\s).*)?\s*$"
)
# Parentheses that hold only a year range or "n.d.", as in "Smith (n.d.)".
ONLY_RANGE = re.compile(rf"^\s*{YEAR}\s*[\-–—]\s*\d{{2,4}}\s*$")
ONLY_NO_YEAR = re.compile(rf"^\s*{NO_YEAR}\s*$", re.IGNORECASE)

# The authors right before such parentheses: "Smith", "Smith and Jones",
# "Smith, Jones, and Lee", "Smith et al."
AUTHORS_BEFORE = re.compile(
    rf"(?P<authors>{NAME}(?:(?:\s*,\s*{NAME})+\s*,\s*(?:and|&)\s+{NAME}"
    rf"|\s+(?:and|&)\s+{NAME}|\s+et al\.?,?(?:[’']s)?)?)\s*$"
)

PARENTHESES = re.compile(r"\(([^()]*)\)")
# Square brackets with letters inside, as in "[Smith, 2020]".
SQUARE_BRACKETS = re.compile(r"\[([^\[\]]*[A-Za-z][^\[\]]*)\]")
SQUARE_NOTE = "written in square brackets, which is unusual for author-year citations"


# ---------------------------------------------------------------------------
# Citations in the text
# ---------------------------------------------------------------------------

def looks_like_author(authors: str, has_comma: bool) -> bool:
    """Reject months and words like "In", and a lone acronym without a comma,
    as in "(NIPS 2017)", which is a conference and not an author."""
    first = re.split(r"\s+et al\b|\s*[,&]|\s+and\s+", authors)[0]
    if first.split()[0] in NOT_NAMES:
        return False
    lone_acronym = first == authors and first.isupper() and len(first) > 1
    return has_comma or not lone_acronym


def no_year(authors: str, written: str) -> Citation:
    return Citation(authors, "", f"the citation ({written}) has no year: not matched")


def unclear(written: str) -> Citation:
    years = re.findall(YEAR, written)
    return Citation("", years[0] if years else "",
                    f"could not read this citation clearly ({written}): not matched",
                    raw=written)


def has_named_year(part: str) -> bool:
    """Is there something like "Smith, 2020" inside this text?"""
    for match in NAMED_YEAR.finditer(part):
        name = match["name"]
        # "December 2013" is a date; "ILSVRC 2012" (no comma) is a conference.
        lone_acronym = name.isupper() and "," not in match.group()
        if name.split()[-1] not in NOT_NAMES and not lone_acronym:
            return True
    return False


def read_parenthesis(inside: str, skipped: list) -> list[Citation]:
    """Citations written fully inside parentheses: "Smith, 2020; Lee 2019".
    Something that looks like a citation but cannot be read becomes a Citation
    with a "problem". Other parts with a year are added to "skipped"."""
    citations, bare_names = [], []
    for chunk in inside.split(";"):
        for part in NEXT_PART.split(chunk):
            part = LEAD_IN.sub("", part).strip()
            match = PART.match(part)
            missing = PART_WITHOUT_YEAR.match(part)
            if match and AUTHORS.fullmatch(match["authors"].strip()) \
                    and looks_like_author(match["authors"].strip(), bool(match["comma"])):
                for year in re.findall(YEAR, match["years"]):
                    citations.append(Citation(match["authors"].strip(), year))
            elif missing and AUTHORS.fullmatch(missing["authors"].strip()) \
                    and looks_like_author(missing["authors"].strip(), True):
                citations.append(no_year(missing["authors"].strip(), part))
            elif re.fullmatch(YEARS, part) and citations and citations[-1].authors:
                # "Smith, 2019; 2020": the same authors as just before.
                for year in re.findall(YEAR, part):
                    citations.append(Citation(citations[-1].authors, year))
            elif has_named_year(part):
                citations.append(unclear(part))
            elif re.search(YEAR, part):
                skipped.append(part)
            elif re.fullmatch(rf"{NAME}(?:\s*(?:&|and)\s+{NAME}|\s+et al\.?)", part):
                bare_names.append(no_year(part, part))
    # A bare name without a year counts only next to a real citation.
    return citations + bare_names if citations else []


def expand_year_letters(inside: str) -> str:
    """Write the short form "2020a, b" in full: "2020a, 2020b"."""
    def full(match: re.Match) -> str:
        letters = re.findall(r"[a-z]", match["more"])
        return match["first"] + "".join(f", {match['year']}{letter}" for letter in letters)

    return re.sub(r"(?P<first>(?P<year>(?:19|20)\d\d)[a-z])(?P<more>(?:\s*,\s*[a-z]\b(?!\.))+)",
                  full, inside)


def citations_in(text: str, skipped: list | None = None) -> list[Citation]:
    """All author-year citations in a piece of text, in order.
    Pass a list as "skipped" to collect parentheses with a year that were not
    taken as a citation."""
    skipped = [] if skipped is None else skipped
    text = re.sub(r"\s+", " ", text)
    citations = []
    for match in PARENTHESES.finditer(text):
        inside = expand_year_letters(match.group(1))
        years = STARTS_WITH_YEARS.match(inside)
        no_normal_year = ONLY_RANGE.match(inside) or ONLY_NO_YEAR.match(inside)
        if not years and not no_normal_year:
            citations.extend(read_parenthesis(inside, skipped))
            continue
        # "Smith (2020)": the authors stand before the "("
        before = AUTHORS_BEFORE.search(text[max(0, match.start() - 120):match.start()])
        if not before or not looks_like_author(before["authors"], has_comma=False):
            skipped.append(f"({inside})")
            continue
        authors = before["authors"].rstrip(",")
        written = f"{authors} ({inside.strip()})"
        if years:
            for year in re.findall(YEAR, years["years"]):
                citations.append(Citation(authors, year))
            if years["rest"]:  # "Smith (2020, see also Lee, 2019)"
                citations.extend(read_parenthesis(years["rest"].lstrip(" ,;:"), skipped))
        elif ONLY_RANGE.match(inside):
            citations.append(unclear(written))
        else:
            citations.append(no_year(authors, written))

    # "[Smith, 2020]": read like parentheses, but always with a note.
    for match in SQUARE_BRACKETS.finditer(text):
        if has_named_year(match.group(1)):
            for citation in read_parenthesis(match.group(1), skipped):
                citations.append(citation._replace(remark=SQUARE_NOTE))
    return citations


# ---------------------------------------------------------------------------
# The reference list
# ---------------------------------------------------------------------------

# An entry can start as "Surname, A." or "Surname, Firstname" ...
SURNAME_FIRST = re.compile(rf"^{_PARTICLES}{NAME}(?:\s+{NAME})?,\s+{_CAPITAL}")
# ... or with the first name first, followed soon by "(2020)".
NAME_THEN_YEAR = re.compile(rf"^{_CAPITAL}[^():\d]{{1,200}}\({YEAR}[,)]")
# Lines that continue an entry although they could look like a new one.
CONTINUATION = re.compile(r"^(?:In|Retrieved|Available|Proceedings|Journal|URL|doi)\b")
# "Surname, A." with an initial: a clear start of an entry.
SURNAME_INITIAL = re.compile(rf"^{_PARTICLES}{NAME}(?:\s+{NAME})?,\s+{_CAPITAL}\.")
# An entry that ends like this is not complete: more authors or text follow.
UNFINISHED = re.compile(r"(?:,|&|-|\band|\bIn)$")
# The list ends at an appendix heading, such as "Appendix" or "A LOCALISATION".
END_OF_LIST = re.compile(r"^(?:Appendix|APPENDIX|Appendices|Supplementary)\b"
                         r"|^[A-Z] [A-Z][A-Z \-]{4,}$")


def line_is_finished(line: str) -> bool:
    """Can an entry end with this line? (A final initial like "K." cannot.)"""
    if re.search(r"(?:^|[\s.\-])[A-Z]\.$", line):
        return False
    return bool(re.search(r"[.\d)/]$", line)) or "://" in line.split()[-1]


def starts_after_complete_entry(next_lines: str, current: list[str]) -> bool:
    """"Surname, A. ... year" after an entry that already has its year (or
    "n.d.") starts a new entry, even if that entry has no final full stop."""
    so_far = " ".join(current)
    # "Smith, A. ... 2020", or a name or organisation first: "Anna Smith (2020)".
    looks_new = ((SURNAME_INITIAL.match(next_lines) and re.search(YEAR, next_lines))
                 or NAME_THEN_YEAR.match(next_lines))
    return bool(looks_new
                and re.search(rf"{YEAR}|\((?i:{NO_YEAR})\)", so_far)
                and not UNFINISHED.search(so_far))


def years_in_brackets(entry: str) -> int:
    """How many "(2020)" years an entry holds. Two or more can mean that two
    entries were glued together."""
    return len(re.findall(rf"\({YEAR}[,)]", entry))


def has_several_authors(entry: str) -> bool:
    """Does the author part of an entry name more than one author?
    The author part ends at "(year)", or after the last initial ("K."),
    or at the first full stop."""
    authors = re.split(rf"\({YEAR}", entry)[0]
    if authors == entry:
        initials = re.match(r"^.*?[A-Z]\.(?:\s*[A-Z]\.)*(?=\s+[A-Z][a-z])", entry)
        authors = initials.group() if initials else entry.split(". ")[0]
    return bool(re.search(r"&|\band\b|\bet al\b", authors))


def split_entries(reference_text: str) -> list[str]:
    """Cut the reference list into entries, one string each."""
    lines = [line.strip() for line in reference_text.split("\n")]
    entries, current, blank_before = [], [], False
    for index, line in enumerate(lines):
        if not line:
            blank_before = True
            continue
        if END_OF_LIST.match(line):
            break
        following = lines[index + 1] if index + 1 < len(lines) else ""
        looks_new = bool(SURNAME_FIRST.match(line)
                         or NAME_THEN_YEAR.match(f"{line} {following}"))
        new = (not current
               or (blank_before and line[0].isupper())
               or (looks_new and not CONTINUATION.match(line)
                   and line_is_finished(current[-1]))
               or starts_after_complete_entry(" ".join(lines[index:index + 3]), current))
        if new and current:
            entries.append(" ".join(current))
            current = []
        current.append(line)
        blank_before = False
    if current:
        entries.append(" ".join(current))
    return [re.sub(r"\s+", " ", entry) for entry in entries]


def entry_surname(entry: str) -> str:
    """The first author of an entry: "Smith, A. ..." or "Anna Smith (2020) ..."."""
    first = re.split(r",|\(|&|\sand\s|(?<=[a-z]{2})\.\s", entry)[0]
    return first.strip(" .")


def entry_years(entry: str) -> tuple:
    """The year in brackets, "(2020)". Without one: every year that is followed
    by a full stop or ends the entry, as in "..., May 2010."."""
    in_brackets = (re.search(rf"\(({YEAR})[,)]", entry[:300])
                   # A long author list (APA prints up to 20 names) pushes "(2020)"
                   # past 300 characters: there it counts only right after an initial.
                   or re.search(rf"{_CAPITAL}\.\s*\(({YEAR})[,)]", entry))
    if in_brackets:
        return (in_brackets.group(1),)
    return tuple(re.findall(rf"(?<![/\d.])({YEAR})(?=\.(?!\d)|\s*$)", entry))


def parse_entries(reference_text: str) -> list[Entry]:
    """All entries of the reference list, with first author and year."""
    return [Entry(entry_surname(text), entry_years(text), text)
            for text in split_entries(reference_text)]


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def name_key(surname: str) -> str:
    """A simple form of a surname for comparing: the last word, in small
    letters, without accents, hyphens or apostrophes."""
    words = surname.split()
    if not words:
        return ""
    last = re.sub(r"[’']s$", "", words[-1])  # "Smith’s" -> "Smith"
    plain = unicodedata.normalize("NFKD", last)
    return "".join(c for c in plain.casefold() if c.isalpha() and c not in "ˆ")


def same_year(cited: str, found: str) -> bool:
    """"2020a" must match exactly. A plain "2020" also matches "2020a"."""
    return cited == found or (cited.isdigit() and found.startswith(cited))


def match_entries(citation: Citation, entries: list[Entry]) -> list[Entry]:
    """Every entry with the same first-author surname and year."""
    key = name_key(citation.surname)
    return [entry for entry in entries
            if key and name_key(entry.surname) == key
            and any(same_year(citation.year, year) for year in entry.years)]
