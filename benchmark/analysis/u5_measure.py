"""
U5 measurement: run ONLY the Matcher (matcher.match_record) on one data set and
save the result under a label, so that "baseline" and "after" can be compared.
No Retriever, no Judge, no Groq. External lookups are counted in the budget.

  data = dev        benchmark/u5_dev.csv (2307.00610 natural + 90 restyled)
         heldout    benchmark/u5_heldout.csv (run ONCE after the fix + its baseline)
         synthetic  benchmark/synthetic_refs.csv (safety: FABRICATED / WRONG_DETAILS)
         setb       the 53 unique Set B references (safety: same matched title)
         b2         the 41 unique Set B2 references (safety, section 11)
Run from the project root, for example:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\u5_measure.py dev baseline
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\u5_measure.py dev after --compare baseline
Writes benchmark/analysis/out/u5_<data>_<label>.csv
"""
import csv
import logging
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH.parent / "backend"))

from citecheck import budget, matcher  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402

OUT = HERE / "out"


def plain(text: str) -> str:
    return " ".join(matcher.words(text))


def load(data: str) -> list[dict]:
    """Rows with id, group (style or kind), reference_text, expected_title."""
    if data in ("dev", "heldout"):
        with open(BENCH / f"u5_{data}.csv", encoding="utf-8", newline="") as f:
            return [{**r, "group": r["style"]} for r in csv.DictReader(f)]
    if data == "synthetic":
        with open(BENCH / "synthetic_refs.csv", encoding="utf-8", newline="") as f:
            return [{**r, "group": r["kind"], "expected_title": ""} for r in csv.DictReader(f)]
    name = "to_label_b2_labelled.csv" if data == "b2" else "to_label_labelled.csv"   # b2 / setb
    with open(BENCH / name, encoding="utf-8", newline="") as f:
        unique = {}
        for r in csv.DictReader(f):
            unique.setdefault(r["cited_reference"], r)
    return [{"id": r["id"], "group": "Set B2" if data == "b2" else "Set B", "reference_text": ref,
             "expected_title": r["matched_title"]} for ref, r in unique.items()]


def right_match(row: dict, found: str) -> bool:
    """The matched paper has exactly the expected title (letters and digits). For
    the natural 2307.00610 rows (no expected title): the found title is written
    in the reference."""
    if not found:
        return False
    if row["expected_title"]:
        return plain(found) == plain(row["expected_title"])
    return plain(found) in plain(row["reference_text"])


def run(rows: list[dict]) -> list[dict]:
    out = []
    for row in rows:
        record = matcher.match_record(CitationRecord(sentence="U5 TEST",
                                                     reference_text=row["reference_text"]))
        found = record.matched_paper.title if record.matched_paper else ""
        out.append({"id": row["id"], "group": row["group"],
                    "title_guessed": matcher.guess_title(row["reference_text"]),
                    "matched": "yes" if found else "no", "title_found": found,
                    "right": "yes" if right_match(row, found) else "no",
                    "status": record.status, "notes": " | ".join(record.notes)})
    return out


def table(results: list[dict]) -> list[str]:
    groups = defaultdict(list)
    for r in results:
        groups[r["group"]].append(r)
    lines = ["| group | n | title found | matched | right match |", "|---|---|---|---|---|"]
    for name, part in list(groups.items()) + [("ALL", results)]:
        n = len(part)
        pct = lambda k: f"{sum(r[k] == 'yes' for r in part)} ({100 * sum(r[k] == 'yes' for r in part) / n:.0f}%)"  # noqa: E731
        found = sum(bool(r["title_guessed"]) for r in part)
        lines.append(f"| {name} | {n} | {found} ({100 * found / n:.0f}%) | {pct('matched')} | {pct('right')} |")
    return lines


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("WARNING")
    data, label = sys.argv[1], sys.argv[2]
    start = budget.summary()["external"]
    results = run(load(data))
    OUT.mkdir(exist_ok=True)
    with open(OUT / f"u5_{data}_{label}.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(f"== {data} / {label}: external lookups {budget.summary()['external'] - start}")
    print("\n".join(table(results)))
    if "--compare" in sys.argv:
        old_label = sys.argv[sys.argv.index("--compare") + 1]
        with open(OUT / f"u5_{data}_{old_label}.csv", encoding="utf-8", newline="") as f:
            old = {r["id"]: r for r in csv.DictReader(f)}
        lost = [r["id"] for r in results if old[r["id"]]["matched"] == "yes" and r["matched"] == "no"]
        changed = [(r["id"], old[r["id"]]["title_found"], r["title_found"]) for r in results
                   if old[r["id"]]["matched"] == "yes" and r["matched"] == "yes"
                   and plain(old[r["id"]]["title_found"]) != plain(r["title_found"])]
        print(f"matched before, not now ({len(lost)}): {lost}")
        print(f"matched before, now another paper ({len(changed)}): {changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
