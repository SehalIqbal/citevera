"""
The shared "citation record". Each agent fills in its own part of it.
One record is one citation: a sentence that cites two papers gives two records.
Pydantic checks the values, so a wrong value raises an error.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# The verdict for a "sentence" that the Finder marked as table text or a fragment
# (U1): it is not a claim, so the Judge does not check it.
NOT_CHECKED = "not checked: table or fragment"
# Fix batch 1: the words for a citation skipped because the request budget was
# used up (it keeps the NOT_CHECKED verdict; only the shown reason differs).
BUDGET_SKIPPED = "not checked: the request budget was used up"

# validate_assignment: also check values that are changed after creation.
# extra="forbid": reject misspelled field names instead of ignoring them.
STRICT = ConfigDict(validate_assignment=True, extra="forbid")


class MatchedPaper(BaseModel):
    """The real paper that a reference was matched to."""
    model_config = STRICT

    title: str                                         # title of the real paper
    authors: list[str] = Field(default_factory=list)   # author names
    year: int | None = None                            # publication year, empty if unknown
    doi: str | None = None                             # DOI (permanent paper ID), if it has one
    openalex_id: str | None = None                     # the paper's ID in OpenAlex, if found there
    source: str | None = None                          # which index matched it (openalex, crossref, ...)
    source_id: str | None = None                       # the paper's ID in that index
    arxiv_id: str | None = None                        # arXiv ID, if known (for the open PDF)
    pdf_url: str | None = None                         # an open-access PDF link, if the index gave one
    abstract: str = ""                                 # the abstract from that index, "" if none


class CitationRecord(BaseModel):
    """Everything we know about one citation."""
    model_config = STRICT

    # The sentence in the draft that cites something.
    sentence: str
    # The entry in the draft's reference list, as written.
    reference_text: str
    # The real paper that was found, empty until matched.
    matched_paper: MatchedPaper | None = None
    # How similar the reference and the matched paper are (0 to 1), empty until matched.
    match_score: float | None = Field(default=None, ge=0, le=1)
    # The result, empty until decided.
    verdict: Literal["supported", "contradicted", "cannot tell", "could not verify",
                     "not checked: table or fragment"] | None = None
    # False = the Finder found that the "sentence" is table text or a fragment,
    # not a checkable claim; the reason says which sign it saw.
    checkable: bool = True
    not_checkable_reason: str = ""
    # F2: True = over the per-run citation limit; then NO step runs for it.
    over_limit: bool = False
    # Long drafts, Part B: why the citation was skipped before ANY step ran:
    # "cap" (over the per-run limit), "budget" (the request budget was already
    # used up when it would have started), or "" (not skipped).
    skip_reason: str = ""
    # Short quote from the paper that backs the verdict.
    evidence_quote: str = ""
    # Short pieces of the paper's text that were looked at as evidence.
    passages: list[str] = Field(default_factory=list)
    # The next-best passages, kept for a second round (Critic).
    extra_passages: list[str] = Field(default_factory=list)
    # How many Judge rounds were used (0 = not judged, 2 = the Critic asked again).
    rounds: int = Field(default=0, ge=0, le=2)
    # How sure the system is about the verdict, empty until judged.
    confidence: Literal["low", "medium", "high"] | None = None
    # The AI's short explanation of the final answer (one line, at most 400
    # characters), "" if none. It never changes the verdict.
    reason: str = ""
    # The label the AI itself gave for the final answer, BEFORE our safety rules
    # (they can change it, e.g. "contradicted" without a real quote becomes
    # "cannot tell"). "" = no AI answer.
    ai_label: Literal["", "supported", "contradicted", "cannot tell"] = ""
    # The exact passages the Judge saw for the final answer (after the Critic, if
    # its second answer was used).
    judge_passages: list[str] = Field(default_factory=list)
    # True = retracted, False = checked and not found, empty = not checked.
    retracted: bool | None = None
    # How far this citation got.
    status: Literal["found", "matched", "judged", "error"] = "found"
    # C7: why a citation is "could not verify" (or a lookup error), so the card can
    # say it plainly: "unreadable" (the reference could not be read), "not_found"
    # (no source has the paper), "details_mismatch" (a paper was found, but the
    # author, year or ID does not fit), "ambiguous" (several papers fit),
    # "rate_limited" (a source was busy, so the answer may be wrong), "book" (a
    # book or other non-paper source), or "" (not set).
    unverified_reason: Literal["", "unreadable", "not_found", "details_mismatch", "ambiguous",
                               "rate_limited", "book"] = ""
    # Short messages for the human reviewer.
    notes: list[str] = Field(default_factory=list)
