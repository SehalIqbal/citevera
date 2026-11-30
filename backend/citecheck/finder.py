"""
Finder (build step 4): find the citing sentences in a draft and match each
citation to its entry in the reference list. Rules only, no LLM.
Part 1: the numbered style, such as [5], [1, 3] and [1-3] (this file).
Part 2: the author-year style, such as (Smith, 2020) (author_year.py reads
the text, this file builds the records).

Main function: find_citations(text) -> list of CitationRecord.
"""
import re

from citecheck import author_year
from citecheck.log import get_logger
from citecheck.record import CitationRecord

logger = get_logger("finder")

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

# Hyphen and the other dash characters used in ranges like [1-3].
DASHES = r"\-‐‑‒–—−"

# One bracket made only of numbers: [5], [1, 3], [2,4-6]. Group 1 is the inside.
BRACKET = re.compile(rf"\[\s*(\d+(?:\s*[,;{DASHES}]\s*\d+)*)\s*\]")

# A range written with two brackets: [1]-[3].
TWO_BRACKET_RANGE = re.compile(rf"\[\s*(\d+)\s*\]\s*[{DASHES}]\s*\[\s*(\d+)\s*\]")

# A line that is only the heading "References" or "Bibliography",
# possibly with a section number, such as "7. REFERENCES".
HEADING_LINE = re.compile(
    r"^[ \t]*(?:\d+(?:\.\d+)*\.?[ \t]+)?(?:references|bibliography)[ \t]*:?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
# The heading glued to the first entry: "References [1] ...", "References 1. A...",
# "References Smith, A. ..." or "References Anna Smith (2020) ..."
HEADING_GLUED = re.compile(
    r"\b(?:References|REFERENCES|Bibliography|BIBLIOGRAPHY)[ \t]*:?\s*"
    r"(?=\[\s*1\s*\]|1\.\s+[A-Z]|[A-Z][\w’'\-]+,\s+[A-Z]\."
    r"|[A-Z][\w’'\-]+(?:\s+[A-Z][\w.’'\-]*){1,3}\s*\((?:19|20)\d\d)"
)

# A numbered section heading on its own line, such as "2 Methods" or "3.1 Data".
SECTION_HEADING = re.compile(r"(?:\d+(?:\.\d+)*\.?|[IVX]+\.)[ \t]+[A-Z][^.!?\[\]]{0,60}")

# Short forms that end with a "." but do NOT end a sentence.
ABBREVIATIONS = ["et al.", "e.g.", "i.e.", "Fig.", "Figs.", "Eq.", "Eqs.",
                 "Sec.", "Tab.", "vs.", "cf.", "approx.", "resp.", "Dr.", "Prof.", "n.d."]

# One capital letter and a dot, like the "A." in "A. Smith". It is not treated
# as an initial when the next word is a usual first word of a sentence.
INITIAL = re.compile(
    r"\b([A-Z])\.(?=\s+(?!(?:The|This|These|We|In|It|Our|For|However|Each|A|An)\b)[A-Z])"
)

# The dot of "p. 5" or "pp. 5-9" ends no sentence.
PAGE_DOT = re.compile(r"\b(pp?)\.(?=\s*\d)")

# Citations at the start of a piece, followed by a capital letter or nothing.
# They belong to the sentence before: "... was shown. [5] The next ..."
LEADING_CITATIONS = re.compile(rf"^(?:\[[\d\s,;{DASHES}]+\][\s,.;]*)+(?=[A-Z]|$)")
# The same for parentheses; they count only if they hold a citation.
LEADING_PARENTHESES = re.compile(r"^(?:\([^()]*\)[\s,.;]*)+(?=[A-Z]|$)")

DOT = "<DOT>"            # temporary stand-in for a dot that ends no sentence
MAX_RANGE = 50           # a "range" wider than this is not a citation
MAX_NUMBER_GAP = 3       # the reference list may skip at most this many numbers
MAX_LAST_ENTRY = 600     # characters; the last entry is cut after this
CUT_MARK = " [cut]"
LONG_SENTENCE = 400      # characters; longer sentences get a note
MANY_CITATIONS = 3       # this many different citations in a sentence get a note
LONG_SENTENCE_NOTE = "may contain table or figure text"
MANY_CITATIONS_NOTE = ("several citations in one sentence: the Judge should use only "
                       "the part around this citation")
EARLIER_LIST_NOTE = ("this sentence comes after an earlier reference list heading: "
                     "it may be a reference entry and not a citation")
SEVERAL_LISTS_NOTE = ("the draft has more than one reference list: only the last one "
                      "was used, please check the reference")

# U1: signs that a "sentence" is table text or a fragment, not a claim.
# The limits were set by looking at Set B and Set A (development data only).
# In those sets, a normal sentence had at most 4 citation brackets, at most 9
# numbers, at most 17% numbers and at most 125 words.
TABLE_MARKS = re.compile(r"[✓✔✗✘]")   # check and cross marks used in table cells
MIN_TABLE_MARKS = 2                  # one mark could be a symbol in a sentence
MANY_BRACKETS = 10                   # citation brackets in one sentence
MANY_NUMBERS = 10                    # numbers outside the citation brackets
NUMBER_SHARE = 0.30                  # ...and at least this share of all words
MAX_WORDS = 150                      # longer than any normal sentence we saw
# A number such as 28.07, -3, 2.5M or 54% that stands alone (not part of a word
# like "ResNet-50" or "GPT-2", and not a section number glued to a word).
NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?[%MBK]?(?!\w)")
NOT_CHECKABLE_NOTE = "not a checkable claim: table or fragment"


# ---------------------------------------------------------------------------
# Step 1: split the draft into body and reference list
# ---------------------------------------------------------------------------

def split_draft(text: str) -> tuple[str, str]:
    """Cut the draft at the LAST "References" or "Bibliography" heading.
    Returns (body, reference part). The reference part is "" if there is no
    heading."""
    headings = find_headings(text)
    if not headings:
        return text, ""
    last = headings[-1]
    return text[:last.start()], text[last.end():]


def find_headings(text: str) -> list[re.Match]:
    """All reference list headings, in the order they appear."""
    matches = list(HEADING_LINE.finditer(text)) + list(HEADING_GLUED.finditer(text))
    headings = []
    for match in sorted(matches, key=lambda match: match.start()):
        # Both patterns can find the same heading: keep the later start.
        if headings and match.start() < headings[-1].end():
            headings[-1] = match
        else:
            headings.append(match)
    return headings


# ---------------------------------------------------------------------------
# Step 2: read bracket numbers and detect the citation style
# ---------------------------------------------------------------------------

def read_bracket(inside: str) -> list[int] | None:
    """Turn the inside of a bracket into numbers: "2,4-6" -> [2, 4, 5, 6].
    Returns None if it is not a citation: it holds 0, a backwards range such
    as 5-2, or a very wide range."""
    numbers = []
    for part in re.split(r"[,;]", inside):
        ends = [int(value) for value in re.split(rf"[{DASHES}]", part)]
        if len(ends) == 1:
            numbers.append(ends[0])
        elif len(ends) == 2 and 0 < ends[1] - ends[0] <= MAX_RANGE:
            numbers.extend(range(ends[0], ends[1] + 1))
        else:
            return None
    return None if 0 in numbers else numbers


def join_two_bracket_range(match: re.Match) -> str:
    """Rewrite "[1]-[3]" as "[1-3]". Leave it unchanged if it is no valid range."""
    start, end = match.group(1), match.group(2)
    if 0 < int(end) - int(start) <= MAX_RANGE:
        return f"[{start}-{end}]"
    return match.group()


def citation_numbers(sentence: str) -> list[int]:
    """All reference numbers cited in one sentence, in order, without repeats."""
    sentence = TWO_BRACKET_RANGE.sub(join_two_bracket_range, sentence)
    numbers = []
    for match in BRACKET.finditer(sentence):
        found = read_bracket(match.group(1))
        if found is None:
            logger.warning("not a citation, skipped: %s", match.group())
            continue
        for number in found:
            if number not in numbers:
                numbers.append(number)
    return numbers


def detect_style(body: str) -> str:
    """Return "numbered", "author-year" or "none": the more frequent kind wins."""
    numbered = sum(read_bracket(m.group(1)) is not None for m in BRACKET.finditer(body))
    by_name = len(author_year.citations_in(body))
    if numbered == 0 and by_name == 0:
        style = "none"
    elif numbered >= by_name:
        style = "numbered"
    else:
        style = "author-year"
    logger.info("detected style: %s (numbered brackets: %d, author-year: %d)",
                style, numbered, by_name)
    return style


# ---------------------------------------------------------------------------
# Step 3: split the body into sentences
# ---------------------------------------------------------------------------

def split_paragraphs(text: str) -> list[str]:
    """Cut the text at blank lines and at numbered section headings, so that a
    heading is not glued to a sentence. Heading lines are left out."""
    paragraphs = [[]]
    for line in text.split("\n"):
        line = line.strip()
        # A heading can only come after a finished line. This avoids mistaking
        # a wrapped line that starts with a number for a heading.
        previous = paragraphs[-1]
        previous_finished = not previous or previous[-1].endswith((".", "!", "?", ":"))
        if not line or (previous_finished and SECTION_HEADING.fullmatch(line)):
            paragraphs.append([])
        else:
            paragraphs[-1].append(line)
    return ["\n".join(lines) for lines in paragraphs if lines]


def clean_lines(text: str) -> str:
    """Remove lines that are only a page number and join words that were split
    by a hyphen at a line end (this can also remove a real hyphen)."""
    text = re.sub(r"^[ \t]*\d{1,3}[ \t]*\n", "", text, flags=re.MULTILINE)
    return re.sub(r"([a-z])-\n([a-z])", r"\1\2", text)


def stray_citation_length(piece: str) -> int:
    """How many characters at the start of a piece are citations that belong to
    the sentence before. 0 if there are none."""
    match = LEADING_CITATIONS.match(piece)
    if match:
        return match.end()
    match = LEADING_PARENTHESES.match(piece)
    if match and author_year.citations_in(match.group()):
        return match.end()
    return 0


def split_sentences(body: str) -> list[str]:
    """Turn the body text into a list of sentences."""
    sentences = []
    for paragraph in split_paragraphs(clean_lines(body)):
        text = re.sub(r"\s+", " ", paragraph).strip()  # lines -> one string

        # Hide the dots that do not end a sentence.
        for short in ABBREVIATIONS:
            text = re.sub(r"\b" + re.escape(short), short.replace(".", DOT), text)
        text = INITIAL.sub(r"\1" + DOT, text)
        text = PAGE_DOT.sub(r"\1" + DOT, text)

        # Split after . ! ? (maybe followed by a closing quote or bracket),
        # when the next piece starts like a new sentence.
        pieces = re.split(r"(?:(?<=[.!?])|(?<=[.!?][\"”)]))\s+(?=[A-Z0-9\"“(\[])", text)

        in_paragraph = []
        for piece in pieces:
            piece = piece.replace(DOT, ".").strip()
            length = stray_citation_length(piece)
            if length and in_paragraph:  # give the citation to the sentence before
                in_paragraph[-1] += " " + piece[:length].strip()
                piece = piece[length:].strip()
            if piece:
                in_paragraph.append(piece)
        sentences.extend(in_paragraph)
    return sentences


# ---------------------------------------------------------------------------
# Step 4: read the reference list
# ---------------------------------------------------------------------------

def parse_references(reference_part: str) -> dict[int, str]:
    """Return {number: entry text} for entries written as "[1] ..." or "1. ..."."""
    text = clean_lines(reference_part)
    if re.search(r"\[\s*1\s*\]", text):
        marker = re.compile(r"\[\s*(\d{1,4})\s*\]")  # anywhere, entries may be glued
    else:
        marker = re.compile(r"^[ \t]*(\d{1,4})\.[ \t]+", re.MULTILINE)  # line start

    # Keep only markers that follow the number order. This ignores numbers
    # inside an entry and a second list that starts again at 1 (an appendix).
    starts = []  # list of (number, position)
    previous = 0
    for match in marker.finditer(text):
        number = int(match.group(1))
        if previous < number <= previous + MAX_NUMBER_GAP:
            starts.append((number, match.start()))
            previous = number

    entries = {}
    for index, (number, start) in enumerate(starts):
        if index + 1 < len(starts):
            entry = text[start:starts[index + 1][1]]
            cut = False
        else:
            # Nothing follows the last entry, so find where it ends: a blank
            # line, an "Appendix" heading, or at most MAX_LAST_ENTRY characters.
            entry = re.split(r"\n\s*\n|\n\s*(?:Appendix|APPENDIX|Appendices|Supplementary)\b",
                             text[start:])[0]
            cut = len(entry) > MAX_LAST_ENTRY
            entry = entry[:MAX_LAST_ENTRY]
        entry = re.sub(r"\s+", " ", entry).strip()
        entries[number] = entry + CUT_MARK if cut else entry
    return entries


# ---------------------------------------------------------------------------
# Step 5: build the records
# ---------------------------------------------------------------------------

def table_or_fragment(sentence: str) -> str:
    """U1: why this "sentence" looks like table text or a fragment and not a
    claim. Returns the reason, or "" for a normal sentence. Only general signs
    are used, never the words of a known example."""
    words = sentence.split()
    # Rule 1: two or more check or cross marks. Tables use them in their cells;
    # normal sentences almost never do.
    marks = len(TABLE_MARKS.findall(sentence))
    if marks >= MIN_TABLE_MARKS:
        return f"{marks} check or cross marks, as in a table"
    # Rule 2: very many citation brackets. A table row or a list of works cites
    # many papers one after another; a normal sentence cites a few.
    brackets = len(BRACKET.findall(sentence))
    if brackets >= MANY_BRACKETS:
        return f"{brackets} citation brackets in one sentence, as in a table or list"
    # Rule 3: mostly numbers (outside the citation brackets). A row of results
    # such as "28.07 9.33 24.27 7.38" is not a sentence.
    without_brackets = BRACKET.sub(" ", sentence)
    numbers = len(NUMBER.findall(without_brackets))
    share = numbers / max(1, len(without_brackets.split()))
    if numbers >= MANY_NUMBERS and share >= NUMBER_SHARE:
        return f"{numbers} numbers ({share:.0%} of the words), as in a table of results"
    # Rule 4: far too long for one sentence. This happens when table or figure
    # text has no full stops, so the Finder glues it into one "sentence".
    if len(words) > MAX_WORDS:
        return f"{len(words)} words, too long for one sentence (table or figure text?)"
    return ""


def add_sentence_notes(record: CitationRecord, different_citations: int) -> None:
    """Notes about the citing sentence, used for both styles."""
    if len(record.sentence) > LONG_SENTENCE:
        record.notes.append(LONG_SENTENCE_NOTE)
    if different_citations >= MANY_CITATIONS:
        record.notes.append(MANY_CITATIONS_NOTE)
    reason = table_or_fragment(record.sentence)
    if reason:   # U1: the Judge will skip this record
        record.checkable = False
        record.not_checkable_reason = reason
        record.notes.append(f"{NOT_CHECKABLE_NOTE} ({reason})")


def build_records(sentences: list[str], entries: dict[int, str]) -> list[CitationRecord]:
    """One record per (citing sentence, cited number). A number without an
    entry still gets a record, with a note."""
    records = []
    for sentence in sentences:
        numbers = citation_numbers(sentence)
        for number in numbers:
            record = CitationRecord(sentence=sentence,
                                    reference_text=entries.get(number, ""),
                                    status="found")
            if number not in entries:
                record.notes.append(f"no reference entry for [{number}]")
            elif record.reference_text.endswith(CUT_MARK):
                record.notes.append(f"the entry for [{number}] was cut because it is very long")
            add_sentence_notes(record, len(numbers))
            records.append(record)
    return records


def add_match_notes(record: CitationRecord, citation, written: str) -> None:
    """Warnings about a match that was made but may be wrong."""
    entry = record.reference_text
    if author_year.years_in_brackets(entry) >= 2:
        record.notes.append("this reference entry holds two years in brackets: it may "
                            "be two entries glued together")
    one_name = not re.search(r"&|\band\b|\bet al\b|,", citation.authors)
    if one_name and author_year.has_several_authors(entry):
        record.notes.append(f"({written}) names one author, but the entry has more: "
                            "matched by first author and year only")


def use_backup(citation, entries: list, backup):
    """Ask the LLM backup to read a citation the rules could not read.
    Returns (matches, note). The backup's answer was already checked against
    the citation text, so it cannot invent a name or a year."""
    authors, year, reason = backup(citation.raw)
    if not authors:
        return [], f"the LLM backup could not help: {reason}"
    reading = author_year.Citation(", ".join(authors), year)
    matches = author_year.match_entries(reading, entries)
    written = f"{reading.authors}, {year}"
    if len(matches) != 1:
        found = "no" if not matches else f"{len(matches)}"
        return [], f"the LLM backup read it as ({written}), but {found} reference entries match"
    return matches, (f"the rules could not read ({citation.raw}); the LLM backup read it as "
                     f"({written}), checked against the citation text")


def build_author_year_records(sentences: list[str], entries: list[author_year.Entry],
                              backup=None) -> list[CitationRecord]:
    """One record per (citing sentence, cited work). If no entry or several
    entries match, the record has no reference text, only a note.
    "backup" (optional) is the LLM backup for citations the rules cannot read."""
    records = []
    for sentence in sentences:
        skipped = []
        found = author_year.citations_in(sentence, skipped)
        for part in skipped:
            logger.warning("has a year but was not read as a citation: %s", part)
        citations = list(dict.fromkeys(found))  # remove exact repeats, keep order
        for citation in citations:
            # A citation with a "problem" is never matched.
            matches = [] if citation.problem else author_year.match_entries(citation, entries)
            record = CitationRecord(
                sentence=sentence,
                reference_text=matches[0].text if len(matches) == 1 else "",
                status="found")
            written = f"{citation.authors}, {citation.year}"
            if citation.problem and citation.raw and backup:
                matches, note = use_backup(citation, entries, backup)
                if matches:
                    record.reference_text = matches[0].text
                else:
                    record.notes.append(citation.problem)
                record.notes.append(note)
            elif citation.problem:
                record.notes.append(citation.problem)
            elif not matches:
                record.notes.append(f"no reference entry matches ({written})")
            elif len(matches) > 1:
                choices = " | ".join(entry.text[:80] for entry in matches)
                record.notes.append(f"{len(matches)} reference entries match ({written}), "
                                    f"none was chosen: {choices}")
            elif len(record.reference_text) > MAX_LAST_ENTRY:
                record.notes.append(f"the entry for ({written}) is very long and may "
                                    "contain other text")
            if len(matches) == 1 and not citation.problem:
                add_match_notes(record, citation, written)
            if citation.remark:
                record.notes.append(f"({written}): {citation.remark}")
            add_sentence_notes(record, len(citations))
            records.append(record)
    return records


def records_from_body(body: str, headings: list[re.Match], build) -> tuple[list, list]:
    """Split the body into sentences and call build(sentences) to make records.
    Returns (records, sentences). With two or more reference lists, the records
    get notes, so that nothing is matched or kept silently."""
    parts = [(body, "")]
    if len(headings) > 1:
        # The earlier list is still inside the body, from its heading on.
        cut = headings[0].start()
        parts = [(body[:cut], ""), (body[cut:], EARLIER_LIST_NOTE)]

    records, all_sentences = [], []
    for text, note in parts:
        sentences = split_sentences(text)
        new_records = build(sentences)
        for record in new_records:
            if note:
                record.notes.append(note)
            if len(headings) > 1:
                record.notes.append(SEVERAL_LISTS_NOTE)
        records.extend(new_records)
        all_sentences.extend(sentences)
    return records, all_sentences


def find_author_year(body: str, reference_part: str,
                     headings: list[re.Match], backup=None) -> list[CitationRecord]:
    """The author-year steps: read the entries, split sentences, build records."""
    entries = author_year.parse_entries(clean_lines(reference_part))
    logger.info("reference entries found: %d, without a year: %d",
                len(entries), sum(not entry.years for entry in entries))
    if not entries:
        logger.warning("no entries found: every record will have a note")

    records, sentences = records_from_body(
        body, headings, lambda found: build_author_year_records(found, entries, backup))

    logger.info("sentences: %d, with a citation: %d",
                len(sentences), len({record.sentence for record in records}))
    unmatched = sum(not record.reference_text for record in records)
    logger.info("records made: %d, without a reference entry: %d", len(records), unmatched)
    return records


def find_citations(text: str, backup=None) -> list[CitationRecord]:
    """Find all citations in a draft. Returns an empty list (with a log message)
    when there is nothing that can be checked. "backup" (optional, see
    finder_backup.py) asks the LLM about citations the rules cannot read."""
    text = text.replace("\r\n", "\n")  # Windows line ends -> plain line ends
    if not text.strip():
        logger.warning("the draft is empty: returning an empty list")
        return []

    body, reference_part = split_draft(text)
    logger.info("split: %d characters of body, %d of reference list",
                len(body), len(reference_part))

    headings = find_headings(text)
    if len(headings) > 1:
        logger.warning("found %d reference list headings: using the LAST one, because a "
                       "draft normally ends with its full list (please check this)",
                       len(headings))

    style = detect_style(body)
    if style == "none":
        logger.warning("no citations found: returning an empty list")
        return []
    if not reference_part.strip():
        logger.warning("no reference list found (heading 'References' or 'Bibliography'): "
                       "returning an empty list")
        return []
    if style == "author-year":
        return find_author_year(body, reference_part, headings, backup)

    entries = parse_references(reference_part)
    logger.info("reference entries found: %d", len(entries))
    if not entries:
        logger.warning("no numbered entries found: every record will have a note")

    records, sentences = records_from_body(
        body, headings, lambda found: build_records(found, entries))
    citing = sum(bool(BRACKET.search(sentence)) for sentence in sentences)
    logger.info("sentences: %d, with a number bracket: %d", len(sentences), citing)
    missing = sum(not record.reference_text for record in records)
    logger.info("records made: %d, without a reference entry: %d", len(records), missing)
    return records
