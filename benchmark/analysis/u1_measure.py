"""
U1 measurement (no model calls, no web calls): how many rows does the Finder's
table/fragment rule (finder.table_or_fragment) flag on the DEVELOPMENT data?
  - Set B (to_label_labelled.csv): all 60 rows, and the 9 table ids;
  - Set A claims (set_a_claims_v2.csv, 98 rows) and all Set A pairs (200 rows).
Set B2 is the test set and is NOT read here.
Every flagged row that is not one of the 9 table ids is printed in full, so a
person can read it and decide if it was wrongly flagged.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\u1_measure.py
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import evaluate as ev  # noqa: E402  (only for the list of the 9 table ids)
from citecheck import finder  # noqa: E402

SETS = [("Set B", HERE.parent / "to_label_labelled.csv"),
        ("Set A claims (v2)", HERE.parent / "set_a_claims_v2.csv"),
        ("Set A all pairs", HERE.parent / "set_a_auto_pairs.csv")]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    for name, path in SETS:
        with open(path, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        flagged = {r["id"]: finder.table_or_fragment(r["sentence"]) for r in rows}
        flagged = {i: reason for i, reason in flagged.items() if reason}
        print(f"\n== {name}: {len(rows)} rows, flagged {len(flagged)}")
        if name == "Set B":
            table = sorted(ev.TABLE_FRAGMENT_IDS)
            caught = [i for i in table if i in flagged]
            print(f"   table ids flagged: {len(caught)} of {len(table)}")
            print(f"   table ids missed: {[i for i in table if i not in flagged]}")
            for i in caught:
                print(f"   {i}: {flagged[i]}")
        others = [r for r in rows if r["id"] in flagged and r["id"] not in ev.TABLE_FRAGMENT_IDS]
        print(f"   flagged rows that are not table ids: {len(others)}")
        for r in others:
            print(f"   --- {r['id']} ({flagged[r['id']]}):\n   {r['sentence']}")
    wider_check()
    return 0


def wider_check() -> None:
    """Every citing sentence the Finder finds in the development papers
    (papers.json), read from the cache only (web requests are blocked).
    The flagged ones are printed (first 230 characters) to be read by a person."""
    import logging
    import build_benchmark as bb
    from citecheck import webcache

    def blocked(*args, **kwargs):
        raise ConnectionError("cache only: web requests are blocked in this script")
    webcache._send = blocked
    logging.getLogger("citecheck").setLevel("CRITICAL")
    total = flagged = 0
    print("\n== All citing sentences of the development papers (papers.json, cache only)")
    for paper in bb.load_papers():
        text = bb.paper_text(paper["arxiv_id"])
        if not text:
            print(f"   {paper['arxiv_id']}: no cached text")
            continue
        sentences = {record.sentence for record in finder.find_citations(text)}
        hits = [(s, finder.table_or_fragment(s)) for s in sorted(sentences)]
        hits = [(s, reason) for s, reason in hits if reason]
        total, flagged = total + len(sentences), flagged + len(hits)
        for sentence, reason in hits:
            print(f"   {paper['arxiv_id']} [{reason}] {sentence[:230]}")
    print(f"   TOTAL: {total} citing sentences, flagged {flagged}")


if __name__ == "__main__":
    sys.exit(main())
