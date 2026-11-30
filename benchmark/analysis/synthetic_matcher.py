"""
SYNTHETIC Matcher test (not natural data): run ONLY the Matcher
(matcher.match_record, the same code the app uses) on benchmark/synthetic_refs.csv.
No Retriever, no Judge, no Groq. External lookups are counted in the budget.
Expectations were fixed before the run (UPGRADE_PLAN.md section 7).

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\synthetic_matcher.py
Writes benchmark/results/synthetic_matcher.md (and .csv).
"""
import csv
import logging
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import build_synthetic_refs as build  # noqa: E402
from citecheck import budget, matcher  # noqa: E402
from citecheck.record import CitationRecord  # noqa: E402

IN = HERE.parent / "synthetic_refs.csv"
OUT_MD = HERE.parent / "results" / "synthetic_matcher.md"
OUT_CSV = HERE.parent / "results" / "synthetic_matcher.csv"
KINDS = ["REAL", "FABRICATED", "WRONG_DETAILS"]
AUTHOR_NOTE = "first author not found"
YEAR_NOTE = "year differs"


def check_rows(rows: list[dict]) -> None:
    """The rows test what the plan says (before any lookup)."""
    by_source = {}
    for row in rows:
        by_source.setdefault(row["source_id"], {})[row["kind"]] = row["reference_text"]
    for source, kinds in by_source.items():
        real, fake, wrong = kinds["REAL"], kinds["FABRICATED"], kinds["WRONG_DETAILS"]
        real_title = matcher.guess_title(real)
        assert matcher.title_similarity(matcher.guess_title(fake), real_title) < 0.8, source
        assert matcher.guess_title(wrong) == real_title, source
        assert matcher.first_author(wrong) != matcher.first_author(real), source
        assert abs(matcher.entry_year(wrong) - matcher.entry_year(real)) >= 3, source
        assert not matcher.find_doi(fake) and not matcher.find_doi(wrong), source


def outcome(record: CitationRecord) -> str:
    """The app's own result: matched, could not verify, or error (status error).
    (Fixed after the first run: a source that was skipped is NOT an error when the
    app still gives "could not verify"; that is reported in its own column.)"""
    if record.status == "error":
        return "error"
    return "matched" if record.matched_paper else "could not verify"


def skipped_source(notes: str) -> str:
    """"yes" when a source was not asked or did not answer (rate limit, budget stop,
    network): then "could not verify" rests on fewer sources."""
    words = ("NOT RUN", "gave up", "network or server error")
    return "yes" if any(w in notes for w in words) else "no"


def run_matcher(rows: list[dict]) -> tuple[list[dict], str]:
    """Match every row (web lookups, counted in the budget)."""
    start = budget.summary()["external"]
    results = []
    for row in rows:
        record = matcher.match_record(CitationRecord(sentence="SYNTHETIC TEST",
                                                     reference_text=row["reference_text"]))
        paper = record.matched_paper
        results.append({**row, "outcome": outcome(record),
                        "title_guessed": matcher.guess_title(row["reference_text"]),
                        "title_found": paper.title if paper else "",
                        "source": paper.source if paper else "",
                        "score": record.match_score if record.match_score is not None else "",
                        "notes": " | ".join(record.notes)})
        print(f"{row['id']} {row['kind']}: {results[-1]['outcome']}")
    used = budget.summary()["external"] - start
    return results, f"{used} (cached answers are not counted)"


def from_saved_results() -> list[dict]:
    """--report-only: rebuild the report from the saved results CSV, no lookups.
    The app's verdict is read from the saved columns."""
    with open(OUT_CSV, encoding="utf-8", newline="") as f:
        results = list(csv.DictReader(f))
    for r in results:
        r["outcome"] = ("matched" if r["title_found"] else
                        "error" if "matcher failed" in r["notes"] else "could not verify")
    return results


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.getLogger("citecheck").setLevel("WARNING")
    with open(IN, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 90 and all(r["synthetic"] == "yes" for r in rows)
    check_rows(rows)
    if "--report-only" in sys.argv:
        results = from_saved_results()
        used = "149 in the one real run (see analysis/out/synthetic_matcher.log)"
    else:
        results, used = run_matcher(rows)
    for r in results:
        r["source_skipped"] = skipped_source(r["notes"])

    lines = ["# Matcher test with made-up references (SYNTHETIC)", "",
             "**These are SYNTHETIC tests, not natural data.** 30 real references from Set B "
             f"(seed {build.SEED}), each also with an invented title (FABRICATED) and with a "
             "changed first author and year (WRONG_DETAILS). Only the Matcher ran (no "
             "Retriever, no Judge, no Groq). Expectations were fixed before the run "
             "(UPGRADE_PLAN.md section 7). The Matcher was not changed.", "",
             f"External lookups: {used}.", "",
             "'source skipped' = at least one of the 4 sources was not asked or did not answer "
             "(here: Semantic Scholar was rate limited and then stopped; once an arXiv "
             "timeout). Then 'could not verify' rests on the sources that answered.", "",
             "| kind | rows | matched | could not verify | errors | source skipped |",
             "|---|---|---|---|---|---|"]
    for kind in KINDS:
        part = [r for r in results if r["kind"] == kind]
        counts = [sum(r["outcome"] == o for r in part) for o in ("matched", "could not verify", "error")]
        skipped = sum(r["source_skipped"] == "yes" for r in part)
        lines.append(f"| {kind} | {len(part)} | " + " | ".join(map(str, counts)) + f" | {skipped} |")
    lines += ["", "## FABRICATED references that got a match", ""]
    fab = [r for r in results if r["kind"] == "FABRICATED" and r["outcome"] == "matched"]
    lines += [f"- {r['id']} (from {r['source_id']}): invented {r['title_guessed']!r} -> found "
              f"{r['title_found']!r} ({r['source']}, score {r['score']})" for r in fab] or ["- none"]
    lines += ["", "## WRONG_DETAILS: outcome and the notes the app shows", ""]
    for r in (r for r in results if r["kind"] == "WRONG_DETAILS"):
        warn = [n for n in r["notes"].split(" | ") if AUTHOR_NOTE in n or YEAR_NOTE in n]
        lines.append(f"- {r['id']} (from {r['source_id']}): {r['outcome']}"
                     + (f"; author/year warning: {warn}" if warn else "; no author/year warning")
                     + f"; note: {r['notes'][:220]!r}")
    lines += ["", "## REAL references that did not match", ""]
    lines += [f"- {r['id']} (from {r['source_id']}): {r['outcome']}; {r['notes'][:220]!r}"
              for r in results if r["kind"] == "REAL" and r["outcome"] != "matched"] or ["- none"]
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
