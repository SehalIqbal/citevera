"""
B2 report (no model calls, saved answers only), as fixed BEFORE the run in
UPGRADE_PLAN.md section 9: 'cannot tell' = flag, pass-1 labels, all 50 rows and
the 45 rows where both label passes agree, 95% Wilson intervals for accuracy,
paired wins/losses against no_critic, error rows, same-passage share, and
Set B (51 checked rows) next to B2.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\b2_compare.py
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402

Z = 1.96   # 95%


def wilson(right: int, n: int) -> tuple[float, float]:
    """The 95% Wilson score interval for a proportion right / n."""
    if n == 0:
        return (0.0, 0.0)
    p = right / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / (1 + Z * Z / n)
    return round(centre - half, 3), round(centre + half, 3)


def answers(folder: Path, rows: list[dict]) -> dict:
    out = {}
    for system in ev.SYSTEMS:
        out[system] = {}
        for r in rows:
            path = folder / system / f"{r['id']}.json"
            if path.exists():
                out[system][r["id"]] = json.loads(path.read_text(encoding="utf-8"))
    return out


def scored(rows: list[dict], verdicts: dict) -> list[tuple[dict, bool]]:
    """(row, right?) for the rows with a real verdict (no error, not 'not checked')."""
    out = []
    for r in rows:
        a = verdicts.get(r["id"])
        if a and a["verdict"] not in ("error", ev.NOT_CHECKED):
            gold = ev.gold_positive(r["label_person_1"], True)
            out.append((r, gold == ev.predicted_positive(a["verdict"], True)))
    return out


def table(title: str, rows: list[dict], all_answers: dict) -> None:
    print(f"\n### {title}")
    print("| system | n | accuracy | 95% Wilson | precision | recall | F1 | cannot tell | errors |")
    print("|---|---|---|---|---|---|---|---|---|")
    for system, verdicts in all_answers.items():
        m = ev.score(rows, {i: a for i, a in verdicts.items() if i in {r["id"] for r in rows}}, True)
        ok = sum(right for _, right in scored(rows, verdicts))
        low, high = wilson(ok, m["n"])
        print(f"| {system} | {m['n']} | {m['accuracy']} | {low}–{high} | {m['precision']} | "
              f"{m['recall']} | {m['f1']} | {m['cannot_tell_rate']} | {m['errors']} |")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows, _ = ev.read_set_b(ev.SET_B2_FILE, name="set_b2")
    b2 = answers(ev.V1_CACHE.parent / "eval_b2", rows)
    agreed = [r for r in rows if r["label_person_1"] == r["label_person_2"]]
    print(f"B2 rows {len(rows)}, agreed rows {len(agreed)}; answers per system: "
          f"{ {s: len(a) for s, a in b2.items()} }")
    table("B2, all 50 rows ('cannot tell' = flag, pass-1 labels)", rows, b2)
    table(f"B2, the {len(agreed)} rows where both label passes agree", agreed, b2)

    print("\n### same passages as the labellers (B2)")
    for system, verdicts in b2.items():
        compared = [a for a in verdicts.values() if "same_passages" in a]
        if compared:
            print(f"- {system}: {sum(a['same_passages'] for a in compared)} of {len(compared)}")

    print("\n### paired against no_critic (B2, all rows; win = the other system right "
          "and no_critic wrong)")
    base = dict((r["id"], ok) for r, ok in scored(rows, b2["no_critic"]))
    for system, verdicts in b2.items():
        if system == "no_critic":
            continue
        other = dict((r["id"], ok) for r, ok in scored(rows, verdicts))
        both = set(base) & set(other)
        wins = sorted(i for i in both if other[i] and not base[i])
        losses = sorted(i for i in both if base[i] and not other[i])
        print(f"- {system}: on {len(both)} rows, wins {len(wins)} {wins}, losses {len(losses)} {losses}")

    print("\n### error rows (B2; not scored)")
    errors = [(s, i, a.get("problem", "")) for s, v in b2.items() for i, a in v.items()
              if a["verdict"] == "error"]
    print("\n".join(f"- {s} {i}: {p}" for s, i, p in errors) or "- none")

    print("\n### no_critic wrong rows (B2)")
    for r, ok in scored(rows, b2["no_critic"]):
        if not ok:
            print(f"- {r['id']}: gold {r['label_person_1']} (pass 2 {r['label_person_2']}); "
                  f"no_critic {b2['no_critic'][r['id']]['verdict']}")

    set_b, _ = ev.read_set_b()
    flagged = ev.not_checked_reasons(set_b)
    checked = [r for r in set_b if r["id"] not in flagged]
    sb = answers(ev.V1_CACHE, checked)
    print("\n### Set B (51 checked rows) vs B2 (50 rows), accuracy ('cannot tell' = flag)")
    print("| system | Set B n | Set B accuracy (95% Wilson) | B2 n | B2 accuracy (95% Wilson) |")
    print("|---|---|---|---|---|")
    for system in ev.SYSTEMS:
        a_ok, b_ok = scored(checked, sb[system]), scored(rows, b2[system])
        a_n, b_n = len(a_ok), len(b_ok)
        a_r, b_r = sum(ok for _, ok in a_ok), sum(ok for _, ok in b_ok)
        print(f"| {system} | {a_n} | {a_r / a_n:.3f} ({'–'.join(map(str, wilson(a_r, a_n)))}) | "
              f"{b_n} | {b_r / b_n:.3f} ({'–'.join(map(str, wilson(b_r, b_n)))}) |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
