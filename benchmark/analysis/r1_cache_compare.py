"""
R1 rule (a): for every cached benchmark answer (backend/data/cache/eval*), the
passages the Retriever chooses are IDENTICAL before and after the R1 change
(the OpenAlex lookup by DOI). Pass = 0 differences.

How:
- "before" is retriever.py from commit f5fc3cd (the last commit without R1),
  loaded from Git; "after" is the current retriever.py.
- Both run on the SAME input built from each saved answer: the sentence, the
  reference, the matched paper, and the "several citations" note (it changes
  the claim). The mode follows the system (keyword_only, meaning_only, else hybrid).
- The network is BLOCKED: every answer must come from the disk cache. A request
  that would have been sent is counted (it fails the same way in both runs).
- Read-only: no cache file and no budget is changed. Both runs share one
  in-memory store of meaning vectors, so the same text gets the same vector.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\r1_cache_compare.py
Writes benchmark/analysis/out/r1_cache_compare.txt
"""
import importlib.util
import json
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from citecheck import finder, retriever, webcache  # noqa: E402
from citecheck.record import CitationRecord, MatchedPaper  # noqa: E402

BEFORE_COMMIT = "f5fc3cd"
CACHE = ROOT / "backend" / "data" / "cache"
OUT = HERE / "out" / "r1_cache_compare.txt"
MODES = {"keyword_only": "keyword", "meaning_only": "meaning"}


class Blocked(requests.ConnectionError):
    """A request that was not in the cache (the network is blocked)."""


blocked = []


def no_network(service, url, *args, **kwargs):
    blocked.append(url)
    raise Blocked(url)


def load_before():
    """retriever.py as it was at BEFORE_COMMIT, as a separate module."""
    source = subprocess.run(["git", "show", f"{BEFORE_COMMIT}:backend/citecheck/retriever.py"],
                            cwd=ROOT, capture_output=True, check=True).stdout
    path = Path(tempfile.mkdtemp()) / "retriever_before.py"
    path.write_bytes(source)
    spec = importlib.util.spec_from_file_location("retriever_before", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vectors = {}


def shared_embedder(texts):
    """The real local model, each text embedded once and reused by both runs."""
    missing = [t for t in dict.fromkeys(texts) if t not in vectors]
    if missing:
        for text, vector in zip(missing, retriever.embed(missing)):
            vectors[text] = vector
    return [vectors[t] for t in texts]


def input_record(saved: dict) -> CitationRecord:
    """A fresh record (the Retriever may fill the paper, so never shared)."""
    notes = [n for n in saved.get("notes", []) if n == finder.MANY_CITATIONS_NOTE]
    return CitationRecord(sentence=saved["sentence"], reference_text=saved["reference_text"],
                          matched_paper=MatchedPaper(**saved["matched_paper"]),
                          notes=notes, status="matched")


def main() -> int:
    logging.getLogger("citecheck").setLevel("CRITICAL")
    webcache._send = no_network            # nothing leaves this computer
    before = load_before()
    answers, runs, differences, lookup_cases = 0, {}, [], []
    for path in sorted(CACHE.glob("eval*/*/*.json")):
        saved = json.loads(path.read_text(encoding="utf-8"))
        record = saved.get("record")
        if not record or not record.get("matched_paper"):
            continue                        # existence and abstract_only keep no passages
        answers += 1
        system = path.parent.name
        mode = MODES.get(system, "hybrid")
        key = (mode, json.dumps(record["matched_paper"], sort_keys=True), record["sentence"],
               record["reference_text"], finder.MANY_CITATIONS_NOTE in record.get("notes", []))
        if key not in runs:
            old = before.retrieve(input_record(record), mode=mode, embedder=shared_embedder)
            new_input = input_record(record)
            if retriever.needs_doi_lookup(new_input.matched_paper):
                lookup_cases.append(str(path.relative_to(CACHE)))
            new = retriever.retrieve(new_input, mode=mode, embedder=shared_embedder)
            runs[key] = (old.passages == new.passages and old.extra_passages == new.extra_passages)
        if not runs[key]:
            differences.append(str(path.relative_to(CACHE)))
    lines = [
        "R1 rule (a): Retriever passages before (commit f5fc3cd) and after, cached answers only",
        f"cached answers with a matched paper: {answers}",
        f"distinct Retriever inputs run: {len(runs)}",
        f"inputs where the new DOI lookup runs (no abstract, no OpenAlex ID, a DOI): {len(lookup_cases)}",
        f"requests blocked (not in the cache; the same in both runs): {len(blocked)}",
        f"answers with different passages or extra passages: {len(differences)}",
        "RESULT: PASS (0 differences)" if not differences else "RESULT: FAIL",
    ]
    lines += [f"  lookup case: {c}" for c in lookup_cases[:20]]
    lines += [f"  different: {d}" for d in differences[:50]]
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if not differences else 1


if __name__ == "__main__":
    sys.exit(main())
