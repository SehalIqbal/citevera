"""
Run every offline check script and print one line of counts per script.
Run from backend/ with the venv active:
  python run_all_checks.py
No network and no Groq calls: the checks use fakes and saved real answers.
"""
import contextlib
import importlib
import io
import sys

CHECKS = ["check_skeleton", "check_finder", "check_matcher", "check_retriever", "check_judge",
          "check_graph", "check_agents", "check_finder_backup", "check_retraction", "check_critic", "check_api",
          "check_benchmark", "check_evaluate", "check_filter_set_a",
          "check_classify_set_a", "check_multi_key", "check_keys"]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    total_passed = total = 0
    for name in CHECKS:
        try:
            module = importlib.import_module(f"citecheck.{name}")
        except ModuleNotFoundError as error:
            if error.name == f"citecheck.{name}":
                print(f"{name:22} not built yet")
                continue
            raise
        output = io.StringIO()
        try:
            with contextlib.redirect_stdout(output):
                failed = module.run_checks()
        except Exception as error:   # a broken check script must not hide the others
            print(f"{name:22} CRASHED ({type(error).__name__})")
            total += len(module.CHECKS)
            continue
        passed = len(module.CHECKS) - failed
        total_passed, total = total_passed + passed, total + len(module.CHECKS)
        fails = [line for line in output.getvalue().splitlines() if line.startswith("FAIL")]
        print(f"{name:22} {passed} of {len(module.CHECKS)} passed" + "".join(f"\n    {f}" for f in fails))
    print(f"\nALL: {total_passed} of {total} checks passed")
    return 0 if total_passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
