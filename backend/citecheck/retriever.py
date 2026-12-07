"""
Retriever (build step 6, upgraded): find the parts of the cited paper that are
closest to the citing sentence (or the clause around this citation).

Evidence:
- the abstract given by the index that matched the paper (OpenAlex, Crossref,
  Semantic Scholar or arXiv);
- the open full text, when an arXiv PDF or an open-access PDF link is known.
  It is downloaded once, cached, read with pypdf and cut before its reference
  list. If that fails, the abstract is used alone, with a note.
Ranking ("hybrid"): keyword score (BM25) AND meaning score (a local embedding
model), joined by reciprocal rank fusion. The best 5 passages (at most 70
words each) go to the Judge; the best abstract passage is always among them.
The next ones are kept for a second round (Critic).
No abstract and no full text = a note; the Judge must then say "cannot tell".
R1: a paper matched by an index that gives no text (for example Crossref: no
abstract, no OpenAlex ID) but that has a DOI is looked up ONCE in OpenAlex by
that DOI, to find its abstract and open PDF link.
"""
import json
import os
import re
import threading
import time

import requests
from pypdf import PdfReader
from rank_bm25 import BM25Okapi

from citecheck import budget, finder, judge, openalex, sources, webcache
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp
from citecheck.record import CitationRecord

logger = get_logger("retriever")

MAX_WORDS = 60       # per passage; keeps the Judge prompt small (Groq tokens per minute)
MAX_PASSAGES = 4     # used by pick_passages, the old keyword-only choice
NO_ABSTRACT_NOTE = "no evidence text available: the Judge must say cannot tell"
# R1: the notes of the OpenAlex lookup by DOI.
DOI_TEXT_NOTE = "text found through OpenAlex by DOI"
NO_TEXT_FETCHED_NOTE = ("the paper was found, but its text could not be fetched "
                        "(a source may be rate limited)")

# Common words that say nothing about the topic.
STOPWORDS = set("""a an the and or of in on for to with by from as at is are was were be
been this that these those it its we our their they which who using use used based via
into than then also can may such not no more most other both each between over under""".split())


# ---------------------------------------------------------------------------
# Timing log only: nothing here changes which passages are chosen.
# Each citation runs in its own thread, so each thread keeps its own numbers.
# ---------------------------------------------------------------------------

_timing = threading.local()


def add_time(name: str, value) -> None:
    """Add seconds (or a count) to this thread's timing numbers."""
    parts = getattr(_timing, "parts", None)
    if parts is not None:
        parts[name] = parts.get(name, 0) + value


def note_full_text(source: str) -> None:
    """Say where the full text came from, e.g. "from cache" or "downloaded"."""
    parts = getattr(_timing, "parts", None)
    if parts is not None:
        parts["full_source"] = source


def timing_text(parts: dict) -> str:
    """One short text from the timing numbers, e.g.
    "abstract 0.0 s; full text from cache 0.4 s; 300 passages (cut 0.1 s); ...".
    The embeddings time includes the model load, so the load is taken off;
    the ranking time is the whole choice minus the embeddings."""
    pieces = []
    if "abstract" in parts:
        pieces.append(f"abstract {parts['abstract']:.1f} s")
    if "full_text" in parts:
        source = parts.get("full_source", "")
        pieces.append(f"full text {source + ' ' if source else ''}{parts['full_text']:.1f} s")
    if "passages" in parts:
        pieces.append(f"{parts['passages']} passages (cut {parts.get('cut', 0):.1f} s)")
    load = parts.get("model_load", 0)
    if "model_load" in parts:
        pieces.append(f"model loaded {load:.1f} s (first use)")
    embedding = parts.get("embeddings", 0)
    if "embedded" in parts:
        pieces.append(f"embeddings for {parts['embedded']} passages {embedding - load:.1f} s "
                      f"(no saved copy: computed now)")
    elif "ranking" in parts:
        pieces.append("embeddings not used")
    if "ranking" in parts:
        pieces.append(f"ranking {parts['ranking'] - embedding:.1f} s")
    return "; ".join(pieces)


def timing_line() -> str:
    """The timing text of the last retrieve() in this thread ("" if none),
    then forgotten. graph.py logs it as "citation N: retriever: ..."."""
    text = getattr(_timing, "line", "")
    _timing.line = ""
    return text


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
    """The OLD keyword-only choice (kept for comparison; the pipeline uses
    choose_passages). The passages sharing most topic words, in original order."""
    if len(passages) <= limit:
        return passages
    wanted = topic_words(sentence)
    ranked = sorted(range(len(passages)),
                    key=lambda i: (len(wanted & topic_words(passages[i])), -i), reverse=True)
    keep = sorted(ranked[:limit])
    return [passages[i] for i in keep]


# ---------------------------------------------------------------------------
# Open full text (an arXiv PDF, or an open-access PDF link from the index)
# ---------------------------------------------------------------------------

MIN_TEXT_CHARS = 1500      # less text than this = the PDF could not be read
MAX_FULLTEXT_PASSAGES = 300


def pdf_source(paper) -> tuple[str, str]:
    """(service, URL) of an open PDF for the paper, or ("", "") if none is known."""
    arxiv_id = paper.arxiv_id or sources.find_arxiv_id(paper.doi or "")
    if arxiv_id:
        return "arxiv", f"https://arxiv.org/pdf/{arxiv_id}"
    if paper.pdf_url:
        return "pdf", paper.pdf_url
    return "", ""


def readable(text: str) -> bool:
    """Enough text, and mostly letters (a scanned or broken PDF gives little)."""
    letters = sum(ch.isalpha() for ch in text)
    return len(text) >= MIN_TEXT_CHARS and letters / max(1, len(text)) > 0.6


def pdf_text(path) -> str:
    """The body text of a PDF (before its reference list), cleaned like the Finder does."""
    reader = PdfReader(path)
    raw = "\n".join(page.extract_text() or "" for page in reader.pages)
    for single, letters in {"ﬁ": "fi", "ﬂ": "fl", "ﬀ": "ff", "ﬃ": "ffi", "ﬄ": "ffl"}.items():
        raw = raw.replace(single, letters)
    body, _ = finder.split_draft(raw)
    return re.sub(r"\s+", " ", finder.clean_lines(body)).strip()


# C4: why a paper got NO full-text passages. Every such path gives one of these
# codes in its note ("... (reason code: too_large)"), shown under Technical details.
FULL_TEXT_CODES = {"no_pdf_link", "too_large", "not_run", "download_failed", "not_a_pdf",
                   "parse_failed", "too_little_text"}


def no_full_text(code: str, text: str) -> tuple[list[str], str]:
    """C4: no full-text passages, with a note that says why and its reason code."""
    assert code in FULL_TEXT_CODES, code
    return [], f"{text} (reason code: {code})"


def full_text_passages(paper) -> tuple[list[str], str]:
    """Passages of the paper's open full text. Returns (passages, note); with no
    passages, the note always says why, with a reason code (C4).
    Never raises: full text is a bonus, the abstract is enough."""
    service, url = pdf_source(paper)
    if not url:
        note_full_text("none (no open PDF known)")   # timing log only
        return no_full_text("no_pdf_link", "full text not used: no open PDF link is known for "
                                           "this paper")
    saved = webcache.cache_file("fulltext", url)
    if saved.exists():
        note_full_text("from cache")   # timing log only
        text = json.loads(saved.read_text(encoding="utf-8"))["text"]
    else:
        # Timing log only: was the PDF file already saved, or downloaded now?
        pdf_saved = webcache.cache_file(service, url, ".pdf").exists()
        started = time.monotonic()
        note_full_text("PDF file from cache" if pdf_saved else "downloaded (failed)")
        try:
            path = webcache.get_pdf(service, url)
        except webcache.TooLarge:
            return no_full_text("too_large", f"full text skipped: the PDF is larger than "
                                             f"{webcache.MAX_PDF_BYTES // 2**20} MB")
        except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
            return no_full_text("not_run", f"full text NOT RUN: {error}")
        except Exception as error:   # network, rate limit: use the abstract only
            return no_full_text("download_failed", f"full text could not be downloaded "
                                                   f"({webcache.short_error(error)})")
        if path is None:
            return no_full_text("not_a_pdf", "full text not available (the link gave no PDF)")
        fetched = time.monotonic()
        try:
            text = pdf_text(path)
        except Exception as error:
            return no_full_text("parse_failed", f"full text could not be read "
                                                f"({type(error).__name__})")
        # Timing log only: the download (or saved file) time and the PDF read time.
        note_full_text(f"{'PDF file from cache' if pdf_saved else 'downloaded'} "
                       f"(download {fetched - started:.1f} s, PDF read "
                       f"{time.monotonic() - fetched:.1f} s)")
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps({"url": url, "text": text}), encoding="utf-8")
    if not readable(text):
        return no_full_text("too_little_text", "full text could not be read (too little text "
                                               "in the PDF)")
    started = time.monotonic()
    passages = cut_passages(text)[:MAX_FULLTEXT_PASSAGES]
    add_time("cut", time.monotonic() - started)   # timing log only
    return passages, ""


# ---------------------------------------------------------------------------
# Hybrid ranking: keyword (BM25) + meaning (local embeddings), fused by RRF
# ---------------------------------------------------------------------------

EMBED_MODEL = "all-mpnet-base-v2"   # local model named in PROJECT_CONTEXT.md
RRF_K = 60                          # the usual constant of reciprocal rank fusion
TOP_PASSAGES = 5
MAX_PASSAGE_WORDS = 70
MAX_PROMPT_TOKENS = 1200
PROMPT_TOKENS = 330                 # the Judge's fixed instructions, roughly
_model = []
_model_lock = threading.Lock()


def embed(texts: list[str]):
    """Meaning vectors from the local model (loaded once, files on disk only)."""
    with _model_lock:
        if not _model:
            started = time.monotonic()
            os.environ.setdefault("HF_HUB_OFFLINE", "1")   # never download in a run
            from sentence_transformers import SentenceTransformer
            _model.append(SentenceTransformer(EMBED_MODEL))
            add_time("model_load", time.monotonic() - started)   # timing log only
    return _model[0].encode(texts, normalize_embeddings=True)


def keyword_scores(query: str, passages: list[str]) -> list[float]:
    """BM25: shared rare words count more than shared common words."""
    corpus = [sorted(topic_words(p)) or ["_"] for p in passages]
    return [float(s) for s in BM25Okapi(corpus).get_scores(sorted(topic_words(query)))]


def meaning_scores(query: str, passages: list[str], embedder=None) -> list[float]:
    """Cosine similarity between the query and each passage (vectors are normalised)."""
    started = time.monotonic()
    vectors = (embedder or embed)([query] + passages)
    add_time("embeddings", time.monotonic() - started)   # timing log only
    add_time("embedded", len(passages))
    return [float(sum(a * b for a, b in zip(vectors[0], v))) for v in vectors[1:]]


def ranks(scores: list[float]) -> list[int]:
    """The place of each item in a ranking (0 = best). Equal scores share the
    same place, so a ranking that sees no difference does not change the order."""
    return [sum(1 for other in scores if other > score) for score in scores]


def fuse(*score_lists: list[float]) -> list[int]:
    """Reciprocal rank fusion: each ranking gives 1 / (60 + place + 1).
    Returns the passage numbers, best first."""
    total = [0.0] * len(score_lists[0])
    for scores in score_lists:
        for index, place in enumerate(ranks(scores)):
            total[index] += 1 / (RRF_K + place + 1)
    return sorted(range(len(total)), key=lambda i: (-total[i], i))


MODES = ("hybrid", "keyword", "meaning")   # switches for the evaluation (step 14)


def rank_passages(query: str, passages: list[str], embedder=None,
                  mode: str = "hybrid") -> tuple[list[int], str]:
    """Order of the passages, best first. "hybrid" (normal) fuses keyword and
    meaning; "keyword" or "meaning" uses only one of them (for the evaluation).
    If the meaning model cannot be used, keyword order only, with a note."""
    if mode not in MODES:
        raise ValueError(f"unknown ranking mode {mode!r}")
    if len(passages) <= 1:
        return list(range(len(passages))), ""
    if mode == "keyword":
        return fuse(keyword_scores(query, passages)), ""
    try:
        meaning = meaning_scores(query, passages, embedder)
    except Exception as error:
        return (fuse(keyword_scores(query, passages)),
                f"meaning search not available ({type(error).__name__}): keyword only")
    if mode == "meaning":
        return fuse(meaning), ""
    return fuse(keyword_scores(query, passages), meaning), ""


def estimated_tokens(claim: str, passages: list[str]) -> int:
    """A rough count: about 1.35 tokens per English word, plus the instructions."""
    words = len(claim.split()) + sum(len(p.split()) for p in passages)
    return PROMPT_TOKENS + int(words * 1.35)


def same_words(a: str, b: str) -> float:
    """Share of words two passages have in common (0 to 1, Jaccard)."""
    left, right = set(a.lower().split()), set(b.lower().split())
    return len(left & right) / max(1, len(left | right))


def drop_repeats(abstract_parts: list[str], full_parts: list[str]) -> list[str]:
    """The full text usually repeats the abstract: drop those copies."""
    return [p for p in full_parts if all(same_words(p, a) < 0.8 for a in abstract_parts)]


def choose_passages(query: str, abstract_parts: list[str], full_parts: list[str],
                    embedder=None, mode: str = "hybrid") -> tuple[list[str], list[str], str]:
    """The best TOP_PASSAGES passages (always with the best abstract passage),
    the next ones for a second round, and a note."""
    pool = abstract_parts + drop_repeats(abstract_parts, full_parts)
    order, note = rank_passages(query, pool, embedder, mode)
    top = order[:TOP_PASSAGES]
    if abstract_parts and not any(i < len(abstract_parts) for i in top):
        best_abstract = next(i for i in order if i < len(abstract_parts))
        top = top[:-1] + [best_abstract]
    chosen = [" ".join(pool[i].split()[:MAX_PASSAGE_WORDS]) for i in top]
    while len(chosen) > 1 and estimated_tokens(query, chosen) > MAX_PROMPT_TOKENS:
        chosen.pop()   # the weakest passage goes first
    rest = [pool[i] for i in order if i not in top][:TOP_PASSAGES * 2]
    return chosen, rest, note


# ---------------------------------------------------------------------------
# Filling the record
# ---------------------------------------------------------------------------

def get_abstract(paper, get_work) -> str:
    """The abstract the index gave; for older records, ask OpenAlex by ID."""
    if paper.abstract:
        return paper.abstract
    if paper.openalex_id:
        return openalex.abstract_text(get_work(paper.openalex_id) or {})
    return ""


def needs_doi_lookup(paper) -> bool:
    """R1: the ONLY case for the OpenAlex lookup by DOI: no abstract, no
    OpenAlex ID, and a DOI."""
    return not paper.abstract and not paper.openalex_id and bool(paper.doi)


def fill_from_doi(paper, get_by_doi) -> bool:
    """Ask OpenAlex for the paper by its DOI (one request, cached and counted in
    the budget, the same function the Matcher uses) and fill only the fields
    that are missing: abstract, openalex_id, arxiv_id, pdf_url.
    Returns True if it found text to read (an abstract or an open PDF link).
    Never raises: a failed lookup only means no text."""
    try:
        work = get_by_doi(paper.doi)
    except (budget.BudgetUsedUp, budget.ServiceStopped, RateLimitGiveUp,
            requests.RequestException, openalex.HttpStatusError, ValueError, KeyError) as error:
        logger.info("OpenAlex lookup by DOI failed for %s (%s)", paper.doi, type(error).__name__)
        return False
    if not work:
        return False
    if not paper.abstract and work.get("abstract"):
        paper.abstract = work["abstract"]
    if not paper.openalex_id and str(work.get("id") or "").startswith("https://openalex.org/"):
        paper.openalex_id = work["id"]
    if not paper.arxiv_id and work.get("arxiv_id"):
        paper.arxiv_id = work["arxiv_id"]
    if not paper.pdf_url and work.get("pdf_url"):
        paper.pdf_url = work["pdf_url"]
    return bool(paper.abstract or paper.arxiv_id or paper.pdf_url)


# The notes of the last-resort lookup. The card reads them (plainNotes.js).
BACKUP_NOTE = "abstract from Europe PMC (no abstract or full text from the other sources)"
BACKUP_FAILED_NOTE = "backup abstract not fetched from Europe PMC"


def backup_abstract(record: CitationRecord, get_backup) -> str:
    """Last resort: ask Europe PMC for the abstract of a paper that has a DOI and
    no text at all. Never raises: a failed lookup only means no text."""
    try:
        return get_backup(record.matched_paper.doi) or ""
    except (budget.BudgetUsedUp, budget.ServiceStopped, RateLimitGiveUp,
            requests.RequestException, webcache.HttpStatusError, ValueError, KeyError) as error:
        record.notes.append(f"{BACKUP_FAILED_NOTE} ({webcache.short_error(error)})")
        return ""


def retrieve(record: CitationRecord, get_work=None, get_full_text=None,
             embedder=None, mode: str = "hybrid", get_by_doi=None,
             get_backup=None) -> CitationRecord:
    """Fill record.passages (and extra_passages) from the abstract and the open
    full text. The five functions can be fakes in tests (no network).
    Timing log only: the seconds of each sub-step are kept for timing_line()."""
    _timing.parts = {}
    try:
        return fill_passages(record, get_work, get_full_text, embedder, mode, get_by_doi,
                             get_backup)
    finally:
        _timing.line = timing_text(_timing.parts)
        _timing.parts = None


def fill_passages(record: CitationRecord, get_work, get_full_text, embedder,
                  mode: str, get_by_doi, get_backup) -> CitationRecord:
    """The work of retrieve() (see there)."""
    get_work = get_work or openalex.work_by_id
    get_full_text = get_full_text or full_text_passages
    get_by_doi = get_by_doi or sources.openalex_doi
    get_backup = get_backup or sources.europepmc_abstract
    paper = record.matched_paper
    if paper is None:
        record.notes.append("retriever skipped: no matched paper")
        return record
    # R1: decided BEFORE anything is filled; every other paper takes the old path.
    doi_lookup = needs_doi_lookup(paper)
    started = time.monotonic()   # timing log only: the abstract (with a DOI lookup)
    text_found = False
    if doi_lookup:
        text_found = fill_from_doi(paper, get_by_doi)
        if text_found:
            record.notes.append(DOI_TEXT_NOTE)
    try:
        # After the lookup by DOI we already have OpenAlex's answer for this
        # paper, so we do not ask again by its ID (at most one request).
        abstract = paper.abstract if doi_lookup else get_abstract(paper, get_work)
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
        record.notes.append(f"retriever failed: network or server error ({webcache.short_error(error)})")
        return record
    add_time("abstract", time.monotonic() - started)   # timing log only

    started = time.monotonic()
    full_parts, full_note = get_full_text(paper)
    add_time("full_text", time.monotonic() - started)   # timing log only
    if full_note:
        record.notes.append(full_note)
    started = time.monotonic()
    abstract_parts = cut_passages(abstract) if abstract else []
    add_time("cut", time.monotonic() - started)   # timing log only
    # Last resort, ONLY when there is nothing at all to read: a paper with any
    # abstract or full-text passage never gets here.
    if not abstract_parts and not full_parts and paper.doi:
        abstract = backup_abstract(record, get_backup)
        if abstract:
            abstract_parts = cut_passages(abstract)
            record.notes.append(BACKUP_NOTE)
    add_time("passages", len(abstract_parts) + len(full_parts))
    if not abstract_parts and not full_parts:
        if doi_lookup and not text_found:
            record.notes.append(NO_TEXT_FETCHED_NOTE)   # R1: say why, not only "cannot tell"
        record.notes.append(NO_ABSTRACT_NOTE)
        return record
    if not abstract_parts:
        record.notes.append("no abstract: evidence from the full text only")

    query = judge.claim_for(record)
    started = time.monotonic()
    chosen, rest, note = choose_passages(query, abstract_parts, full_parts, embedder, mode)
    add_time("ranking", time.monotonic() - started)   # timing log only (embeddings are taken off)
    record.passages = chosen
    record.extra_passages = rest
    if note:
        record.notes.append(note)
    if full_parts or len(abstract_parts) > len(chosen):
        record.notes.append(f"kept the {len(chosen)} best of {len(abstract_parts)} abstract "
                            f"and {len(full_parts)} full-text passages")
    logger.debug("%d passages for %s", len(record.passages), paper.title[:60])
    return record
