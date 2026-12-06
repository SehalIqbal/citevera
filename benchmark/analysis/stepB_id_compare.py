"""
Step B: match_record() before and after, on every saved reference entry that
contains an arXiv ID. "before" is backend/citecheck/matcher.py at a Git commit;
"after" is the current one. CACHE ONLY: the network is blocked, so a lookup that
is not saved fails the same way in both runs and counts as "not in cache".
No Groq. Read-only (no cache file is written).
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\stepB_id_compare.py 8666936
Writes benchmark/analysis/out/stepB_ids.txt
"""
import csv
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import a4_compare  # noqa: E402  (load_before, the data files, the network block)
from a4_compare import BENCH, KEY_FILES, matcher, webcache  # noqa: E402
from citecheck import openalex, sources  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402

lookups = []   # (source, outcome) of every arXiv-ID lookup in the "after" run


def counted(name, function):
    def lookup(arxiv_id):
        try:
            work = function(arxiv_id)
        except Exception:
            lookups.append((name, "not in cache"))
            raise
        lookups.append((name, "found" if work else "nothing"))
        return work
    return lookup


def result_of(module, reference: str) -> tuple:
    rec = module.match_record(CitationRecord(sentence="STEP B TEST", reference_text=reference))
    return (rec.status, rec.matched_paper.title if rec.matched_paper else "",
            [n for n in rec.notes if "arXiv ID" in n])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("CRITICAL")
    webcache._send = a4_compare.no_network
    openalex._send = lambda url: a4_compare.no_network("openalex", url)
    before = a4_compare.load_before(sys.argv[1])
    sources.OPENALEX[1]["arxiv_id"] = counted("openalex", sources.OPENALEX[1]["arxiv_id"])
    sources.ARXIV_SOURCE[1]["arxiv_id"] = counted("arxiv", sources.ARXIV_SOURCE[1]["arxiv_id"])
    refs = set()
    for name, column in KEY_FILES.items():
        with open(BENCH / name, encoding="utf-8", newline="") as f:
            refs |= {row[column] for row in csv.DictReader(f) if row[column].strip()}
    with_id = sorted(r for r in refs if matcher.arxiv_id_in(r))
    by_id = [r for r in with_id if not matcher.find_doi(r)]
    lines = [f"unique reference entries: {len(refs)}",
             f"with an arXiv ID: {len(with_id)}; looked up by ID now (no DOI in the entry): {len(by_id)}"]
    changes, notes = [], []
    for ref in with_id:
        old, new = result_of(before, ref), result_of(matcher, ref)
        if new[2]:
            notes.append((ref, new[2]))
        if old[:2] != new[:2]:
            changes.append((ref, old, new))
    outcome = {}
    for name, result in lookups:
        outcome[(name, result)] = outcome.get((name, result), 0) + 1
    lines.append("ID lookups in the after run: " + ", ".join(
        f"{name} {result} {count}" for (name, result), count in sorted(outcome.items())))
    lines.append(f"matched by the arXiv ID: {sum('matched by' in n[0] for _, n in notes)}; "
                 f"rejected as a different paper: {sum("different paper" in n[0] for _, n in notes)}; rejected for the first author: {sum("does not fit" in n[0] for _, n in notes)}")
    lines += ["", f"CHANGED RESULTS: {len(changes)}"]
    for ref, old, new in changes:
        lines += [f"- {ref[:170]}", f"    before: {old[0]}, {old[1] or '(no paper)'}",
                  f"    after:  {new[0]}, {new[1] or '(no paper)'}  {new[2]}"]
    rejected = [(r, n) for r, n in notes if "matched by" not in n[0]]
    if rejected:
        lines += ["", "REJECTED BY ID (for review):"]
        lines += [f"- {r[:120]}\n    {n[0]}" for r, n in rejected]
    out = HERE / "out" / "stepB_ids.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
