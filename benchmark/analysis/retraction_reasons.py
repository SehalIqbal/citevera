"""
Error analysis helper: WHY the Retraction Checker could not check a row,
replayed from the Crossref cache only (no web requests, like phase1.py).
Also counts the DOIs in the Set B CSV (matched_doi) and in the Set A rows.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\retraction_reasons.py
"""
import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402
import requests  # noqa: E402
from citecheck import retraction_checker, webcache  # noqa: E402
from citecheck.record import CitationRecord, MatchedPaper  # noqa: E402


def blocked(*args, **kwargs):
    raise requests.ConnectionError("not in cache")


webcache._send = blocked          # no real web request can be sent
sys.stdout.reconfigure(encoding="utf-8")
rows_b, _ = ev.read_set_b()
rows_a, _ = ev.select_rows("a_claims_both")
print("Set B CSV matched_doi filled:", sum(bool(r["matched_doi"].strip()) for r in rows_b), "of", len(rows_b))
print("Set A abstract_paper_doi filled:", sum(bool(r["abstract_paper_doi"].strip()) for r in rows_a), "of", len(rows_a))
for name, rows in (("Set A", rows_a), ("Set B", rows_b)):
    reasons = collections.Counter()
    for r in rows:
        answer = json.loads(ev.cache_path("no_critic", r["id"]).read_text(encoding="utf-8"))
        paper = MatchedPaper(**answer["record"]["matched_paper"])
        record = retraction_checker.check_record(
            CitationRecord(sentence="-", reference_text="-", matched_paper=paper))
        if record.retracted is None:
            note = [n for n in record.notes if n.startswith("retraction not checked")][-1]
            reasons[re.sub(r"10\.\S+", "<doi>", note)] += 1
        else:
            reasons[f"checked, retracted={record.retracted}"] += 1
    print(f"\n{name}:")
    for reason, count in reasons.most_common():
        print(f"  {count:3d}  {reason}")
