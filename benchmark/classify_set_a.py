"""
Model-based sentence-type filter for Set A (replaces the weak part of the
rule filter in filter_set_a.py, which is kept only for comparison).

The Groq model (GROQ_MODEL) gets ONLY the sentence text: no abstracts, no
labels, no verdicts. 10 sentences per call (100 sentences = about 10 calls).
For each sentence it returns a type and a short reason:
  method_use / own_results / claim_about_cited_work / background_claim / other
A sentence is kept only if its type is claim_about_cited_work or background_claim.

Answers are cached in backend/data/cache/classify/ (Git-ignored), so a
re-run costs 0 calls. A batch that cannot be read is tried once more; if it
fails again its sentences are marked "model failed" and left out (no guess).

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\classify_set_a.py

Reads  benchmark/set_a_auto_pairs.csv (unchanged), pilot/pilot_data.csv
Writes benchmark/set_a_claims_v2.csv
The Set A labels are still AUTOMATIC and not checked by a human.
"""
import csv
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(HERE))

from citecheck import budget, judge  # noqa: E402
from citecheck.rate_limit import RateLimitGiveUp, call_with_retry  # noqa: E402
import filter_set_a  # noqa: E402
import load  # noqa: E402

SOURCE = HERE / "set_a_auto_pairs.csv"
TARGET = HERE / "set_a_claims_v2.csv"
PILOT_FILE = ROOT / "pilot" / "pilot_data.csv"
CACHE = ROOT / "backend" / "data" / "cache" / "classify"
BATCH_SIZE = 10
SAMPLE_SEED = 45
PROMPT_VERSION = "1"      # change this if the prompt changes, so old answers are not reused
KEEP_TYPES = {"claim_about_cited_work", "background_claim"}
TYPES = ["method_use", "own_results", "claim_about_cited_work", "background_claim", "other"]
MAX_REASON_WORDS = 12
NEW_COLUMNS = ["model_type", "model_reason", "rule_decision", "agree", "in_gate2_pilot"]

PROMPT = """You classify sentences from scientific papers. Each sentence contains a
citation such as [12] or (Smith et al., 2020). Decide what ROLE the cited work
plays in the sentence. Use only the sentence text.

Types:
- method_use: the citing authors use, adopt, follow or set up a method, dataset,
  tool or setting from the cited work in their own work (also passive wording
  that describes their own setup, e.g. "weights are initialized as in [3]").
- own_results: the sentence reports or discusses the citing authors' own
  results, experiments, comparisons or plans.
- claim_about_cited_work: the sentence states what the cited work proposes,
  does, shows, found, or what the cited method or dataset is.
- background_claim: a general factual or background statement that the
  citation is given as support for.
- other: anything else (for example "see [4]", fragments, notation).

For every numbered sentence give: number, type, and reason (at most 12 words).
Answer for every number exactly once.

Sentences:
{sentences}
"""


class SentenceType(BaseModel):
    number: int
    type: Literal["method_use", "own_results", "claim_about_cited_work", "background_claim", "other"]
    reason: str


class BatchAnswer(BaseModel):
    answers: list[SentenceType]


# ---------------------------------------------------------------------------
# One batch
# ---------------------------------------------------------------------------

def read_batch(answer, count: int) -> list[dict] | None:
    """Check the model's answer: every number 1..count exactly once and a
    known type. Returns the answers in order, or None if it cannot be used."""
    try:
        items = answer.answers
    except AttributeError:
        return None
    numbers = sorted(item.number for item in items)
    if numbers != list(range(1, count + 1)):
        return None
    out = []
    for item in sorted(items, key=lambda i: i.number):
        if item.type not in TYPES:
            return None
        words = item.reason.split()
        # Reasons over 12 words are cut (the type is not changed).
        out.append({"type": item.type, "reason": " ".join(words[:MAX_REASON_WORDS])})
    return out


def ask_batch(sentences: list[str], llm) -> list[dict] | None:
    """Ask once, and once more if the answer cannot be read. None = model failed.
    Rate-limit and budget errors are passed on (the run stops)."""
    numbered = "\n".join(f"{n}. {' '.join(s.split())}" for n, s in enumerate(sentences, start=1))
    prompt = PROMPT.format(sentences=numbered)
    structured = llm.with_structured_output(BatchAnswer, method="json_schema", strict=True)
    for attempt in (1, 2):
        try:
            answer = call_with_retry(lambda: judge.one_call(lambda: structured.invoke(prompt)),
                                     sleep=judge.SLEEP)
        except (RateLimitGiveUp, budget.BudgetUsedUp, budget.ServiceStopped):
            raise
        except Exception as error:   # the reply was not valid JSON for the schema
            print(f"  batch attempt {attempt}: could not read the answer ({type(error).__name__})")
            continue
        result = read_batch(answer, len(sentences))
        if result is not None:
            return result
        print(f"  batch attempt {attempt}: wrong numbers or types in the answer")
    return None


def cache_file(sentences: list[str], model: str) -> Path:
    key = json.dumps([PROMPT_VERSION, model, sentences], ensure_ascii=False)
    return CACHE / (hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".json")


def classify(items: list[tuple[str, str]], llm_factory, model: str) -> tuple[dict, int]:
    """items = [(id, sentence)]. Returns ({id: {type, reason}}, batches sent).
    Only successful batches are cached."""
    batches = [items[i:i + BATCH_SIZE] for i in range(0, len(items), BATCH_SIZE)]
    to_ask = [b for b in batches if not cache_file([s for _, s in b], model).exists()]
    if to_ask:
        state = budget.summary()
        left = state.get("limits", budget.LIMITS)["groq"] - state.get("groq", 0)
        needed = 2 * len(to_ask)     # worst case: every batch needs its retry
        if left < needed:
            raise budget.BudgetUsedUp(f"need up to {needed} Groq calls, only {left} left "
                                      "in run_budget.json (limits not changed)")
    llm = llm_factory() if to_ask else None
    results, sent = {}, 0
    for batch in batches:
        sentences = [s for _, s in batch]
        path = cache_file(sentences, model)
        if path.exists():
            answers = json.loads(path.read_text(encoding="utf-8"))
        else:
            sent += 1
            answers = ask_batch(sentences, llm)
            if answers is not None:
                CACHE.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(answers, ensure_ascii=False, indent=1), encoding="utf-8")
        for n, (item_id, _) in enumerate(batch):
            results[item_id] = answers[n] if answers else {"type": "model failed", "reason": ""}
    return results, sent


# ---------------------------------------------------------------------------
# Gate 2 pilot overlap
# ---------------------------------------------------------------------------

def normal(text: str) -> str:
    """Lower case, letters and digits only, single spaces (for matching text)."""
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def in_pilot(sentence: str, pilot_sentences: list[str]) -> bool:
    """Same text after normal(), or one contains the other."""
    s = normal(sentence)
    return any(s == p or (p and (s in p or p in s)) for p in pilot_sentences)


def pilot_sentences(path: Path = PILOT_FILE) -> list[str]:
    with open(path, encoding="utf-8", newline="") as f:
        return [normal(r["sentence"]) for r in csv.DictReader(f)]


# ---------------------------------------------------------------------------
# The whole file
# ---------------------------------------------------------------------------

def build_rows(rows: list[dict], types: dict, pilot: list[str]) -> tuple[list[dict], dict]:
    """Return (rows to write, {pair key: info}). The model's type decides."""
    first = {}
    for row in rows:
        first.setdefault(filter_set_a.pair_key(row), row)
    info = {}
    for key, row in first.items():
        rule_keep, strict, reason = filter_set_a.decide(row["sentence"])
        model = types[row["id"]]
        model_keep = model["type"] in KEEP_TYPES
        info[key] = {"id": row["id"], "sentence": row["sentence"], "model_keep": model_keep,
                     "rule_keep": rule_keep, "model_type": model["type"],
                     "model_reason": model["reason"], "about_cited_work": strict,
                     "filter_reason": reason, "pilot": in_pilot(row["sentence"], pilot)}
    out = []
    for row in rows:
        i = info[filter_set_a.pair_key(row)]
        if not i["model_keep"]:
            continue
        out.append(dict(row, about_cited_work=i["about_cited_work"], filter_reason=i["filter_reason"],
                        model_type=i["model_type"], model_reason=i["model_reason"],
                        rule_decision="keep" if i["rule_keep"] else "drop",
                        agree="yes" if i["rule_keep"] == i["model_keep"] else "no",
                        in_gate2_pilot="yes" if i["pilot"] else "no"))
    return out, info


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    from core.config import settings
    with open(SOURCE, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        columns = list(reader.fieldnames)
        rows = list(reader)
    # One item per sentence: the id of its "supported (assumed)" row.
    items = [(r["id"], r["sentence"]) for r in rows if r["label"] == "supported (assumed)"]
    start = budget.summary()["groq"]
    try:
        types, sent = classify(items, judge.make_llm, settings.GROQ_MODEL)
    except (budget.BudgetUsedUp, budget.ServiceStopped, RateLimitGiveUp) as error:
        sys.exit(f"STOPPED, nothing written: {error}")
    # Both rows of a pair get the type of the pair's sentence.
    by_key = {filter_set_a.pair_key(r): types[r["id"]] for r in rows if r["id"] in types}
    types_all = {r["id"]: by_key[filter_set_a.pair_key(r)] for r in rows}
    out, info = build_rows(rows, types_all, pilot_sentences())
    load.validate_set_a(out)
    with open(TARGET, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns + filter_set_a.NEW_COLUMNS + NEW_COLUMNS)
        writer.writeheader()
        writer.writerows(out)

    values = list(info.values())
    print("NOTE: the Set A labels are still AUTOMATIC and not checked by a human.")
    print(f"batches sent: {sent}; Groq requests used: {budget.summary()['groq'] - start}\n")
    print(f"sentences: {len(values)}")
    print(f"kept by the model: {sum(v['model_keep'] for v in values)} ({len(out)} rows written)")
    print(f"kept by the rules: {sum(v['rule_keep'] for v in values)}")
    print(f"kept by both:      {sum(v['model_keep'] and v['rule_keep'] for v in values)}")
    print(f"disagree:          {sum(v['model_keep'] != v['rule_keep'] for v in values)}")
    print(f"model failed:      {sum(v['model_type'] == 'model failed' for v in values)}")
    print(f"in Gate 2 pilot:   {sum(v['pilot'] for v in values)} of all, "
          f"{sum(v['pilot'] and v['model_keep'] for v in values)} of the kept")
    print("\nmodel types:")
    for t in TYPES + ["model failed"]:
        print(f"  {sum(v['model_type'] == t for v in values):3}  {t}")
    print("\nper paper (kept by the model / all):")
    papers = {}
    for key, v in info.items():
        papers.setdefault(key[0], [0, 0])
        papers[key[0]][0] += v["model_keep"]
        papers[key[0]][1] += 1
    for paper, (k, n) in papers.items():
        print(f"  {paper:12} {k:3} / {n}")
    print("\ndisagreements (for information only):")
    for v in values:
        if v["model_keep"] != v["rule_keep"]:
            print(f"  {v['id']} model={v['model_type']} (rules: {'keep' if v['rule_keep'] else 'drop'})"
                  f" | {v['model_reason']} | {' '.join(v['sentence'].split())[:70]}")
    rng = random.Random(SAMPLE_SEED)
    for name, group in (("KEPT", [v for v in values if v["model_keep"]]),
                        ("DROPPED", [v for v in values if not v["model_keep"]])):
        print(f"\n10 random {name} by the model (seed {SAMPLE_SEED}):")
        for v in rng.sample(group, min(10, len(group))):
            print(f"  {v['id']} {v['model_type']} | {v['model_reason']} | "
                  f"{' '.join(v['sentence'].split())[:70]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
