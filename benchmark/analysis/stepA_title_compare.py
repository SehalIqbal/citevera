"""
Step A: the title guess before and after, on every saved reference entry.
"before" is backend/citecheck/matcher.py at a Git commit (loaded as a separate
module); "after" is the current matcher.py. Only guess_title() is called: no
network, no cache, no Groq. Read-only.
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\stepA_title_compare.py 4a7a5d9
Writes benchmark/analysis/out/stepA_titles.txt
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import a4_compare  # noqa: E402  (load_before and the list of data files)
from a4_compare import BENCH, KEY_FILES, matcher  # noqa: E402


def main() -> None:
    before = a4_compare.load_before(sys.argv[1])
    refs = set()
    for name, column in KEY_FILES.items():
        with open(BENCH / name, encoding="utf-8", newline="") as f:
            refs |= {row[column] for row in csv.DictReader(f) if row[column].strip()}
    changed = [(r, before.guess_title(r), matcher.guess_title(r)) for r in sorted(refs)
               if before.guess_title(r) != matcher.guess_title(r)]
    lines = [f"unique reference entries: {len(refs)}", f"titles changed: {len(changed)}", ""]
    for ref, old, new in changed:
        lines += [f"ENTRY: {ref[:160]}", f"  old: {old!r}", f"  new: {new!r}", ""]
    out = HERE / "out" / "stepA_titles.txt"
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
