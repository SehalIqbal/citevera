"""
Accuracy pilot: ask the LLM for a 3-label verdict on each (sentence, abstract)
pair, save the answers and score them.
Run with the backend venv Python:
  python pilot/pilot.py run          -> pilot_data.csv -> pilot_results.csv (Groq calls)
  python pilot/pilot.py run-demo     -> demo rows (Groq calls)
  python pilot/pilot.py score-demo   -> score the demo results (no Groq call)
"""
import csv
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Literal

import httpx
from langchain_groq import ChatGroq
from pydantic import BaseModel

# Python only looks in this file's own folder (pilot/) by default.
# Add the backend/ folder so that "from core.config import settings" works.
# The path is built from this file's location, so it works from any folder.
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from core.config import settings  # noqa: E402  (must come after sys.path line)

# The three allowed labels. We keep them in one place.
LABELS = ["supported", "contradicted", "cannot tell"]

# Seconds to wait between LLM calls. The Groq free tier is small
# (about 8K tokens per minute; I did not verify the exact number).
# One call uses roughly 600-1500 tokens (prompt + abstract + answer, and
# possibly hidden "reasoning" tokens). At 10 seconds we make at most
# 6 calls per minute, which should stay under the limit.
PAUSE_SECONDS = 10

# Safety limits for one run.
MAX_GROQ_CALLS = 50
MAX_ERRORS_IN_A_ROW = 3

# What happened during this run (filled in by the functions below).
call_statuses = []   # one entry per real request to Groq: the HTTP status (0 = no reply)
models_seen = set()  # model names that Groq reports in its replies
stop_reasons = []    # filled when a safety limit is reached


def check_limits(request) -> None:
    """Runs just BEFORE every request to Groq, including the library's own
    automatic retries. Blocks the request if a safety limit is reached."""
    last = call_statuses[-MAX_ERRORS_IN_A_ROW:]
    if len(call_statuses) >= MAX_GROQ_CALLS:
        reason = f"the limit of {MAX_GROQ_CALLS} Groq calls is reached"
    elif len(last) == MAX_ERRORS_IN_A_ROW and all(status != 200 for status in last):
        reason = f"{MAX_ERRORS_IN_A_ROW} Groq errors in a row (statuses {last})"
    else:
        call_statuses.append(0)  # count this request
        return
    stop_reasons.append(reason)
    raise RuntimeError(reason)  # the request is not sent


def note_reply(response) -> None:
    """Runs after every reply from Groq: remember the status and the model."""
    call_statuses[-1] = response.status_code
    if response.status_code == 200:
        response.read()
        models_seen.add(response.json().get("model"))


def make_llm() -> ChatGroq:
    """The same model and key as the backend uses (temperature 0 = least random),
    plus the two functions above so every real request is counted."""
    llm = settings.get_llm(temperature=0)
    client = httpx.Client(event_hooks={"request": [check_limits], "response": [note_reply]})
    return ChatGroq(model=llm.model_name, api_key=llm.groq_api_key,
                    temperature=0, http_client=client)


# ---------------------------------------------------------------------------
# THE PROMPT. Edit the text here to improve results later.
# {sentence} and {abstract} are filled in for each row.
# ---------------------------------------------------------------------------
JUDGE_PROMPT = """You are checking one citation in a draft.
You get a sentence from the draft and the abstract of the paper it cites.
Decide if the abstract supports the sentence.

Answer with exactly one label:
- supported: the abstract clearly agrees with the sentence.
- contradicted: the abstract clearly says the opposite.
- cannot tell: the abstract does not mention the claim, or is not clear enough.

Rules:
- Use only the abstract. Do not use your own knowledge.
- If the abstract does not mention the claim, answer "cannot tell". Do not guess.
- Give a short quote from the abstract as evidence. If there is nothing to
  quote, write "none" as the quote.

Sentence from the draft:
{sentence}

Abstract of the cited paper:
{abstract}
"""
# What each part of the prompt does:
# - "You are checking one citation..." tells the model its job.
# - "Answer with exactly one label" + the 3 bullets limit it to our 3 labels
#   and explain what each label means.
# - "Use only the abstract" stops it from using outside knowledge.
# - "If the abstract does not mention the claim, answer cannot tell" is our
#   design rule: missing evidence is NOT the same as unsupported.
# - The quote line asks for evidence we can check by eye.
# - The last two parts are where the row's text is inserted.


class Verdict(BaseModel):
    """The shape of the answer we want back from the LLM (structured output)."""
    label: Literal["supported", "contradicted", "cannot tell"]
    quote: str


def find_label_in_text(text: str) -> str:
    """Fallback: look for one of the 3 labels in a plain-text reply.
    Returns the label, or "error" if none is found (we never guess)."""
    text = text.lower()
    # \b means "whole word", so "unsupported" does NOT match "supported".
    # We check "cannot tell" and "contradicted" first, "supported" last.
    for label in ["cannot tell", "contradicted", "supported"]:
        if re.search(r"\b" + label + r"\b", text):
            return label
    return "error"


def ask_llm(sentence: str, abstract: str) -> dict:
    """Ask the LLM for a verdict. Returns {"label": ..., "quote": ..., "method": ...}.
    method is "structured" normally, or "fallback" if we had to read plain text."""
    prompt = JUDGE_PROMPT.format(sentence=sentence, abstract=abstract)
    llm = make_llm()

    # First try: structured output (the model fills in the Verdict shape).
    try:
        verdict = llm.with_structured_output(Verdict).invoke(prompt)
        return {"label": verdict.label, "quote": verdict.quote, "method": "structured"}
    except Exception as err:
        print(f"[structured output failed: {type(err).__name__}] using fallback")

    # Second try: plain text reply, then search it for a label.
    time.sleep(PAUSE_SECONDS)  # this is one more call, so pause first
    reply = llm.invoke(prompt).content
    return {"label": find_label_in_text(reply), "quote": reply.strip(), "method": "fallback"}


def load_rows(path: Path, skip_first_line: bool) -> list[dict]:
    """Read a CSV file into a list of rows (each row is a dict).
    skip_first_line=True is ONLY for pilot_demo.csv, which starts with a
    "TEST ONLY" warning line. For pilot_data.csv it must be False."""
    with open(path, encoding="utf-8", newline="") as f:
        if skip_first_line:
            next(f)  # throw away the warning line
        return list(csv.DictReader(f))


def run_pilot(input_path: Path, output_path: Path, skip_first_line: bool) -> None:
    """Ask the LLM about every row and save each answer to output_path."""
    rows = load_rows(input_path, skip_first_line)
    columns = ["row", "sentence", "expected", "model_label", "quote", "method"]

    with open(output_path, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=columns)
        writer.writeheader()
        errors_in_a_row = 0

        for number, row in enumerate(rows, start=1):
            print(f"Row {number} of {len(rows)} ...")
            try:
                answer = ask_llm(row["sentence"], row["abstract"])
            except Exception as err:
                # One bad row must not stop the whole run.
                answer = {"label": "error", "quote": f"{type(err).__name__}", "method": "error"}

            if stop_reasons:  # a safety limit blocked a request
                print(f"STOPPING: {stop_reasons[0]}. Row {number} was not saved.")
                break

            writer.writerow({
                "row": number,
                "sentence": row["sentence"],
                "expected": row["label"],
                "model_label": answer["label"],
                "quote": answer["quote"],
                "method": answer["method"],
            })
            out.flush()  # write to disk now, so a crash does not lose answers
            print(f"  expected={row['label']}  model={answer['label']}  ({answer['method']})")

            errors_in_a_row = errors_in_a_row + 1 if answer["label"] == "error" else 0
            if errors_in_a_row >= MAX_ERRORS_IN_A_ROW:
                print(f"STOPPING: {errors_in_a_row} rows in a row ended in 'error'.")
                break

            # Pause before the next call (not after the last one).
            if number < len(rows):
                time.sleep(PAUSE_SECONDS)

    print(f"Groq calls made: {len(call_statuses)}, by HTTP status: "
          f"{dict(Counter(call_statuses))}, model: {', '.join(map(str, models_seen))}")


def is_correct(expected: str, model_label: str) -> bool:
    """Our scoring rule for ONE row.
    - "supported" row (correct pair): right only if the model said "supported".
    - "swapped" row (wrong pair): right if the model said anything EXCEPT
      "supported". But "error" never counts as right."""
    if model_label == "error":
        return False
    if expected == "supported":
        return model_label == "supported"
    if expected == "swapped":
        return model_label != "supported"
    # An unknown label in the data is probably a typo, so stop and say so.
    raise ValueError(f"Unknown expected label in the CSV: {expected!r}")


def percent(part: int, total: int) -> str:
    """Format part/total as a percentage. Avoids dividing by zero."""
    if total == 0:
        return "n/a (0 rows)"
    return f"{100 * part / total:.1f}% ({part}/{total})"


def score_results(results_path: Path, is_demo: bool) -> None:
    """Read a results file and print accuracy, rates and the go/no-go line.
    No LLM call happens here."""
    with open(results_path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    # Mark each row right or wrong, using our rule above.
    for row in rows:
        row["correct"] = is_correct(row["expected"], row["model_label"])

    # Split into the two groups.
    supported_rows = [r for r in rows if r["expected"] == "supported"]
    swapped_rows = [r for r in rows if r["expected"] == "swapped"]

    def count_correct(group):
        return sum(1 for r in group if r["correct"])

    def count_cannot_tell(group):
        return sum(1 for r in group if r["model_label"] == "cannot tell")

    print(f"Results file: {results_path.name}  ({len(rows)} rows)")
    print()
    print("Overall accuracy:          ", percent(count_correct(rows), len(rows)))
    print("Accuracy, supported rows:  ", percent(count_correct(supported_rows), len(supported_rows)))
    print("Accuracy, swapped rows:    ", percent(count_correct(swapped_rows), len(swapped_rows)))
    print()
    print("'cannot tell' rate, supported rows:", percent(count_cannot_tell(supported_rows), len(supported_rows)))
    print("'cannot tell' rate, swapped rows:  ", percent(count_cannot_tell(swapped_rows), len(swapped_rows)))
    print()
    print("Rows that used the fallback:", sum(1 for r in rows if r["method"] == "fallback"))
    print("Rows with 'error':          ", sum(1 for r in rows if r["model_label"] == "error"))
    print()

    wrong_rows = [r for r in rows if not r["correct"]]
    print("Wrong rows:", "none" if not wrong_rows else "")
    for r in wrong_rows:
        print(f"  row {r['row']}: expected={r['expected']}  model said={r['model_label']}")
    print()

    # Go / no-go line (our own rough thresholds from CLAUDE.md).
    accuracy = 100 * count_correct(rows) / len(rows) if rows else 0
    if accuracy >= 75:
        decision = "GO (75% or more)"
    elif accuracy >= 65:
        decision = "TUNE THE PROMPTS (65% to 75%)"
    else:
        decision = "NO-GO: fall back to existence + retraction checking only (below 65%)"
    print("Go / no-go:", decision)
    if is_demo:
        print("*** DEMO FILE: these rows are invented. This result is MEANINGLESS. ***")
        print("*** Do NOT use it to decide anything. ***")


if __name__ == "__main__":
    # Choose what to do from the command line. Demo files and real files are
    # kept apart: demo results go to their OWN file, never to pilot_results.csv.
    #   python pilot.py run          -> the real pilot, ONCE (Groq calls)
    #   python pilot.py run-demo     -> asks the LLM about the demo rows (Groq calls)
    #   python pilot.py score-demo   -> only scores pilot_demo_results.csv (no Groq call)
    here = Path(__file__).resolve().parent
    action = sys.argv[1] if len(sys.argv) > 1 else ""

    if action == "run":
        results = here / "pilot_results.csv"
        if results.exists():
            sys.exit("pilot_results.csv already exists. The pilot is run only once.")
        run_pilot(here / "pilot_data.csv", results, skip_first_line=False)
    elif action == "run-demo":
        run_pilot(here / "pilot_demo.csv", here / "pilot_demo_results.csv", skip_first_line=True)
    elif action == "score-demo":
        score_results(here / "pilot_demo_results.csv", is_demo=True)
    else:
        print("Usage: python pilot.py run | run-demo | score-demo")
