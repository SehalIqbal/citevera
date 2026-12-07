"""
Final summary of the evaluation. It only READS saved files: no model call, no web
request, no change to any saved record.

Run from the project root, after the evaluation runs:
  backend\\venv\\Scripts\\python.exe benchmark\\final_scores.py
Writes benchmark/results/final_summary.md.

Every section names its source file. A file that is missing gives "NOT RUN". A
file written BEFORE the tagged commit is marked OLD, so numbers of an earlier
version cannot pass as new ones.
"""
import csv
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "analysis"))
sys.path.insert(0, str(ROOT / "backend"))

import evaluate as ev  # noqa: E402  (the same scoring rules as the evaluation)
from b2_compare import wilson  # noqa: E402

TAG = "eval-final"
DATA = ROOT / "backend" / "data"
CACHE = DATA / "cache"
RUNS = DATA / "runs"
RESULTS = HERE / "results"
OUT = RESULTS / "final_summary.md"
SERVER_LOG = DATA / "server_log_demo.txt"
DEMO_DRAFT = ROOT / "docs" / "demo_draft.txt"

# The saved whole-pipeline runs of the sleep paper (named by the team).
MAIN_RUN = "35766df781f94ed7afde911651c32b86"
REPEAT_RUN = "21d7e150a3354c489384cfd459ace668"
COST_RUN = "8196cb1b506845959f8fa50f72fafcf2"   # an older version: cost numbers only

KNOWN_LIMITS = [
    "All labels (pilot, Set B, Set B2) are AI labels. No person has checked them.",
    "Contradicted accuracy is not measured: there are no 'contradicted' labels.",
    'A quote joined with "..." can come from two different sentences.',
    "A sentence with citations in separate brackets is judged as a whole.",
    "Papers without any abstract or open text stay 'Needs a look'.",
    "Books are mostly not recognised: only some publisher words, an edition or an ISBN "
    "mark a book; other books come out as 'could not verify'.",
]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True,
                          text=True, check=True).stdout.strip()


COMMIT = git("rev-parse", "--short", f"{TAG}^{{commit}}")
TAG_TIME = int(git("show", "-s", "--format=%ct", COMMIT))


def name_of(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def is_old(path: Path) -> bool:
    return path.stat().st_mtime < TAG_TIME


def source(*paths: Path) -> str:
    """The "Source:" line under a block of numbers."""
    texts = []
    for path in paths:
        if not path.exists():
            texts.append(f"{name_of(path)} (MISSING)")
        elif path.is_dir():
            files = list(path.rglob("*.json"))
            old = sum(is_old(f) for f in files)
            texts.append(f"{name_of(path)}/ ({len(files)} records"
                         + (f", **{old} OLD: written before {TAG}**" if old else "") + ")")
        else:
            texts.append(name_of(path) + (f" (**OLD: written before {TAG}**)" if is_old(path) else ""))
    return f"Source: {'; '.join(texts)}. Code: {TAG} = {COMMIT}."


def share(right: int, n: int) -> str:
    """"12 of 20 = 60.0% (95% interval 38.7% to 78.1%)"."""
    if n == 0:
        return "0 of 0 (n/a)"
    low, high = wilson(right, n)
    return (f"{right} of {n} = {100 * right / n:.1f}% "
            f"(95% interval {100 * low:.1f}% to {100 * high:.1f}%)")


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def saved_answers(folder: Path, rows: list[dict]) -> dict:
    """{system: {row id: saved answer}} from one cache folder."""
    out = {}
    for system in ev.SYSTEMS:
        out[system] = {}
        for row in rows:
            path = folder / system / f"{row['id']}.json"
            if path.exists():
                out[system][row["id"]] = json.loads(path.read_text(encoding="utf-8"))
    return out


def judged(rows: list[dict], answers: dict) -> list[tuple[dict, dict]]:
    """(row, answer) pairs that have a real verdict (no error, not skipped)."""
    return [(r, answers[r["id"]]) for r in rows
            if r["id"] in answers and answers[r["id"]]["verdict"] not in ("error", ev.NOT_CHECKED)]


def is_right(row: dict, answer: dict) -> bool:
    """The headline rule: "cannot tell" counts as a flag, pass-1 labels."""
    return (ev.gold_positive(row["label_person_1"], True)
            == ev.predicted_positive(answer["verdict"], True))


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------

def headline(rows: list[dict], b2: dict, folder: Path) -> list[str]:
    lines = ["## 1. Headline: Set B2, the full system", "",
             "'cannot tell' counts as a flag; pass-1 labels. The never-flag baseline calls "
             "every citation fine.", ""]
    agreed = [r for r in rows if r["label_person_1"] == r["label_person_2"]]
    for title, part in (("all rows", rows), ("rows where both label passes agree", agreed)):
        pairs = judged(part, b2["full"])
        n = len(pairs)
        right = sum(is_right(r, a) for r, a in pairs)
        baseline = sum(not ev.gold_positive(r["label_person_1"], True) for r, _ in pairs)
        metrics = ev.score(part, {r["id"]: a for r, a in pairs}, True)
        verdict = ("beats" if right > baseline else "equals" if right == baseline
                   else "is WORSE than")
        lines += [f"**{title}** ({len(part)} rows, {n} scored)",
                  f"- full system: {share(right, n)}",
                  f"- never-flag baseline: {share(baseline, n)}",
                  f"- the full system {verdict} the baseline ({right} against {baseline})",
                  f"- flags: precision {metrics['precision']}, recall {metrics['recall']} "
                  "(the baseline flags nothing, so it has recall 0)", ""]
    return lines + [source(folder / "full"), f"Labels: {name_of(ev.SET_B2_FILE)}.", ""]


def supported_agreement(sets: list, pilot_file: Path) -> list[str]:
    lines = ["## 2. When the system says Supported, how often do the labels agree?", ""]
    if pilot_file.exists():
        said = [r for r in read_csv(pilot_file) if r["model_label"] == "supported"]
        right = sum(r["expected"] == "supported" for r in said)
        lines.append(f"- Pilot (Judge only): {share(right, len(said))}")
    else:
        lines.append("- Pilot: NOT RUN")
    for title, rows, answers, folder in sets:
        said = [(r, a) for r, a in judged(rows, answers["full"]) if a["verdict"] == "supported"]
        right = sum(r["label_person_1"] == "supported" for r, _ in said)
        lines.append(f"- {title}, full system: {share(right, len(said))}")
    paths = [pilot_file] + [folder / "full" for _, _, _, folder in sets]
    return lines + ["", source(*paths), ""]


def systems_tables(sets: list) -> list[str]:
    lines = ["## 3. All systems: Retriever variants and the Critic", "",
             "no_critic ranks passages by keywords AND meaning (hybrid); meaning_only and "
             "keyword_only use one of the two. full = no_critic plus the Critic's second look. "
             "In this test every row that qualifies gets the second look; the app allows it "
             "for at most 25% of citations.", ""]
    for title, rows, answers, folder in sets:
        lines += [f"### {title} ('cannot tell' = flag, pass-1 labels)", "",
                  "| system | scored | accuracy (95% interval) | precision | recall | F1 | errors |",
                  "|---|---|---|---|---|---|---|"]
        for system in ev.SYSTEMS:
            pairs = judged(rows, answers[system])
            if not pairs:
                lines.append(f"| {system} | NOT RUN | | | | | |")
                continue
            m = ev.score(rows, answers[system], True)
            right = sum(is_right(r, a) for r, a in pairs)
            precision, recall, f1 = (m[k] if m[k] is not None else "n/a"
                                     for k in ("precision", "recall", "f1"))
            lines.append(f"| {system} | {len(pairs)} | {share(right, len(pairs))} | {precision} "
                         f"| {recall} | {f1} | {m['errors']} |")
        first = {r["id"]: a for r, a in judged(rows, answers["no_critic"])}
        last = {r["id"]: a for r, a in judged(rows, answers["full"])}
        both = [r for r in rows if r["id"] in first and r["id"] in last]
        looked = [r for r in both if last[r["id"]].get("second_round")]
        changed = [r for r in looked if first[r["id"]]["verdict"] != last[r["id"]]["verdict"]]
        wins = sum(is_right(r, last[r["id"]]) and not is_right(r, first[r["id"]]) for r in both)
        losses = sum(is_right(r, first[r["id"]]) and not is_right(r, last[r["id"]]) for r in both)
        lines += ["", f"Critic: {len(looked)} of {len(both)} rows got a second look; it changed "
                  f"{len(changed)} verdicts; against no_critic it won {wins} rows and lost {losses}.",
                  "", source(folder), ""]
    return lines


def pilot_section(pilot_file: Path) -> list[str]:
    lines = ["## 4. Judge on the 31 pilot rows (repeat on this version)", ""]
    if not pilot_file.exists():
        return lines + ["NOT RUN", "", source(pilot_file), ""]
    from pilot import is_correct   # the same rule as Gate 2
    rows = read_csv(pilot_file)
    lines.append(f"- all rows: {share(sum(is_correct(r['expected'], r['model_label']) for r in rows), len(rows))}")
    for kind in ("supported", "swapped"):
        part = [r for r in rows if r["expected"] == kind]
        lines.append(f"- '{kind}' rows: {sum(is_correct(kind, r['model_label']) for r in part)} "
                     f"of {len(part)}")
    lines.append(f"- errors: {sum(r['model_label'] == 'error' for r in rows)}")
    return lines + ["", source(pilot_file), ""]


def quotes_and_confidence(sets: list) -> list[str]:
    lines = ["## 5. Quote check and accuracy by the model's confidence (full system)", ""]
    for title, rows, answers, folder in sets:
        pairs = judged(rows, answers["full"])
        records = [a.get("record") or {} for _, a in pairs]
        kept = sum(bool(r.get("evidence_quote")) for r in records)
        dropped = sum(any("quote dropped" in n for n in r.get("notes", [])) for r in records)
        unused = sum(any("without a real quote; kept the first answer" in n
                         for n in r.get("notes", [])) for r in records)
        lines += [f"### {title}",
                  f"- answers with a quote that IS in the paper: {kept} of {len(records)}",
                  f"- answers where our check dropped a quote (not in the paper): {dropped}",
                  f"- second looks not used because they had no real quote: {unused}",
                  "", "| confidence | right / answers |", "|---|---|"]
        for level in ("high", "medium", "low", None):
            part = [(r, a) for r, a in pairs if (a.get("record") or {}).get("confidence") == level]
            if part:
                lines.append(f"| {level or 'none given'} | "
                             f"{sum(is_right(r, a) for r, a in part)} / {len(part)} |")
        lines += ["", source(folder / "full"), ""]
    return lines


def finder_section() -> list[str]:
    """The Finder's table/fragment rule, from the saved output of u1_measure.py."""
    lines = ["## 9. Finder: the rule that skips table text and fragments (development data)", ""]
    saved = HERE / "analysis" / "out" / "u1_evalfinal.txt"
    if saved.exists():
        for line in saved.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("== ") or "table ids flagged:" in line:
                lines.append("- " + line.strip("= "))
    else:
        lines.append("NOT RUN")
    return lines + ["", source(saved), ""]


def matcher_and_retraction() -> list[str]:
    lines = ["## 6. Matcher", ""]
    synthetic = RESULTS / "synthetic_matcher.csv"
    if synthetic.exists():
        rows = read_csv(synthetic)
        lines.append("SYNTHETIC references (30 real, 30 invented titles, 30 wrong author and year):")
        for kind in ("REAL", "FABRICATED", "WRONG_DETAILS"):
            part = [r for r in rows if r["kind"] == kind]
            lines.append(f"- {kind}: matched {sum(r['outcome'] == 'matched' for r in part)} of "
                         f"{len(part)}; a source did not answer in "
                         f"{sum(r['source_skipped'] == 'yes' for r in part)}")
    else:
        lines.append("Synthetic references: NOT RUN")
    lines += ["", source(synthetic), ""]
    heldout = HERE / "analysis" / "out" / "u5_heldout_evalfinal.csv"
    if heldout.exists():
        rows = read_csv(heldout)
        lines.append("Held-out reference list:")
        lines.append(f"- matched: {share(sum(r['matched'] == 'yes' for r in rows), len(rows))}")
        lines.append(f"- matched the right paper: {share(sum(r['right'] == 'yes' for r in rows), len(rows))}")
    else:
        lines.append("Held-out reference list: NOT RUN")
    lines += ["", source(heldout), "", "## 7. Retraction Checker", ""]

    set_c = RESULTS / "set_c_retraction.md"
    if set_c.exists():
        lines.append("Set C (labels come from the same Crossref data the checker uses, so this only "
                     "shows that the lookup works):")
        lines += [t for t in set_c.read_text(encoding="utf-8").splitlines() if t.startswith("- ")]
    else:
        lines.append("Set C: NOT RUN")
    lines += ["", source(set_c), ""]
    doi = RESULTS / "retraction_doi.csv"
    if doi.exists():
        rows = read_csv(doi)
        lines.append("15 papers PubMed marks as retracted and 15 normal papers, references with a DOI "
                     "(a repeat of an earlier test, so not fresh any more):")
        for kind in ("RETRACTED", "NORMAL"):
            part = [r for r in rows if r["kind"] == kind]
            count = Counter(r["retracted"] for r in part)
            lines.append(f"- {kind}: flagged {count['flagged']} of {len(part)}, not retracted "
                         f"{count['not retracted']}, not checked {count['not checked']}")
    else:
        lines.append("DOI test: NOT RUN")
    return lines + ["", source(doi), ""]


# ---------------------------------------------------------------------------
# Whole-pipeline runs (saved by the app)
# ---------------------------------------------------------------------------

def stamp(item: dict) -> str:
    """The card's main stamp: the same rules as stampOf in verdicts.js."""
    if item.get("retracted") is True:
        return "RETRACTED"
    if item.get("status") == "error" and not item.get("verdict"):
        return "ERROR"
    if item.get("verdict") == "supported" and item.get("confidence") == "low":
        return "PROBABLY SUPPORTED"
    return {"supported": "SUPPORTED", "contradicted": "CONTRADICTED",
            "cannot tell": "NEEDS A LOOK", "could not verify": "COULD NOT VERIFY",
            ev.NOT_CHECKED: "SKIPPED"}.get(item.get("verdict"), "NOT JUDGED")


def run_lines(title: str, path: Path) -> list[str]:
    if not path.exists():
        return [f"### {title}", "NOT FOUND", "", source(path), ""]
    report = json.loads(path.read_text(encoding="utf-8"))["report"]
    stamps = Counter(stamp(item) for item in report["items"])
    return [f"### {title}",
            f"- citations: {len(report['items'])}",
            "- stamps: " + ", ".join(f"{name} {n}" for name, n in stamps.most_common()),
            f"- requests: {report.get('requests_used')}",
            f"- model tokens: {report.get('model_tokens')} (None = no model answer was needed)",
            f"- seconds: {report.get('seconds')}",
            "", source(path), ""]


def demo_run() -> Path:
    """The newest real (not test mode) saved run of docs/demo_draft.txt."""
    wanted = DEMO_DRAFT.read_text(encoding="utf-8").split()
    found = []
    for path in RUNS.glob("*.json"):
        run = json.loads(path.read_text(encoding="utf-8"))
        if run["draft_text"].split() == wanted and not run["report"].get("test_mode") and not is_old(path):
            found.append(path)
    return max(found, key=lambda p: p.stat().st_mtime) if found else RUNS / "demo_run_not_found.json"


def agent_times() -> list[str]:
    """Seconds per agent step, from the saved server log of the demo run."""
    lines = ["### Seconds per agent step (demo run, from the server log)"]
    if not SERVER_LOG.exists():
        return lines + ["NOT RUN", "", source(SERVER_LOG), ""]
    text = SERVER_LOG.read_text(encoding="utf-8", errors="replace")
    times: dict[str, list[float]] = {}
    for agent, seconds in re.findall(r"citation \d+: (.+?) took ([\d.]+) s", text):
        times.setdefault(agent, []).append(float(seconds))
    lines += ["| agent | steps | total s | mean s |", "|---|---|---|---|"]
    lines += [f"| {agent} | {len(v)} | {sum(v):.1f} | {sum(v) / len(v):.1f} |"
              for agent, v in times.items()]
    return lines + ["", source(SERVER_LOG), ""]


def pipeline_section() -> list[str]:
    main, repeat, cost = (RUNS / f"{job}.json" for job in (MAIN_RUN, REPEAT_RUN, COST_RUN))
    lines = ["## 8. Whole pipeline: stamps, cost and time", ""]
    lines += run_lines("Sleep paper, main run", main)
    if main.exists() and repeat.exists():
        first, second = (
            [stamp(i) for i in sorted(json.loads(p.read_text(encoding="utf-8"))["report"]["items"],
                                      key=lambda i: i["number"])]
            for p in (main, repeat))
        different = [n + 1 for n, (a, b) in enumerate(zip(first, second)) if a != b]
        same = len(first) == len(second) and not different
        lines += ["### Repeat check (the same draft again, answers from the cache)",
                  f"- stamps in the two runs: {len(first)} and {len(second)}",
                  "- identical: " + ("yes" if same else f"NO, citations {different}"),
                  "", source(main, repeat), ""]
    else:
        lines += ["### Repeat check", "NOT FOUND", "", source(main, repeat), ""]
    if cost.exists():
        report = json.loads(cost.read_text(encoding="utf-8"))["report"]
        lines += ["### Cost of a first run with fewer saved answers (an OLDER version: cost only)",
                  f"- requests: {report.get('requests_used')}",
                  f"- model tokens: {report.get('model_tokens')}",
                  f"- seconds: {report.get('seconds')}",
                  "", f"Source: {name_of(cost)} (made before {TAG}, so its verdicts are not reported).", ""]
    lines += run_lines("Demo draft (made-up TEST references)", demo_run())
    return lines + agent_times()


def token_section(sets: list) -> list[str]:
    lines = ["## 10. Model tokens in the saved evaluation records (totals)", "",
             "| set | system | examples | input tokens | output tokens | estimated only |",
             "|---|---|---|---|---|---|"]
    for title, rows, answers, _ in sets:
        for system in ("abstract_only", "no_critic", "full"):
            pairs = judged(rows, answers[system])
            if pairs:
                total = ev.token_totals({r["id"]: a for r, a in pairs})
                lines.append(f"| {title} | {system} | {len(pairs)} | {total['input']} | "
                             f"{total['output']} | {total['estimated']} |")
    lines += ["", "'full' includes the tokens of no_critic (the same first answer).", "",
              source(*[folder for *_, folder in sets]), ""]
    return lines


def build() -> str:
    b_rows, _ = ev.read_set_b()
    b2_rows, _ = ev.read_set_b(ev.SET_B2_FILE, name="set_b2")
    b_folder, b2_folder = CACHE / "eval", CACHE / "eval_b2"
    b2 = saved_answers(b2_folder, b2_rows)
    sets = [("Set B2", b2_rows, b2, b2_folder),
            ("Set B", b_rows, saved_answers(b_folder, b_rows), b_folder)]
    pilot_file = ROOT / "pilot" / "judge_regression_final.csv"
    sys.path.insert(0, str(ROOT / "pilot"))

    lines = [f"# Final evaluation summary ({TAG} = {COMMIT})", "",
             "- All labels are AI labels. Hand-labelling was skipped for now.",
             "- Set A was SKIPPED. The noise repeat on Set B was SKIPPED.",
             "- Set B was used while building the system; Set B2 is the test set.",
             "- The system flags citations for a person to review. It accuses nobody.", ""]
    lines += headline(b2_rows, b2, b2_folder)
    lines += supported_agreement(sets, pilot_file)
    lines += systems_tables(sets)
    lines += pilot_section(pilot_file)
    lines += quotes_and_confidence(sets)
    lines += matcher_and_retraction()
    lines += pipeline_section()
    lines += finder_section()
    lines += token_section(sets)
    lines += ["## Known limits", ""] + [f"- {limit}" for limit in KNOWN_LIMITS]
    return "\n".join(lines) + "\n"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    text = build()
    # --check: print only, write nothing (to try the script on older records).
    if "--check" in sys.argv:
        print(text)
    else:
        OUT.write_text(text, encoding="utf-8")
        print(f"written: {name_of(OUT)}")
        old, missing = text.count("OLD: written before"), text.count("(MISSING)")
        print(f"lines to look at: {old} OLD sources, {missing} MISSING sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
