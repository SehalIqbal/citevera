"""
Check the claim-only Set A filter (benchmark/filter_set_a.py). No network,
no model calls. Run from backend/:
  python -m citecheck.check_filter_set_a
"""
import csv
import sys
from collections import Counter
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmark"
sys.path.insert(0, str(BENCHMARK))

import filter_set_a  # noqa: E402
import load  # noqa: E402

# Made-up TEST sentences: (sentence, expected keep?, expected about_cited_work)
FAKE = [
    ("TESTNet [3] introduces a new TEST layer for small images.", True, "yes"),
    ("Smith et al. (2020) showed that TEST models forget old tasks quickly.", True, "yes"),
    ("TEST models are known to need large amounts of training data [4].", True, "no"),
    ("We used the TEST optimizer [5] with a learning rate of 0.1 here.", False, "no"),
    ("The TEST augmentation described in [6] is used for all of the runs.", False, "no"),
    ("All TEST weights are initialized as in [7] for every single layer.", False, "no"),
    ("See [8].", False, "no"),
    ("TEST works well [9].", False, "no"),
    ("The loss is L = a + b * 0.5 = 1.2 [10] (x, y) = (1, 2) + 3.", False, "no"),
    # The citation inside "described in ..." is NOT the subject of "is".
    ("The main difference to the TEST network described in [11] is the size.", True, "no"),
]


def check_fake_sentences() -> None:
    for sentence, keep, strict in FAKE:
        got = filter_set_a.decide(sentence)
        assert (got[0], got[1]) == (keep, strict), f"{sentence!r}: got {got}"


def check_pairs_kept_together() -> None:
    def row(i, number, label, sentence):
        return {"id": f"T{i}", "paper_id": "0000.0000", "sentence_number": str(number),
                "sentence": sentence, "label": label}
    rows = [row(1, 1, "supported (assumed)", FAKE[0][0]), row(2, 1, "wrong (by construction)", FAKE[0][0]),
            row(3, 2, "supported (assumed)", FAKE[3][0]), row(4, 2, "wrong (by construction)", FAKE[3][0])]
    kept, decisions = filter_set_a.filter_rows(rows)
    assert [r["id"] for r in kept] == ["T1", "T2"]
    assert all(r["about_cited_work"] == "yes" and r["filter_reason"].startswith("keep") for r in kept)
    assert len(decisions) == 2


def check_built_file() -> None:
    """If set_a_claims.csv was built: valid, pairs complete, labels still automatic."""
    path = BENCHMARK / "set_a_claims.csv"
    if not path.exists():
        return
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    load.validate_set_a(rows)
    assert reader.fieldnames[-2:] == filter_set_a.NEW_COLUMNS
    pairs = Counter(filter_set_a.pair_key(r) for r in rows)
    assert all(n == 2 for n in pairs.values()), "a pair was split"
    assert all(r["label_source"] == "auto, not checked by a human" for r in rows)
    assert {r["about_cited_work"] for r in rows} <= {"yes", "no"}


CHECKS = [
    ("fake sentences are kept or dropped as expected", check_fake_sentences),
    ("both rows of a pair are kept or dropped together", check_pairs_kept_together),
    ("the built set_a_claims.csv is valid (if built)", check_built_file),
]


def run_checks() -> int:
    failed = 0
    for name, check in CHECKS:
        try:
            check()
            print(f"PASS {name}")
        except Exception as error:
            failed += 1
            print(f"FAIL {name}: {type(error).__name__} {error}")
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(1 if run_checks() else 0)
