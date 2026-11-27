"""
Score the accuracy pilot. Reads a results file and prints the accuracy, the
"cannot tell" rates, the wrong rows and the go / no-go line.
No LLM call and no network use.

The scoring rules are in pilot.py (is_correct and score_results), so there is
only ONE copy of them:
  - a "supported" row is right only if the model said "supported"
  - a "swapped" row is right only if the model said something other than
    "supported"
  - "error" is never right
  - go: 75% or more; tune the prompts: 65% to 75%; no-go: below 65%

Run from the project folder:
  python pilot/score.py          -> scores pilot_results.csv (the real pilot)
  python pilot/score.py demo     -> scores pilot_demo_results.csv (test only)
"""
import csv
import sys
from pathlib import Path

from pilot import score_results  # pilot.py is in the same folder

HERE = Path(__file__).resolve().parent
RESULTS_FILE = HERE / "pilot_results.csv"
DEMO_FILE = HERE / "pilot_demo_results.csv"


def main() -> None:
    """Pick the file from the command line, check it, and score it."""
    choice = sys.argv[1] if len(sys.argv) > 1 else ""
    if choice not in ("", "demo"):
        print("Usage: python score.py          (real results)")
        print("       python score.py demo     (demo results, test only)")
        sys.exit(1)
    is_demo = choice == "demo"
    path = DEMO_FILE if is_demo else RESULTS_FILE

    if not path.exists():
        print(f"Cannot score: {path.name} does not exist yet.")
        sys.exit(1)
    with open(path, encoding="utf-8", newline="") as f:
        if not list(csv.DictReader(f)):
            print(f"Cannot score: {path.name} has no rows.")
            sys.exit(1)

    score_results(path, is_demo=is_demo)


if __name__ == "__main__":
    main()
