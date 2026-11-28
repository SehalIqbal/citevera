"""
Load and validate the benchmark files, and print a table of counts.
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\load.py
"""
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent

SET_A_LABELS = {"supported (assumed)", "wrong (by construction)"}
SET_B_LABELS = {"", "supported", "contradicted", "cannot tell", "paper not found"}
SET_C_LABELS = {"retracted", "not retracted"}
# Words that would mean a model's answer leaked into the labelling file.
MODEL_COLUMNS = {"verdict", "confidence", "model_label", "evidence_quote", "judge"}


class BadFile(Exception):
    """The file does not follow the rules."""


def read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def validate_set_a(rows: list[dict]) -> None:
    ids = Counter(r["id"] for r in rows)
    if any(n > 1 for n in ids.values()):
        raise BadFile("Set A: repeated id")
    for row in rows:
        if not row["sentence"].strip():
            raise BadFile(f"Set A {row['id']}: empty sentence")
        if not row["abstract"].strip():
            raise BadFile(f"Set A {row['id']}: missing abstract")
        if row["label"] not in SET_A_LABELS:
            raise BadFile(f"Set A {row['id']}: unknown label {row['label']!r}")
        if row["label_source"] != "auto, not checked by a human":
            raise BadFile(f"Set A {row['id']}: the label must be marked as automatic")
    pairs = Counter((r["sentence"], r["label"]) for r in rows)
    if any(n > 1 for n in pairs.values()):
        raise BadFile("Set A: the same sentence has two rows with the same label")
    by_sentence = {}
    for row in rows:
        by_sentence.setdefault(row["sentence"], {})[row["label"]] = row["abstract_paper_title"]
    for sentence, labels in by_sentence.items():
        if labels.get("supported (assumed)") == labels.get("wrong (by construction)"):
            raise BadFile(f"Set A: the swapped abstract is the same paper: {sentence[:60]}")


def validate_set_b(rows: list[dict], columns: list[str]) -> None:
    leaked = MODEL_COLUMNS & {c.lower() for c in columns}
    if leaked:
        raise BadFile(f"Set B: the labelling file must not contain model output: {sorted(leaked)}")
    if any(n > 1 for n in Counter(r["id"] for r in rows).values()):
        raise BadFile("Set B: repeated id")
    for row in rows:
        if not row["sentence"].strip() or not row["evidence_passages"].strip():
            raise BadFile(f"Set B {row['id']}: empty sentence or evidence")
        for column in ("label_person_1", "label_person_2"):
            if row[column].strip().lower() not in SET_B_LABELS:
                raise BadFile(f"Set B {row['id']}: unknown label {row[column]!r}")


def validate_set_c(rows: list[dict]) -> None:
    dois = Counter(r["doi"] for r in rows)
    if any(n > 1 for n in dois.values()):
        raise BadFile("Set C: repeated DOI")
    for row in rows:
        if row["expected"] not in SET_C_LABELS or not row["doi"].startswith("10."):
            raise BadFile(f"Set C: bad row {row}")


def summary(folder: Path = HERE) -> dict:
    """Validate the three sets and return their counts."""
    counts = {}
    a = folder / "set_a_auto_pairs.csv"
    if a.exists():
        rows = read_rows(a)
        validate_set_a(rows)
        counts["Set A (auto pairs)"] = Counter(r["label"] for r in rows)
    # Set B labels live in the labelled copy; to_label.csv stays the blank original.
    b = folder / "to_label_labelled.csv"
    if not b.exists():
        b = folder / "to_label.csv"
    if b.exists():
        with open(b, encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
            validate_set_b(rows, reader.fieldnames or [])
        labelled = Counter(r["label_person_1"] or "(not labelled yet)" for r in rows)
        counts[f"Set B ({b.name}, label_person_1)"] = labelled
    c = folder / "set_c_retraction.csv"
    if c.exists():
        rows = read_rows(c)
        validate_set_c(rows)
        counts["Set C (retraction)"] = Counter(r["expected"] for r in rows)
    return counts


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = summary()
    except BadFile as error:
        sys.exit(f"INVALID: {error}")
    print(f"{'set':34} {'label':28} count")
    for name, counter in result.items():
        for label, count in sorted(counter.items()):
            print(f"{name:34} {label:28} {count}")
        print(f"{name:34} {'TOTAL':28} {sum(counter.values())}")
