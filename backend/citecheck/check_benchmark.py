"""
Check the benchmark tools (no network). Run from backend/:
  python -m citecheck.check_benchmark
"""
import csv
import random
import sys
import tempfile
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmark"
sys.path.insert(0, str(BENCHMARK))

import build_benchmark  # noqa: E402
import load  # noqa: E402


def item(n: int, key: str) -> dict:
    """A made-up TEST sentence and paper."""
    return {"paper_id": "0000.0000", "sentence_number": n, "sentence": f"TEST sentence {n} [1].",
            "reference": "[1] TEST.", "title": f"TEST paper {key}", "doi": f"10.0000/{key}",
            "arxiv_id": "", "pdf_url": "", "abstract": f"TEST abstract of {key}.", "paper_key": key}


def write(path: Path, columns: list[str], rows: list[dict]) -> Path:
    build_benchmark.write_csv(path, columns, rows)
    return path


def check_pair_maker() -> None:
    items = [item(1, "a"), item(2, "b"), item(3, "c")]
    rows = build_benchmark.make_pairs(items, random.Random(1))
    assert len(rows) == 6
    assert [r["label"] for r in rows[:2]] == ["supported (assumed)", "wrong (by construction)"]
    assert all(r["label_source"] == "auto, not checked by a human" for r in rows)
    assert rows[0]["abstract"] == "TEST abstract of a." and rows[0]["sentence"] == rows[1]["sentence"]


def check_swap_never_same_paper() -> None:
    items = [item(n, key) for n, key in enumerate("aabbccdd")]   # two sentences per paper
    for seed in range(20):
        rows = build_benchmark.make_pairs(items, random.Random(seed))
        for good, wrong in zip(rows[0::2], rows[1::2]):
            assert good["abstract_paper_doi"] != wrong["abstract_paper_doi"]
    assert build_benchmark.make_pairs([item(1, "a")], random.Random(1)) == []   # nothing to swap


def check_to_label_has_no_model_output() -> None:
    columns = build_benchmark.SET_B_COLUMNS
    assert not load.MODEL_COLUMNS & {c.lower() for c in columns}
    real = BENCHMARK / "to_label.csv"
    if real.exists():   # the built file too, if it exists
        with open(real, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        assert not load.MODEL_COLUMNS & {c.lower() for c in reader.fieldnames}
        assert all(not r["label_person_1"] and not r["label_person_2"] for r in rows)


def check_loader_rejects_bad_files() -> None:
    folder = Path(tempfile.mkdtemp())
    good = build_benchmark.make_pairs([item(1, "a"), item(2, "b")], random.Random(1))
    write(folder / "set_a_auto_pairs.csv", build_benchmark.SET_A_COLUMNS, good)
    assert load.summary(folder)["Set A (auto pairs)"]["supported (assumed)"] == 2
    for broken in ({"abstract": ""}, {"sentence": " "}, {"label": "probably fine"},
                   {"label_source": "checked by a model"}):
        rows = [dict(good[0], **broken)] + good[1:]
        write(folder / "set_a_auto_pairs.csv", build_benchmark.SET_A_COLUMNS, rows)
        try:
            load.summary(folder)
            raise AssertionError(f"accepted a bad file: {broken}")
        except load.BadFile:
            pass
    (folder / "set_a_auto_pairs.csv").unlink()
    leaked = build_benchmark.SET_B_COLUMNS + ["verdict"]
    row = {c: "x" for c in leaked}
    write(folder / "to_label.csv", leaked, [row])
    try:
        load.summary(folder)
        raise AssertionError("accepted a labelling file with model output")
    except load.BadFile:
        pass
    (folder / "to_label.csv").unlink()
    write(folder / "set_c_retraction.csv", build_benchmark.SET_C_COLUMNS,
          [{"doi": "10.1/a", "expected": "retracted", "label_source": "x", "found_through": "x"}] * 2)
    try:
        load.summary(folder)
        raise AssertionError("accepted a repeated DOI")
    except load.BadFile:
        pass


def check_built_files_are_valid() -> None:
    """The committed benchmark files pass the loader (if they were built)."""
    load.summary(BENCHMARK)


CHECKS = [
    ("pair maker: one supported and one swapped row per sentence", check_pair_maker),
    ("the swap never uses the same paper", check_swap_never_same_paper),
    ("the labelling file has no model output and empty labels", check_to_label_has_no_model_output),
    ("the loader rejects bad files", check_loader_rejects_bad_files),
    ("the built benchmark files are valid", check_built_files_are_valid),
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
