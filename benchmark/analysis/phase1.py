"""
Error analysis, phase 1: measured facts from SAVED results only.

No Groq calls and no web requests: it reads
  - benchmark/to_label_labelled.csv (Set B rows and AI labels)
  - benchmark/set_a_claims_v2.csv (Set A, a_claims_both = agree yes)
  - backend/data/cache/eval/<system>/<id>.json (the saved answers)
  - backend/data/cache/crossref/ (saved Crossref answers, retraction part only)
Any real web request is blocked (webcache._send raises NotCached), so the
retraction part reports "not in cache" instead of asking Crossref.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\phase1.py
Writes benchmark/analysis/out/phase1.txt and phase1_rows.json.
"""
import json
import random
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH.parent / "backend"))

import evaluate as ev  # noqa: E402  (the evaluation code itself: same scoring rules)
import requests  # noqa: E402
from citecheck import retraction_checker, webcache  # noqa: E402
from citecheck.record import CitationRecord, MatchedPaper  # noqa: E402

OUT = HERE / "out"
SURVEY = "2303.18223"          # the paper_id that most Set B rows come from
LINES = []


def say(text: str = "") -> None:
    LINES.append(text)


def cached(system: str, example_id: str):
    path = ev.cache_path(system, example_id)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def correct(gold: str, verdict: str) -> bool:
    """Same rule as the main table: 'cannot tell' counted as a flag."""
    return ev.gold_positive(gold, True) == ev.predicted_positive(verdict, True)


def acc(pairs) -> str:
    pairs = list(pairs)
    if not pairs:
        return "n/a (0 rows)"
    right = sum(correct(g, v) for g, v in pairs)
    return f"{right}/{len(pairs)} = {right / len(pairs):.3f}"


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def squash(text: str) -> str:
    return "".join(words(text))


# ---------------------------------------------------------------------------
rows_b, _ = ev.read_set_b()
rows_a, _ = ev.select_rows("a_claims_both")
by_b = {r["id"]: r for r in rows_b}
systems = ["abstract_only", "no_critic", "full", "meaning_only", "keyword_only"]
ans_b = {s: {r["id"]: cached(s, r["id"]) for r in rows_b} for s in systems + ["existence"]}
ans_a = {s: {r["id"]: cached(s, r["id"]) for r in rows_a} for s in systems + ["existence"]}
missing = [(s, i) for s in ans_b for i, a in ans_b[s].items() if a is None]
missing += [(s, i) for s in ans_a for i, a in ans_a[s].items() if a is None]
say(f"rows: Set B {len(rows_b)}, Set A a_claims_both {len(rows_a)}; missing cached answers: {missing}")
nc = {i: ans_b["no_critic"][i]["verdict"] for i in by_b}

# 1. Finder -----------------------------------------------------------------
say("\n## 1. Finder (Set B)")
multi = {i for i, r in by_b.items() if r["claim_checked"] != r["sentence"]}
table = ev.TABLE_FRAGMENT_IDS
say(f"claim_checked differs from sentence (narrowed clause): {len(multi)} rows: {sorted(multi)}")
say(f"table/fragment rows (TABLE_FRAGMENT_IDS): {len(table)}: {sorted(table)}")
say(f"overlap narrowed AND table: {sorted(multi & table)}")
groups = {"narrowed": multi, "whole sentence": set(by_b) - multi,
          "table/fragment": table, "not table": set(by_b) - table}
for name, ids in groups.items():
    say(f"no_critic accuracy, {name}: {acc((by_b[i]['label_person_1'], nc[i]) for i in ids)}")

# 2. Matcher ----------------------------------------------------------------
say("\n## 2. Matcher (Set B)")
no_doi, arxiv_doi, poor = [], [], []
for i, r in by_b.items():
    rec = ans_b["no_critic"][i]["record"]["matched_paper"]
    doi = (rec.get("doi") or "").lower()
    if not doi:
        no_doi.append(i)
    elif doi.startswith("10.48550/arxiv."):
        arxiv_doi.append(i)
    title_words = [w for w in words(rec["title"]) if len(w) > 2]
    ref_words = set(words(r["cited_reference"]))
    overlap = sum(w in ref_words for w in title_words) / max(1, len(title_words))
    inside = squash(rec["title"]) in squash(r["cited_reference"])
    if not inside:
        poor.append((i, round(overlap, 2), rec["title"], r["cited_reference"][:160]))
say(f"matched title is NOT a substring of cited_reference (after lower case, letters/digits only): {len(poor)}")
for p in poor:
    say(f"  {p[0]} overlap={p[1]} | matched: {p[2]} | ref: {p[3]}")
say(f"matched paper has no DOI: {len(no_doi)} {no_doi}")
say(f"matched paper has an arXiv DOI (10.48550/arxiv.*): {len(arxiv_doi)}")
same_as_labellers = sum(ev.same_title(ans_b['no_critic'][i]['record']['matched_paper']['title'],
                                      by_b[i]['matched_title']) for i in by_b)
say(f"no_critic matched title == labellers' matched_title: {same_as_labellers}/60")

# 3. Retriever --------------------------------------------------------------
say("\n## 3. Retriever (Set B): rows where a system's verdict differs from no_critic")
for s in ["abstract_only", "full", "meaning_only", "keyword_only"]:
    diff = [i for i in by_b if ans_b[s][i]["verdict"] != nc[i]]
    sys_right = [i for i in diff if correct(by_b[i]["label_person_1"], ans_b[s][i]["verdict"])
                 and not correct(by_b[i]["label_person_1"], nc[i])]
    nc_right = [i for i in diff if correct(by_b[i]["label_person_1"], nc[i])
                and not correct(by_b[i]["label_person_1"], ans_b[s][i]["verdict"])]
    say(f"{s}: differs in {len(diff)}; only {s} matches gold: {len(sys_right)} {sys_right}; "
        f"only no_critic matches gold: {len(nc_right)} {nc_right}; "
        f"neither/both: {len(diff) - len(sys_right) - len(nc_right)}")

# 4. Judge ------------------------------------------------------------------
say("\n## 4. Judge: no_critic errors on Set B ('cannot tell' = flag)")
errors = [i for i in by_b if not correct(by_b[i]["label_person_1"], nc[i])]
say(f"errors: {len(errors)}")
error_rows = []
for i in errors:
    rec = ans_b["no_critic"][i]["record"]
    item = {"id": i, "gold": by_b[i]["label_person_1"], "verdict": nc[i],
            "confidence": rec.get("confidence"), "quote": rec.get("evidence_quote"),
            "judge_notes": [n for n in rec.get("notes", []) if "Judge" in n or "quote" in n],
            "label_note": by_b[i]["notes"], "claim": by_b[i]["claim_checked"],
            "narrowed": i in multi, "table": i in table,
            "source": by_b[i]["paper_id"]}
    error_rows.append(item)
    say(json.dumps(item, ensure_ascii=False))

say("\n## 4b. Where 'cannot tell' comes from (records saved in the cache)")
RULE = "changed to cannot tell"
NOPASS = "no passages of the cited paper"
for set_name, answers in (("Set B", ans_b), ("Set A", ans_a)):
    for s in ["no_critic", "full", "meaning_only", "keyword_only"]:
        ct = [a for a in answers[s].values() if a["verdict"] == "cannot tell"]
        rule = sum(any(RULE in n for n in a["record"]["notes"]) for a in ct)
        nopass = sum(any(NOPASS in n for n in a["record"]["notes"]) for a in ct)
        dropped = sum(any("quote is not in the passages" in n for n in a["record"]["notes"])
                      for a in answers[s].values())
        fallback = sum(any("plain-text fallback" in n for n in a["record"]["notes"])
                       for a in answers[s].values())
        say(f"{set_name} {s}: cannot tell {len(ct)}; from the contradicted->cannot tell rule {rule}; "
            f"from 'no passages' (no model call) {nopass}; from the model itself {len(ct) - rule - nopass}; "
            f"quotes dropped (any verdict) {dropped}; plain-text fallback used {fallback}")
say("abstract_only answers keep only verdict+tokens (no record, no notes): source of its 'cannot tell' NOT kept.")

# 5. Critic -----------------------------------------------------------------
say("\n## 5. Critic: full vs no_critic")
for set_name, rows, answers, gold_key in (("Set B", rows_b, ans_b, "label_person_1"),
                                          ("Set A", rows_a, ans_a, "label")):
    second = [r["id"] for r in rows if answers["full"][r["id"]].get("second_round")]
    changed = [r["id"] for r in rows
               if answers["full"][r["id"]]["verdict"] != answers["no_critic"][r["id"]]["verdict"]]
    to_right = [i for i in changed if correct(next(r[gold_key] for r in rows if r["id"] == i),
                                              answers["full"][i]["verdict"])]
    kinds = {}
    for i in changed:
        key = f"{answers['no_critic'][i]['verdict']} -> {answers['full'][i]['verdict']}"
        kinds[key] = kinds.get(key, 0) + 1
    say(f"{set_name}: second round run {len(second)}/{len(rows)}; verdict changed {len(changed)}; "
        f"changed to correct {len(to_right)} {to_right}; changed to wrong "
        f"{len(changed) - len(to_right)} {[i for i in changed if i not in to_right]}; kinds {kinds}")

# 6. Retraction Checker (cache only) ----------------------------------------
say("\n## 6. Retraction Checker (Crossref answers from the cache only)")


class NotCached(requests.ConnectionError):
    pass


def blocked(*args, **kwargs):
    raise NotCached("not in cache (phase 1 makes no web requests)")


webcache._send = blocked
for set_name, rows, answers in (("Set A", rows_a, ans_a), ("Set B", rows_b, ans_b)):
    counts = {"with DOI": 0, "arXiv DOI": 0, "no DOI": 0, "checked": 0, "retracted": 0,
              "not checked: not in cache": 0, "not checked: other": 0}
    for r in rows:
        paper = MatchedPaper(**answers["no_critic"][r["id"]]["record"]["matched_paper"])
        doi = (paper.doi or "").lower()
        counts["no DOI" if not doi else "arXiv DOI" if doi.startswith("10.48550/arxiv.") else "with DOI"] += 1
        record = retraction_checker.check_record(CitationRecord(sentence="-", reference_text="-",
                                                                matched_paper=paper))
        if record.retracted is None:
            why = " ".join(record.notes)
            counts["not checked: not in cache" if "RequestException" in why or "ConnectionError" in why
                   or "NotCached" in why else "not checked: other"] += 1
        else:
            counts["checked"] += 1
            counts["retracted"] += int(record.retracted)
    cnv = sum(answers[s][r["id"]]["verdict"] == "could not verify" for s in answers for r in rows)
    say(f"{set_name}: {counts}; 'could not verify' verdicts over all systems: {cnv}")
say("Note: the evaluated systems never call the Retraction Checker; these counts are a separate cache-only replay.")

# 7. Slices -----------------------------------------------------------------
say("\n## 7. Slices of no_critic accuracy (Set B)")
say(f"source {SURVEY}: {acc((r['label_person_1'], nc[r['id']]) for r in rows_b if r['paper_id'] == SURVEY)}")
say(f"other sources: {acc((r['label_person_1'], nc[r['id']]) for r in rows_b if r['paper_id'] != SURVEY)}")
say(f"source papers: { {p: sum(r['paper_id'] == p for r in rows_b) for p in sorted({r['paper_id'] for r in rows_b})} }")
lengths = {r["id"]: len(r["claim_checked"].split()) for r in rows_b}
median = statistics.median(lengths.values())
say(f"claim length (words): median {median}, min {min(lengths.values())}, max {max(lengths.values())}")
say(f"claim <= median: {acc((by_b[i]['label_person_1'], nc[i]) for i in by_b if lengths[i] <= median)}")
say(f"claim > median: {acc((by_b[i]['label_person_1'], nc[i]) for i in by_b if lengths[i] > median)}")
say(f"multi-citation (narrowed): {acc((by_b[i]['label_person_1'], nc[i]) for i in multi)}")
say(f"single citation: {acc((by_b[i]['label_person_1'], nc[i]) for i in set(by_b) - multi)}")
for g in ("supported", "cannot tell"):
    say(f"gold {g}: {acc((by_b[i]['label_person_1'], nc[i]) for i in by_b if by_b[i]['label_person_1'] == g)}")

# 8. Set A false alarms (sample for reading) ---------------------------------
say("\n## 8. Set A: no_critic false alarms (gold supported (assumed), flagged)")
by_a = {r["id"]: r for r in rows_a}
false_alarms = sorted(i for i, r in by_a.items() if r["label"].startswith("supported")
                      and ev.predicted_positive(ans_a["no_critic"][i]["verdict"], True))
say(f"false alarms: {len(false_alarms)}")
sample = sorted(random.Random(0).sample(false_alarms, min(10, len(false_alarms))))
say(f"sample (random.Random(0), 10): {sample}")
sample_rows = [{"id": i, "verdict": ans_a["no_critic"][i]["verdict"], "sentence": by_a[i]["sentence"],
                "cited_reference": by_a[i]["cited_reference"][:200],
                "abstract_title": by_a[i]["abstract_paper_title"], "abstract": by_a[i]["abstract"],
                "passages": ans_a["no_critic"][i]["record"]["passages"]} for i in sample]

OUT.mkdir(exist_ok=True)
(OUT / "phase1.txt").write_text("\n".join(LINES) + "\n", encoding="utf-8")
(OUT / "phase1_rows.json").write_text(json.dumps({"errors_b": error_rows, "set_a_sample": sample_rows},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(LINES))
