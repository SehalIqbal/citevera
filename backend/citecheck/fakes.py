"""
FAKE services for testing the API and the dashboard without any network or
Groq call. Every result here is MADE UP. The app uses them only when the
environment variable CITECHECK_FAKE_SERVICES is "1", and the report then says
"test_mode": true so the page can show a clear "fake data" banner.

F2: [6] gives an ERROR card (the fake Matcher fails), and [7] is an unmatched
reference with a DOI that is "retracted" (the section-12 note shows). The fake
papers take their author and year from the reference text.
"""
import os
import re
import time

from citecheck.record import MatchedPaper

# Part E: seconds each FAKE step waits, so a person can watch the agent panel.
# Only the fake services read it (real services never do). Read at app start.
PAUSE_SETTING = "CITECHECK_FAKE_PAUSE"
MAX_PAUSE = 5.0   # seconds; a larger value is cut to this

# A made-up draft that gives one card of each kind (TEST text).
DEMO_DRAFT = """TEST DRAFT (made up, for checking the dashboard)

The TEST method is supported by its paper [1].
The TEST method is said to be slow [2].
The TEST paper says nothing about this point [3].
This TEST reference does not exist [4].
This TEST paper was retracted [5].
This TEST citation makes the fake service fail [6].
This TEST reference has a DOI that belongs to a retracted paper [7].
This TEST paper backs the point up, but not clearly [8].
TEST-Net [1] 12.10 3.40 TEST-Big 11.85 3.12 TEST-Small 14.02 4.51 TEST-Tiny 15.33 5.07 TEST-Huge 10.91 2.98 Table 9.

References
[1] Anna Example. A supported TEST paper. Test Venue, 2020.
[2] Bob Example. A contradicting TEST paper. Test Venue, 2019.
[3] Cara Example. A silent TEST paper. Test Venue, 2018.
[4] Dan Example. A missing TEST paper. Test Venue, 2017.
[5] Eve Example. A retracted TEST paper. Test Venue, 2016.
[6] Fay Example. A TEST paper that makes the fake service fail. Test Venue, 2015.
[7] Gus Example. A TEST paper behind a retracted DOI. Test Venue, 2014. doi: 10.0000/fake.retracted
[8] Hal Example. A TEST paper that is not quite clear. Test Venue, 2013.
"""

# What each fake citation gets, by reference number.
PLAN = {
    "1": ("supported", "high", "the TEST method works as described", False),
    "2": ("contradicted", "medium", "the TEST method is fast", False),
    "3": ("cannot tell", "low", "", None),
    "4": ("could not verify", None, "", None),
    "5": ("supported", "high", "the retracted TEST result", True),
    "6": ("error", None, "", None),                 # the fake Matcher fails: ERROR card
    "7": ("could not verify", None, "", True),      # unmatched, but its DOI is retracted
    "8": ("supported", "low", "the TEST method may work", False),   # low confidence
}


def number_of(record) -> str:
    return record.reference_text.split("]")[0].strip("[ ") or "1"


def author_and_year(reference: str) -> tuple[str, int | None]:
    """The first author and the year as written in a fake reference, so the fake
    paper agrees with it: "[1] Anna Example. A TEST paper. Test Venue, 2020." ->
    ("Anna Example", 2020)."""
    text = reference.split("]", 1)[-1].strip()
    author = text.split(".", 1)[0].strip()
    years = re.findall(r"\b(?:19|20)\d\d\b", text)
    return author, int(years[0]) if years else None


def match(record):
    verdict = PLAN.get(number_of(record), PLAN["1"])[0]
    if verdict == "error":
        raise RuntimeError("TEST failure (fake service)")   # -> an ERROR card
    if verdict == "could not verify":
        record.verdict = "could not verify"
        record.notes.append("TEST: no paper found (fake service)")
        if number_of(record) == "4":   # so the page can show a named source warning
            # Fix batch 1: a source that is ON (Semantic Scholar is off by default).
            record.notes.append("matcher: crossref: rate limit, gave up after retries "
                                "(TEST, fake service)")
        return record
    number = number_of(record)
    author, year = author_and_year(record.reference_text)
    record.matched_paper = MatchedPaper(
        title=f"FAKE TEST paper {number}", authors=[author], year=year,
        doi=f"10.0000/fake.{number}", source="openalex",
        openalex_id=f"https://openalex.org/W000{number}", arxiv_id=f"0000.0000{number}")
    record.match_score, record.status = 1.0, "matched"
    return record


def retraction(record):
    number = number_of(record)
    if record.matched_paper is None:
        if PLAN.get(number, PLAN["1"])[3] is True:
            # Not matched, but the DOI in the reference is "retracted": the same two
            # notes as the real Retraction Checker (section 12), all FAKE.
            record.retracted = True
            record.notes.append(f"RETRACTED: retraction notice 10.0000/fake.notice{number} "
                                "(source: fake). Please check the citation by hand.")
            record.notes.append(f"the DOI in your reference belongs to a retracted paper "
                                f"'FAKE TEST paper {number}'; the reference details did not "
                                "match, please check it is the paper you mean")
        return record
    record.retracted = PLAN.get(number, PLAN["1"])[3]
    if record.retracted:
        record.notes.append("RETRACTED: retraction notice 10.0000/fake.notice (source: "
                            "fake). Please check the citation by hand.")
    elif record.retracted is None:   # the real note for an arXiv DOI, marked TEST
        record.notes.append(f"retraction not checked: the DOI 10.48550/arxiv.0000.0000{number} "
                            "is not registered with Crossref (for example an arXiv DOI) "
                            "(TEST, fake service)")
    return record


def retrieve(record):
    if record.matched_paper is not None:
        record.passages = ["FAKE passage: the TEST method works as described in this TEST paper.",
                           "FAKE passage: the TEST method is fast on all TEST data."]
    return record


def judge(record):
    if record.verdict or record.status == "error":
        return record
    verdict, confidence, quote, _ = PLAN.get(number_of(record), PLAN["1"])
    record.verdict, record.confidence, record.evidence_quote = verdict, confidence, quote
    record.status, record.rounds = "judged", 1
    return record


def fake_pause() -> float:
    """Part E: the pause from CITECHECK_FAKE_PAUSE (default 0). Not a number, or
    below 0, gives 0; above MAX_PAUSE gives MAX_PAUSE."""
    try:
        value = float(os.environ.get(PAUSE_SETTING, "") or 0)
    except ValueError:
        return 0.0
    if not value > 0:          # also catches "nan"
        return 0.0
    return min(value, MAX_PAUSE)


def paused(step, seconds: float):
    """The same fake step, but it waits first (Part E)."""
    def slow_step(record):
        time.sleep(seconds)
        return step(record)
    return slow_step


def services() -> dict:
    """The fake services, in the same shape as graph.DEFAULT_SERVICES."""
    steps = {"match": match, "retraction": retraction, "retrieve": retrieve, "judge": judge}
    pause = fake_pause()
    if pause:
        steps = {name: paused(step, pause) for name, step in steps.items()}
    return steps
