"""
Error analysis, phase 2 comparison (no model calls): the other model's
Judge answers (phase2_<model>.json) against gpt-oss-120b's no_critic
answers on the SAME 60 Set B rows, passages and claim.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\phase2_compare.py openai_gpt-oss-20b
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
name = sys.argv[1]
other = json.loads((HERE / "out" / f"phase2_{name}.json").read_text(encoding="utf-8"))
rows, _ = ev.read_set_b()
rows = [r for r in rows if r["id"] in other]


def ok(gold, verdict):
    return ev.gold_positive(gold, True) == ev.predicted_positive(verdict, True)


base = {r["id"]: json.loads(ev.cache_path("no_critic", r["id"]).read_text(encoding="utf-8"))
        for r in rows}
assert all(b["same_passages"] for b in base.values()), "baseline must use the labellers' passages"
for label, pick in (("gpt-oss-120b (no_critic)", lambda r: base[r["id"]]["verdict"]),
                    (name, lambda r: other[r["id"]]["checked"]["label"] or "error")):
    for drop in (False, True):
        use = [r for r in rows if not (drop and r["id"] in ev.TABLE_FRAGMENT_IDS)]
        gold = [ev.gold_positive(r["label_person_1"], True) for r in use]
        pred = [ev.predicted_positive(pick(r), True) for r in use]
        m = ev.metrics(gold, pred)
        ct = sum(pick(r) == "cannot tell" for r in use)
        print(f"{label}{' (no table rows)' if drop else ''}: n {m['n']}, accuracy {m['accuracy']}, "
              f"precision {m['precision']}, recall {m['recall']}, F1 {m['f1']}, cannot tell {ct}")
base_err = {r["id"] for r in rows if not ok(r["label_person_1"], base[r["id"]]["verdict"])}
new_err = {r["id"] for r in rows if not ok(r["label_person_1"], other[r["id"]]["checked"]["label"])}
print(f"\nbaseline errors {len(base_err)}: {sorted(base_err)}")
print(f"{name} errors {len(new_err)}: {sorted(new_err)}")
print(f"fixed by {name}: {sorted(base_err - new_err)}")
print(f"new errors with {name}: {sorted(new_err - base_err)}")
print(f"errors in both: {sorted(base_err & new_err)}")
agree = sum(base[r["id"]]["verdict"] == other[r["id"]]["checked"]["label"] for r in rows)
print(f"same verdict as 120b: {agree}/{len(rows)}")
changed = {i: (o["raw"]["label"], o["checked"]["label"]) for i, o in other.items()
           if o["raw"]["label"] != o["checked"]["label"]}
print(f"rows where a safety rule changed the raw label: {len(changed)} {changed}")
print(f"rows with a note: { {i: o['notes'] for i, o in other.items() if o['notes']} }")
print(f"methods: { {m: sum(o['raw'].get('method') == m for o in other.values()) for m in ('structured', 'fallback')} }")
for i in sorted(base_err | new_err):
    r = next(x for x in rows if x["id"] == i)
    print(f"  {i}: gold {r['label_person_1']}; 120b {base[i]['verdict']}; {name} "
          f"{other[i]['checked']['label']} (quote: {other[i]['checked']['quote'][:90]!r})")
