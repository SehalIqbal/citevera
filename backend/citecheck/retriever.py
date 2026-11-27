"""
Retriever (build step 6): get the abstract of the matched paper and cut it
into short passages for the Judge.

- The abstract comes from OpenAlex (usually already in the cache, because the
  Matcher saved the work it found). Open full text is NOT fetched (see DECISIONS.md).
- The abstract is cut into passages of at most MAX_WORDS words (whole sentences).
- If there are more than MAX_PASSAGES passages, the ones that share the most
  words with the citing sentence are kept, in their original order.
- No abstract = a note; the Judge must then answer "cannot tell".
"""
import re

import requests

from citecheck import budget, openalex
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp
from citecheck.record import CitationRecord

logger = get_logger("retriever")

MAX_WORDS = 60       # per passage; keeps the Judge prompt small (Groq tokens per minute)
MAX_PASSAGES = 4     # at most about 240 words of evidence per citation
NO_ABSTRACT_NOTE = "no abstract available: the Judge must answer cannot tell"

# Common words that say nothing about the topic.
STOPWORDS = set("""a an the and or of in on for to with by from as at is are was were be
been this that these those it its we our their they which who using use used based via
into than then also can may such not no more most other both each between over under""".split())


def sentences_of(text: str) -> list[str]:
    """Split text after . ! ? when a capital letter or digit follows."""
    pieces = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text.strip())
    return [piece.strip() for piece in pieces if piece.strip()]


def cut_passages(abstract: str, max_words: int = MAX_WORDS) -> list[str]:
    """Group whole sentences into passages of at most max_words words.
    A single sentence longer than that becomes its own passage, cut at max_words."""
    passages, current = [], []
    for sentence in sentences_of(abstract):
        words = sentence.split()
        if len(words) > max_words:
            if current:
                passages.append(" ".join(current))
                current = []
            passages.append(" ".join(words[:max_words]))
            continue
        if len(current) + len(words) > max_words and current:
            passages.append(" ".join(current))
            current = []
        current.extend(words)
    if current:
        passages.append(" ".join(current))
    return passages


def topic_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS and len(w) > 2}


def pick_passages(passages: list[str], sentence: str, limit: int = MAX_PASSAGES) -> list[str]:
    """Keep the passages that share the most topic words with the sentence,
    in their original order. All of them if there are not more than "limit"."""
    if len(passages) <= limit:
        return passages
    wanted = topic_words(sentence)
    ranked = sorted(range(len(passages)),
                    key=lambda i: (len(wanted & topic_words(passages[i])), -i), reverse=True)
    keep = sorted(ranked[:limit])
    return [passages[i] for i in keep]


def retrieve(record: CitationRecord, get_work=None) -> CitationRecord:
    """Fill record.passages from the matched paper's abstract.
    "get_work" can be replaced by a fake function in tests (no network)."""
    get_work = get_work or openalex.work_by_id
    paper = record.matched_paper
    if paper is None or not paper.openalex_id:
        record.notes.append("retriever skipped: no matched paper")
        return record
    try:
        work = get_work(paper.openalex_id)
    except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
        record.status = "error"
        record.notes.append(f"retriever NOT RUN: {error}")
        return record
    except RateLimitGiveUp:
        record.status = "error"
        record.notes.append("retriever failed: OpenAlex rate limit, gave up after retries")
        return record
    except (requests.RequestException, openalex.HttpStatusError, ValueError) as error:
        record.status = "error"
        record.notes.append(f"retriever failed: network or server error ({type(error).__name__})")
        return record

    abstract = openalex.abstract_text(work or {})
    if not abstract:
        record.notes.append(NO_ABSTRACT_NOTE)
        return record
    passages = cut_passages(abstract)
    record.passages = pick_passages(passages, record.sentence)
    if len(record.passages) < len(passages):
        record.notes.append(f"kept {len(record.passages)} of {len(passages)} abstract passages "
                            "(the ones closest to the sentence)")
    logger.debug("%d passages for %s", len(record.passages), paper.title[:60])
    return record
