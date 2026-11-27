"""
Build pilot_data.csv from the rows marked keep=y in review.csv and review_2.csv.
For each kept sentence it writes two pairs:
  "supported": the sentence with the abstract of the paper it cites
  "swapped":   the same sentence with the abstract of a DIFFERENT cited paper
No network use.

Run:  python pilot/make_pilot_data.py
"""
import csv
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW_FILES = [HERE / "review.csv", HERE / "review_2.csv"]  # used in this order
DATA_FILE = HERE / "pilot_data.csv"
RESULTS_FILE = HERE / "pilot_results.csv"

MAX_CORRECT_PAIRS = 20   # so at most 40 rows
MIN_Y_ROWS = 10          # fewer than this is too small to use
SEED = 42                # fixed, so every run makes the same swaps

# pilot.py reads "sentence", "abstract" and "label". The last four columns only
# record where each row came from.
DATA_COLUMNS = ["sentence", "abstract", "label", "source_file", "source_line",
                "cited_paper", "abstract_paper"]


def read_y_rows(path: Path) -> list[dict]:
    """The keep=y rows of one review file, with their file name and line number."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return [{**row, "source_file": path.name, "source_line": line}
            for line, row in enumerate(rows, start=2)  # line 1 is the header
            if row["keep"].strip().lower() == "y"]


def same_paper(a: dict, b: dict) -> bool:
    return a["matched_title"].strip().lower() == b["matched_title"].strip().lower()


def swap_partners(rows: list[dict]) -> list[dict]:
    """For each row, pick the row whose abstract it gets in the swapped pair.
    Every abstract is used once, and never one from the same cited paper.
    We shuffle until that is true."""
    rng = random.Random(SEED)
    partners = list(rows)
    for _ in range(1000):
        rng.shuffle(partners)
        if not any(same_paper(row, partner) for row, partner in zip(rows, partners)):
            return partners
    sys.exit("Stopping: could not give every sentence an abstract of a different paper.")


def make_pilot_data() -> None:
    if RESULTS_FILE.exists():
        sys.exit(f"Stopping: {RESULTS_FILE.name} exists, so the data must not change.")
    y_rows = [row for path in REVIEW_FILES for row in read_y_rows(path)]
    if len(y_rows) < MIN_Y_ROWS:
        sys.exit(f"Stopping: only {len(y_rows)} rows are marked y (need {MIN_Y_ROWS}).")

    used = y_rows[:MAX_CORRECT_PAIRS]
    pairs = []
    for row, partner in zip(used, swap_partners(used)):
        # The correct pair and the swapped pair of a sentence are written together.
        for label, source in (("supported", row), ("swapped", partner)):
            pairs.append({"sentence": row["sentence"],
                          "abstract": source["abstract"],
                          "label": label,
                          "source_file": row["source_file"],
                          "source_line": row["source_line"],
                          "cited_paper": row["matched_title"],
                          "abstract_paper": source["matched_title"]})

    with open(DATA_FILE, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=DATA_COLUMNS)
        writer.writeheader()
        writer.writerows(pairs)
    print(f"y rows found: {len(y_rows)}, used: {len(used)}")
    print(f"Saved {DATA_FILE.name}: {len(used)} supported + {len(used)} swapped "
          f"= {len(pairs)} rows")


if __name__ == "__main__":
    make_pilot_data()
