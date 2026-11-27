"""
FAKE services for testing the API and the dashboard without any network or
Groq call. Every result here is MADE UP. The app uses them only when the
environment variable CITECHECK_FAKE_SERVICES is "1", and the report then says
"test_mode": true so the page can show a clear "fake data" banner.
"""
from citecheck.record import MatchedPaper

# A made-up draft that gives one card of each kind (TEST text).
DEMO_DRAFT = """TEST DRAFT (made up, for checking the dashboard)

The TEST method is supported by its paper [1].
The TEST method is said to be slow [2].
The TEST paper says nothing about this point [3].
This TEST reference does not exist [4].
This TEST paper was retracted [5].

References
[1] Anna Example. A supported TEST paper. Test Venue, 2020.
[2] Bob Example. A contradicting TEST paper. Test Venue, 2019.
[3] Cara Example. A silent TEST paper. Test Venue, 2018.
[4] Dan Example. A missing TEST paper. Test Venue, 2017.
[5] Eve Example. A retracted TEST paper. Test Venue, 2016.
"""

# What each fake citation gets, by reference number.
PLAN = {
    "1": ("supported", "high", "the TEST method works as described", False),
    "2": ("contradicted", "medium", "the TEST method is fast", False),
    "3": ("cannot tell", "low", "", None),
    "4": ("could not verify", None, "", None),
    "5": ("supported", "high", "the retracted TEST result", True),
}


def number_of(record) -> str:
    return record.reference_text.split("]")[0].strip("[ ") or "1"


def match(record):
    verdict = PLAN.get(number_of(record), PLAN["1"])[0]
    if verdict == "could not verify":
        record.verdict = "could not verify"
        record.notes.append("TEST: no paper found (fake service)")
        return record
    number = number_of(record)
    record.matched_paper = MatchedPaper(
        title=f"FAKE TEST paper {number}", authors=["Anna Example", "Bob Example"], year=2020,
        doi=f"10.0000/fake.{number}", source="openalex",
        openalex_id=f"https://openalex.org/W000{number}", arxiv_id=f"0000.0000{number}")
    record.match_score, record.status = 1.0, "matched"
    return record


def retraction(record):
    if record.matched_paper is None:
        return record
    record.retracted = PLAN.get(number_of(record), PLAN["1"])[3]
    if record.retracted:
        record.notes.append("RETRACTED: retraction notice 10.0000/fake.notice (source: "
                            "fake). Please check the citation by hand.")
    elif record.retracted is None:
        record.notes.append("retraction not checked: TEST (fake service)")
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


def services() -> dict:
    """The fake services, in the same shape as graph.DEFAULT_SERVICES."""
    return {"match": match, "retraction": retraction, "retrieve": retrieve, "judge": judge}
