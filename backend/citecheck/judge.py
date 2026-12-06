"""
Judge (build step 7): does the cited paper's text support the citing sentence?

For one record it returns a verdict (supported / contradicted / cannot tell),
a short evidence quote, a confidence (low / medium / high) and the AI's short
reason (shown on the card; it never changes the verdict).

What Gate 2 taught us, and how it is used here:
- Structured output failed on 18 of 31 pilot rows, so a plain-text fallback
  is kept. We ask for Groq's strict JSON-schema mode first (see DECISIONS.md).
- The Groq library's own retries are OFF (max_retries=0); only our rate-limit
  helper retries. Every request is counted in the budget BEFORE it is sent.
- The model name comes from GROQ_MODEL in backend/.env (no default).
Safety rules after the answer:
- The quote must really appear in a passage, or it is dropped and the
  confidence goes down one step.
- "contradicted" without a valid quote becomes "cannot tell".
- No passages = "cannot tell" without asking the model.
"""
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from citecheck import author_year, budget, finder, groq_keys
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp, call_with_retry
from citecheck.record import NOT_CHECKED, CitationRecord

logger = get_logger("judge")

SERVICE = "groq"
PAUSE_SECONDS = 10   # between Groq calls: 8K tokens per minute (Groq docs, not verified for our account)
MIN_CLAUSE_WORDS = 6
LEVELS = ["low", "medium", "high"]

# Replaceable in tests, so that checks do not really wait.
SLEEP = time.sleep

_lock = threading.Lock()
_last_call = [0.0]


# ---------------------------------------------------------------------------
# The clause around this citation
# ---------------------------------------------------------------------------

def split_clauses(sentence: str) -> list[tuple[int, str]]:
    """Cut a sentence at "," and ";" that are NOT inside brackets.
    Returns (start position, clause) pairs."""
    clauses, depth, start = [], 0, 0
    for index, char in enumerate(sentence):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth = max(0, depth - 1)
        elif char in ",;" and depth == 0:
            clauses.append((start, sentence[start:index]))
            start = index + 1
    clauses.append((start, sentence[start:]))
    return [(pos, text) for pos, text in clauses if text.strip()]


def marker_position(sentence: str, reference_text: str) -> int:
    """Where this citation is written in the sentence (-1 if not found).
    Numbered: the bracket that holds the entry's number. Author-year: the
    entry's first-author surname."""
    number = re.match(r"\s*\[(\d+)\]", reference_text)
    if number:
        wanted = int(number.group(1))
        for match in finder.BRACKET.finditer(sentence):
            if wanted in (finder.read_bracket(match.group(1)) or []):
                return match.start()
        return -1
    surname = author_year.entry_surname(reference_text).split()
    if not surname:
        return -1
    found = re.search(r"\b" + re.escape(surname[-1]) + r"\b", sentence)
    return found.start() if found else -1


def cut_clause(sentence: str, position: int) -> str:
    """The clause that holds "position". A very short clause gets the start of
    the sentence in front of it, so it still makes sense."""
    clauses = split_clauses(sentence)
    holding = [text for pos, text in clauses if pos <= position][-1].strip()
    first = clauses[0][1].strip()
    if len(holding.split()) < MIN_CLAUSE_WORDS and holding != first:
        return f"{first} ... {holding}"
    return holding


def claim_for(record: CitationRecord) -> str:
    """What the Judge checks: the whole sentence, or only the clause around
    this citation when the sentence cites several works."""
    if finder.MANY_CITATIONS_NOTE not in record.notes:
        return record.sentence
    position = marker_position(record.sentence, record.reference_text)
    if position < 0:
        return record.sentence
    return cut_clause(record.sentence, position)


# ---------------------------------------------------------------------------
# Asking the model
# ---------------------------------------------------------------------------

PROMPT = """You check one citation in a draft. You get a claim from the draft and
passages from the paper it cites. Decide whether the passages support the claim.

Labels:
- supported: the passages clearly state what the claim says about the cited paper.
- contradicted: the passages clearly state the opposite of the claim.
- cannot tell: the passages do not mention the claim, or are not clear enough.

Rules:
- Use only the passages. Do not use your own knowledge of the paper.
- If the passages do not mention the claim, answer "cannot tell". Missing
  evidence is not a contradiction.
- Answer "contradicted" only if you can quote words that conflict with the claim.
- quote: copy a short piece (at most 30 words) exactly from the passages, or
  write "none".
- confidence: low, medium or high.
- reason: one or two plain sentences for a student reader. Say which part of
  the claim the passages confirm and which part they do not show. If the
  passages do not mention the topic, say so. Do not copy the quote.

Claim from the draft:
{claim}

Passages from the cited paper:
{passages}

Answer as JSON: {{"label": "...", "quote": "...", "confidence": "...", "reason": "..."}}
"""


# U3b: prompt variant J2 ("scope"), chosen as a PROCESS setting (environment
# variable JUDGE_PROMPT=scope, set by evaluate.py --judge-prompt). It is the
# default prompt above plus ONE rule; everything else, and the JSON format, is
# the same. Not set = the default prompt, exactly as in v1.
PROMPT_FLAG = "JUDGE_PROMPT"
SCOPE_RULE = """- Judge only the part of the sentence that the citation is for. If the cited
  paper's passages support that part, answer supported, even if other parts of
  the sentence are the citing paper's own work or are cited elsewhere. Answer
  cannot tell only if the passages do not show the cited part.
"""
PROMPTS = {"": PROMPT,
           "scope": PROMPT.replace("- quote: copy", SCOPE_RULE + "- quote: copy")}


def current_prompt() -> str:
    """The prompt for this process: the default, or a variant named by JUDGE_PROMPT."""
    name = os.environ.get(PROMPT_FLAG, "")
    if name not in PROMPTS:
        raise ValueError(f"{PROMPT_FLAG} must be one of {sorted(PROMPTS)}, not {name!r}")
    return PROMPTS[name]


class Verdict(BaseModel):
    """The answer shape we ask for."""
    # (This docstring is sent to the model as the schema description: keep it short.)
    label: Literal["supported", "contradicted", "cannot tell"]
    quote: str
    confidence: Literal["low", "medium", "high"]
    # No default on purpose: in strict JSON-schema mode every field is required.
    reason: str


MAX_REASON_CHARS = 400


def clean_reason(text) -> str:
    """The AI's reason as one line of at most 400 characters ("" if missing).
    Only spaces and length change, never the words; nothing is made up."""
    return " ".join(str(text or "").split())[:MAX_REASON_CHARS].rstrip()


def make_llm():
    """The Groq model from GROQ_MODEL, temperature 0, library retries OFF.
    With 2 or more keys set (or EVAL_MULTI_KEY=1), the same model over all keys,
    each with its own pause (groq_keys.py). With one key, or with
    CITECHECK_SINGLE_KEY=1, GROQ_API_KEY only, as before."""
    if groq_keys.multi_key_on():
        return groq_keys.make_rotating_llm()
    from langchain_groq import ChatGroq
    from core.config import settings
    base = settings.get_llm(temperature=0)   # checks that model and key are set
    return ChatGroq(model=base.model_name, api_key=base.groq_api_key,
                    temperature=0, max_retries=0,
                    **groq_keys.effort_options(),   # U4a: {} unless a run sets it
                    **groq_keys.seed_options())     # C1: a fixed seed


def one_call(action, llm=None):
    """Run one Groq request: wait for the pause, count it, then send it.
    Several keys (groq_keys.RotatingLLM, "paces_itself"): each key keeps its own
    pause there, so the single shared pause here is skipped and requests on
    different keys can run at the same time."""
    with _lock:
        if not getattr(llm, "paces_itself", False):
            wait = _last_call[0] + PAUSE_SECONDS - time.monotonic()
            if wait > 0:
                SLEEP(wait)
        budget.spend("groq", SERVICE)     # counted before it is sent
        _last_call[0] = time.monotonic()
    return action()


def read_plain_answer(text: str) -> dict:
    """Fallback: read a plain-text reply. JSON inside the text is used if
    present; otherwise the label words are searched (never guessed).
    The fallback never keeps a reason: reason is always "" here."""
    found = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if found:
        try:
            data = json.loads(found.group())
            data["reason"] = ""   # fallback: no reason, and a missing one never breaks the label
            return Verdict(**data).model_dump()
        except (ValueError, TypeError):
            pass
    lower = text.lower()
    # "cannot tell" and "contradicted" first; \b stops "unsupported" from matching.
    label = next((name for name in ["cannot tell", "contradicted", "supported"]
                  if re.search(r"\b" + name + r"\b", lower)), "")
    quote = re.search(r"quote\W+(.+)", text, flags=re.IGNORECASE)
    return {"label": label, "quote": quote.group(1).strip(' "') if quote else "",
            "confidence": "low", "reason": ""}


def ask(claim: str, passages: list[str], llm=None) -> dict:
    """Ask the model. Returns label, quote, confidence and method
    ("structured" or "fallback"). Rate-limit and budget errors are passed on."""
    llm = llm or make_llm()
    numbered = "\n".join(f"[{i}] {p}" for i, p in enumerate(passages, start=1))
    prompt = current_prompt().format(claim=claim, passages=numbered)
    structured = llm.with_structured_output(Verdict, method="json_schema", strict=True)
    try:
        verdict = call_with_retry(lambda: one_call(lambda: structured.invoke(prompt), structured),
                                  sleep=SLEEP)
        return {**verdict.model_dump(), "method": "structured"}
    except (RateLimitGiveUp, budget.BudgetUsedUp, budget.ServiceStopped):
        raise
    except Exception as error:
        logger.warning("structured output failed (%s): using the plain-text fallback",
                       type(error).__name__)
    reply = call_with_retry(lambda: one_call(lambda: llm.invoke(prompt), llm), sleep=SLEEP)
    return {**read_plain_answer(str(reply.content)), "method": "fallback"}


# ---------------------------------------------------------------------------
# C1: a saved copy of every Judge answer
# ---------------------------------------------------------------------------

# Change this number whenever the Judge prompt or the answer format changes on
# purpose. (The prompt text itself is also part of the key, so an edit to the
# prompt misses the cache even if this number is forgotten.)
PROMPT_VERSION = "2"   # 2: the answer has a "reason" field (old answers have none)
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "cache" / "judge"
CACHE_NOTE = "Judge answer reused from the saved copy (same claim, paper, passages, model and prompt)"


def model_name_of(llm) -> str:
    """The model name of a real model ("" for a test fake without one). A
    several-key model (groq_keys.RotatingLLM) uses one model name for all keys."""
    name = getattr(llm, "model_name", "")
    if not name and getattr(llm, "models", None):
        name = getattr(llm.models[0][1], "model_name", "")
    return name if isinstance(name, str) else ""


def paper_key(record: CitationRecord) -> str:
    """The matched paper's ID for the cache key ("" if there is no matched paper)."""
    paper = record.matched_paper
    if paper is None:
        return ""
    return f"{paper.source}:{paper.source_id or paper.doi or paper.arxiv_id or paper.title}"


def cache_key(claim: str, paper_id: str, passages: list[str], model: str) -> str:
    """A hash of everything that decides the Judge's answer: the claim, the
    matched paper, the passages sent (in order), the model, the prompt version,
    the prompt variant and the prompt text."""
    parts = {"claim": claim, "paper": paper_id, "passages": passages, "model": model,
             "version": PROMPT_VERSION, "variant": os.environ.get(PROMPT_FLAG, ""),
             "prompt": current_prompt()}
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode("utf-8")).hexdigest()


def cached_ask(claim: str, passages: list[str], llm, paper_id: str) -> dict:
    """ask(), but a repeat question gets the saved answer and NO model request.
    Only used when the paper ID and the model name are known (the pipeline);
    the evaluation scripts call decide() without a paper ID, so they are
    unchanged. Errors are never saved, so they are tried again next time."""
    llm = llm or make_llm()
    model = model_name_of(llm)
    if not paper_id or not model:
        return ask(claim, passages, llm)
    path = CACHE_DIR / (cache_key(claim, paper_id, passages, model) + ".json")
    if path.exists():
        return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
    answer = ask(claim, passages, llm)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(answer), encoding="utf-8")
    temporary.replace(path)   # whole file at once: a parallel reader never sees half
    return answer


# ---------------------------------------------------------------------------
# Checking the answer and filling the record
# ---------------------------------------------------------------------------

# Fix batch 1 and C2: characters that look the same but are different code points.
# Every hyphen and dash (U+2010 to U+2015, so also the non-breaking hyphen U+2011)
# and the minus sign (U+2212) -> "-".
DASHES = {chr(code): "-" for code in list(range(0x2010, 0x2016)) + [0x2212]}
SMART_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'",
                "“": '"', "”": '"', "„": '"', "‟": '"'}
SOFT_HYPHEN = "­"   # an invisible "you may break the word here" mark in PDF text
# C2: a hyphen between two letters or digits, maybe with ONE space after it.
# PDF text breaks words at the line end ("multi-" + line end + "agent" becomes
# "multi- agent" once the spaces are joined), so
# such a hyphen is removed on BOTH sides: "multi- agent", "multi-agent" and
# "multiagent" all compare as "multiagent", "lan- guage" as "language".
WORD_HYPHEN = re.compile(r"(?<=\w)- ?(?=\w)")
# A short LaTeX math piece left in an abstract, such as "$x$" or "$\alpha$":
# the "$" signs are dropped ("$x$-test" -> "x-test"). At most 10 characters, no space.
LATEX_DOLLARS = re.compile(r"\$([^$\s]{1,10})\$")
# PDF text sometimes puts a space BEFORE a hyphen that joins a symbol to a word
# ("x -test"); the space is dropped, so WORD_HYPHEN can then treat it like "x-test".
SPACE_BEFORE_HYPHEN = re.compile(r"(?<=\w) -(?=\w)")


def plain(text: str) -> str:
    """The form used to compare a quote with the passages (both sides):
    Unicode NFKC (this also turns ligatures such as "ﬁ", "ﬂ", "ﬃ" into "fi", "fl",
    "ffi" and "…" into "..."), soft hyphens removed, every dash to "-", smart
    quotes to plain quotes, "$" around a short math piece removed, single spaces,
    lower case, a space before a word hyphen removed, and hyphens inside a word
    (or at a line end) removed. Only the way characters are written changes,
    never the words."""
    text = unicodedata.normalize("NFKC", text).replace(SOFT_HYPHEN, "")
    for special, simple in {**DASHES, **SMART_QUOTES}.items():
        text = text.replace(special, simple)
    text = LATEX_DOLLARS.sub(r"\1", text)
    text = re.sub(r"\s+", " ", text).strip().lower()
    text = SPACE_BEFORE_HYPHEN.sub("-", text)
    return WORD_HYPHEN.sub("", text)


MIN_SEGMENT_CHARS = 15   # C2: shorter parts between "..." are not checked
SEGMENT_EDGES = " .,;:\"'[]()"


def quote_segments(quote: str) -> list[str]:
    """The parts of a quote between "...", "…" or "[...]", in the compare form,
    without the parts shorter than 15 characters."""
    pieces = [piece.strip(SEGMENT_EDGES) for piece in plain(quote).split("...")]
    return [piece for piece in pieces if len(piece) >= MIN_SEGMENT_CHARS]


def quote_problem(quote: str, passages: list[str]) -> str:
    """Why the quote is NOT in the passages ("" = it is). Every part of 15 or
    more characters must be found inside ONE passage, and the parts must come in
    the same order (a later part in the same passage or a later one)."""
    segments = quote_segments(quote)
    if not segments:
        return f"no part of the quote has {MIN_SEGMENT_CHARS} or more characters to check"
    # Passages joined by a line end: plain() leaves no line end inside a part,
    # so one part can never run across two passages.
    joined, position = "\n".join(plain(p) for p in passages), 0
    for number, segment in enumerate(segments, start=1):
        found = joined.find(segment, position)
        if found < 0:
            where = "out of order" if segment in joined else "not found in the passages"
            return f"part {number} of {len(segments)} {where}: {segment[:60]!r}"
        position = found + len(segment)
    return ""


def quote_is_real(quote: str, passages: list[str]) -> bool:
    """Is the quote really in the passages? (see quote_problem)"""
    return not quote_problem(quote, passages)


def lower(confidence: str) -> str:
    return LEVELS[max(0, LEVELS.index(confidence) - 1)] if confidence in LEVELS else "low"


def check_answer(answer: dict, passages: list[str]) -> tuple[dict, list[str]]:
    """Apply the safety rules. Returns (answer, notes).
    The reason and the AI's own label are only passed through: they never
    change the label, the quote check or the confidence."""
    notes = []
    label, quote = answer.get("label"), (answer.get("quote") or "").strip()
    confidence = answer.get("confidence") if answer.get("confidence") in LEVELS else "low"
    if label not in ("supported", "contradicted", "cannot tell"):
        return {"label": "", "quote": "", "confidence": "low", "reason": "", "ai_label": ""}, [
            "the Judge's answer could not be read"]
    ai_label = label                                 # what the AI said, before our rules
    reason = clean_reason(answer.get("reason"))      # "" for old answers without one
    if quote.lower() in ("", "none", "n/a"):
        quote = ""
    elif quote_problem(quote, passages):
        problem = quote_problem(quote, passages)
        logger.info("Judge quote dropped: %s", problem)   # C2: which part failed, and why
        notes.append(f"the Judge's quote is not in the passages: quote dropped ({quote[:100]!r}; "
                     f"{problem})")
        quote, confidence = "", lower(confidence)
    if label == "contradicted" and not quote:
        notes.append("'contradicted' without a real conflicting quote: changed to cannot tell")
        label, confidence = "cannot tell", "low"
    if label == "supported" and not quote:
        notes.append("'supported' without a quote: confidence lowered")
        confidence = lower(confidence)
    return {"label": label, "quote": quote, "confidence": confidence,
            "reason": reason, "ai_label": ai_label}, notes


def decide(claim: str, passages: list[str], llm=None, paper_id: str = "") -> dict:
    """The full decision for one claim, as a dict with "notes" and "method".
    "error" in "problem" means no verdict could be made. C1: with a paper_id,
    a repeat of the same question uses the saved answer (cached_ask)."""
    if not passages:
        return {"label": "cannot tell", "quote": "", "confidence": "low", "method": "no call",
                "reason": "", "ai_label": "",
                "notes": ["no passages of the cited paper: cannot tell (no model call)"],
                "problem": ""}
    try:
        answer = cached_ask(claim, passages, llm, paper_id)
    except RateLimitGiveUp:
        budget.note_give_up(SERVICE)
        return {"label": "", "method": "error", "problem": "rate limit",
                "notes": ["Judge failed: Groq rate limit, gave up after retries"]}
    except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
        return {"label": "", "method": "error", "problem": "not run",
                "notes": [f"Judge NOT RUN: {error}"]}
    except Exception as error:
        return {"label": "", "method": "error", "problem": "error",
                "notes": [f"Judge failed: {type(error).__name__}"]}
    if not answer.get("cached"):
        budget.note_success(SERVICE)
    checked, notes = check_answer(answer, passages)
    if answer["method"] == "fallback":
        notes.insert(0, "Judge used the plain-text fallback")
    if answer.get("cached"):
        notes.insert(0, CACHE_NOTE)
    problem = "" if checked["label"] else "unreadable"
    return {**checked, "method": answer["method"], "notes": notes, "problem": problem}


def judge_record(record: CitationRecord, llm=None) -> CitationRecord:
    """Fill verdict, evidence_quote, confidence, reason, ai_label and the
    passages the Judge saw (judge_passages) of one record."""
    if record.verdict or record.status == "error":
        return record   # already decided ("could not verify") or failed earlier
    if not record.checkable:
        record.verdict = NOT_CHECKED   # U1: table text or a fragment, no model call
        return record
    result = decide(claim_for(record), record.passages, llm, paper_id=paper_key(record))
    record.notes.extend(result["notes"])
    if result["problem"] == "rate limit":
        record.verdict, record.status = "could not verify", "error"
        record.unverified_reason = "rate_limited"   # C7: not "no matching paper"
        return record
    if result["problem"]:
        record.status = "error"
        return record
    record.verdict = result["label"]
    record.evidence_quote = result["quote"]
    record.confidence = result["confidence"]
    record.reason = result["reason"]
    record.ai_label = result["ai_label"]
    record.judge_passages = list(record.passages)   # exactly what the Judge saw
    record.status = "judged"
    record.rounds = 1
    return record
