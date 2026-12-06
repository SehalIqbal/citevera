"""
Step C: old vs new on the SAVED data only. Network blocked, no Groq call,
read-only (no cache file is written).

1. Matcher: match_record() on every saved reference entry (the files of the
   A4 / Step A / Step B compares) plus the real reference lines in
   check_matcher (test text). "old" = matcher.py at a Git commit, "new" = now.
   EVERY changed result is listed.
2. Quotes: every Judge answer saved by the evaluation runs
   (backend/data/cache/eval*/). The old quote rule (judge.py at the commit) and
   the new one are both run on the same quote and the same passages.
   - kept quotes: is the saved quote still accepted?
   - dropped quotes: would the new rule keep it? (The note keeps only the first
     100 characters of a quote: a longer quote cannot be rechecked.)
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\stepC_compare.py 062e3a6
Writes benchmark/analysis/out/stepC_compare.txt
"""
import ast
import csv
import importlib.util
import json
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import a4_compare  # noqa: E402  (load_before, the data files, the network block)
from a4_compare import BENCH, KEY_FILES, ROOT, matcher, webcache  # noqa: E402
from citecheck import check_matcher, judge, openalex  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402

EVAL_ROOT = ROOT / "backend" / "data" / "cache"
DROPPED = "the Judge's quote is not in the passages: quote dropped ("


def load_old(commit: str, name: str):
    """backend/citecheck/<name>.py as it was at the commit, as a separate module."""
    source = subprocess.run(["git", "show", f"{commit}:backend/citecheck/{name}.py"],
                            cwd=ROOT, capture_output=True, check=True).stdout
    path = Path(tempfile.mkdtemp()) / f"{name}_before.py"
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location(f"{name}_before", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def flags(rec) -> list[str]:
    """The notes that matter for this compare, in short words."""
    found = []
    for note in rec.notes:
        if note.startswith("matched paper: year differs"):
            found.append("YEAR FLAG")
        elif note.startswith("year note:"):
            found.append("year note")
        elif note.startswith("data-source note:"):
            found.append("data-source note")
        elif "belongs to a different paper" in note:
            found.append("ID WARNING (different paper)")
        elif "first author in your reference does not fit" in note:
            found.append("ID WARNING (first author)")
        elif note.startswith("book or non-paper"):
            found.append("BOOK")
    return found


def result_of(module, reference: str) -> dict:
    rec = module.match_record(CitationRecord(sentence="STEP C TEST", reference_text=reference))
    return {"verdict": rec.verdict or "-", "status": rec.status,
            "paper": rec.matched_paper.title[:70] if rec.matched_paper else "(no paper)",
            "arxiv_id": (rec.matched_paper.arxiv_id or "-") if rec.matched_paper else "-",
            "reason": getattr(rec, "unverified_reason", "") or "-", "flags": flags(rec)}


def compare_matcher(before) -> list[str]:
    refs = set()
    for name, column in KEY_FILES.items():
        with open(BENCH / name, encoding="utf-8", newline="") as f:
            refs |= {row[column] for row in csv.DictReader(f) if row[column].strip()}
    real = set(check_matcher.STEP_A_REAL) | {check_matcher.REAL_24}
    lines = [f"MATCHER: {len(refs)} saved reference entries + {len(real - refs)} real test lines"]
    changes, blocked = [], {"old": 0, "new": 0}
    for ref in sorted(refs | real):
        start = len(a4_compare.blocked)
        old = result_of(before, ref)
        blocked["old"] += len(a4_compare.blocked) - start
        start = len(a4_compare.blocked)
        new = result_of(matcher, ref)
        blocked["new"] += len(a4_compare.blocked) - start
        keys = ("verdict", "status", "paper", "arxiv_id", "flags")
        if any(old[k] != new[k] for k in keys) or new["reason"] != "-":
            changes.append((ref, old, new))
    lines.append(f"lookups that were NOT in the cache (blocked): old {blocked['old']}, "
                 f"new {blocked['new']}")
    real_changes = [(r, o, n) for r, o, n in changes
                    if any(o[k] != n[k] for k in ("verdict", "status", "paper", "arxiv_id", "flags"))]
    only_reason = [(r, o, n) for r, o, n in changes if (r, o, n) not in real_changes]
    lines += ["", f"CHANGED RESULTS (verdict, paper, arXiv ID or flags): {len(real_changes)}"]
    for ref, old, new in real_changes:
        lines += [f"- {ref[:160]}",
                  f"    old: {old['verdict']} / {old['status']} / {old['paper']} / arXiv {old['arxiv_id']} / {old['flags']}",
                  f"    new: {new['verdict']} / {new['status']} / {new['paper']} / arXiv {new['arxiv_id']} / {new['flags']} / reason {new['reason']}"]
    counts = {}
    for _, _, new in only_reason:
        counts[new["reason"]] = counts.get(new["reason"], 0) + 1
    lines += ["", f"SAME RESULT, NEW REASON CODE ONLY (C7): {len(only_reason)} "
                  f"({', '.join(f'{k} {v}' for k, v in sorted(counts.items()))})"]
    return lines


def saved_records():
    """(file, record dict) of every evaluation answer that has a record."""
    for path in sorted(EVAL_ROOT.glob("eval*/**/*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        record = data.get("record")
        if isinstance(record, str):
            try:
                record = ast.literal_eval(record)
            except (ValueError, SyntaxError):
                continue
        if isinstance(record, dict) and record.get("passages"):
            yield path.relative_to(EVAL_ROOT), record


def compare_quotes(old_judge) -> list[str]:
    kept_total = dropped_total = cut = 0
    kept_lost, dropped_now_kept, dropped_still, short_skipped = [], [], 0, []
    old_rejects_new_accepts = []
    for path, record in saved_records():
        passages = record["passages"]
        quote = record.get("evidence_quote") or ""
        if quote:
            kept_total += 1
            pieces = [p for p in judge.plain(quote).split("...") if p.strip(judge.SEGMENT_EDGES)]
            short = [p for p in pieces if len(p.strip(judge.SEGMENT_EDGES)) < judge.MIN_SEGMENT_CHARS]
            if short:
                short_skipped.append((path, quote, short))
            if old_judge.quote_is_real(quote, passages) and not judge.quote_is_real(quote, passages):
                kept_lost.append((path, quote, judge.quote_problem(quote, passages)))
            if not old_judge.quote_is_real(quote, passages) and judge.quote_is_real(quote, passages):
                old_rejects_new_accepts.append(path)
        for note in record.get("notes", []):
            if not note.startswith(DROPPED):
                continue
            # A dropped quote in round 1 is checked only if the passages are still
            # the round-1 passages (the Critic did not replace them).
            if record.get("rounds") == 2 and not any("kept the first answer" in n
                                                     for n in record.get("notes", [])):
                continue
            dropped_total += 1
            text = note[len(DROPPED):]
            try:
                dropped = ast.literal_eval(text.rsplit(")", 1)[0].split(";")[0])
            except (ValueError, SyntaxError):
                continue
            if len(dropped) >= 100:
                cut += 1
                continue
            if judge.quote_is_real(dropped, passages):
                dropped_now_kept.append((path, dropped, record.get("verdict"),
                                         record.get("confidence"),
                                         any("'contradicted' without" in n for n in record["notes"])))
            else:
                dropped_still += 1
    lines = ["", f"QUOTES: {kept_total} kept quotes, {dropped_total} dropped quotes in the saved "
                 "evaluation answers (same quote, same passages, old rule vs new rule)",
             f"kept quotes the NEW rule would drop (WORSE?): {len(kept_lost)}"]
    for path, quote, problem in kept_lost:
        lines += [f"- {path}: {quote[:120]!r}", f"    new rule: {problem}"]
    lines.append(f"saved quotes the OLD rule (062e3a6) would drop but the NEW rule keeps: "
                 f"{len(old_rejects_new_accepts)}")
    lines.append(f"kept quotes with a part under {judge.MIN_SEGMENT_CHARS} characters that the "
                 f"new rule does NOT check (the looser side): {len(short_skipped)}")
    for path, quote, short in short_skipped:
        lines += [f"- {path}: {quote[:140]!r}", f"    not checked: {short}"]
    lines.append(f"dropped quotes the new rule would KEEP: {len(dropped_now_kept)} "
                 f"(still dropped: {dropped_still}; cannot recheck, cut at 100 characters: {cut})")
    for path, quote, verdict, confidence, was_contradicted in dropped_now_kept:
        effect = ("was 'contradicted', made 'cannot tell'; would stay 'contradicted'"
                  if was_contradicted else f"verdict {verdict} stays; confidence {confidence} "
                                            "would be one step higher")
        lines += [f"- {path}: {quote[:140]!r}", f"    effect: {effect}"]
    return lines


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("CRITICAL")
    webcache._send = a4_compare.no_network
    openalex._send = lambda url: a4_compare.no_network("openalex", url)
    openalex.save_work = lambda work: None   # read-only: accept() must not save a work
    commit = sys.argv[1]
    lines = compare_matcher(a4_compare.load_before(commit))
    lines += compare_quotes(load_old(commit, "judge"))
    out = HERE / "out" / "stepC_compare.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
