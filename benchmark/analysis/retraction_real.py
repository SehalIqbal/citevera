"""
Retraction Checker on real retracted papers (UPGRADE_PLAN.md section 10).
Runs ONLY matcher.match_record and then retraction_checker.check_record (the
same code as the app) on benchmark/retraction_real.csv. No Retriever, no Judge,
no Groq. External lookups are counted in the budget.

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\retraction_real.py
Writes benchmark/results/retraction_real.md and .csv
"""
import csv
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import build_retraction_real as build  # noqa: E402
from citecheck import budget, matcher, retraction_checker  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402

IN = HERE.parent / "retraction_real.csv"
OUT_MD = HERE.parent / "results" / "retraction_real.md"
OUT_CSV = HERE.parent / "results" / "retraction_real.csv"
MIN_FLAGGED, MAX_WRONG = 12, 1   # pass rule, fixed before the run


def plain(text: str) -> str:
    return " ".join(matcher.words(build.RETRACTION_LABEL.sub("", text)))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("WARNING")
    with open(IN, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    start = budget.summary()["external"]
    results = []
    for row in rows:
        record = CitationRecord(sentence="RETRACTION TEST", reference_text=row["reference_text"])
        record = matcher.match_record(record)
        if record.matched_paper is not None:
            record = retraction_checker.check_record(record)
        paper = record.matched_paper
        found = paper.title if paper else ""
        results.append({"id": row["id"], "kind": row["kind"], "source_id": row["source_id"],
                        "has_doi_in_reference": "yes" if matcher.find_doi(row["reference_text"]) else "no",
                        "matched": "yes" if paper else "no",
                        "right_paper": "yes" if found and plain(found) == plain(row["title"]) else "no",
                        "matched_title": found, "matched_doi": (paper.doi or "") if paper else "",
                        "retracted": {True: "flagged", False: "not retracted",
                                      None: "not checked"}[record.retracted],
                        "notes": " | ".join(record.notes)})
        print(f"{row['id']}: matched {results[-1]['matched']}, {results[-1]['retracted']}")
    used = budget.summary()["external"] - start

    def count(kind, key, value):
        return sum(r["kind"] == kind and r[key] == value for r in results)
    flagged = count("RETRACTED", "retracted", "flagged")
    wrong = count("NORMAL", "retracted", "flagged")
    passed = flagged >= MIN_FLAGGED and wrong <= MAX_WRONG
    lines = ["# Retraction Checker on real retracted papers", "",
             "Positive set: 15 papers PubMed marks as 'Retracted Publication' (NCBI E-utilities, "
             f"query {build.QUERY!r}, seed {build.SEED}). The checker uses Crossref (which includes "
             "Retraction Watch), NOT PubMed; both go back to publisher notices, so the test is "
             "partly circular. Negative set: 15 Set B papers. Only the Matcher and the "
             "Retraction Checker ran (no Judge, no Groq). No code was changed after the run.", "",
             f"External lookups in this run: {used}.", "",
             "| kind | n | matched | right paper | flagged retracted | not retracted | not checked |",
             "|---|---|---|---|---|---|---|"]
    for kind in ("RETRACTED", "NORMAL"):
        n = sum(r["kind"] == kind for r in results)
        lines.append(f"| {kind} | {n} | {count(kind, 'matched', 'yes')} | {count(kind, 'right_paper', 'yes')} | "
                     f"{count(kind, 'retracted', 'flagged')} | {count(kind, 'retracted', 'not retracted')} | "
                     f"{count(kind, 'retracted', 'not checked')} |")
    lines += ["", f"**Pass rule (fixed before the run):** retracted flagged >= {MIN_FLAGGED}/15 and "
              f"normal wrongly flagged <= {MAX_WRONG}/15. Result: flagged {flagged}/15, wrongly "
              f"flagged {wrong}/15 -> **{'PASS' if passed else 'FAIL'}**.", "",
              "## Retracted papers that were NOT flagged", ""]
    for r in results:
        if r["kind"] == "RETRACTED" and r["retracted"] != "flagged":
            lines.append(f"- {r['id']} ({r['source_id']}, DOI in reference: {r['has_doi_in_reference']}): "
                         f"matched {r['matched']} (right paper {r['right_paper']}), {r['retracted']}; "
                         f"notes: {r['notes'][:300]!r}")
    lines += ["", "## Normal papers wrongly flagged", ""]
    lines += [f"- {r['id']} ({r['source_id']}): {r['notes'][:300]!r}" for r in results
              if r["kind"] == "NORMAL" and r["retracted"] == "flagged"] or ["- none"]
    lines += ["", "## Normal papers not checked", ""]
    lines += [f"- {r['id']} ({r['source_id']}): matched {r['matched']}; {r['notes'][:200]!r}"
              for r in results if r["kind"] == "NORMAL" and r["retracted"] == "not checked"] or ["- none"]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
