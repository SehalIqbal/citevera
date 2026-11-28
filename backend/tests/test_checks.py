"""
pytest runs every offline check script (the same checks as run_all_checks.py)
plus a few direct tests. No network and no Groq calls.
Run from backend/ with the venv active:
  python -m pytest tests -q
"""
import contextlib
import importlib
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from citecheck import finder, judge, matcher  # noqa: E402

CHECK_SCRIPTS = ["check_skeleton", "check_finder", "check_matcher", "check_retriever",
                 "check_judge", "check_graph", "check_finder_backup", "check_retraction",
                 "check_critic", "check_api", "check_benchmark", "check_evaluate",
                 "check_filter_set_a", "check_classify_set_a", "check_multi_key"]


@pytest.mark.parametrize("name", CHECK_SCRIPTS)
def test_check_script(name):
    """Every check in the script passes (the output shows which one failed)."""
    module = importlib.import_module(f"citecheck.{name}")
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        failed = module.run_checks()
    fails = [line for line in output.getvalue().splitlines() if line.startswith("FAIL")]
    assert failed == 0, "\n".join(fails)


# ---- a few direct tests of key rules (not repeated from the check scripts) ----

def test_finder_numbered_citation_gets_its_entry():
    text = "A TEST claim [2].\n\nReferences\n[1] A. TEST one.\n[2] B. TEST two.\n"
    records = finder.find_citations(text)
    assert [r.reference_text for r in records] == ["[2] B. TEST two."]


@pytest.mark.parametrize("title_score, author, year, accepted", [
    (1.0, True, True, True),     # everything fits: score 1.0
    (1.0, True, False, True),    # year off: 0.85, still accepted
    (1.0, False, False, False),  # title only: 0.60, rejected
    (0.79, True, True, False),   # the title itself must be >= 0.80
])
def test_matcher_score_rule(title_score, author, year, accepted):
    total = round(0.6 * title_score + 0.25 * author + 0.15 * year, 2)
    candidate = {"score": total, "title": title_score}
    assert matcher.accepted(candidate) is accepted


@pytest.mark.parametrize("reply, label", [
    ('{"label": "supported", "quote": "x", "confidence": "high"}', "supported"),
    ("Label: contradicted. Quote: none", "contradicted"),
    ("This claim is unsupported.", ""),            # "unsupported" is NOT "supported"
    ("I cannot tell from these passages.", "cannot tell"),
])
def test_judge_reads_plain_answers(reply, label):
    assert judge.read_plain_answer(reply)["label"] == label
