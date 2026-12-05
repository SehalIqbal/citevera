"""
Judge (build step 7): does the cited paper's text support the citing sentence?

For one record it returns a verdict (supported / contradicted / cannot tell),
a short evidence quote and a confidence (low / medium / high).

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
import json
import os
import re
import threading
import time
import unicodedata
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

Claim from the draft:
{claim}

Passages from the cited paper:
{passages}

Answer as JSON: {{"label": "...", "quote": "...", "confidence": "..."}}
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
    label: Literal["supported", "contradicted", "cannot tell"]
    quote: str
    confidence: Literal["low", "medium", "high"]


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
                    **groq_keys.effort_options())   # U4a: {} unless a run sets it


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
    present; otherwise the label words are searched (never guessed)."""
    found = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if found:
        try:
            data = json.loads(found.group())
            return Verdict(**data).model_dump()
        except (ValueError, TypeError):
            pass
    lower = text.lower()
    # "cannot tell" and "contradicted" first; \b stops "unsupported" from matching.
    label = next((name for name in ["cannot tell", "contradicted", "supported"]
                  if re.search(r"\b" + name + r"\b", lower)), "")
    quote = re.search(r"quote\W+(.+)", text, flags=re.IGNORECASE)
    return {"label": label, "quote": quote.group(1).strip(' "') if quote else "",
            "confidence": "low"}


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
# Checking the answer and filling the record
# ---------------------------------------------------------------------------

# Fix batch 1: characters that look the same but are different code points.
# Every hyphen and dash (U+2010 to U+2015) and the minus sign (U+2212) -> "-".
DASHES = {chr(code): "-" for code in list(range(0x2010, 0x2016)) + [0x2212]}
SMART_QUOTES = {"‘": "'", "’": "'", "‚": "'", "‛": "'",
                "“": '"', "”": '"', "„": '"', "‟": '"'}


def plain(text: str) -> str:
    """The form used to compare a quote with the passages (both sides):
    Unicode NFKC (this also turns ligatures such as "ﬁ" into "fi" and "…" into
    "..."), every dash to "-", smart quotes to plain quotes, single spaces,
    lower case. Only the way characters are written changes, never the words."""
    text = unicodedata.normalize("NFKC", text)
    for special, simple in {**DASHES, **SMART_QUOTES}.items():
        text = text.replace(special, simple)
    return re.sub(r"\s+", " ", text).strip().lower()


MIN_PIECE_WORDS = 4   # every piece between "..." must have at least this many words


def quote_is_real(quote: str, passages: list[str]) -> bool:
    """Is the quote really in the passages (both sides normalised by plain())?
    A quote with "..." (or "…") is cut into pieces: EVERY piece must have 4 or
    more words and be found, in the same order; otherwise the quote fails.
    (Empty pieces, from dots at the very start or end, are not pieces.)"""
    text = plain(quote)
    if "..." not in text:
        piece = text.strip(" .\"'")
        return bool(piece) and any(piece in plain(p) for p in passages)
    pieces = [p.strip(" .,;:\"'") for p in text.split("...")]
    pieces = [p for p in pieces if p]
    if not pieces or any(len(p.split()) < MIN_PIECE_WORDS for p in pieces):
        return False
    joined, position = plain(" ".join(passages)), 0
    for piece in pieces:
        found = joined.find(piece, position)
        if found < 0:
            return False
        position = found + len(piece)
    return True


def lower(confidence: str) -> str:
    return LEVELS[max(0, LEVELS.index(confidence) - 1)] if confidence in LEVELS else "low"


def check_answer(answer: dict, passages: list[str]) -> tuple[dict, list[str]]:
    """Apply the safety rules. Returns (answer, notes)."""
    notes = []
    label, quote = answer.get("label"), (answer.get("quote") or "").strip()
    confidence = answer.get("confidence") if answer.get("confidence") in LEVELS else "low"
    if label not in ("supported", "contradicted", "cannot tell"):
        return {"label": "", "quote": "", "confidence": "low"}, [
            "the Judge's answer could not be read"]
    if quote.lower() in ("", "none", "n/a"):
        quote = ""
    elif not quote_is_real(quote, passages):
        notes.append(f"the Judge's quote is not in the passages: quote dropped ({quote[:100]!r})")
        quote, confidence = "", lower(confidence)
    if label == "contradicted" and not quote:
        notes.append("'contradicted' without a real conflicting quote: changed to cannot tell")
        label, confidence = "cannot tell", "low"
    if label == "supported" and not quote:
        notes.append("'supported' without a quote: confidence lowered")
        confidence = lower(confidence)
    return {"label": label, "quote": quote, "confidence": confidence}, notes


def decide(claim: str, passages: list[str], llm=None) -> dict:
    """The full decision for one claim, as a dict with "notes" and "method".
    "error" in "problem" means no verdict could be made."""
    if not passages:
        return {"label": "cannot tell", "quote": "", "confidence": "low", "method": "no call",
                "notes": ["no passages of the cited paper: cannot tell (no model call)"],
                "problem": ""}
    try:
        answer = ask(claim, passages, llm)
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
    budget.note_success(SERVICE)
    checked, notes = check_answer(answer, passages)
    if answer["method"] == "fallback":
        notes.insert(0, "Judge used the plain-text fallback")
    problem = "" if checked["label"] else "unreadable"
    return {**checked, "method": answer["method"], "notes": notes, "problem": problem}


def judge_record(record: CitationRecord, llm=None) -> CitationRecord:
    """Fill verdict, evidence_quote and confidence of one record."""
    if record.verdict or record.status == "error":
        return record   # already decided ("could not verify") or failed earlier
    if not record.checkable:
        record.verdict = NOT_CHECKED   # U1: table text or a fragment, no model call
        return record
    result = decide(claim_for(record), record.passages, llm)
    record.notes.extend(result["notes"])
    if result["problem"] == "rate limit":
        record.verdict, record.status = "could not verify", "error"
        return record
    if result["problem"]:
        record.status = "error"
        return record
    record.verdict = result["label"]
    record.evidence_quote = result["quote"]
    record.confidence = result["confidence"]
    record.status = "judged"
    record.rounds = 1
    return record
