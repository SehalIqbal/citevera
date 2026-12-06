"""
Reporter (build step 11): turn the records of one draft into a report.

- counts for supported / contradicted / cannot tell / could not verify /
  retracted / error, and the "cannot tell" rate (honestly reported);
- the requests used (Groq and external);
- every record, sorted so that the ones a human should look at come first:
  retracted, contradicted, could not verify, error, low confidence.
The results are flags for a human to review, never an accusation.
"""
import re

from citecheck.record import BUDGET_SKIPPED, NOT_CHECKED, CitationRecord

NOTICE = ("These results are automatic flags for a human to review. They are not a "
          "judgement about any author, and a flag can be wrong.")
# The review reason of a citation that is retracted only through the DOI in its
# reference (the reference did not match a paper).
DOI_RETRACTED_REASON = ("The DOI in your reference belongs to a retracted paper. Please check "
                        "that it is the paper you mean.")
# F2: shown when the Finder found no citation at all.
ZERO_CITATIONS = ("No citations found. Does your draft end with a 'References' heading? "
                  "We read numbered [1] or author-year references after it.")
# NOT_CHECKED (U1) is counted on its own: never as supported or contradicted,
# and not in the "cannot tell" rate.
VERDICTS = ["supported", "contradicted", "cannot tell", "could not verify", NOT_CHECKED]
# C7: the "Why" line of a citation that could not be verified, by its reason code
# (record.unverified_reason). "" = an older record without a code.
# Each code can stand for more than one case (D4-D7), so each text covers all of
# its cases; the card names the exact case from the Matcher's note.
UNVERIFIED_REASONS = {
    "unreadable": "this reference could not be looked up (there is no reference entry for it, "
                  "or no title or ID we could read)",
    "not_found": "no matching paper was found in any source we searched",
    "details_mismatch": "a paper was found by its title, DOI or arXiv ID, but the rest of your "
                        "reference does not fit it",
    "ambiguous": "more than one paper fits this reference (several fit equally well, or two "
                 "sources pointed to different papers), so none was picked",
    "rate_limited": "a data source was busy (rate limited) or could not be reached, so the "
                    "search for the paper was not complete",
    "": "no matching paper was found",
}
# C7: the Judge itself was rate limited (the paper WAS found).
MODEL_BUSY_REASON = "our model was busy (rate limited), so it could not judge this sentence"
# C6: a book or other non-paper source.
BOOK_REASON = "book or non-paper source, not checkable in paper databases"


def review_reason(record: CitationRecord) -> tuple[int, str]:
    """(order, reason): lower order = look at it first."""
    if record.retracted and record.matched_paper is None:
        # Retracted only through the DOI written in the reference (section 12): the
        # reference itself did not match a paper.
        return 0, DOI_RETRACTED_REASON
    if record.retracted:
        return 0, "the cited paper was retracted"
    if record.verdict == "contradicted":
        return 1, "the cited paper seems to say the opposite"
    if record.verdict == "could not verify":
        if record.unverified_reason == "rate_limited" and record.matched_paper is not None:
            return 2, MODEL_BUSY_REASON
        return 2, UNVERIFIED_REASONS.get(record.unverified_reason, UNVERIFIED_REASONS[""])
    if record.status == "error":
        if record.unverified_reason == "rate_limited":
            return 3, ("no data source could be reached (busy or offline), so this citation "
                       "could not be looked up")
        return 3, "something went wrong while processing this citation (see the technical details)"
    if record.confidence == "low":
        return 4, "our model was not sure, or its answer has no verified quote"
    if record.verdict == "cannot tell":
        return 5, "our model could not confirm this sentence from the text we could get"
    if record.skip_reason == "earlier":
        # Part D: skipped on purpose; shown last, after everything this run checked.
        return 7, f"skipped: {record.not_checkable_reason}"
    if record.skip_reason == "budget":
        return 5, BUDGET_SKIPPED   # fix batch 1: not "not a checkable claim"
    if record.skip_reason == "cap":
        # D9: over the per-run limit is not "not a checkable claim".
        return 5, f"not checked: {record.not_checkable_reason}"
    if record.unverified_reason == "book":
        return 5, BOOK_REASON   # C6: not "not a checkable claim", not "no matching paper"
    if record.verdict == NOT_CHECKED:
        return 5, f"not a checkable claim: {record.not_checkable_reason}"
    return 6, ""


def stopped_by_limits(record: CitationRecord) -> bool:
    """Did a rate limit or a used-up budget stop a step of this record's check?
    Only notes that say a step was NOT RUN or GAVE UP count; a plain
    "not found" is a normal result, not a stop."""
    text = " ".join(record.notes).lower()
    return "not run" in text or "gave up" in text


# F2 point 3: which data source was rate limited, stopped or not asked. The notes
# come from the Matcher, Retriever, Retraction Checker and Judge; three forms:
#   "<source> rate limit, gave up" / "matcher: <source>: rate limit, gave up"
#   "<source> was stopped after repeated rate limits"   (so it was not asked)
#   "the <groq|external> budget of N requests is used up"  (so it was not asked)
SOURCE_NAMES = {"openalex": "OpenAlex", "crossref": "Crossref", "semanticscholar": "Semantic Scholar",
                "arxiv": "arXiv", "groq": "The model (Groq)", "pdf": "The full-text download",
                "external": "The external data sources"}
RATE_LIMITED = re.compile(r"(?:matcher: (\w+): rate limit|(\w+) rate limit), gave up", re.IGNORECASE)
STOPPED = re.compile(r"(\w+) was stopped after repeated rate limits")
BUDGET_USED_UP = re.compile(r"the (groq|external) budget of \d+ requests is used up")
PLURAL_SOURCES = {"external"}
PROBLEM_WORDS = {"rate limited": "was rate limited",
                 "stopped": "was not asked (stopped after earlier rate limits)",
                 "budget": "was not asked (the request budget was used up)"}


def source_problems(records: list[CitationRecord]) -> list[str]:
    """Plain sentences such as "Semantic Scholar was not asked (stopped after
    earlier rate limits) for 2 citations." Each source counts once per citation."""
    found = {}   # (source, problem) -> number of citations
    for record in records:
        pairs = set()
        for note in record.notes:
            for match in RATE_LIMITED.finditer(note):
                pairs.add(((match.group(1) or match.group(2)).lower(), "rate limited"))
            for match in STOPPED.finditer(note):
                pairs.add((match.group(1).lower(), "stopped"))
            for match in BUDGET_USED_UP.finditer(note):
                pairs.add((match.group(1).lower(), "budget"))
        for pair in pairs:
            found[pair] = found.get(pair, 0) + 1
    lines = []
    for (source, problem), count in sorted(found.items()):
        name = SOURCE_NAMES.get(source, source)
        words = PROBLEM_WORDS[problem]
        if source in PLURAL_SOURCES:      # "The external data sources were ..."
            words = words.replace("was ", "were ", 1)
        lines.append(f"{name} {words} for {count} "
                     f"citation{'' if count == 1 else 's'}.")
    return lines


def links(paper) -> dict:
    """Web links for the matched paper (only the ones that exist)."""
    found = {}
    if paper.doi:
        found["doi"] = f"https://doi.org/{paper.doi}"
    if paper.openalex_id:
        found["openalex"] = paper.openalex_id
    if paper.arxiv_id:
        found["arxiv"] = f"https://arxiv.org/abs/{paper.arxiv_id}"
    return found


def retraction_notice(record: CitationRecord) -> str:
    """The DOI of the retraction notice, read from the Retraction Checker's note."""
    for note in record.notes:
        match = re.match(r"RETRACTED: retraction notice (\S+?)[ ,(]", note)
        if match:
            return match.group(1)
    return ""


def item(index: int, record: CitationRecord) -> dict:
    order, reason = review_reason(record)
    paper = record.matched_paper
    return {
        "number": index + 1,
        "review_order": order,
        "review_reason": reason,
        "sentence": record.sentence,
        "reference_text": record.reference_text,
        "matched_paper": None if paper is None else {
            "title": paper.title, "authors": paper.authors, "year": paper.year,
            "doi": paper.doi, "source": paper.source,
            "link": f"https://doi.org/{paper.doi}" if paper.doi else None,
            "links": links(paper)},
        "match_score": record.match_score,
        "verdict": record.verdict,
        "not_checkable_reason": record.not_checkable_reason,
        "skip_reason": record.skip_reason,      # Part B: "cap", "budget" or ""
        "unverified_reason": record.unverified_reason,   # C7: why it could not be verified
        "confidence": record.confidence,
        "evidence_quote": record.evidence_quote,
        "passages": record.passages,
        # Added for the card's "why" text (old saved reports do not have these):
        "reason": record.reason,                    # the model's short reason, "" if none
        "ai_label": record.ai_label,                # the model's own label, before our rules
        "judge_passages": record.judge_passages,    # what the Judge saw for the final answer
        "retracted": record.retracted,
        "retraction_notice": retraction_notice(record),
        "status": record.status,
        "rounds": record.rounds,
        "notes": record.notes,
    }


# F2 point 4: each citation is counted ONCE, in the most important category.
# The order is the team's: Retracted > Contradicted > Could not verify > Needs a look
# > Supported > Skipped. "error" (not in that list) is put after "could not verify",
# because an error also needs a human.
CATEGORY_ORDER = ["retracted", "contradicted", "could not verify", "error", "cannot tell",
                  "supported", NOT_CHECKED]
ATTENTION = {"retracted", "contradicted", "could not verify", "error", "cannot tell"}


def category(record: CitationRecord) -> str:
    """The one category a citation is counted in (see CATEGORY_ORDER)."""
    if record.retracted is True:
        return "retracted"            # a retracted paper is never also "supported"
    if record.verdict in ("contradicted", "could not verify"):
        return record.verdict
    if record.status == "error":
        return "error"
    if record.verdict == "supported" and record.confidence == "low":
        # Counted as "Needs a look" in the summary only; the verdict and confidence in
        # the data, the card (SUPPORTED (LOW CONFIDENCE)) and the filter do not change.
        return "cannot tell"
    if record.verdict in ("supported", NOT_CHECKED):
        return record.verdict
    return "cannot tell"              # "cannot tell", or not judged at all


def summary_counts(records: list[CitationRecord]) -> dict:
    """Counts with every citation once, plus "need attention" / "look fine" / "skipped"."""
    counts = {name: 0 for name in CATEGORY_ORDER}
    for record in records:
        counts[category(record)] += 1
    counts["need_attention"] = sum(counts[name] for name in ATTENTION)
    counts["look_fine"] = counts["supported"]
    counts["skipped"] = counts[NOT_CHECKED]
    # Part D: how many of the skipped ones were skipped on purpose (earlier run).
    counts["skipped_earlier"] = sum(record.skip_reason == "earlier" for record in records)
    return counts


def limit_message(records: list[CitationRecord]) -> str:
    """F2 point 8: the message when citations were over the per-run limit ("" if none)."""
    over = sum(record.over_limit for record in records)
    # Part B: citations skipped because the request budget was used up first.
    budget_skipped = sum(record.skip_reason == "budget" for record in records)
    earlier = sum(record.skip_reason == "earlier" for record in records)   # Part D
    parts = []
    if over:
        checked = len(records) - over - earlier
        first = earlier + 1
        where = (f"the first {checked}" if earlier == 0
                 else f"citations {first} to {first + checked - 1}")
        parts.append(f"Only {where} of {len(records)} citations were checked: the "
                     f"limit is {checked} per run (setting CITECHECK_MAX_CITATIONS). The other "
                     f"{over} are marked SKIPPED.")
    if budget_skipped:
        parts.append(f"{budget_skipped} citation{'' if budget_skipped == 1 else 's'} "
                     "not checked: request budget reached. They are marked SKIPPED.")
    return " ".join(parts)


START_WORDS = 8   # Part C: how many words of the last checked sentence are shown


def first_words(text: str, count: int = START_WORDS) -> str:
    """The first words of a sentence, with "…" if it was cut."""
    words = text.split()
    return " ".join(words[:count]) + ("…" if len(words) > count else "")


def stop_summary(records: list[CitationRecord]) -> dict | None:
    """Part C: where the run stopped, for the block at the top of the results.
    None when nothing was skipped. Numbers are citation numbers (1 = first in the
    draft), never page numbers.
    Part D: citations skipped on purpose before the start ("earlier") are told
    apart: "started_at" is the first citation this run checked, and only the
    "cap" and "budget" skips count as "not checked" at the end."""
    earlier = sum(record.skip_reason == "earlier" for record in records)
    skipped = [n for n, record in enumerate(records, start=1)
               if record.skip_reason in ("cap", "budget")]
    if not skipped and not earlier:
        return None
    started_at = earlier + 1                      # the earlier ones are always 1..earlier
    first = skipped[0] if skipped else None
    last_checked = first - 1 if skipped else len(records)
    if last_checked < started_at:
        last_checked = 0                          # 0 = this run checked no citation
    return {
        "started_at": started_at,                 # Part D: 1 when start_from was not used
        "earlier_count": earlier,                 # Part D: skipped on purpose
        "checked_to": last_checked,
        "skipped_from": first,                    # None when nothing was cut at the end
        "total": len(records),
        "skipped_count": len(skipped),
        "skipped_numbers": skipped,
        # True when the skipped ones are exactly first..total (the usual case).
        # With parallel branches a budget stop can leave a gap: then the page
        # lists the numbers instead of a range.
        "one_block": bool(skipped) and skipped == list(range(first, len(records) + 1)),
        "reasons": sorted({records[n - 1].skip_reason for n in skipped}),
        "last_checked": None if last_checked == 0 else {
            "number": last_checked,
            "start": first_words(records[last_checked - 1].sentence)},
    }


def make_report(records: list[CitationRecord], requests_used: dict | None = None) -> dict:
    counts = {verdict: sum(r.verdict == verdict for r in records) for verdict in VERDICTS}
    counts["retracted"] = sum(r.retracted is True for r in records)
    counts["retraction not checked"] = sum(r.matched_paper is not None and r.retracted is None
                                           for r in records)
    counts["error"] = sum(r.status == "error" for r in records)
    judged = counts["supported"] + counts["contradicted"] + counts["cannot tell"]
    limited = sum(stopped_by_limits(r) for r in records)
    problems = source_problems(records)
    if problems:   # F2 point 3: name the sources instead of the general warning
        warning = "Not every data source answered: " + " ".join(problems)
    elif limited:
        warning = (f"{limited} citation(s) were not fully checked because a rate limit or "
                   "the request budget stopped a step.")
    else:
        warning = ""
    items = sorted((item(i, r) for i, r in enumerate(records)),
                   key=lambda entry: (entry["review_order"], entry["number"]))
    return {
        "notice": NOTICE,
        "citations": len(records),
        "counts": counts,                                  # older counts, kept for the checks
        "summary_counts": summary_counts(records),         # F2: each citation once
        "category_order": CATEGORY_ORDER,
        "cannot_tell_rate": round(counts["cannot tell"] / judged, 3) if judged else None,
        "stopped_by_rate_limit_or_budget": limited,
        "warning": warning,
        "source_problems": problems,
        "requests_used": requests_used or {},
        "message": "" if records else ZERO_CITATIONS,   # F2: why there is nothing to show
        "limit_message": limit_message(records),         # F2: over the per-run limit
        "stop_summary": stop_summary(records),           # Part C: where the run stopped
        "items": items,
    }
