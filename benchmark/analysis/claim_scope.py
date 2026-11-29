"""
Error analysis helper: does the claim the Judge checked (claim_checked) also
hold citation markers of OTHER works? (numbered style only: [n] brackets)
Reads Set B and the saved no_critic answers; no model or web calls.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\claim_scope.py
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402
from citecheck import finder  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
rows, _ = ev.read_set_b()
wrong, total = [], {"own only": [], "other works too": [], "no number": []}
for r in rows:
    own = re.match(r"\s*\[(\d+)\]", r["cited_reference"])
    numbers = set()
    for m in finder.BRACKET.finditer(r["claim_checked"]):
        numbers |= set(finder.read_bracket(m.group(1)) or [])
    if not own:
        group = "no number"
    else:
        group = "other works too" if numbers - {int(own.group(1))} else "own only"
    total[group].append(r["id"])
    verdict = json.loads(ev.cache_path("no_critic", r["id"]).read_text(encoding="utf-8"))["verdict"]
    if ev.gold_positive(r["label_person_1"], True) != ev.predicted_positive(verdict, True):
        wrong.append((r["id"], group))
for group, ids in total.items():
    errs = [i for i, g in wrong if g == group]
    print(f"{group}: {len(ids)} rows, no_critic errors {len(errs)} {errs}")
