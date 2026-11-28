"""
Evaluation (step 14): compare systems on the benchmark.

The positive class is "the citation does NOT support its sentence".
Systems (the real components, with switches; no copies):
  existence     Matcher only: paper found = "ok" (predicts negative)
  abstract_only the Judge with the abstract passages in order (no ranking, no Critic)
  no_critic     the full pipeline (Retriever hybrid + Judge), without the Critic
  full          no_critic + the Critic's one extra round when a record qualifies
  meaning_only  like no_critic, but the Retriever ranks by meaning only
  keyword_only  like no_critic, but the Retriever ranks by keywords only
Run from the project root with the backend venv, for example:
  python benchmark\\evaluate.py --set a --systems abstract_only,no_critic,full --limit 3 --max-calls 25
  python benchmark\\evaluate.py --set a_claims_both --limit 3   (PRIMARY Set A subset)
  python benchmark\\evaluate.py --set a_claims_v2 --no-pilot    (extended set, pilot rows left out)
  python benchmark\\evaluate.py --set c           (the retraction test; no model calls)
Every result is cached per (system, example id) in backend/data/cache/eval/,
so a run can stop and go on later. A partial run says so on its first line.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend"))

from citecheck import budget, critic, judge, matcher, retraction_checker, retriever  # noqa: E402
from citecheck.record import CitationRecord, MatchedPaper  # noqa: E402

CACHE = ROOT / "backend" / "data" / "cache" / "eval"
RESULTS = HERE / "results"
PRICES = HERE / "prices.json"
SYSTEMS = ["existence", "abstract_only", "no_critic", "full", "meaning_only", "keyword_only"]
CALLS_PER_EXAMPLE = 4   # the most one example can need (2 rounds x structured + fallback)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def ratio(part: float, whole: float):
    """part / whole, or None when whole is 0 (shown as "n/a")."""
    return round(part / whole, 3) if whole else None


def metrics(gold: list[bool], predicted: list[bool]) -> dict:
    """Accuracy, precision, recall and F1 for the positive class."""
    tp = sum(g and p for g, p in zip(gold, predicted))
    fp = sum(p and not g for g, p in zip(gold, predicted))
    fn = sum(g and not p for g, p in zip(gold, predicted))
    tn = sum(not g and not p for g, p in zip(gold, predicted))
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    if precision is None or recall is None:
        f1 = None                      # nothing predicted or nothing to find: n/a
    elif precision + recall == 0:
        f1 = 0.0
    else:
        f1 = round(2 * precision * recall / (precision + recall), 3)
    return {"n": len(gold), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "accuracy": ratio(tp + tn, len(gold)), "precision": precision,
            "recall": recall, "f1": f1}


def predicted_positive(verdict: str, cannot_tell_is_positive: bool) -> bool:
    """Does the system flag this citation? "could not verify" and
    "contradicted" are flags; "cannot tell" is counted both ways (two tables)."""
    if verdict in ("contradicted", "could not verify"):
        return True
    if verdict == "cannot tell":
        return cannot_tell_is_positive
    return False   # supported / ok


def gold_positive_set_a(label: str) -> bool:
    return label == "wrong (by construction)"


# ---------------------------------------------------------------------------
# Running one system on one example (cached)
# ---------------------------------------------------------------------------

def cache_path(system: str, example_id: str) -> Path:
    return CACHE / system / f"{example_id}.json"


def paper_from_row(row: dict) -> MatchedPaper:
    """The paper whose abstract is in the row (for swapped rows: the OTHER paper)."""
    return MatchedPaper(title=row["abstract_paper_title"], doi=row["abstract_paper_doi"] or None,
                        arxiv_id=row["abstract_paper_arxiv_id"] or None,
                        pdf_url=row["abstract_paper_pdf_url"] or None, abstract=row["abstract"],
                        source="benchmark")


def run_judge(claim: str, passages: list[str]) -> dict:
    """judge.decide, plus the token counts that the API itself reports."""
    from langchain_core.callbacks import get_usage_metadata_callback
    with get_usage_metadata_callback() as usage:
        result = judge.decide(claim, passages)
    tokens = {"input": 0, "output": 0}
    for counts in usage.usage_metadata.values():
        tokens["input"] += counts.get("input_tokens", 0)
        tokens["output"] += counts.get("output_tokens", 0)
    if passages and result["method"] != "no call" and not any(tokens.values()):
        tokens = {"estimated": retriever.estimated_tokens(claim, passages)}   # no usage field
    return {**result, "tokens": tokens}


def record_for(row: dict) -> CitationRecord:
    return CitationRecord(sentence=row["sentence"], reference_text=row["cited_reference"],
                          matched_paper=paper_from_row(row), status="matched")


def run_system(system: str, row: dict, services: dict) -> dict:
    """One answer: {"verdict", "tokens", ...}. "services" can hold fakes."""
    if system == "existence":
        record = CitationRecord(sentence=row["sentence"], reference_text=row["cited_reference"])
        record = services["match"](record)
        return {"verdict": "ok" if record.matched_paper else "could not verify", "tokens": {}}
    if system == "abstract_only":
        # No ranking: the abstract passages in their original order, cut to
        # the same size limits as the full system.
        passages = [" ".join(p.split()[:retriever.MAX_PASSAGE_WORDS])
                    for p in retriever.cut_passages(row["abstract"])]
        while len(passages) > 1 and (retriever.estimated_tokens(row["sentence"], passages)
                                     > retriever.MAX_PROMPT_TOKENS):
            passages.pop()
        result = services["decide"](row["sentence"], passages)
        return {"verdict": result["label"] or "error", "tokens": result.get("tokens", {})}
    mode = {"meaning_only": "meaning", "keyword_only": "keyword"}.get(system, "hybrid")
    if system == "full":
        first = cached_or_run("no_critic", row, services)
        record = CitationRecord(**first["record"])
        reason = critic.reason_for_second_round(record)
        tokens = dict(first.get("tokens", {}))
        if reason:
            from langchain_core.callbacks import get_usage_metadata_callback
            with get_usage_metadata_callback() as usage:   # count the Critic's round too
                record = services["second_round"](record, reason)
            for counts in usage.usage_metadata.values():
                tokens["input"] = tokens.get("input", 0) + counts.get("input_tokens", 0)
                tokens["output"] = tokens.get("output", 0) + counts.get("output_tokens", 0)
        return {"verdict": record.verdict or "error", "record": record.model_dump(),
                "tokens": tokens, "second_round": bool(reason)}
    record = services["retrieve"](record_for(row), mode)
    result = services["decide"](judge.claim_for(record), record.passages)
    record.verdict = result["label"] or None
    record.evidence_quote, record.confidence = result.get("quote", ""), result.get("confidence")
    record.status, record.rounds = "judged", 1
    return {"verdict": result["label"] or "error", "record": record.model_dump(),
            "tokens": result.get("tokens", {})}


def cached_or_run(system: str, row: dict, services: dict) -> dict:
    path = cache_path(system, row["id"])
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    answer = run_system(system, row, services)
    if answer["verdict"] != "error":       # errors are not cached, so they can be retried
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(answer), encoding="utf-8")
    return answer


REAL_SERVICES = {
    "match": matcher.match_record,
    "retrieve": lambda record, mode: retriever.retrieve(record, mode=mode),
    "decide": run_judge,
    "second_round": lambda record, reason: critic.second_round(record, reason, decide=run_judge),
}


# ---------------------------------------------------------------------------
# A whole evaluation
# ---------------------------------------------------------------------------

def read_set_a(path: Path = HERE / "set_a_auto_pairs.csv") -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def evaluate(rows: list[dict], systems: list[str], services: dict, max_calls: int) -> dict:
    """Run the systems on the rows until done or the call limit; return the results."""
    start = budget.summary()["groq"]
    answers = {system: {} for system in systems}
    stopped = ""
    for row in rows:
        for system in systems:
            if cache_path(system, row["id"]).exists() or system == "existence":
                answers[system][row["id"]] = cached_or_run(system, row, services)
                continue
            used = budget.summary()["groq"] - start
            if used + CALLS_PER_EXAMPLE > max_calls:
                stopped = f"stopped at the --max-calls limit ({max_calls})"
                break
            try:
                answers[system][row["id"]] = cached_or_run(system, row, services)
            except (budget.BudgetUsedUp, budget.ServiceStopped) as error:
                stopped = f"stopped: {error}"
                break
        if stopped:
            break
    return {"answers": answers, "stopped": stopped,
            "groq_used": budget.summary()["groq"] - start}


def score(rows: list[dict], answers: dict, cannot_tell_is_positive: bool) -> dict:
    by_id = {row["id"]: row for row in rows}
    done = [i for i in answers if answers[i]["verdict"] != "error"]
    gold = [gold_positive_set_a(by_id[i]["label"]) for i in done]
    predicted = [predicted_positive(answers[i]["verdict"], cannot_tell_is_positive) for i in done]
    result = metrics(gold, predicted)
    result["cannot_tell_rate"] = ratio(sum(answers[i]["verdict"] == "cannot tell" for i in done),
                                       len(done))
    result["could_not_verify_rate"] = ratio(
        sum(answers[i]["verdict"] == "could not verify" for i in done), len(done))
    result["errors"] = len(answers) - len(done)
    return result


def token_totals(answers: dict) -> dict:
    total = {"input": 0, "output": 0, "estimated": 0}
    for answer in answers.values():
        for key, value in (answer.get("tokens") or {}).items():
            total[key] = total.get(key, 0) + value
    return total


def cost_line(tokens: dict, examples: int) -> str:
    """Cost per example from prices.json; "price not set" when it is blank."""
    prices = json.loads(PRICES.read_text(encoding="utf-8")) if PRICES.exists() else {}
    inp, out = prices.get("input_usd_per_million_tokens"), prices.get("output_usd_per_million_tokens")
    if inp is None or out is None or not examples:
        return "price not set"
    cost = (tokens["input"] * inp + tokens["output"] * out) / 1e6
    return f"{cost / examples:.6f} USD per example (prices from prices.json)"


def report(rows: list[dict], run: dict, out_name: str) -> str:
    """The Markdown table, with the partial-run line FIRST when it is incomplete."""
    lines = []
    complete = all(len(run["answers"][s]) == len(rows) for s in run["answers"])
    if not complete:
        done = min(len(a) for a in run["answers"].values())
        lines.append(f"**run is partial: {done} of {len(rows)} examples** ({run['stopped'] or 'not finished'})")
        lines.append("")
    lines.append("Set A labels are AUTOMATIC (by construction), not checked by a human.")
    lines.append("")
    for positive in (True, False):
        lines.append(f"### 'cannot tell' counted as {'a flag (positive)' if positive else 'ok (negative)'}")
        lines.append("| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for system, answers in run["answers"].items():
            m = score(rows, answers, positive)
            cells = [m[k] if m[k] is not None else "n/a" for k in
                     ("n", "accuracy", "precision", "recall", "f1", "cannot_tell_rate",
                      "could_not_verify_rate", "errors")]
            lines.append("| " + " | ".join([system] + [str(c) for c in cells]) + " |")
        lines.append("")
    lines.append("### tokens and cost")
    for system, answers in run["answers"].items():
        tokens = token_totals(answers)
        lines.append(f"- {system}: {len(answers)} examples, tokens {tokens}; "
                     f"{cost_line(tokens, len(answers))}")
    text = "\n".join(lines) + "\n"
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{out_name}.md").write_text(text, encoding="utf-8")
    with open(RESULTS / f"{out_name}.csv", "w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["system", "id", "gold", "verdict"])
        by_id = {row["id"]: row for row in rows}
        for system, answers in run["answers"].items():
            for example_id, answer in answers.items():
                writer.writerow([system, example_id, by_id[example_id]["label"], answer["verdict"]])
    return text


# ---------------------------------------------------------------------------
# Set C: the retraction test (no model calls)
# ---------------------------------------------------------------------------

def evaluate_retraction(path: Path = HERE / "set_c_retraction.csv", check=None) -> str:
    check = check or retraction_checker.check_record
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    gold, predicted, not_checked = [], [], 0
    for row in rows:
        record = CitationRecord(sentence="-", reference_text="-",
                                matched_paper=MatchedPaper(title="-", doi=row["doi"]))
        record = check(record)
        if record.retracted is None:
            not_checked += 1
            continue
        gold.append(row["expected"] == "retracted")
        predicted.append(record.retracted)
    m = metrics(gold, predicted)
    text = ("Set C labels come from the SAME Crossref data the checker uses: this shows "
            "that the lookup works, not that the retraction data is complete.\n\n"
            f"- examples {len(rows)}, checked {m['n']}, not checked {not_checked}\n"
            f"- accuracy {m['accuracy']}, precision {m['precision']}, recall {m['recall']}, "
            f"F1 {m['f1']} (positive = retracted)\n")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "set_c_retraction.md").write_text(text, encoding="utf-8")
    return text


# The Set A versions (all labels still automatic, not checked by a human):
#   a               all 200 rows (set_a_auto_pairs.csv)
#   a_claims        old rule filter, comparison only (set_a_claims.csv)
#   a_claims_v2     extended set: every sentence the model kept (set_a_claims_v2.csv)
#   a_claims_both   PRIMARY set: model AND old rules keep (agree = yes in set_a_claims_v2.csv)
SET_FILES = {"a": "set_a_auto_pairs.csv", "a_claims": "set_a_claims.csv",
             "a_claims_v2": "set_a_claims_v2.csv", "a_claims_both": "set_a_claims_v2.csv"}


def select_rows(set_name: str, no_pilot: bool = False, folder: Path = HERE) -> tuple[list[dict], str]:
    """Return (rows, name for the results files) for one Set A version.
    no_pilot leaves out the rows that are also Gate 2 pilot sentences."""
    rows = read_set_a(folder / SET_FILES[set_name])
    out_name = "set_" + set_name
    if set_name == "a_claims_both":
        # Every row in the v2 file is kept by the model; agree = yes means
        # the old rules kept it too.
        rows = [r for r in rows if r["agree"] == "yes"]
    if no_pilot:
        if rows and "in_gate2_pilot" not in rows[0]:
            sys.exit("--no-pilot needs the in_gate2_pilot column (only a_claims_v2 / a_claims_both)")
        rows = [r for r in rows if r["in_gate2_pilot"] != "yes"]
        out_name += "_no_pilot"
    return rows, out_name


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluate the systems on the benchmark.")
    parser.add_argument("--set", choices=list(SET_FILES) + ["c"], default="a")
    parser.add_argument("--no-pilot", action="store_true",
                        help="leave out rows with in_gate2_pilot = yes")
    parser.add_argument("--systems", default=",".join(SYSTEMS))
    parser.add_argument("--limit", type=int, default=0, help="only the first N examples")
    parser.add_argument("--max-calls", type=int, default=25, help="Groq calls allowed in this run")
    args = parser.parse_args()
    if args.set == "c":
        print(evaluate_retraction())
        return 0
    rows, out_name = select_rows(args.set, args.no_pilot)
    if args.limit:
        rows = rows[:args.limit]
        out_name += "_smoke"
    systems = [s for s in args.systems.split(",") if s]
    unknown = set(systems) - set(SYSTEMS)
    if unknown:
        sys.exit(f"unknown systems: {sorted(unknown)}")
    run = evaluate(rows, systems, REAL_SERVICES, args.max_calls)
    print(report(rows, run, out_name))
    print(f"Groq requests in this run: {run['groq_used']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
