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

# --fresh = the section 11 retest (other input and output files, same pass rule).
FRESH = "--fresh" in sys.argv
DOI_FIRST = "--doi" in sys.argv          # the section 12 fresh test
NAME = "retraction_doi" if DOI_FIRST else "retraction_fresh" if FRESH else "retraction_real"
IN = HERE.parent / f"{NAME}.csv"
OUT_MD = HERE.parent / "results" / f"{NAME}.md"
OUT_CSV = HERE.parent / "results" / f"{NAME}.csv"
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
        # Like the app's graph: the Retraction Checker always runs after the Matcher
        # (since section 12 it can also check a DOI written in an unmatched reference).
        record = retraction_checker.check_record(record)
        paper = record.matched_paper
        found = paper.title if paper else ""
        results.append({"id": row["id"], "kind": row["kind"], "source_id": row["source_id"],
                        "has_doi_in_reference": "yes" if matcher.find_doi(row["reference_text"]) else "no",
                        "matched": "yes" if paper else "no",
                        "right_paper": "yes" if found and plain(found) == plain(row["title"]) else "no",
                        "right_doi": "yes" if paper and (paper.doi or "").lower() == row["doi"].lower() else "no",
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
    openalex_limits = sum("openalex: rate limit" in r["notes"] for r in results)
    s2_limits = sum("semanticscholar:" in r["notes"] for r in results)
    title = ("# Section 12 fresh test: DOI-first retraction check (all references with a DOI, "
             "year = pubdate)" if DOI_FIRST else
             "# FRESH retraction retest (section 11, after the Matcher fixes)" if FRESH
             else "# Retraction Checker on real retracted papers")
    negatives = ("15 Set B2 papers with a non-arXiv DOI, seed 35, DOI added to the reference "
                 "when missing" if DOI_FIRST else
                 "15 Set B2 papers with a non-arXiv DOI" if FRESH else "15 Set B papers")
    lines = [title, "",
             ("The 15 retracted papers are qualifying papers 31-45 of the same seed-34 PubMed list "
              "(none used before). " if DOI_FIRST else
              "The 15 retracted papers are the NEXT qualifying ones in the same seed-34 PubMed list "
              "(none from section 10). " if FRESH else "") +
             "Positive set: 15 papers PubMed marks as 'Retracted Publication' (NCBI E-utilities, "
             f"query {build.QUERY!r}, seed {build.SEED}). The checker uses Crossref (which includes "
             "Retraction Watch), NOT PubMed; both go back to publisher notices, so the test is "
             "partly circular. " f"Negative set: {negatives}. " "Only the Matcher and the "
             "Retraction Checker ran (no Judge, no Groq). No code was changed after the run.", "",
             f"External lookups in this run: {used}. Rows with an OpenAlex rate-limit stop: "
             f"{openalex_limits}; rows where Semantic Scholar was not asked or gave up: {s2_limits}.", "",
             "| kind | n | matched | right paper (title) | right paper (DOI) | flagged retracted | not retracted | not checked |",
             "|---|---|---|---|---|---|---|---|"]
    for kind in ("RETRACTED", "NORMAL"):
        n = sum(r["kind"] == kind for r in results)
        lines.append(f"| {kind} | {n} | {count(kind, 'matched', 'yes')} | {count(kind, 'right_paper', 'yes')} | {count(kind, 'right_doi', 'yes')} | "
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
