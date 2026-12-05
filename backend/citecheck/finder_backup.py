"""
Finder LLM backup (proposal objective 2): ONLY for author-year citations that
the rules flag as "could not read this citation clearly".

One short Groq call per such citation. The model says which author surname(s)
and year it sees. The answer is accepted ONLY if every name and the year
appear literally in that citation text. So the backup can help match a
reference that is in the draft, but it can never invent a citation or a name.
"""
import json
import re

from pydantic import BaseModel

from citecheck import budget, judge
from citecheck.log import get_logger
from citecheck.rate_limit import RateLimitGiveUp, call_with_retry

logger = get_logger("finder_backup")

PROMPT = """Read this citation from a draft. Give the surname of each cited author and
the year, copied exactly as they are written in the text. If you cannot see an author
or a year, give an empty list or an empty string. Do not add anything.

Citation text: {text}

Answer as JSON: {{"authors": ["..."], "year": "..."}}
"""
YEAR = re.compile(r"(?:19|20)\d\d[a-z]?")


class Reading(BaseModel):
    """The answer shape we ask for."""
    authors: list[str]
    year: str


def check_reading(text: str, authors: list, year: str) -> str:
    """"" if the answer is safe to use, else the reason it is rejected."""
    if not authors or not year:
        return "the model saw no author or no year"
    if not YEAR.fullmatch(year) or year not in text:
        return f"the year {year!r} is not written in the citation"
    for name in authors:
        if not isinstance(name, str) or not name.strip():
            return "an empty author name"
        if not re.search(r"\b" + re.escape(name.strip()) + r"\b", text):
            return f"the name {name!r} is not written in the citation"
    return ""


def read_plain(text: str) -> dict:
    """Fallback: JSON inside a plain-text reply ({} if there is none)."""
    found = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not found:
        return {}
    try:
        return Reading(**json.loads(found.group())).model_dump()
    except (ValueError, TypeError):
        return {}


def ask(text: str, llm=None) -> tuple[list[str], str, str]:
    """Returns (authors, year, reason). authors is [] when the answer cannot be
    used; "reason" then says why. Never raises."""
    try:
        llm = llm or judge.make_llm()
        prompt = PROMPT.format(text=text)
        structured = llm.with_structured_output(Reading, method="json_schema", strict=True)
        try:
            answer = call_with_retry(lambda: judge.one_call(lambda: structured.invoke(prompt),
                                                            structured),
                                     sleep=judge.SLEEP).model_dump()
        except (RateLimitGiveUp, budget.BudgetUsedUp, budget.ServiceStopped):
            raise
        except Exception as error:
            logger.warning("structured output failed (%s): plain-text fallback", type(error).__name__)
            reply = call_with_retry(lambda: judge.one_call(lambda: llm.invoke(prompt), llm),
                                    sleep=judge.SLEEP)
            answer = read_plain(str(reply.content))
    except RateLimitGiveUp:
        budget.note_give_up(judge.SERVICE)
        return [], "", "Groq rate limit, gave up after retries"
    except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
        return [], "", f"NOT RUN ({error})"
    except Exception as error:
        return [], "", f"the call failed ({type(error).__name__})"
    if not answer:
        return [], "", "the answer could not be read"
    authors = [str(name).strip() for name in answer.get("authors", [])]
    year = str(answer.get("year", "")).strip()
    reason = check_reading(text, authors, year)
    if reason:
        return [], "", reason
    return authors, year, ""
