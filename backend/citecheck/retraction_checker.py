"""
Retraction Checker (build step 9): has the matched paper been retracted?

Uses Crossref's free REST API, which includes the Retraction Watch data
(docs: crossref.org/documentation/retrieve-metadata/retraction-watch/):
  1. GET /works/{doi}                 is the DOI known to Crossref at all?
  2. GET /works?filter=updates:{doi}  the notices that update this DOI
     (retraction, correction, expression of concern ...), each with an
     "update-to" list giving the updated DOI, the "type" and the "source"
     ("publisher" or "retraction-watch").
Result in record.retracted: True / False / None.
None = not checked (no DOI, DOI not in Crossref, or the lookup failed), with a
note. False is ONLY set when Crossref knows the DOI and lists no retraction.
A retracted paper keeps its verdict; the flag is added next to it.
"""
from urllib.parse import quote

import requests

from citecheck import budget, sources, webcache
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp
from citecheck.record import CitationRecord

logger = get_logger("retraction")
WORKS = "https://api.crossref.org/works"


def crossref_work(doi: str):
    return webcache.get_json("crossref", f"{WORKS}/{quote(doi, safe='/')}",
                             extra=sources.crossref_extra())


def crossref_updates(doi: str):
    return webcache.get_json("crossref", WORKS, {"filter": f"updates:{doi}", "rows": 20},
                             extra=sources.crossref_extra())


DEFAULT_LOOKUP = {"work": crossref_work, "updates": crossref_updates,
                  "title": sources.crossref_title}


def is_arxiv_doi(doi: str | None) -> bool:
    return (doi or "").lower().startswith("10.48550/arxiv.")


def published_version(paper, search_title) -> str:
    """The DOI of the published version of an arXiv paper (or of a paper
    without a DOI): Crossref is searched by title, and the result must pass the
    Matcher's same score rules (title, first author, year). "" if none."""
    from citecheck import matcher
    if not paper.title or not paper.authors:
        return ""
    surname = paper.authors[0].split()[-1]
    year = f" ({paper.year})" if paper.year else ""
    entry = f"{surname}, A.{year}. {paper.title}."   # a reference entry built from the paper
    works = [w for w in search_title(paper.title) or []
             if w.get("doi") and not is_arxiv_doi(w.get("doi"))]
    result = matcher.choose(entry, paper.title, works)
    return result["best"]["work"]["doi"] if result["kind"] == "match" else ""


def updates_for(doi: str, answer: dict) -> list[dict]:
    """The "update-to" entries (from the notices) that point at this DOI."""
    found = []
    for notice in (answer.get("message") or {}).get("items", []):
        for update in notice.get("update-to") or []:
            if (update.get("DOI") or "").lower() == doi.lower():
                found.append({**update, "notice": notice.get("DOI", "")})
    return found


def not_checked(record: CitationRecord, why: str) -> CitationRecord:
    record.retracted = None
    record.notes.append(f"retraction not checked: {why}")
    return record


def check_record(record: CitationRecord, lookup: dict | None = None) -> CitationRecord:
    """Set record.retracted. "lookup" can be fakes in tests (no network)."""
    lookup = lookup or DEFAULT_LOOKUP
    paper = record.matched_paper
    if paper is None:
        return record   # nothing was matched, so there is nothing to check
    doi = (paper.doi or "").lower()
    try:
        # An arXiv DOI (or none): look for the published version first.
        if (not doi or is_arxiv_doi(doi)) and "title" in lookup:
            published = published_version(paper, lookup["title"])
            if published:
                record.notes.append(f"retraction checked with the published version's DOI "
                                    f"{published} (found in Crossref by title and first author)")
                doi = published
        if not doi:
            return not_checked(record, "the matched paper has no DOI")
        work = lookup["work"](doi)
        if work is None:
            return not_checked(record, f"the DOI {doi} is not registered with Crossref "
                                       "(for example an arXiv DOI)")
        updates = updates_for(doi, lookup["updates"](doi) or {})
    except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
        return not_checked(record, f"NOT RUN ({error})")
    except RateLimitGiveUp:
        return not_checked(record, "Crossref rate limit, gave up after retries")
    except (requests.RequestException, webcache.HttpStatusError, ValueError, KeyError) as error:
        return not_checked(record, f"Crossref lookup failed ({type(error).__name__})")

    kinds = {}
    for update in updates:
        kinds.setdefault((update.get("type") or "update").lower(), []).append(update)
    record.retracted = "retraction" in kinds
    for kind, items in sorted(kinds.items()):
        notices = ", ".join(sorted({u["notice"] for u in items if u["notice"]}))
        origin = ", ".join(sorted({u.get("source") or "unknown" for u in items}))
        if kind == "retraction":
            record.notes.append(f"RETRACTED: retraction notice {notices} (source: {origin}). "
                                "Please check the citation by hand.")
        else:
            label = kind.replace("_", " ")
            record.notes.append(f"this paper has a {label} notice: {notices} (source: {origin})")
    return record
