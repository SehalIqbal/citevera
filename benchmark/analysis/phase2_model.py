"""
Error analysis, phase 2: does ANOTHER model change the Judge's errors?
A diagnostic only: it never writes benchmark/results/.

For every Set B row it sends the SAME Judge prompt (judge.ask) with the
labellers' fixed passages (evidence_passages) and the same claim
(claim_checked), then applies the same safety rules (judge.check_answer).
The raw model answer is saved too, so we can see if a rule changed it.
Baseline: no_critic with gpt-oss-120b saw exactly these passages on all
60 rows (set_b.md: "same passages as the labellers in 60 of 60").

The model comes from a PROCESS environment variable (never .env):
  $env:GROQ_MODEL = "openai/gpt-oss-20b"
  backend\\venv\\Scripts\\python.exe benchmark\\analysis\\phase2_model.py --max-calls 150
Keys: up to 3 in turn (EVAL_MULTI_KEY=1, groq_keys.py); only key NUMBERS are printed.
Answers are saved after every row in benchmark/analysis/out/phase2_<model>.json,
so a stopped run goes on where it stopped.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent.parent / "backend"))

os.environ["EVAL_MULTI_KEY"] = "1"            # this process only

import evaluate as ev  # noqa: E402
from citecheck import budget, groq_keys, judge  # noqa: E402
from core.config import groq_key_list, settings  # noqa: E402

OUT = HERE / "out"


def safe(text: str) -> str:
    """An error message without anything that looks like a key."""
    return re.sub(r"gsk_\w+", "<key>", str(text))[:300]


def probe(model_name: str) -> bool:
    """One tiny request: is the model available on our keys? (1 Groq call)"""
    llm = judge.make_llm()
    try:
        reply = judge.one_call(lambda: llm.invoke("Reply with the word OK."))
    except Exception as error:   # noqa: BLE001 - we only report it
        print(f"model {model_name} NOT available: {type(error).__name__}: {safe(error)}")
        return False
    print(f"model {model_name} available; API says model = "
          f"{(reply.response_metadata or {}).get('model_name', 'not reported')}")
    return True


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-calls", type=int, default=150)
    args = parser.parse_args()
    model_name = settings.GROQ_MODEL.strip().strip('"').strip("'")
    if model_name == "openai/gpt-oss-120b":
        sys.exit("GROQ_MODEL is the normal model: set another one in this process first")
    print("model:", model_name, "| keys:", ", ".join(f"key {n}" for n, _ in groq_key_list()))
    out_file = OUT / f"phase2_{model_name.replace('/', '_')}.json"
    saved = json.loads(out_file.read_text(encoding="utf-8")) if out_file.exists() else {}
    start = budget.summary()["groq"]
    if not saved and not probe(model_name):
        print("Groq calls used:", budget.summary()["groq"] - start)
        return 1
    rows, _ = ev.read_set_b()
    for row in rows:
        if row["id"] in saved:
            continue
        if budget.summary()["groq"] - start + 2 > args.max_calls:   # 2 = structured + fallback
            print("stopped at --max-calls")
            break
        passages = row["evidence_passages"].split(" || ")
        try:
            raw = judge.ask(row["claim_checked"], passages)
        except Exception as error:   # noqa: BLE001 - rate limit / budget / network: stop
            print(f"{row['id']}: stopped ({type(error).__name__}: {safe(error)})")
            break
        checked, notes = judge.check_answer(raw, passages)
        saved[row["id"]] = {"raw": raw, "checked": checked, "notes": notes}
        OUT.mkdir(exist_ok=True)
        out_file.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
        print(row["id"], raw["label"], "->", checked["label"], raw.get("method"))
    print(f"rows done: {len(saved)} of {len(rows)}; Groq calls used in this run: "
          f"{budget.summary()['groq'] - start}")
    for name, counts in budget.summary().get("by_key", {}).items():
        print(f"{name}: {counts['calls']} requests, {counts['tokens']} tokens (all runs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
