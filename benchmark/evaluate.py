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
  python benchmark\\evaluate.py --set b --max-rows 5 (Set B, AI labels; --no-table-fragments)
  python benchmark\\evaluate.py --set c           (the retraction test; no model calls)
  python benchmark\\evaluate.py --set a_claims_both --multi-key --max-calls 150
                                                  (up to 3 Groq keys in turn, see groq_keys.py)
Every result is cached per (system, example id) in backend/data/cache/eval/,
so a run can stop and go on later. A partial run says so on its first line.
"""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend"))

from citecheck import (budget, critic, finder, groq_keys, judge, matcher, openalex,  # noqa: E402
                       retraction_checker, retriever)
from core.config import groq_key_list  # noqa: E402
from citecheck.record import NOT_CHECKED, CitationRecord, MatchedPaper  # noqa: E402

CACHE = ROOT / "backend" / "data" / "cache" / "eval"
# The saved v1 answers. A variant run (--judge-effort, --judge-prompt,
# --rerun-v1) READS them (passages) but writes
# its own answers to a separate folder, so they are never overwritten.
V1_CACHE = CACHE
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


def gold_label(row: dict) -> str:
    """The gold label: Set B keeps it in label_person_1, Set A in label."""
    return row["label_person_1"] if "label_person_1" in row else row["label"]


def gold_positive(label: str, cannot_tell_is_positive: bool) -> bool:
    """Is the gold label a flag? Set A: "wrong (by construction)". Set B:
    "contradicted" and "paper not found"; "cannot tell" is counted both ways,
    with the SAME rule as the system's verdict in the same table."""
    if label in ("wrong (by construction)", "contradicted", "paper not found"):
        return True
    if label == "cannot tell":
        return cannot_tell_is_positive
    return False   # "supported (assumed)" / "supported"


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


def abstract_passages(claim: str, abstract: str) -> list[str]:
    """abstract_only: the abstract passages in their original order (no
    ranking), cut to the same size limits as the full system."""
    passages = [" ".join(p.split()[:retriever.MAX_PASSAGE_WORDS])
                for p in retriever.cut_passages(abstract)]
    while len(passages) > 1 and (retriever.estimated_tokens(claim, passages)
                                 > retriever.MAX_PROMPT_TOKENS):
        passages.pop()
    return passages


def run_system(system: str, row: dict, services: dict) -> dict:
    """One answer: {"verdict", "tokens", ...}. "services" can hold fakes."""
    if is_set_b(row) and system != "full":
        return run_system_b(system, row, services)
    if system == "existence":
        record = CitationRecord(sentence=row["sentence"], reference_text=row["cited_reference"])
        record = services["match"](record)
        return {"verdict": "ok" if record.matched_paper else "could not verify", "tokens": {}}
    if system == "abstract_only":
        passages = abstract_passages(row["sentence"], row["abstract"])
        result = services["decide"](row["sentence"], passages)
        return {"verdict": result["label"] or "error", "tokens": result.get("tokens", {})}
    mode = {"meaning_only": "meaning", "keyword_only": "keyword"}.get(system, "hybrid")
    if system == "full":
        first = cached_or_run("no_critic", row, services)
        if "record" not in first:
            return first          # Set B: no_critic failed (for example another paper matched)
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
        answer = {"verdict": record.verdict or "error", "record": record.model_dump(),
                  "tokens": tokens, "second_round": bool(reason)}
        if "same_passages" in first:
            # Set B: the Critic's second round adds OTHER passages, so only a
            # row without a second round keeps the labellers' passages.
            answer["same_passages"] = first["same_passages"] and not reason
        return answer
    record = services["retrieve"](record_for(row), mode)
    result = services["decide"](judge.claim_for(record), record.passages)
    record.verdict = result["label"] or None
    record.evidence_quote, record.confidence = result.get("quote", ""), result.get("confidence")
    record.notes.extend(result.get("notes", []))   # e.g. "quote dropped", so it can be counted
    record.reason, record.ai_label = result.get("reason", ""), result.get("ai_label", "")
    record.judge_passages = list(record.passages)   # what the Judge saw
    record.status, record.rounds = "judged", 1
    return {"verdict": result["label"] or "error", "record": record.model_dump(),
            "tokens": result.get("tokens", {})}


# ---------------------------------------------------------------------------
# Set B: real citations with AI labels (to_label_labelled.csv)
# ---------------------------------------------------------------------------
# The labellers saw passages from an EARLIER pipeline run, and a Set B row
# keeps only the paper's title, year and DOI. So every system starts like the
# real pipeline: the real Matcher matches the reference again (its web
# answers come from the cache when the same request was made while building
# Set B), and each system then gets its own passages. A row is NOT judged if
# the Matcher now finds a different paper than the one the labellers saw.
# The gold label (label_person_1) is never read here: it is only for scoring.

SET_B_FILE = HERE / "to_label_labelled.csv"
# Set B2, the TEST set (UPGRADE_PLAN.md): read and scored exactly like Set B,
# with its own cache folder (eval_b2/) and results names (set_b2*).
SET_B2_FILE = HERE / "to_label_b2_labelled.csv"
# The 9 table rows, fixed by the team before any Set B result (DECISIONS.md).
# Since U1 this list is ONLY a cross-check: which rows are "not checked" is
# decided by the Finder's rule (not_checked_reasons below).
TABLE_FRAGMENT_IDS = {"B013", "B018", "B025", "B028", "B029", "B032", "B033", "B044", "B060"}
NOT_A_MODEL_GAIN = ("The checked-rows score uses the SAME saved answers on fewer rows. "
                    "When the rule flags exactly the 9 old ids, it equals the old "
                    "--no-table-fragments result. This is NOT a model improvement.")


def not_checked_reasons(rows: list[dict]) -> dict[str, str]:
    """U1: {id: reason} for the rows that the Finder's rule marks as table text
    or a fragment (finder.table_or_fragment on the sentence). These rows are
    "not checked": never counted as correct or wrong."""
    reasons = {}
    for row in rows:
        reason = finder.table_or_fragment(row["sentence"])
        if reason:
            reasons[row["id"]] = reason
    return reasons


def cross_check_line(rows: list[dict], flagged: dict) -> str:
    """Does the rule flag exactly the old TABLE_FRAGMENT_IDS (among these rows)?"""
    old = {row["id"] for row in rows} & TABLE_FRAGMENT_IDS
    if set(flagged) == old:
        return f"Cross-check: the rule flags exactly the {len(old)} old table ids."
    return (f"Cross-check: the rule DIFFERS from the old table ids: only the rule "
            f"{sorted(set(flagged) - old)}, only the old list {sorted(old - set(flagged))}.")


def is_set_b(row: dict) -> bool:
    return "label_person_1" in row


def same_title(a: str, b: str) -> bool:
    """Equal after lower case, keeping only letters and digits."""
    plain = lambda text: "".join(c for c in (text or "").lower() if c.isalnum())  # noqa: E731
    return plain(a) == plain(b)


def read_set_b(path: Path = SET_B_FILE, no_table_fragments: bool = False,
               name: str = "set_b") -> tuple[list[dict], str]:
    """Return (rows, name for the results files). The rows are chosen by id
    only; the gold label is checked to be filled in, never used to choose."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if any(not r["label_person_1"].strip() for r in rows):
        sys.exit(f"{path.name}: some rows have no label_person_1")
    out_name = name
    if no_table_fragments:
        flagged = not_checked_reasons(rows)      # U1: the Finder's rule, not the id list
        print(cross_check_line(rows, flagged))
        rows = [r for r in rows if r["id"] not in flagged]
        out_name += "_no_table_fragments"
    return rows, out_name


def run_system_b(system: str, row: dict, services: dict) -> dict:
    """One answer for one Set B row (every system except "full")."""
    if system != "existence":
        reason = finder.table_or_fragment(row["sentence"])
        if reason:   # U1: table text or a fragment: no Matcher, no Judge, no Groq call
            return {"verdict": NOT_CHECKED, "tokens": {}, "not_checked_reason": reason}
    if system == "no_critic" and "reuse_v1" in services:
        return judge_v1_passages(row, services)
    record = CitationRecord(sentence=row["sentence"], reference_text=row["cited_reference"])
    if row["claim_checked"] != row["sentence"]:
        # The sentence cites several works: the Judge and the Retriever use
        # the same clause the labellers saw (judge.claim_for).
        record.notes.append(finder.MANY_CITATIONS_NOTE)
    record = services["match"](record)
    if system == "existence":
        return {"verdict": "ok" if record.matched_paper else "could not verify", "tokens": {}}
    paper = record.matched_paper
    if paper is None or not same_title(paper.title, row["matched_title"]):
        return {"verdict": "error", "tokens": {},
                "problem": "the Matcher did not find the paper the labellers saw"}
    record.status = "matched"
    claim = row["claim_checked"]
    if system == "abstract_only":
        try:
            abstract = services["abstract"](paper)
        except (budget.BudgetUsedUp, budget.ServiceStopped):
            raise                                     # evaluate() stops the run
        except Exception as error:                    # network: retried in a later run
            return {"verdict": "error", "tokens": {}, "problem": type(error).__name__}
        passages = abstract_passages(claim, abstract) if abstract else []
        result = services["decide"](claim, passages)
        return {"verdict": result["label"] or "error", "tokens": result.get("tokens", {}),
                "same_passages": passages == row["evidence_passages"].split(" || ")}
    mode = {"meaning_only": "meaning", "keyword_only": "keyword"}.get(system, "hybrid")
    record = services["retrieve"](record, mode)
    result = services["decide"](claim, record.passages)
    record.verdict = result["label"] or None
    record.evidence_quote, record.confidence = result.get("quote", ""), result.get("confidence")
    record.notes.extend(result.get("notes", []))   # e.g. "quote dropped", so it can be counted
    record.reason, record.ai_label = result.get("reason", ""), result.get("ai_label", "")
    record.judge_passages = list(record.passages)   # what the Judge saw
    record.status, record.rounds = "judged", 1
    return {"verdict": result["label"] or "error", "record": record.model_dump(),
            "tokens": result.get("tokens", {}),
            "same_passages": record.passages == row["evidence_passages"].split(" || ")}


def judge_v1_passages(row: dict, services: dict) -> dict:
    """U4a: the Judge again on EXACTLY the matched paper and passages of the
    saved v1 no_critic answer, so that only the Judge setting changes.
    No Matcher and no Retriever call. same_passages is copied from v1."""
    saved = services["reuse_v1"](row["id"])
    if not saved or "record" not in saved:
        return {"verdict": "error", "tokens": {}, "problem": "no saved v1 answer to reuse"}
    record = CitationRecord(**saved["record"])
    claim = row["claim_checked"]
    start = time.monotonic()
    result = services["decide"](claim, record.passages)
    seconds = round(time.monotonic() - start, 1)
    record.verdict = result["label"] or None
    record.evidence_quote, record.confidence = result.get("quote", ""), result.get("confidence")
    record.notes.extend(result.get("notes", []))   # e.g. "quote dropped", so it can be counted
    record.reason, record.ai_label = result.get("reason", ""), result.get("ai_label", "")
    record.judge_passages = list(record.passages)   # what the Judge saw
    record.status, record.rounds = "judged", 1
    return {"verdict": result["label"] or "error", "record": record.model_dump(),
            "tokens": result.get("tokens", {}), "seconds": seconds,
            "same_passages": saved["same_passages"]}


def read_v1_answer(example_id: str) -> dict | None:
    """The saved v1 no_critic answer of one row, or None."""
    path = V1_CACHE / "no_critic" / f"{example_id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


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
    "abstract": lambda paper: retriever.get_abstract(paper, openalex.work_by_id),   # Set B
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
    # U1: "not checked" rows are never counted as correct or wrong (and are no error).
    done = [i for i in answers if answers[i]["verdict"] not in ("error", NOT_CHECKED)]
    gold = [gold_positive(gold_label(by_id[i]), cannot_tell_is_positive) for i in done]
    predicted = [predicted_positive(answers[i]["verdict"], cannot_tell_is_positive) for i in done]
    result = metrics(gold, predicted)
    result["cannot_tell_rate"] = ratio(sum(answers[i]["verdict"] == "cannot tell" for i in done),
                                       len(done))
    result["could_not_verify_rate"] = ratio(
        sum(answers[i]["verdict"] == "could not verify" for i in done), len(done))
    result["errors"] = sum(answers[i]["verdict"] == "error" for i in answers)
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
    set_b = bool(rows) and is_set_b(rows[0])
    if set_b:
        lines.extend(set_b_header(rows, "Set B2" if out_name.startswith("set_b2") else "Set B"))
    else:
        lines.append("Set A labels are AUTOMATIC (by construction), not checked by a human.")
    lines.append("")
    for positive in (True, False):
        lines.append(f"### 'cannot tell' counted as {'a flag (positive)' if positive else 'ok (negative)'}")
        if set_b:
            lines.append(CANNOT_TELL_WORDING[positive])
            lines.append("")
        lines.append("| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for system, answers in run["answers"].items():
            m = score(rows, answers, positive)
            cells = [m[k] if m[k] is not None else "n/a" for k in
                     ("n", "accuracy", "precision", "recall", "f1", "cannot_tell_rate",
                      "could_not_verify_rate", "errors")]
            lines.append("| " + " | ".join([system] + [str(c) for c in cells]) + " |")
        lines.append("")
    if set_b:
        lines.extend(agreed_rows_tables(rows, run["answers"]))
        lines.extend(checked_rows_tables(rows, run["answers"]))
        lines.extend(same_passage_tables(rows, run["answers"]))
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
                writer.writerow([system, example_id, gold_label(by_id[example_id]),
                                 answer["verdict"]])
    return text


# The exact sentence under each Set B table (EVALUATION_PLAN.md: "counted both ways").
CANNOT_TELL_WORDING = {
    True: "In this table 'cannot tell' counts as a flag (positive) for BOTH the gold "
          "label and the system's verdict: a gold 'cannot tell' row is a citation to flag.",
    False: "In this table 'cannot tell' counts as ok (negative) for BOTH the gold label "
           "and the system's verdict. Only 'contradicted' and 'paper not found' gold rows "
           "are positive; if there are none, recall and F1 are n/a and accuracy is the "
           "share of citations the system does NOT flag.",
}


def score_table(rows: list[dict], all_answers: dict, positive: bool) -> list[str]:
    """One scores table (one line per system)."""
    lines = ["| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |",
             "|---|---|---|---|---|---|---|---|---|"]
    for system, answers in all_answers.items():
        m = score(rows, answers, positive)
        cells = [m[k] if m[k] is not None else "n/a" for k in
                 ("n", "accuracy", "precision", "recall", "f1", "cannot_tell_rate",
                  "could_not_verify_rate", "errors")]
        lines.append("| " + " | ".join([system] + [str(c) for c in cells]) + " |")
    return lines


def checked_rows_tables(rows: list[dict], all_answers: dict) -> list[str]:
    """U1: Set B scored on the CHECKED rows only. Rows the Finder's rule marks
    as table text or a fragment are "not checked" and never counted as correct
    or wrong. The full tables above stay as they are, to compare with v1-baseline."""
    flagged = not_checked_reasons(rows)
    lines = ["### U1: checked rows only (rows marked 'not checked: table or fragment' left out)",
             f"- rows total {len(rows)}, rows checked {len(rows) - len(flagged)}, "
             f"rows not checked {len(flagged)} {sorted(flagged)}",
             f"- {cross_check_line(rows, flagged)}",
             "- 'Not checked' rows are never counted as correct or wrong.",
             f"- {NOT_A_MODEL_GAIN}",
             ""]
    checked = {system: {i: a for i, a in answers.items() if i not in flagged}
               for system, answers in all_answers.items()}
    for positive in (True, False):
        lines.append(f"#### checked rows only, 'cannot tell' counted as "
                     f"{'a flag (positive)' if positive else 'ok (negative)'}")
        lines.extend(score_table(rows, checked, positive))
        lines.append("")
    return lines


def same_passage_tables(rows: list[dict], all_answers: dict) -> list[str]:
    """Set B: the scores again, but for each system ONLY on the rows where its
    passages equal the passages the labellers saw (where the gold label fits
    best). The row count can differ per system. "existence" has no passages."""
    lines = ["### passages compared with what the labellers saw"]
    subsets = {}
    for system, answers in all_answers.items():
        compared = {i: a for i, a in answers.items() if "same_passages" in a}
        if not compared:
            continue
        subsets[system] = {i: a for i, a in compared.items() if a["same_passages"]}
        lines.append(f"- {system}: same passages as the labellers in "
                     f"{len(subsets[system])} of {len(compared)} examples")
    lines.append("")
    for positive in (True, False):
        lines.append("### only rows with the labellers' passages, 'cannot tell' counted as "
                     f"{'a flag (positive)' if positive else 'ok (negative)'}")
        lines.append("| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |")
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for system, answers in subsets.items():
            m = score(rows, answers, positive)
            cells = [m[k] if m[k] is not None else "n/a" for k in
                     ("n", "accuracy", "precision", "recall", "f1", "cannot_tell_rate",
                      "could_not_verify_rate", "errors")]
            lines.append("| " + " | ".join([system] + [str(c) for c in cells]) + " |")
        lines.append("")
    return lines


def both_passes(rows: list[dict]) -> bool:
    """True when every row has a second label pass (Set B2; Set B has none)."""
    return bool(rows) and all(r.get("label_person_2", "").strip() for r in rows)


def agreed_rows_tables(rows: list[dict], all_answers: dict) -> list[str]:
    """Set B2: the scores again on ONLY the rows where both label passes agree."""
    if not both_passes(rows):
        return []
    agreed = {r["id"] for r in rows if r["label_person_1"] == r["label_person_2"]}
    lines = [f"### rows where both label passes agree ({len(agreed)} of {len(rows)})", ""]
    subset = {system: {i: a for i, a in answers.items() if i in agreed}
              for system, answers in all_answers.items()}
    for positive in (True, False):
        lines.append(f"#### agreed rows only, 'cannot tell' counted as "
                     f"{'a flag (positive)' if positive else 'ok (negative)'}")
        lines.extend(score_table(rows, subset, positive))
        lines.append("")
    return lines


def set_b_header(rows: list[dict], name: str = "Set B") -> list[str]:
    """The lines above the Set B / B2 tables: where the labels come from, and the gold counts."""
    counts = {label: sum(gold_label(r) == label for r in rows)
              for label in ("supported", "cannot tell", "contradicted", "paper not found")}
    if both_passes(rows):
        agree = sum(r["label_person_1"] == r["label_person_2"] for r in rows)
        source = (f"{name} labels are AI labels: two separate AI passes (pass 1 = the working "
                  f"label), agreement {agree}/{len(rows)}. No human check has been done.")
    else:
        source = (f"{name} labels are AI-labelled (one blind AI pass, compared with a second AI "
                  "pass, 90% agreement). No human check has been done.")
    lines = [source, "",
             "Gold labels: " + ", ".join(f"{label} {n}" for label, n in counts.items()) + "."]
    for label in ("contradicted", "paper not found"):
        if counts[label] == 0:
            lines.append(f"Note: {name} has 0 '{label}' rows, so this set cannot measure "
                         f"whether the system finds '{label}' citations.")
    lines.append(f"Gold positives: {sum(gold_positive(gold_label(r), True) for r in rows)} "
                 f"of {len(rows)} when 'cannot tell' is a flag; "
                 f"{sum(gold_positive(gold_label(r), False) for r in rows)} of {len(rows)} "
                 "when it is ok.")
    lines.append("Each system matches and retrieves passages itself; rows where the Matcher "
                 "finds a different paper than the labellers saw are errors (not scored).")
    return lines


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


def variant_name(args) -> str:
    """The name of a Set B variant run ("" = a normal run). It names the separate
    cache folder (eval_<name>) and the results file (set_b_<name>). One at a time."""
    names = [f"effort_{args.judge_effort}" if args.judge_effort else "",
             f"prompt_{args.judge_prompt}" if args.judge_prompt else "",
             "rerun_v1" if args.rerun_v1 else ""]
    names = [name for name in names if name]
    if len(names) > 1:
        sys.exit("use only one of --judge-effort, --judge-prompt, --rerun-v1")
    return names[0] if names else ""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluate the systems on the benchmark.")
    parser.add_argument("--set", choices=list(SET_FILES) + ["b", "b2", "c"], default="a")
    parser.add_argument("--no-pilot", action="store_true",
                        help="leave out rows with in_gate2_pilot = yes")
    parser.add_argument("--no-table-fragments", action="store_true",
                        help="Set B only: leave out the 9 table rows (TABLE_FRAGMENT_IDS)")
    parser.add_argument("--systems", default=",".join(SYSTEMS))
    parser.add_argument("--limit", "--max-rows", dest="limit", type=int, default=0,
                        help="only the first N examples (results file name gets _smoke)")
    parser.add_argument("--max-calls", type=int, default=25, help="Groq calls allowed in this run")
    parser.add_argument("--multi-key", action="store_true",
                        help="use GROQ_API_KEY, GROQ_API_KEY_2, GROQ_API_KEY_3 in turn")
    parser.add_argument("--judge-effort", choices=list(groq_keys.EFFORTS), default="",
                        help="Set B only: the Judge's reasoning effort for THIS run; no_critic "
                             "reuses v1's passages; separate cache and results name")
    parser.add_argument("--judge-prompt", choices=[n for n in judge.PROMPTS if n], default="",
                        help="Set B only: a Judge prompt variant for THIS run (U3b); no_critic "
                             "reuses v1's passages; separate cache and results name")
    parser.add_argument("--rerun-v1", action="store_true",
                        help="Set B only: the default Judge again on v1's passages, to "
                             "measure run-to-run noise; separate cache and results name")
    args = parser.parse_args()
    global CACHE
    services = REAL_SERVICES
    variant = variant_name(args)
    if variant:
        if args.set != "b":
            sys.exit("--judge-effort, --judge-prompt and --rerun-v1 are for Set B only")
        # Process settings only (this process); the defaults in judge.py stay.
        if args.judge_effort:
            os.environ[groq_keys.EFFORT_FLAG] = args.judge_effort
        if args.judge_prompt:
            os.environ[judge.PROMPT_FLAG] = args.judge_prompt
        CACHE = CACHE.parent / f"eval_{variant}"          # never the v1 folder
        services = {**REAL_SERVICES, "reuse_v1": read_v1_answer}
        print(f"variant {variant}: answers in {CACHE.name}/, v1 passages reused")
    if args.multi_key:
        os.environ[groq_keys.FLAG] = "1"   # read by judge.make_llm (only in this process)
        # Only the key NUMBERS are printed, never the keys.
        print("multi-key run with: " + ", ".join(f"key {n}" for n, _ in groq_key_list()))
    if args.set == "c":
        print(evaluate_retraction())
        return 0
    if args.set == "b":
        if args.no_pilot:
            sys.exit("--no-pilot is for Set A only")
        rows, out_name = read_set_b(no_table_fragments=args.no_table_fragments)
    elif args.set == "b2":
        if args.no_pilot:
            sys.exit("--no-pilot is for Set A only")
        CACHE = CACHE.parent / "eval_b2"     # B2 has its own cache folder
        rows, out_name = read_set_b(SET_B2_FILE, args.no_table_fragments, name="set_b2")
    else:
        if args.no_table_fragments:
            sys.exit("--no-table-fragments is for Set B only")
        rows, out_name = select_rows(args.set, args.no_pilot)
    if variant:
        out_name += f"_{variant}"
    if args.limit:
        rows = rows[:args.limit]
        out_name += "_smoke"
    systems = [s for s in args.systems.split(",") if s]
    unknown = set(systems) - set(SYSTEMS)
    if unknown:
        sys.exit(f"unknown systems: {sorted(unknown)}")
    run = evaluate(rows, systems, services, args.max_calls)
    print(report(rows, run, out_name))
    print(f"Groq requests in this run: {run['groq_used']}")
    if args.multi_key:   # totals per key so far (all multi-key runs together)
        for name, counts in budget.summary().get("by_key", {}).items():
            print(f"{name}: {counts['calls']} requests, {counts['tokens']} tokens (all runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
