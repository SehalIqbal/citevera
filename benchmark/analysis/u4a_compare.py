"""
U4a comparison (no model calls): Judge reasoning effort "high" against the
saved v1 no_critic answers on Set B (development set only).
"cannot tell" counts as a flag. The decision rule was fixed BEFORE the run
(UPGRADE_PLAN.md section 5): adopt "high" only if wins - losses >= 4 on the
51 checked rows AND tokens per row <= 2x v1.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\u4a_compare.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402

EFFORT = "high"
MIN_NET_WINS = 4      # fixed before the run
MAX_COST_RATIO = 2.0  # fixed before the run


def load(folder: Path, example_id: str) -> dict | None:
    path = folder / "no_critic" / f"{example_id}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def right(row: dict, verdict: str) -> bool:
    return ev.gold_positive(row["label_person_1"], True) == ev.predicted_positive(verdict, True)


def tokens(answer: dict) -> int:
    t = answer.get("tokens") or {}
    return t.get("input", 0) + t.get("output", 0)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows, _ = ev.read_set_b()
    flagged = ev.not_checked_reasons(rows)
    v1 = {r["id"]: load(ev.V1_CACHE, r["id"]) for r in rows}
    high = {r["id"]: load(ev.V1_CACHE.parent / f"eval_effort_{EFFORT}", r["id"]) for r in rows}
    checked = [r for r in rows if r["id"] not in flagged]
    missing = [r["id"] for r in checked if not high[r["id"]] or high[r["id"]]["verdict"] == "error"]
    print(f"rows: total {len(rows)}, checked {len(checked)}, not checked {len(flagged)}; "
          f"high missing or error on checked rows: {missing}")
    use = [r for r in checked if r["id"] not in missing]

    def scores(pick, subset):
        gold = [ev.gold_positive(r["label_person_1"], True) for r in subset]
        pred = [ev.predicted_positive(pick(r), True) for r in subset]
        return ev.metrics(gold, pred)

    # On 60 rows, "high" has no Judge answer for the 9 not-checked rows (U1), so
    # those 9 keep the v1 answer for BOTH systems (the difference is on the 51).
    def high_60(r):
        return v1[r["id"]]["verdict"] if r["id"] in flagged else high[r["id"]]["verdict"]
    table = [("v1 no_critic", "checked", scores(lambda r: v1[r["id"]]["verdict"], use)),
             (f"effort {EFFORT}", "checked", scores(lambda r: high[r["id"]]["verdict"], use)),
             ("v1 no_critic", "all 60", scores(lambda r: v1[r["id"]]["verdict"], rows)),
             (f"effort {EFFORT}", "all 60 (9 rows = v1)", scores(high_60, rows))]
    print("\n| system | rows | n | accuracy | precision | recall | F1 |")
    print("|---|---|---|---|---|---|---|")
    for name, which, m in table:
        print(f"| {name} | {which} | {m['n']} | {m['accuracy']} | {m['precision']} | "
              f"{m['recall']} | {m['f1']} |")

    wins = [r for r in use if right(r, high[r["id"]]["verdict"]) and not right(r, v1[r["id"]]["verdict"])]
    losses = [r for r in use if right(r, v1[r["id"]]["verdict"]) and not right(r, high[r["id"]]["verdict"])]
    changed = [r for r in use if high[r["id"]]["verdict"] != v1[r["id"]]["verdict"]]
    print(f"\npaired (checked rows): high right & v1 wrong {len(wins)}, "
          f"v1 right & high wrong {len(losses)}, net {len(wins) - len(losses)}")
    print(f"changed verdicts: {len(changed)} of {len(use)}")
    for r in changed:
        a, b = v1[r["id"]]["verdict"], high[r["id"]]["verdict"]
        mark = "WIN" if r in wins else "LOSS" if r in losses else "same score"
        print(f"  {r['id']}: gold {r['label_person_1']}; v1 {a} -> high {b} ({mark})")

    v1_tokens = sum(tokens(v1[r["id"]]) for r in use) / len(use)
    high_tokens = sum(tokens(high[r["id"]]) for r in use) / len(use)
    out_v1 = sum((v1[r["id"]].get("tokens") or {}).get("output", 0) for r in use) / len(use)
    out_high = sum((high[r["id"]].get("tokens") or {}).get("output", 0) for r in use) / len(use)
    ratio = high_tokens / v1_tokens if v1_tokens else float("inf")
    seconds = [high[r["id"]].get("seconds") for r in use if high[r["id"]].get("seconds") is not None]
    same = sum(bool(high[r["id"]].get("same_passages")) for r in use)
    print(f"\ntokens per row (input+output): v1 {v1_tokens:.0f}, high {high_tokens:.0f}, "
          f"ratio {ratio:.2f}x (output only: v1 {out_v1:.0f}, high {out_high:.0f})")
    if seconds:
        print(f"high: Judge seconds per row: mean {sum(seconds) / len(seconds):.1f}, "
              f"max {max(seconds):.1f} (v1 time per row was not saved)")
    print(f"same passages as the labellers (copied from v1): {same} of {len(use)}")
    passes = len(wins) - len(losses) >= MIN_NET_WINS and ratio <= MAX_COST_RATIO
    print(f"\nDECISION (rule fixed before the run): net wins {len(wins) - len(losses)} "
          f"(need >= {MIN_NET_WINS}), cost {ratio:.2f}x (need <= {MAX_COST_RATIO}x) -> "
          f"{'ADOPT high' if passes else 'KEEP the default'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
