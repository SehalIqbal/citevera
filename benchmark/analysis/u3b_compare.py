"""
U3b comparison (no model calls): Judge prompt variant J2 ("scope") against the
saved v1 no_critic answers on the 51 checked Set B rows (development set only),
plus the run-to-run NOISE: v1 run again with the default prompt (rerun_v1).
"cannot tell" counts as a flag. The decision rule was fixed BEFORE the run
(UPGRADE_PLAN.md section 6): adopt J2 only if wins - losses >= 4 AND recall
>= 0.85 AND tokens per row <= 1.5x v1.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\u3b_compare.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402
from u4a_compare import load, right, tokens  # noqa: E402  (same helpers as U4a)

MIN_NET_WINS = 4       # fixed before the run
MIN_RECALL = 0.85      # fixed before the run
MAX_COST_RATIO = 1.5   # fixed before the run


def answers(folder_name: str, rows: list[dict]) -> dict:
    folder = ev.V1_CACHE if folder_name == "eval" else ev.V1_CACHE.parent / folder_name
    return {r["id"]: load(folder, r["id"]) for r in rows}


def scores(rows: list[dict], verdicts: dict) -> dict:
    gold = [ev.gold_positive(r["label_person_1"], True) for r in rows]
    pred = [ev.predicted_positive(verdicts[r["id"]]["verdict"], True) for r in rows]
    return ev.metrics(gold, pred)


def paired(rows: list[dict], old: dict, new: dict, show: bool) -> tuple[int, int, int]:
    """(wins, losses, changed verdicts) of new against old; prints changed rows."""
    wins = losses = changed = 0
    for r in rows:
        a, b = old[r["id"]]["verdict"], new[r["id"]]["verdict"]
        if a == b:
            continue
        changed += 1
        win = right(r, b) and not right(r, a)
        loss = right(r, a) and not right(r, b)
        wins, losses = wins + win, losses + loss
        if show:
            mark = "WIN" if win else "LOSS" if loss else "same score"
            print(f"  {r['id']}: gold {r['label_person_1']}; v1 {a} -> {b} ({mark})")
    return wins, losses, changed


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows, _ = ev.read_set_b()
    flagged = ev.not_checked_reasons(rows)
    checked = [r for r in rows if r["id"] not in flagged]
    v1, rerun, j2 = (answers(name, checked) for name in ("eval", "eval_rerun_v1", "eval_prompt_scope"))
    bad = {name: [r["id"] for r in checked if not a[r["id"]] or a[r["id"]]["verdict"] == "error"]
           for name, a in (("rerun_v1", rerun), ("J2", j2))}
    print(f"checked rows {len(checked)}; missing or error: {bad}")
    use = [r for r in checked if not any(r["id"] in ids for ids in bad.values())]

    print("\n| system | n | accuracy | precision | recall | F1 |")
    print("|---|---|---|---|---|---|")
    for name, a in (("v1 no_critic (saved)", v1), ("v1 re-run (noise)", rerun), ("J2 scope", j2)):
        m = scores(use, a)
        print(f"| {name} | {m['n']} | {m['accuracy']} | {m['precision']} | {m['recall']} | {m['f1']} |")

    print("\nNOISE: v1 re-run against saved v1 (same prompt, same passages):")
    n_wins, n_losses, n_changed = paired(use, v1, rerun, show=True)
    print(f"  noise: {n_changed} of {len(use)} verdicts differ; right/wrong changed "
          f"{n_wins + n_losses} (better {n_wins}, worse {n_losses})")

    print("\nJ2 against saved v1:")
    wins, losses, changed = paired(use, v1, j2, show=True)
    print(f"  changed {changed} of {len(use)}; wins {wins}, losses {losses}, net {wins - losses}")

    v1_tok = sum(tokens(v1[r["id"]]) for r in use) / len(use)
    j2_tok = sum(tokens(j2[r["id"]]) for r in use) / len(use)
    rerun_tok = sum(tokens(rerun[r["id"]]) for r in use) / len(use)
    ratio = j2_tok / v1_tok if v1_tok else float("inf")
    print(f"\ntokens per row: v1 {v1_tok:.0f}, v1 re-run {rerun_tok:.0f}, J2 {j2_tok:.0f} "
          f"(J2 / v1 = {ratio:.2f}x)")
    same = sum(bool(j2[r["id"]].get("same_passages")) for r in use)
    print(f"same passages as the labellers (copied from v1): {same} of {len(use)}")

    recall = scores(use, j2)["recall"]
    passes = (wins - losses >= MIN_NET_WINS and recall is not None and recall >= MIN_RECALL
              and ratio <= MAX_COST_RATIO)
    print(f"\nDECISION (rule fixed before the run): net {wins - losses} (need >= {MIN_NET_WINS}), "
          f"recall {recall} (need >= {MIN_RECALL}), cost {ratio:.2f}x (need <= {MAX_COST_RATIO}x) "
          f"-> {'ADOPT J2' if passes else 'KEEP the default prompt'}")
    print(f"For scale: the noise alone changed {n_changed} verdicts ({n_wins + n_losses} right/wrong).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
