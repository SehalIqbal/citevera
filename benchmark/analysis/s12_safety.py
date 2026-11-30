"""
Section 12 safety checks (UPGRADE_PLAN.md section 12). Matcher + Retraction
Checker only; no Judge, no Groq. External lookups are counted in the budget.

  snapshot <label>   Set B and B2 unique references: matched title and retraction
                     result -> out/s12_<label>.csv ("before" and "after" the change)
  compare            before vs after: every difference is printed (must be none)
  dois               after the change: 10 swapped-DOI references and 10 made-up-DOI
                     references (pass rules in the plan)
Run from the project root, for example:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\s12_safety.py snapshot before
"""
import csv
import logging
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
# --code <backend folder>: load the app code from another folder (for example the
# code from BEFORE a change, unpacked with git archive). Default: this repository.
CODE = sys.argv[sys.argv.index("--code") + 1] if "--code" in sys.argv else str(BENCH.parent / "backend")
sys.path.insert(0, CODE)

from citecheck import budget, matcher, retraction_checker  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402

OUT = HERE / "out"
RESULT = {True: "retracted", False: "not retracted", None: "not checked"}


def check(reference: str) -> CitationRecord:
    """The app's two steps for one reference: Matcher, then Retraction Checker."""
    record = matcher.match_record(CitationRecord(sentence="SAFETY TEST", reference_text=reference))
    return retraction_checker.check_record(record)


def unique_refs(name: str) -> list[dict]:
    with open(BENCH / name, encoding="utf-8", newline="") as f:
        unique = {}
        for r in csv.DictReader(f):
            unique.setdefault(r["cited_reference"], r)
    return list(unique.values())


def snapshot(label: str) -> None:
    rows = []
    for set_name, file in (("Set B", "to_label_labelled.csv"), ("Set B2", "to_label_b2_labelled.csv")):
        for r in unique_refs(file):
            record = check(r["cited_reference"])
            rows.append({"set": set_name, "id": r["id"],
                         "matched_title": record.matched_paper.title if record.matched_paper else "",
                         "retraction": RESULT[record.retracted],
                         # the notes are saved too, so a failed lookup can be seen
                         "notes": " | ".join(record.notes)})
    with open(OUT / f"s12_{label}.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for set_name in ("Set B", "Set B2"):
        part = [r for r in rows if r["set"] == set_name]
        counts = {v: sum(r["retraction"] == v for r in part) for v in RESULT.values()}
        print(f"{label} {set_name}: {len(part)} references, matched "
              f"{sum(bool(r['matched_title']) for r in part)}, {counts}")


def compare(old_label: str = "before", new_label: str = "after") -> int:
    """Matched paper, retraction value AND notes must be the same for every reference."""
    def read(label):
        with open(OUT / f"s12_{label}.csv", encoding="utf-8", newline="") as f:
            return {(r["set"], r["id"]): r for r in csv.DictReader(f)}
    before, after = read(old_label), read(new_label)
    fields = ("matched_title", "retraction", "notes")
    diff = [(k, before[k], after[k]) for k in before
            if any(before[k].get(f) != after[k].get(f) for f in fields)]
    print(f"Set B + B2 ({old_label} vs {new_label}): {len(before)} references, differences {len(diff)}")
    for key, old, new in diff:
        for f in fields:
            if old.get(f) != new.get(f):
                print(f"  {key} {f}:")
                print(f"    {old_label}: {old.get(f)!r}")
                print(f"    {new_label}: {new.get(f)!r}")
    return len(diff)


def dois() -> int:
    """The two DOI tests; returns the number of rule breaks."""
    b2 = [r for r in unique_refs("to_label_b2_labelled.csv")
          if r["matched_doi"] and not retraction_checker.is_arxiv_doi(r["matched_doi"])]
    random.Random(36).shuffle(b2)
    ten = b2[:10]
    breaks = 0
    print("swapped DOIs (each reference gets the DOI of the next one):")
    for n, r in enumerate(ten):
        other = ten[(n + 1) % 10]
        reference = f"{without_doi(r['cited_reference'])} doi: {other['matched_doi']}"
        record = check(reference)
        mismatch = any("the DOI in your reference belongs to" in note for note in record.notes)
        own = record.matched_paper is not None and \
            matcher.title_similarity(record.matched_paper.title, r["matched_title"]) >= 0.95
        ok = record.retracted is not True and (mismatch or own)
        breaks += not ok
        print(f"  {'OK ' if ok else 'BAD'} {r['id']}: matched {'own paper' if own else 'no' if not record.matched_paper else 'OTHER'}, "
              f"{RESULT[record.retracted]}, title-mismatch note {mismatch}")
    with open(BENCH / "synthetic_refs.csv", encoding="utf-8", newline="") as f:
        fabricated = [r for r in csv.DictReader(f) if r["kind"] == "FABRICATED"][:10]
    print("made-up DOIs on made-up titles:")
    for n, r in enumerate(fabricated, start=1):
        record = check(f"{r['reference_text']} doi: 10.99999/citecheck-test-{n}")
        ok = record.retracted is None
        breaks += not ok
        print(f"  {'OK ' if ok else 'BAD'} {r['id']}: matched {record.matched_paper is not None}, "
              f"{RESULT[record.retracted]}; {[n for n in record.notes if 'DOI' in n][-1:]}")
    print(f"rule breaks: {breaks}")
    return breaks


def without_doi(reference: str) -> str:
    """The reference without any DOI or URL it already has (a swapped one is added)."""
    import build_synthetic_refs as synth
    return synth.URL_OR_DOI.sub("", reference).rstrip()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("WARNING")
    start = budget.summary()["external"]
    command = sys.argv[1]
    result = 0
    if command == "snapshot":
        snapshot(sys.argv[2])
    elif command == "compare":
        result = compare(*sys.argv[2:4]) if len(sys.argv) >= 4 and not sys.argv[2].startswith("--") else compare()
    elif command == "dois":
        result = dois()
    print(f"external lookups: {budget.summary()['external'] - start}")
    return 1 if result else 0


if __name__ == "__main__":
    sys.exit(main())
