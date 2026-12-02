"""
A4: before/after comparison for the first-author fixes, from the CACHE ONLY.
"before" is backend/citecheck/matcher.py at a given Git commit (loaded as a
separate module); "after" is the current matcher.py.

  keys <commit>     rule 5 (Fix A): first_author() of every unique reference in
                    the old data files, before and after. Pass = 0 differences.
  matches <commit>  rule 6 (Fix B): match_record() on the old Matcher
                    measurement sets (U5 dev, held-out, synthetic, Set B, Set B2),
                    before and after. Lists EVERY reference whose result changes.

The network is BLOCKED: webcache._send raises, so nothing is sent and the
budget is not touched. A request that would have been sent is counted; it fails
the same way in both runs. Read-only: no cache file is written.
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\a4_compare.py keys 4fa659f
Writes benchmark/analysis/out/a4_<mode>.txt
"""
import csv
import importlib.util
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BENCH = ROOT / "benchmark"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "backend"))

from citecheck import matcher, webcache  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402
import u5_measure  # noqa: E402  (the same data loading as the old U5 measurement)

# The old data files and their reference column (rule 5).
KEY_FILES = {"u5_dev.csv": "reference_text", "u5_heldout.csv": "reference_text",
             "synthetic_refs.csv": "reference_text", "to_label_labelled.csv": "cited_reference",
             "to_label_b2_labelled.csv": "cited_reference", "set_a_auto_pairs.csv": "cited_reference"}
MATCH_SETS = ["dev", "heldout", "synthetic", "setb", "b2"]


class Blocked(requests.ConnectionError):
    """A request that was not in the cache (the network is blocked)."""


blocked = []


def no_network(service, url, *args, **kwargs):
    blocked.append(service)
    raise Blocked("blocked")


def load_before(commit: str):
    """matcher.py as it was at the commit, as a separate module."""
    source = subprocess.run(["git", "show", f"{commit}:backend/citecheck/matcher.py"],
                            cwd=ROOT, capture_output=True, check=True).stdout
    path = Path(tempfile.mkdtemp()) / "matcher_before.py"
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location("matcher_before", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compare_keys(before) -> list[str]:
    lines, total_diffs, union = [], 0, set()
    for name, column in KEY_FILES.items():
        with open(BENCH / name, encoding="utf-8", newline="") as f:
            refs = {row[column] for row in csv.DictReader(f)}
        union |= refs
        diffs = [r for r in sorted(refs) if before.first_author(r) != matcher.first_author(r)]
        total_diffs += len(diffs)
        lines.append(f"{name:26} unique references {len(refs):4}  different key: {len(diffs)}")
        for ref in diffs:
            lines.append(f"    {before.first_author(ref)!r} -> {matcher.first_author(ref)!r}: {ref[:100]}")
    per_file = sum(int(line.split("references")[1].split()[0]) for line in lines if "unique" in line)
    lines.append(f"TOTAL: {per_file} references counted per file ({len(union)} unique across "
                 f"all files); different key: {total_diffs}")
    lines.append("RESULT: " + ("PASS (0 differences)" if total_diffs == 0 else "FAIL"))
    return lines


def result_of(module, reference: str) -> tuple[str, str]:
    record = module.match_record(CitationRecord(sentence="A4 TEST", reference_text=reference))
    title = record.matched_paper.title if record.matched_paper else ""
    return record.status, title


def compare_matches(before) -> list[str]:
    lines, changes, count, touched = [], [], 0, []
    for data in MATCH_SETS:
        rows = u5_measure.load(data)
        seen = set()
        for row in rows:
            ref = row["reference_text"]
            if ref in seen:
                continue
            seen.add(ref)
            count += 1
            start = len(blocked)
            old, new = result_of(before, ref), result_of(matcher, ref)
            if len(blocked) > start:
                touched.append((data, row["id"], new[0], bool(new[1])))
            if old != new:
                changes.append((data, row["id"], ref, old, new))
        lines.append(f"{data:10} references {len(seen)}")
    lines.append(f"TOTAL references {count}; requests blocked (not in cache, both runs): "
                 f"{len(blocked)}")
    lines.append(f"references where a request was blocked: {len(touched)} (they may lack an "
                 f"answer from a later source, the same in both runs; matched anyway: "
                 f"{sum(t[3] for t in touched)})")
    synthetic = [r for r in u5_measure.load("synthetic") if r["group"] != "REAL"]
    for kind in ("FABRICATED", "WRONG_DETAILS"):
        part = [r for r in synthetic if r["group"] == kind]
        hits = sum(bool(result_of(matcher, r["reference_text"])[1]) for r in part)
        lines.append(f"rule 4, {kind}: {hits} of {len(part)} matched (after)")
    lines.append(f"CHANGED RESULTS: {len(changes)}")
    for data, row_id, ref, old, new in changes:
        lines.append(f"- [{data} {row_id}] {ref}")
        lines.append(f"    before: {old[0]}, {old[1] or '(no paper)'}")
        lines.append(f"    after:  {new[0]}, {new[1] or '(no paper)'}")
    return lines


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("CRITICAL")
    mode, commit = sys.argv[1], sys.argv[2]
    webcache._send = no_network
    before = load_before(commit)
    lines = [f"A4 {mode}: before = matcher.py at {commit}, after = current matcher.py",
             "cache only, network blocked", ""]
    lines += compare_keys(before) if mode == "keys" else compare_matches(before)
    out = HERE / "out" / f"a4_{mode}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
