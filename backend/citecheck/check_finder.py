"""
Check the Finder. No Groq call and no network.
Run from backend/:
  python -m citecheck.check_finder

First: two short MADE-UP drafts, to show what the Finder returns.
Then:  PASS or FAIL for each messy case (also made-up text).
Last:  real runs on four papers in pilot/cache (skipped if a PDF is missing).
"""
import io
import logging
import re
import sys
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

from citecheck import author_year, finder
from citecheck.finder import find_citations

CACHE_DIR = Path(__file__).resolve().parents[2] / "pilot" / "cache"
PAPERS = ["2005.11401", "1706.03762"]                # numbered style
AUTHOR_YEAR_PAPERS = ["1409.1556", "1502.03167"]     # author-year style

# TEST TEXT, made up for checking the Finder. The references do not exist.
MADE_UP_DRAFT = """TEST TEXT (made up, not a real paper)

1 Introduction
The first example method is fast [1]. A second study, by Author et al. [2, 3],
reports 3.5 points, e.g. in Fig. 2 of that work. Later work agrees [1-3].
One claim cites a number that is not in the list [9].

References
[1] A. Example. TEST entry one. Test Venue, 2000.
[2] B. Example. TEST entry two. Test Venue, 2001.
[3] C. Example. TEST entry three. Test Venue, 2002.
"""

# A made-up reference list with six entries, used by the checks below.
REFERENCES = "\nReferences\n" + "".join(
    f"[{n}] Author {n}. TEST entry {n}. Test Venue, 2000.\n" for n in range(1, 7)
)


def run(body: str, references: str = REFERENCES) -> list:
    """Find the citations in made-up body text followed by a reference list."""
    return find_citations(body + references)


def cited(records: list) -> list[int]:
    """The reference numbers of the records, read from the start of each entry."""
    return [int(re.match(r"\[?(\d+)", r.reference_text).group(1)) for r in records]


# --------------------------- the messy cases -------------------------------

def check_bracket_forms() -> None:
    for text, expected in [("[5]", [5]), ("[1, 3]", [1, 3]), ("[1-3]", [1, 2, 3]),
                           ("[1–3]", [1, 2, 3]), ("[2,4-6]", [2, 4, 5, 6])]:
        assert cited(run(f"This is shown {text}.")) == expected, text


def check_separate_brackets() -> None:
    assert cited(run("This is shown [1], [2].")) == [1, 2]
    assert cited(run("This is shown [1]–[3].")) == [1, 2, 3]


def check_repeat() -> None:
    assert cited(run("One [2] and again [2].")) == [2]


def check_missing_entry() -> None:
    records = run("This is shown [9].")
    assert len(records) == 1 and records[0].reference_text == ""
    assert records[0].notes == ["no reference entry for [9]"]


def check_decimals() -> None:
    records = run("Version 2.0 reached 3.5 points [1]. Another sentence.")
    assert [r.sentence for r in records] == ["Version 2.0 reached 3.5 points [1]."]


def check_abbreviations() -> None:
    sentence = ("Work by A. Smith et al. [1] uses tools, e.g. Parsers, i.e. Readers, "
                "shown in Fig. 2 and Eq. 3.")
    records = run("A first sentence. " + sentence + " A last sentence.")
    assert [r.sentence for r in records] == [sentence], [r.sentence for r in records]


def check_after_period_and_broken() -> None:
    records = run("This was shown. [1] The next sentence has none.")
    assert [r.sentence for r in records] == ["This was shown. [1]"]
    assert cited(run("This is shown [1,\n3] here.")) == [1, 3]
    assert cited(run("This is shown [2-\n4] here.")) == [2, 3, 4]


def check_glued_headings() -> None:
    records = run("The introduction ends.\n2 Methods\nWe use a tool [1].")
    assert [r.sentence for r in records] == ["We use a tool [1]."]
    glued = find_citations("We use a tool [1]. References [1] A. TEST entry one. "
                           "[2] B. TEST entry two.")
    assert [r.reference_text for r in glued] == ["[1] A. TEST entry one."]


def check_word_references_in_text() -> None:
    text = "Please see the References section [1].\nMore text follows [2]."
    body, _ = finder.split_draft(text + REFERENCES)
    assert "More text follows" in body
    assert cited(find_citations(text + REFERENCES)) == [1, 2]


def check_not_citations() -> None:
    assert run("Values lie in [0, 1] always.") == []
    assert run("A backwards range [5-2] here.") == []
    assert cited(run("Values in [0, 1] were used [2].")) == [2]


def check_appendix_not_in_last_entry() -> None:
    appendix = "Appendix A\nExtra TEST text that is not a reference.\n[1] A list item.\n"
    entries = finder.parse_references(REFERENCES + appendix)
    assert len(entries) == 6 and "Extra" not in entries[6], entries[6]
    # Without an "Appendix" heading the last entry is cut and gets a note.
    long_tail = "Extra TEST text. " * 100
    records = find_citations("Shown [6]." + REFERENCES + long_tail)
    assert len(records[0].reference_text) < 700 and "was cut" in records[0].notes[0]


def check_dot_entries_and_bibliography() -> None:
    references = ("\n7. BIBLIOGRAPHY\n"
                  "1. A. Example. TEST entry one, published in\n2000. Test Venue.\n"
                  "2. B. Example. TEST entry two. Test Venue, 2001.\n")
    records = find_citations("Shown before [1, 2]." + references)
    assert cited(records) == [1, 2]
    assert records[0].reference_text.endswith("2000. Test Venue.")


def check_empty_cases() -> None:
    assert find_citations("") == []
    assert find_citations("   \n  ") == []
    assert find_citations("A claim [1]. No list follows.") == []  # no reference list
    assert find_citations("No citations here." + REFERENCES) == []
    assert find_citations("References") == []


def check_author_year_detected() -> None:
    text = "Shown before (Smith, 2020). Smith et al. (2021) agree (Lee & Wu, 2019)."
    assert finder.detect_style(text) == "author-year"
    assert finder.detect_style("Shown (Smith 2020).") == "author-year"
    assert len(find_citations(text + REFERENCES)) == 3


def check_sentence_notes() -> None:
    long_text = "This TEST sentence is long " + "and long " * 50 + "[1]."
    assert run(long_text)[0].notes == [finder.LONG_SENTENCE_NOTE]
    assert all(r.notes == [] for r in run("Two sources [1, 2]."))
    for records in (run("Three sources [1-3]."), run("Three [1], [2] and [3].")):
        assert [r.notes for r in records] == [[finder.MANY_CITATIONS_NOTE]] * 3


# U1: TEST TEXT, made up. Table-like "sentences" and normal sentences.
TABLE_LIKE = [
    # results row: mostly numbers
    "TEST-Net [1] 12.10 3.40 TEST-Big [2] 11.85 3.12 TEST-Small 14.02 4.51 TEST-Tiny 15.33 "
    "5.07 TEST-Huge 10.91 2.98 Table 9.",
    # table cells with check marks
    "Method Retrieval Augment TEST-A [1] ✓ - ✓ TEST-B [2] ✓ ✓ -",
    # a list of works, one bracket after another
    "Model Source " + " ".join(f"TEST-{n} [{n}] Web" for n in range(1, 13)) + ".",
    # figure text glued into one very long "sentence"
    "Overview " + "TEST box label " * 55 + "[1].",
]
NORMAL = [
    "TEST-Net improves accuracy by 2.5% on the TEST benchmark [1].",
    "As shown in Table 3, TEST-Net beats the baseline of [2] by 0.4 points.",
    "We train for 90 epochs with a batch size of 256 and a learning rate of 0.1 [3].",
    "Several TEST models exist, including TEST-A [1], TEST-B [2], TEST-C [3] and TEST-D [4].",
    "A TEST symbol ✓ marks the best result [5].",   # one mark only
]


def check_table_or_fragment() -> None:
    for sentence in TABLE_LIKE:
        assert finder.table_or_fragment(sentence), sentence
    for sentence in NORMAL:
        assert finder.table_or_fragment(sentence) == "", sentence


def check_table_record_is_not_checkable() -> None:
    table = run(TABLE_LIKE[0])
    assert table and all(not r.checkable and r.not_checkable_reason for r in table)
    assert all(finder.NOT_CHECKABLE_NOTE in " ".join(r.notes) for r in table)
    normal = run(NORMAL[0])
    assert normal[0].checkable and normal[0].not_checkable_reason == ""


# ------------------------- author-year cases --------------------------------

# TEST TEXT, made up. These authors and works do not exist.
AUTHOR_YEAR_REFERENCES = """
References
Smith, A. (2020). TEST title one. Test Journal.
Smith, A., & Jones, B. (2019). TEST title two. Test Journal.
Lee, C. (2019). TEST title three. Test Journal.
Dana Brown (2021). TEST title four. Retrieved from https://example.org/four
Green, D. (2018a). TEST title five. Test Journal.
Green, D. (2018b). TEST title six. Test Journal.
Van Test, E. and White, F. TEST title seven. In Test Venue, 2017.
White, Frank. TEST title eight. In Test Venue, May 2016.
O’Test, G. (2015). TEST title nine. Test Journal.
"""

AUTHOR_YEAR_DRAFT = """TEST TEXT (made up, not a real paper)

The first example method is fast (Smith, 2020). Smith and Jones (2019) agree,
as do others (Lee, 2019; Brown, 2021). One work is unknown (Nobody, 2020) and
one citation is unclear (Green, 2018).
""" + AUTHOR_YEAR_REFERENCES


def run_names(body: str) -> list:
    """Made-up body text followed by the made-up author-year list."""
    return find_citations(body + AUTHOR_YEAR_REFERENCES)


def titles(records: list) -> list[str]:
    """For each record, which TEST title it was matched to ("" = none)."""
    found = [re.search(r"TEST title (\w+)", r.reference_text) for r in records]
    return [match.group(1) if match else "" for match in found]


def captured_log(action) -> tuple:
    """Run action() and return (its result, the Finder's log lines)."""
    log = logging.getLogger("citecheck")
    handler, old_level = log.handlers[0], log.level
    memory = io.StringIO()
    old_stream = handler.setStream(memory)
    log.setLevel("INFO")
    try:
        result = action()
    finally:
        handler.setStream(old_stream)
        log.setLevel(old_level)
    return result, memory.getvalue()


def check_author_year_forms() -> None:
    cases = [
        ("(Smith, 2020)", ["one"]), ("(Smith 2020)", ["one"]),
        ("(Smith & Jones, 2019)", ["two"]), ("Smith et al. (2020)", ["one"]),
        ("(Smith et al., 2020)", ["one"]), ("Smith and Jones (2019)", ["two"]),
        ("Smith (2020)", ["one"]), ("(Lee, 2019; Smith, 2020)", ["three", "one"]),
        ("(Green, 2018a)", ["five"]), ("Green (2018b)", ["six"]),
        ("(see Smith, 2020, p. 5)", ["one"]), ("(e.g., Lee, 2019)", ["three"]),
        ("Brown (2021)", ["four"]), ("(Van Test & White, 2017)", ["seven"]),
        ("(White, 2016)", ["eight"]), ("(Lee, 2019, 2019)", ["three"]),
    ]
    for text, expected in cases:
        records = run_names(f"This is shown {text} in the TEST work.")
        assert titles(records) == expected, f"{text}: {titles(records)}"


def check_several_in_one_sentence() -> None:
    records = run_names("Smith (2020) and others agree (Lee, 2019; Brown, 2021).")
    assert titles(records) == ["one", "three", "four"]
    assert all(finder.MANY_CITATIONS_NOTE in r.notes for r in records)


def check_no_matching_entry() -> None:
    records = run_names("Unknown work (Nobody, 2020). Wrong year: Smith (1999).")
    assert titles(records) == ["", ""]
    assert records[0].notes == ["no reference entry matches (Nobody, 2020)"]
    assert records[1].notes == ["no reference entry matches (Smith, 1999)"]


def check_two_matching_entries() -> None:
    records = run_names("Which one is it (Green, 2018)?")
    assert len(records) == 1 and records[0].reference_text == ""
    assert records[0].notes[0].startswith("2 reference entries match (Green, 2018)")


def check_citation_without_year() -> None:
    records = run_names("Shown before (Smith, 2020; Jones & Lee).")
    assert titles(records) == ["one", ""]
    assert "has no year" in records[1].notes[0]


def check_not_author_year() -> None:
    text = ("It was held (NIPS 2017) in spring (May 2010), see the year (2009) "
            "and the start (in 2014).")
    assert author_year.citations_in(text) == []


def check_wrapped_entries() -> None:
    wrapped = ("Van Test, E., White, F., and\nGray, H. TEST title seven. In Test Venue,\n"
               "pp. 1-5, 2017.\n8\nWhite, Frank. TEST title eight. In Test Venue,\n"
               "May 2016.\nAppendix\nMore TEST text, 1999.\n")
    entries = author_year.parse_entries(finder.clean_lines(wrapped))
    assert [(e.surname, e.years) for e in entries] == [
        ("Van Test", ("2017",)), ("White", ("2016",))], entries


def check_two_reference_lists() -> None:
    draft = ("First part cites (Smith, 2020).\n\nReferences\n"
             "Dana Brown (2021). TEST short list. Retrieved from https://example.org\n\n"
             "Appendix\nLater text cites (Lee, 2019).\n" + AUTHOR_YEAR_REFERENCES)
    records, log_lines = captured_log(lambda: find_citations(draft))
    assert "found 2 reference list headings: using the LAST one" in log_lines
    by_title = {titles([r])[0]: r for r in records}
    # Before the first list: only the "several lists" note.
    assert by_title["one"].notes == [finder.SEVERAL_LISTS_NOTE]
    assert finder.EARLIER_LIST_NOTE in by_title["three"].notes
    assert finder.EARLIER_LIST_NOTE in by_title["four"].notes  # the earlier list itself


def check_pasted_from_word() -> None:
    draft = ("1. Introduction Smith (2020) started this “TEST” work.\r\n"
             "It was “extended” later (Smith &\r\nJones, 2019), and Smith et\r\n"
             "al. (2020) agree\xa0(Lee,\r\n2019). We follow O’Test’s (2015) idea.\r\n"
             "The end. References Smith, A. (2020). TEST title one. Test Journal.\r\n"
             "Smith, A., & Jones, B. (2019). TEST title two. Test Journal.\r\n"
             "Lee, C. (2019). TEST title three. Test Journal.\r\n"
             "O’Test, G. (2015). TEST title nine. Test Journal.\r\n")
    records = find_citations(draft)
    assert titles(records) == ["one", "two", "one", "three", "nine"], titles(records)


# ------------------------- the four fixed problems --------------------------

# Made-up sentences; they are also printed, so the records can be read.
UNMATCHABLE = [
    ("Shown (Smith, n.d.).", "has no year"),
    ("Shown (Smith, in press).", "has no year"),
    ("Smith (n.d.) showed it.", "has no year"),
    ("Smith et al. (in press) showed it.", "has no year"),
    ("Shown (Smith, 2019-2020).", "could not read this citation clearly"),
    ("Shown (Smith, 2019–2020).", "could not read this citation clearly"),
    ("Smith (2019-2020) showed it.", "could not read this citation clearly"),
    ("Shown (compare the work of Smith, 2020).", "could not read this citation clearly"),
    ("Shown (see the work of Smith 2020).", "could not read this citation clearly"),
]
TWO_CITATIONS = [
    "Shown (Smith, 2020, and Lee, 2019).",
    "Shown (Smith, 2020 and Lee, 2019).",
    "Shown (Smith, 2020, see also Lee, 2019).",
    "Smith (2020, see also Lee, 2019) showed it.",
]
YEAR_LISTS = [   # (sentence, how many records)
    ("Shown (Smith, 2019, 2020 and 2021).", 3),
    ("Smith (2019, 2020, and 2021) showed it.", 3),
    ("Smith (2019 and 2020) showed it.", 2),
    ("Smith (2019; 2020) showed it.", 2),
    ("Shown (Smith, 2019; 2020).", 2),
    ("Shown (Green, 2018a, b).", 2),
]
STRAY = ["This is shown. (Smith, 2020) Next one.",
         "This is shown. (Smith, 2020). Next one."]

# TEST TEXT as pasted from Word: curly quotes, Windows line ends and
# reference entries WITHOUT a final full stop.
WORD_DRAFT_NO_PERIODS = (
    "The “first” idea (Smith, 2020) was extended (Lee, 2019).\r\n"
    "Both are used (Smith & Jones, 2019; Van Test, 2017).\r\n"
    "References\r\n"
    "Smith, A. (2020). TEST title one\r\n"
    "Smith, A., & Jones, B. (2019). TEST title two\r\n"
    "Lee, C. (2019). TEST title three\r\n"
    "Van Test, E. TEST title seven. In Test Venue, 2017\r\n"
    "Gray, H. TEST title ten. In Test Venue, 2014\r\n"
)

NUMBERED_TWO_LISTS = (
    "The TEST claim uses the main list [1].\n\nReferences\n"
    "[1] Main Author. TEST MAIN entry one. 2000.\n"
    "[2] Main Author. TEST MAIN entry two. 2001.\n\n"
    "Appendix\nThe appendix claim cites its own list [1].\n\nReferences\n"
    "[1] Appendix Author. TEST APPENDIX entry one. 2002.\n"
)


def check_every_citation_gives_a_record() -> None:
    for text, note in UNMATCHABLE:
        records = run_names(text)
        assert len(records) == 1, f"{text}: {len(records)} records"
        assert records[0].reference_text == "" and note in records[0].notes[0], \
            f"{text}: {records[0].notes}"
    for text in TWO_CITATIONS:
        assert titles(run_names(text)) == ["one", "three"], \
            f"{text}: {titles(run_names(text))}"
    for text, count in YEAR_LISTS:
        records = run_names(text)
        assert len(records) == count, f"{text}: {len(records)} records"
        assert all(r.reference_text or r.notes for r in records), text
    assert titles(run_names("Shown (Green, 2018a, b).")) == ["five", "six"]
    # A date or a conference is still not a citation, also next to a real one.
    records = run_names("Held (December 2013) at (the winner of Test-2012) (Smith, 2020).")
    assert titles(records) == ["one"]


def check_entries_without_final_period() -> None:
    records = find_citations(WORD_DRAFT_NO_PERIODS)
    assert titles(records) == ["one", "three", "two", "seven"], titles(records)
    assert all(r.reference_text.count("TEST title") == 1 for r in records)
    assert all(len(r.notes) == 0 or r.notes == [finder.MANY_CITATIONS_NOTE] for r in records)
    body, references = finder.split_draft(WORD_DRAFT_NO_PERIODS.replace("\r\n", "\n"))
    assert len(author_year.parse_entries(references)) == 5
    after_nd = "Smith, A. (n.d.) TEST title one\nLee, C. (2019) TEST title three"
    assert len(author_year.parse_entries(after_nd)) == 2
    # A wrapped author list is one entry, not two.
    for wrapped in ("Smith, A., Jones, B., &\nLee, C. (2020) TEST title one",
                    "Van Test, E., Sutskever, I., and\nHinton, G. TEST title two, 2017",
                    "Van Test, E., Gray, H.,\nHinton, G. TEST title two, 2017"):
        assert len(author_year.parse_entries(wrapped)) == 1, wrapped


def check_stray_citation() -> None:
    assert [r.sentence for r in run_names(STRAY[0])] == ["This is shown. (Smith, 2020)"]
    assert [r.sentence for r in run_names(STRAY[1])] == ["This is shown. (Smith, 2020)."]
    # Other parentheses are not moved.
    sentences = finder.split_sentences("This is shown. (Table 2) Next one.")
    assert sentences == ["This is shown.", "(Table 2) Next one."], sentences


def check_numbered_two_lists() -> None:
    records = find_citations(NUMBERED_TWO_LISTS)
    assert all(finder.SEVERAL_LISTS_NOTE in r.notes for r in records)
    assert finder.EARLIER_LIST_NOTE not in records[0].notes
    assert all(finder.EARLIER_LIST_NOTE in r.notes for r in records[1:])
    assert finder.SEVERAL_LISTS_NOTE not in run("One list only [1].")[0].notes


# TEST TEXT: name-first and organisation entries WITHOUT a final full stop.
NAME_FIRST_NO_PERIODS = (
    "Shown (Smith, 2020), also (Lee, 2019) and (World Health Organization, 2018).\n"
    "References\n"
    "Anna Smith (2020) TEST title one\n"
    "Carl Lee (2019) TEST title three\n"
    "World Health Organization (2018) TEST title eleven\n"
    "Smith, A. (2017) TEST title twelve\n"
)


def check_name_first_entries() -> None:
    entries = author_year.parse_entries(NAME_FIRST_NO_PERIODS.split("References\n")[1])
    assert len(entries) == 4, [e.text for e in entries]
    records = find_citations(NAME_FIRST_NO_PERIODS)
    assert titles(records) == ["one", "three", "eleven"], titles(records)
    # An entry that still holds two years in brackets gets a note.
    glued = ("Shown (Smith, 2020).\nReferences\n"
             "Smith, A. (2020) TEST title one (2019) TEST title two\n")
    notes = find_citations(glued)[0].notes
    assert any("two years in brackets" in note for note in notes), notes


def check_square_brackets() -> None:
    records = run_names("Shown [Smith, 2020] here.")
    assert titles(records) == ["one"]
    assert any(author_year.SQUARE_NOTE in note for note in records[0].notes)
    # Numbered brackets are not affected.
    assert finder.detect_style("Shown [1, 2] and [cs.CL] here.") == "numbered"


def check_first_author_only() -> None:
    # "(Smith, 2019)" matches "Smith, A., & Jones, B. (2019)": note it.
    notes = run_names("Shown (Smith, 2019).")[0].notes
    assert any("matched by first author and year only" in note for note in notes), notes
    # The same with both names, or with a one-author entry: no note.
    assert run_names("Shown (Smith & Jones, 2019).")[0].notes == []
    assert run_names("Shown (Smith, 2020).")[0].notes == []
    assert author_year.has_several_authors("Bell, S., Upchurch, P., and Bala, K. TEST. 2014.")
    assert not author_year.has_several_authors("Krizhevsky, A. TEST and more. 2014.")


# A real APA entry with 20 authors: its "(2015)" starts after character 290.
LONG_AUTHOR_ENTRY = (
    "Hirshkowitz, M., Whiton, K., Albert, S. M., Alessi, C., Bruni, O., DonCarlos, L., "
    "Hazen, N., Herman, J., Katz, E. S., Kheirandish-Gozal, L., Neubauer, D. N., "
    "O'Donnell, A. E., Ohayon, M., Peever, J., Rawding, R., Sachdeva, R. C., Setters, B., "
    "Vitiello, M. V., Ware, J. C., & Adams Hillard, P. J. (2015). National Sleep "
    "Foundation's sleep time duration recommendations: Methodology and results summary. "
    "Sleep Health, 1(1), 40-43. https://doi.org/10.1016/j.sleh.2014.12.010")


def check_long_author_list() -> None:
    assert author_year.entry_years(LONG_AUTHOR_ENTRY) == ("2015",)
    draft = f"Adults need sleep (Hirshkowitz et al., 2015).\nReferences\n{LONG_AUTHOR_ENTRY}\n"
    records = find_citations(draft)
    assert [r.reference_text for r in records] == [LONG_AUTHOR_ENTRY], records
    # Far into an entry, a year in brackets that does not follow an initial is
    # still not taken as the entry's year (made-up text).
    late = "Smith, A. TEST " + "word " * 70 + "in the TEST meeting (1999) held early, 2020."
    assert author_year.entry_years(late) == ("2020",), author_year.entry_years(late)


def show_fixed_cases() -> None:
    """Print the records of the made-up cases, so they can be read."""
    log = logging.getLogger("citecheck")
    old_level = log.level
    log.setLevel("CRITICAL")
    examples = ([text for text, _ in UNMATCHABLE] + TWO_CITATIONS
                + [text for text, _ in YEAR_LISTS] + STRAY)
    drafts = [(text, text + AUTHOR_YEAR_REFERENCES) for text in examples]
    drafts.append(("Word draft, entries without final period", WORD_DRAFT_NO_PERIODS))
    drafts.append(("numbered draft with two reference lists", NUMBERED_TWO_LISTS))
    drafts.append(("name-first entries without final period", NAME_FIRST_NO_PERIODS))
    drafts.append(("square brackets", "Shown [Smith, 2020] here." + AUTHOR_YEAR_REFERENCES))
    drafts.append(("first author only", "Shown (Smith, 2019)." + AUTHOR_YEAR_REFERENCES))
    for title, draft in drafts:
        print(f"\n> {title}")
        for record in find_citations(draft):
            print(f"  sentence:  {record.sentence}")
            print(f"  reference: {record.reference_text or '(none)'}")
            for note in record.notes:
                print(f"  note:      {note}")
    log.setLevel(old_level)


CHECKS = [
    ("bracket forms [5] [1, 3] [1-3] [2,4-6]", check_bracket_forms),
    ("separate brackets [1], [2] and [1]-[3]", check_separate_brackets),
    ("same number twice gives one record", check_repeat),
    ("number without entry gives a record with a note", check_missing_entry),
    ("decimals do not split a sentence", check_decimals),
    ("abbreviations and initials", check_abbreviations),
    ("citation after the period, broken bracket", check_after_period_and_broken),
    ("glued headings", check_glued_headings),
    ("'see the References section' is not a heading", check_word_references_in_text),
    ("[0, 1] and [5-2] are not citations", check_not_citations),
    ("appendix is not added to the last entry", check_appendix_not_in_last_entry),
    ("'1.' entries and a Bibliography heading", check_dot_entries_and_bibliography),
    ("empty cases return an empty list", check_empty_cases),
    ("author-year draft is detected", check_author_year_detected),
    ("notes for long sentences and several citations", check_sentence_notes),
    ("U1: table-like text flagged, normal sentences not", check_table_or_fragment),
    ("U1: a table record is marked not checkable, with a reason",
     check_table_record_is_not_checkable),
    ("author-year: all citation forms", check_author_year_forms),
    ("author-year: several citations in one sentence", check_several_in_one_sentence),
    ("author-year: no matching entry gives a note", check_no_matching_entry),
    ("author-year: two matching entries give a note", check_two_matching_entries),
    ("author-year: citation without a year gives a note", check_citation_without_year),
    ("author-year: conference and date brackets ignored", check_not_author_year),
    ("author-year: wrapped entries, year at the end", check_wrapped_entries),
    ("author-year: draft with two reference lists", check_two_reference_lists),
    ("author-year: text pasted from Word", check_pasted_from_word),
    ("fix 1: every detected citation gives a record", check_every_citation_gives_a_record),
    ("fix 2: entries without a final full stop", check_entries_without_final_period),
    ("fix 3: a stray citation goes back to its sentence", check_stray_citation),
    ("numbered draft with two reference lists gets notes", check_numbered_two_lists),
    ("name-first and organisation entries without full stop", check_name_first_entries),
    ("square-bracket author-year citation gets a note", check_square_brackets),
    ("note when matched by first author and year only", check_first_author_only),
    ("a 20-author entry: the year after the long list is read", check_long_author_list),
]


def run_checks() -> int:
    """Run all checks quietly. Returns the number of failures."""
    log = logging.getLogger("citecheck")
    old_level = log.level
    log.setLevel("CRITICAL")  # hide the Finder's log lines during the checks
    failed = 0
    for name, check in CHECKS:
        try:
            check()
            print(f"PASS {name}")
        except Exception as error:
            failed += 1
            print(f"FAIL {name}: {type(error).__name__} {error}")
    log.setLevel(old_level)
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


# ------------------------------ the real run --------------------------------

# A deliberately simple count, separate from the Finder's own patterns.
SIMPLE_BRACKET = re.compile(r"\[\d[\d\s,;\-–]*\]")


def read_pdf(path: Path) -> str:
    """The text of a PDF. Only this check script reads PDFs; the Finder takes text."""
    text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    # Some PDFs store "fi", "fl" ... as one character. Turn them into letters.
    for single, letters in {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}.items():
        text = text.replace(single, letters)
    return text


def squash(bracket: str) -> str:
    return re.sub(r"\s", "", bracket)


def report_paper(paper_id: str) -> None:
    print(f"\n=== real run: {paper_id}")
    path = CACHE_DIR / f"{paper_id}.pdf"
    if not path.exists():
        print("skipped: the PDF is not in pilot/cache")
        return
    text = read_pdf(path)
    records = find_citations(text)
    body, reference_part = finder.split_draft(text)
    sentences = finder.split_sentences(body)
    entries = finder.parse_references(reference_part)

    in_body = [squash(b) for b in SIMPLE_BRACKET.findall(body)]
    print(f"bracket groups in the body (simple count): {len(in_body)}")
    print(f"records made:                              {len(records)}")
    print(f"reference entries found:                   {len(entries)}"
          f" (numbers {min(entries, default=0)} to {max(entries, default=0)})")
    print_note_counts(records)

    # Which brackets gave no record? (a) rejected as "not a citation"
    no_record = []
    in_sentences = Counter()
    for sentence in sentences:
        for bracket in SIMPLE_BRACKET.findall(sentence):
            in_sentences[squash(bracket)] += 1
            match = finder.BRACKET.fullmatch(bracket)
            if match is None or finder.read_bracket(match.group(1)) is None:
                no_record.append((bracket, sentence))
    # (b) lost because the text around it was dropped while splitting
    for bracket, count in (Counter(in_body) - in_sentences).items():
        no_record.append((bracket, f"(not in any sentence, {count} time(s))"))
    print(f"brackets that produced no record:          {len(no_record)}")
    for bracket, sentence in no_record:
        print(f"  {squash(bracket)}: {sentence}")

    print_samples(records)


def print_note_counts(records: list) -> None:
    print(f"records with a note:                       {sum(bool(r.notes) for r in records)}")
    # Group the notes by their first words, without the names and years.
    kinds = Counter(re.sub(r"\(.*?\)|\[\d+\]|^\d+ |:.*", "", note).strip()
                    for record in records for note in record.notes)
    for kind, count in kinds.most_common():
        print(f"    {count} x {kind}")


def print_samples(records: list) -> None:
    print("\n5 sample records, spread through the paper:")
    last = len(records) - 1
    for index in sorted({round(last * k / 4) for k in range(5)}) if records else []:
        record = records[index]
        print(f"\n--- record {index + 1} of {len(records)} (status: {record.status})")
        print(f"sentence:  {record.sentence}")
        print(f"reference: {record.reference_text}")
        if record.notes:
            print(f"notes:     {record.notes}")


# A deliberately simple count: years written inside parentheses.
SIMPLE_PARENTHESES = re.compile(r"\(([^()]*)\)")
SIMPLE_YEAR = re.compile(r"\b(?:19|20)\d\d[a-z]?\b")


def simple_years(text: str) -> Counter:
    text = re.sub(r"\s+", " ", text)
    return Counter(year for inside in SIMPLE_PARENTHESES.findall(text)
                   for year in SIMPLE_YEAR.findall(inside))


def report_author_year(paper_id: str) -> None:
    print(f"\n=== real run: {paper_id}")
    path = CACHE_DIR / f"{paper_id}.pdf"
    if not path.exists():
        print("skipped: the PDF is not in pilot/cache")
        return
    text = read_pdf(path)
    records, log_lines = captured_log(lambda: find_citations(text))
    # Show the step lines. The many "not read" warnings are summed up below.
    steps = [line for line in log_lines.splitlines() if "not read as a citation" not in line]
    print("\n".join(steps))
    body, reference_part = finder.split_draft(text)
    entries = author_year.parse_entries(finder.clean_lines(reference_part))
    sentences = finder.split_sentences(body)

    style = re.search(r"detected style: (\S+)", log_lines).group(1)
    print(f"style detected:                            {style}")
    print(f"citations in the body (simple count:\n"
          f"  years written inside parentheses):       {sum(simple_years(body).values())}")
    print(f"records made:                              {len(records)}")
    print(f"records matched to one entry:              {sum(bool(r.reference_text) for r in records)}")
    print(f"reference entries found:                   {len(entries)}"
          f" (without a year: {sum(not e.years for e in entries)})")
    print_note_counts(records)

    # Which counted years gave no record?
    no_record = []
    in_sentences = Counter()
    for sentence in sentences:
        written = simple_years(sentence)
        in_sentences += written
        # An unclear citation covers every year written in its note.
        read = Counter()
        for c in author_year.citations_in(sentence):
            read.update(SIMPLE_YEAR.findall(c.problem) if c.problem else [c.year])
        for year, count in (written - read).items():
            no_record.append((year, count, sentence))
    for year, count in (simple_years(body) - in_sentences).items():
        no_record.append((year, count, "(its parentheses were cut apart by sentence splitting)"))
    print(f"citations that produced no record:         {sum(n for _, n, _ in no_record)}")
    for year, count, sentence in no_record:
        print(f"  {year} (x{count}): {sentence[:300]}")

    print("\nrecords without a reference entry:")
    for record in records:
        if not record.reference_text:
            print(f"  - {record.notes[0][:200]}")

    print_samples(records)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # so dashes and quotes can be printed
    logging.getLogger("pypdf").setLevel(logging.ERROR)  # hide PDF font warnings

    print("=== made-up test draft (not a real paper)")
    for record in find_citations(MADE_UP_DRAFT):
        print(f"- {record.sentence}\n    -> {record.reference_text or record.notes}")

    print("\n=== made-up author-year draft (not a real paper)")
    for record in find_citations(AUTHOR_YEAR_DRAFT):
        print(f"- {record.sentence}\n    -> {record.reference_text or record.notes[0]}")

    print("\n=== checks on made-up text")
    failed = run_checks()

    print("\n=== records for the fixed cases (made-up text)")
    show_fixed_cases()

    for paper_id in PAPERS:
        report_paper(paper_id)
    for paper_id in AUTHOR_YEAR_PAPERS:
        report_author_year(paper_id)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
