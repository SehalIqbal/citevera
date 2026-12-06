"""
Check the Reporter and the API (FastAPI test client; no server needed).
Run from backend/:
  python -m citecheck.check_api        offline checks, all services FAKE
  python -m citecheck.check_api live   also ONE live run through the API on the
                                       made-up 3-citation draft (at most 12 Groq calls)
"""
import base64
import io
import logging
import sys

from fastapi.testclient import TestClient

from citecheck import api, budget, reporter
from citecheck.check_graph import FAKE_DRAFT, LIVE_DRAFT, fake_services
from citecheck.record import NOT_CHECKED, CitationRecord

MAX_LIVE_CALLS = 12


def client() -> TestClient:
    from citecheck_app import app
    return TestClient(app)


def start(body: dict) -> tuple[int, dict]:
    response = client().post("/api/citecheck/jobs", json=body)
    return response.status_code, response.json()


def finished_report(body: dict) -> dict:
    """Start a job and read its report. The test client runs the background
    job before it returns, so the job is already done here."""
    status, answer = start(body)
    assert status == 200, answer
    job = client().get(f"/api/citecheck/jobs/{answer['job_id']}").json()
    assert job["status"] == "done", job
    assert job["progress"]["done"] == job["progress"]["total"] == 5, job["progress"]
    return client().get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()


def check_text_upload() -> None:
    report = finished_report({"text": FAKE_DRAFT})
    assert report["citations"] == 5 and report["counts"]["supported"] == 5
    assert report["notice"].startswith("These results are automatic flags for a human")


def check_docx_upload() -> None:
    import docx
    document = docx.Document()
    for line in FAKE_DRAFT.split("\n"):
        document.add_paragraph(line)
    data = io.BytesIO()
    document.save(data)
    body = {"filename": "TEST draft.docx", "file_base64": base64.b64encode(data.getvalue()).decode()}
    assert finished_report(body)["citations"] == 5
    txt = {"filename": "draft.txt", "file_base64": base64.b64encode(FAKE_DRAFT.encode()).decode()}
    assert finished_report(txt)["citations"] == 5


def check_bad_input() -> None:
    assert start({"text": "   "})[0] == 400
    assert start({})[0] == 400
    assert start({"text": "x" * (api.MAX_TEXT_CHARS + 1)})[0] == 413
    assert start({"filename": "draft.pdf", "file_base64": "AAAA"})[0] == 400
    assert start({"filename": "draft.txt", "file_base64": "not base64!!"})[0] == 400
    big = base64.b64encode(b"x" * (api.MAX_FILE_BYTES + 1)).decode()
    assert start({"filename": "draft.txt", "file_base64": big})[0] == 413
    status, answer = start({"filename": "draft.docx", "file_base64": base64.b64encode(b"x").decode()})
    assert status == 400 and "could not be read" in answer["detail"]


def check_unknown_job() -> None:
    assert client().get("/api/citecheck/jobs/nope").status_code == 404
    assert client().get("/api/citecheck/jobs/nope/report").status_code == 404


def check_failing_record() -> None:
    api.SERVICES = fake_services(fail_on="three")
    try:
        report = finished_report({"text": FAKE_DRAFT})
    finally:
        api.SERVICES = fake_services()
    assert report["counts"]["error"] == 1 and report["counts"]["supported"] == 4
    assert report["items"][0]["status"] == "error"   # errors are listed before supported ones


def check_whole_job_failure_is_short() -> None:
    def broken_pipeline(*args, **kwargs):
        raise KeyError("TEST secret detail")   # the detail must not reach the user
    old = api.graph.run_pipeline
    api.graph.run_pipeline = broken_pipeline
    try:
        status, answer = start({"text": FAKE_DRAFT})
        job = client().get(f"/api/citecheck/jobs/{answer['job_id']}").json()
        report = client().get(f"/api/citecheck/jobs/{answer['job_id']}/report")
    finally:
        api.graph.run_pipeline = old
    assert job["status"] == "failed" and job["error"] == "the check failed (KeyError)"
    assert report.status_code == 500 and "Traceback" not in report.text


def check_report_fields() -> None:
    records = [
        CitationRecord(sentence="a", reference_text="r", verdict="supported", status="judged",
                       confidence="high"),
        CitationRecord(sentence="b", reference_text="r", verdict="cannot tell", status="judged",
                       confidence="low"),
        CitationRecord(sentence="c", reference_text="r", verdict="could not verify"),
        CitationRecord(sentence="d", reference_text="r", verdict="supported", retracted=True,
                       status="judged", confidence="high"),
        CitationRecord(sentence="e", reference_text="r", verdict="contradicted", status="judged",
                       confidence="medium"),
        CitationRecord(sentence="f", reference_text="r", status="error",
                       notes=["Judge failed: Groq rate limit, gave up after retries"]),
    ]
    # A plain "not found" must NOT count as a rate-limit stop.
    records[2].notes.append("no paper in openalex matches well enough (best score 0.3)")
    report = reporter.make_report(records, {"groq": 3, "external": 7})
    assert [i["sentence"] for i in report["items"]] == ["d", "e", "c", "f", "b", "a"]
    assert report["counts"] == {"supported": 2, "contradicted": 1, "cannot tell": 1,
                                "could not verify": 1, NOT_CHECKED: 0, "retracted": 1,
                                "retraction not checked": 0, "error": 1}
    assert report["cannot_tell_rate"] == 0.25          # 1 of 4 judged
    assert report["stopped_by_rate_limit_or_budget"] == 1 and report["warning"]
    assert report["requests_used"] == {"groq": 3, "external": 7}
    # The card's "why" fields are on every item ("" / [] when there is none).
    assert all({"reason", "ai_label", "judge_passages"} <= set(i) for i in report["items"])
    records[4].reason, records[4].ai_label = "TEST reason", "contradicted"
    records[4].judge_passages = ["TEST passage"]
    e = next(i for i in reporter.make_report(records)["items"] if i["sentence"] == "e")
    assert (e["reason"], e["ai_label"], e["judge_passages"]) == (
        "TEST reason", "contradicted", ["TEST passage"])
    for word in ("fraud", "cheat", "plagiar", "guilty"):
        assert word not in str(report).lower()


def check_multipart_upload() -> None:
    def upload(name: str, data: bytes) -> tuple[int, dict]:
        response = client().post("/api/citecheck/jobs/upload", files={"file": (name, data)})
        return response.status_code, response.json()
    import docx
    document = docx.Document()
    for line in FAKE_DRAFT.split("\n"):
        document.add_paragraph(line)
    data = io.BytesIO()
    document.save(data)
    for name, content in (("TEST draft.txt", FAKE_DRAFT.encode()), ("TEST.docx", data.getvalue())):
        status, answer = upload(name, content)
        assert status == 200, answer
        report = client().get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()
        assert report["citations"] == 5, name
    assert upload("draft.pdf", b"%PDF")[0] == 400
    assert upload("draft.txt", b"   ")[0] == 400
    assert upload("draft.txt", b"x" * (api.MAX_FILE_BYTES + 1))[0] == 413
    assert client().post("/api/citecheck/jobs/upload").status_code == 422   # no file at all


def preflight(origin: str):
    """A browser's CORS preflight for a JSON POST, from this page address."""
    return client().options("/api/citecheck/jobs", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})


def check_cors_only_local() -> None:
    """Every default dev origin (localhost and 127.0.0.1, ports 5173 and 5174) gets
    200 with its own origin back; a random origin gets 400 and no allow header."""
    for origin in ("http://localhost:5173", "http://127.0.0.1:5173",
                   "http://localhost:5174", "http://127.0.0.1:5174"):
        answer = preflight(origin)
        assert answer.status_code == 200, (origin, answer.status_code, answer.text)
        assert answer.headers.get("access-control-allow-origin") == origin, origin
        assert "access-control-allow-credentials" not in answer.headers   # no cookies
    other = preflight("http://random-site.example:5173")
    assert other.status_code == 400 and "access-control-allow-origin" not in other.headers


def check_cors_setting() -> None:
    """CITECHECK_ALLOWED_ORIGINS replaces the default list (comma-separated)."""
    import os
    import citecheck_app
    old = os.environ.pop("CITECHECK_ALLOWED_ORIGINS", None)
    try:
        assert "http://localhost:5174" in citecheck_app.allowed_origins()   # the default
        os.environ["CITECHECK_ALLOWED_ORIGINS"] = " http://example.test:3000/ , http://a.test "
        assert citecheck_app.allowed_origins() == ["http://example.test:3000", "http://a.test"]
    finally:
        os.environ.pop("CITECHECK_ALLOWED_ORIGINS", None)
        if old is not None:
            os.environ["CITECHECK_ALLOWED_ORIGINS"] = old


def check_zero_citations_message() -> None:
    """F2 point 1: a draft without citations gives the clear message; a normal
    report has an empty message."""
    empty = reporter.make_report([])
    assert empty["citations"] == 0 and empty["message"] == reporter.ZERO_CITATIONS
    assert "References" in empty["message"] and "[1]" in empty["message"]
    one = reporter.make_report([CitationRecord(sentence="a", reference_text="r",
                                               verdict="supported", status="judged")])
    assert one["message"] == ""
    # Through the API (the test client finishes the job before it returns; no
    # citation is found, so no service is called).
    status, answer = start({"text": "A TEST draft without citations."})
    assert status == 200, answer
    report = client().get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()
    assert report["citations"] == 0 and report["message"] == reporter.ZERO_CITATIONS


def check_sources_named() -> None:
    """F2 point 3: the warning names each source and how many citations it hit;
    a source counts once per citation. The real note texts are used."""
    def rec(*notes):
        return CitationRecord(sentence="s", reference_text="r", verdict="could not verify",
                              notes=list(notes))
    records = [
        rec("matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits)",
            "matcher: openalex: rate limit, gave up after retries"),
        rec("matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits)",
            "matcher: semanticscholar: NOT RUN (semanticscholar was stopped after repeated rate limits)"),
        rec("retraction not checked: Crossref rate limit, gave up after retries"),
        rec("Judge failed: Groq rate limit, gave up after retries"),
        rec("matcher: crossref: NOT RUN (the external budget of 10 requests is used up)"),
        rec("no paper in openalex matches well enough (best score 0.3)"),   # not a limit
    ]
    report = reporter.make_report(records)
    assert report["source_problems"] == [
        "Crossref was rate limited for 1 citation.",
        "The external data sources were not asked (the request budget was used up) for 1 citation.",
        "The model (Groq) was rate limited for 1 citation.",
        "OpenAlex was rate limited for 1 citation.",
        "Semantic Scholar was not asked (stopped after earlier rate limits) for 2 citations.",
    ], report["source_problems"]
    assert report["warning"].startswith("Not every data source answered: Crossref was rate limited")
    quiet = reporter.make_report([rec("no paper in openalex matches well enough")])
    assert quiet["source_problems"] == [] and quiet["warning"] == ""


def check_counted_once() -> None:
    """F2 point 4: each citation counted once, in the most important category; a
    retracted paper is not also "supported"; need attention / look fine / skipped."""
    def rec(verdict, **extra):
        return CitationRecord(sentence="s", reference_text="r", verdict=verdict,
                              status=extra.pop("status", "judged"), **extra)
    records = [
        rec("supported", retracted=True),                  # -> retracted only
        rec("contradicted", retracted=False),
        rec("could not verify", status="found"),
        CitationRecord(sentence="s", reference_text="r", status="error"),
        rec("cannot tell"),
        rec("supported"), rec("supported"),
        rec(NOT_CHECKED, checkable=False, status="matched"),
    ]
    counts = reporter.make_report(records)["summary_counts"]
    assert counts["retracted"] == 1 and counts["supported"] == 2, counts
    assert (counts["contradicted"], counts["could not verify"], counts["error"],
            counts["cannot tell"], counts[NOT_CHECKED]) == (1, 1, 1, 1, 1), counts
    assert sum(counts[name] for name in reporter.CATEGORY_ORDER) == len(records)
    assert (counts["need_attention"], counts["look_fine"], counts["skipped"]) == (5, 2, 1)
    # A low-confidence "supported" is counted under "Needs a look" (summary only); the
    # data keeps verdict "supported" and confidence "low". Retracted still wins.
    low = rec("supported", confidence="low")
    retracted_low = rec("supported", confidence="low", retracted=True)
    counts = reporter.make_report([low, retracted_low, rec("supported", confidence="high")])["summary_counts"]
    assert (counts["cannot tell"], counts["retracted"], counts["supported"]) == (1, 1, 1), counts
    assert (counts["need_attention"], counts["look_fine"]) == (2, 1), counts
    assert low.verdict == "supported" and low.confidence == "low"


def check_time_tokens_cost() -> None:
    """F2 point 4: the job report has the run's seconds, cost "price not set", and
    the model tokens that a model call INSIDE a pipeline branch reported (LangChain's
    fake chat model, no Groq). Without model calls, tokens are None."""
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage
    from citecheck import api as api_module

    def judge_with_model(record):
        # LangChain counts a reply only when it names its model (ChatGroq does).
        model = GenericFakeChatModel(messages=iter([AIMessage(
            content="ok", response_metadata={"model_name": "TEST-model"},
            usage_metadata={"input_tokens": 7, "output_tokens": 3, "total_tokens": 10})]))
        model.invoke("TEST")
        record.verdict, record.status = "supported", "judged"
        return record
    services = {"match": lambda r: r, "judge": judge_with_model}
    records, tokens = api_module.run_counting_tokens("TEST claim [1].\n\nReferences\n[1] A. Test. "
                                                     "A TEST title. Venue, 2020.\n", services)
    assert len(records) == 1 and tokens == 10, tokens
    report = finished_report({"text": FAKE_DRAFT})          # fake services: no model calls
    assert isinstance(report["seconds"], float) and report["seconds"] >= 0
    assert report["model_tokens"] is None and report["cost"] == "price not set"
    # Part B: the budget after the run, numbers only (used and cap), read from the file.
    now = budget.summary()
    limits = now.get("limits", budget.LIMITS)
    assert report["budget"] == {kind: {"used": now[kind], "cap": limits[kind]}
                                for kind in ("groq", "external")}, report["budget"]


def check_fake_demo_draft() -> None:
    """F2 point 9: with the FAKE services, the demo draft gives every card kind,
    including an ERROR card and an unmatched reference whose DOI is retracted (with
    the section-12 note); the fake papers' author and year are those of the
    reference; docs/demo_draft.txt is the same text. TEST only."""
    from pathlib import Path
    from citecheck import fakes, graph
    records = graph.run_pipeline(fakes.DEMO_DRAFT, fakes.services())
    by_number = {fakes.number_of(r): r for r in records if r.checkable}
    assert by_number["6"].status == "error" and by_number["6"].verdict is None
    seven = by_number["7"]
    assert seven.matched_paper is None and seven.verdict == "could not verify"
    assert seven.retracted is True
    assert any(n.startswith("the DOI in your reference belongs to a retracted paper")
               for n in seven.notes), seven.notes
    assert any(not r.checkable for r in records)              # the table line: SKIPPED
    for record in records:
        if record.matched_paper:
            author, year = fakes.author_and_year(record.reference_text)
            assert record.matched_paper.authors == [author] and record.matched_paper.year == year
            assert author in record.reference_text and str(year) in record.reference_text
    report = reporter.make_report(records)
    items = {fakes.number_of(CitationRecord(sentence="-", reference_text=i["reference_text"])): i
             for i in report["items"] if not i["not_checkable_reason"]}
    # Retracted only through the reference's DOI: the new reason; the note box text
    # (the section-12 note) is unchanged. A normal retracted card keeps its reason.
    assert items["7"]["review_reason"] == reporter.DOI_RETRACTED_REASON
    assert items["5"]["review_reason"] == "the cited paper was retracted"
    counts = report["summary_counts"]
    assert (counts["need_attention"], counts["look_fine"], counts["skipped"]) == (7, 1, 1), counts
    shown = {reporter.category(r) for r in records}
    assert shown == set(reporter.CATEGORY_ORDER), shown       # every category once or more
    demo = Path(__file__).resolve().parents[2] / "docs" / "demo_draft.txt"
    assert demo.read_text(encoding="utf-8") == fakes.DEMO_DRAFT, "docs/demo_draft.txt differs"
    assert report["summary_counts"]["error"] == 1
    # So every new display can be seen on the page with the fakes (TEST only):
    eight = by_number["8"]
    assert eight.verdict == "supported" and eight.confidence == "low"          # point 5
    assert report["source_problems"] == ["Crossref was rate limited for 1 citation."]
    three = " ".join(by_number["3"].notes)                                     # point 6
    assert "not registered with Crossref" in three and "arxiv" in three and "TEST" in three


def check_extract_file_text() -> None:
    """F2 point 10: /extract returns the text of a .txt or .docx file (no check is
    started), and refuses other types, empty and too large files."""
    import docx
    answer = client().post("/api/citecheck/extract",
                           files={"file": ("draft.txt", "A TEST claim [1].".encode(), "text/plain")})
    assert answer.status_code == 200 and answer.json() == {"filename": "draft.txt",
                                                           "text": "A TEST claim [1]."}
    document = docx.Document()
    document.add_paragraph("A TEST claim from Word [1].")
    data = io.BytesIO()
    document.save(data)
    answer = client().post("/api/citecheck/extract", files={"file": ("draft.docx", data.getvalue())})
    # F3: the text ends with a line break (formatted_text).
    assert answer.status_code == 200 and answer.json()["text"] == "A TEST claim from Word [1].\n"
    refused = {"draft.pdf": b"%PDF TEST", "empty.txt": b"   ",
               "big.txt": b"x" * (api.MAX_FILE_BYTES + 1)}
    for name, content in refused.items():
        answer = client().post("/api/citecheck/extract", files={"file": (name, content)})
        assert answer.status_code in (400, 413), (name, answer.status_code)
        assert "Traceback" not in answer.text
    before = len(api._jobs)          # reading a file never starts a check
    client().post("/api/citecheck/extract", files={"file": ("draft.txt", b"A TEST claim [1].")})
    assert len(api._jobs) == before


def check_extract_keeps_layout() -> None:
    """F3 point 3: a .docx with two body paragraphs and a reference list comes back
    with a blank line between the paragraphs and one reference per line, and the
    Finder finds the same citations as in the same text pasted by hand. TEST TEXT."""
    import docx
    from citecheck import finder
    body = ["The first TEST method is fast [1].", "A second TEST study disagrees [2]. It is slow [1]."]
    refs = ["[1] A. Example. TEST entry one. Test Venue, 2000.",
            "[2] B. Example. TEST entry two. Test Venue, 2001."]
    pasted = "\n\n".join(body) + "\n\nReferences\n" + "\n".join(refs) + "\n"
    document = docx.Document()
    for line in body:
        document.add_paragraph(line)
    document.add_paragraph("")                    # an empty paragraph is left out
    document.add_heading("References", level=1)
    for line in refs:
        document.add_paragraph(line)
    data = io.BytesIO()
    document.save(data)
    answer = client().post("/api/citecheck/extract", files={"file": ("draft.docx", data.getvalue())})
    text = answer.json()["text"]
    assert text == pasted, repr(text)
    assert "fast [1].\n\nA second" in text and "References\n[1] A. Example" in text
    assert "Test Venue, 2000.\n[2] B. Example" in text
    def cited(t):
        return [(r.sentence, r.reference_text) for r in finder.find_citations(t)]
    assert cited(text) == cited(pasted) and len(cited(text)) == 3, cited(text)
    # .txt: as written, with plain line ends and no byte-order mark.
    txt = client().post("/api/citecheck/extract", files={"file": (
        "draft.txt", ("﻿" + pasted.replace("\n", "\r\n")).encode("utf-8"))})
    assert txt.json()["text"] == pasted


def check_report_not_checked() -> None:
    """U1: table text is counted on its own, with its reason, and is not in the
    "cannot tell" rate."""
    records = [
        CitationRecord(sentence="a", reference_text="r", verdict="supported", status="judged",
                       confidence="high"),
        CitationRecord(sentence="t", reference_text="r", verdict=NOT_CHECKED, checkable=False,
                       not_checkable_reason="TEST reason", status="matched"),
    ]
    report = reporter.make_report(records)
    assert report["counts"][NOT_CHECKED] == 1 and report["counts"]["supported"] == 1
    assert report["counts"]["contradicted"] == 0 and report["cannot_tell_rate"] == 0.0
    table = next(i for i in report["items"] if i["sentence"] == "t")
    assert table["verdict"] == NOT_CHECKED and table["not_checkable_reason"] == "TEST reason"
    assert "TEST reason" in table["review_reason"]


def check_start_from_request() -> None:
    """Part D: a bad start_from is refused with a short message (never the draft);
    a good one starts a job whose report marks the earlier citations."""
    for bad in ("abc", 0, -1, 99, True, 2.5, "3x", ""):
        status, answer = start({"text": FAKE_DRAFT, "start_from": bad})
        assert status == 400, (bad, status, answer)
        assert answer["detail"].startswith("start_from "), answer
        assert "TEST" not in answer["detail"] and len(answer["detail"]) < 80, answer
    status, answer = start({"text": FAKE_DRAFT, "start_from": "3"})
    assert status == 200, answer
    report = client().get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()
    skips = [i["skip_reason"] for i in sorted(report["items"], key=lambda i: i["number"])]
    assert skips[:2] == ["earlier", "earlier"] and "earlier" not in skips[2:], skips
    assert report["stop_summary"]["started_at"] == 3


def check_c7_reason_lines() -> None:
    """C7: the "Why" line says which kind of problem it is; a parse failure, a
    rate limit or a book never says "no matching paper was found". A book is
    counted as skipped, not as could-not-verify."""
    from citecheck import reporter
    from citecheck.record import NOT_CHECKED, CitationRecord, MatchedPaper

    def rec(**fields):
        return CitationRecord(sentence="TEST claim [1].", reference_text="[1] TEST.", **fields)
    records = [rec(verdict="could not verify", unverified_reason=code)
               for code in ("unreadable", "not_found", "details_mismatch", "ambiguous",
                            "rate_limited", "")]
    records.append(rec(verdict="could not verify", status="error", unverified_reason="rate_limited",
                       matched_paper=MatchedPaper(title="TEST paper")))      # the Judge was busy
    records.append(rec(status="error", unverified_reason="rate_limited"))    # no source answered
    records.append(rec(verdict=NOT_CHECKED, unverified_reason="book",
                       not_checkable_reason="book or non-paper source, not checkable in paper databases"))
    report = reporter.make_report(records)
    reasons = [item["review_reason"] for item in sorted(report["items"], key=lambda i: i["number"])]
    assert reasons[:6] == [reporter.UNVERIFIED_REASONS[code] for code in
                           ("unreadable", "not_found", "details_mismatch", "ambiguous",
                            "rate_limited", "")], reasons
    assert reasons[6] == reporter.MODEL_BUSY_REASON
    assert reasons[7].startswith("no data source could be reached")   # ERROR, not "search"
    assert reasons[8] == reporter.BOOK_REASON
    # D9: a citation over the per-run limit is "not checked", not "not a checkable claim".
    cap = rec(verdict=NOT_CHECKED, skip_reason="cap", checkable=False,
              not_checkable_reason="over the limit of 30 per run")
    assert reporter.review_reason(cap) == (5, "not checked: over the limit of 30 per run")
    # No card text says "settle" or uses "check" as a noun.
    for text in list(reporter.UNVERIFIED_REASONS.values()) + [
            reporter.MODEL_BUSY_REASON, reasons[7],
            reporter.review_reason(rec(status="error"))[1],
            reporter.review_reason(rec(verdict="cannot tell", status="judged"))[1],
            reporter.review_reason(rec(verdict="supported", status="judged",
                                       confidence="low"))[1]]:
        assert "settle" not in text and "the check" not in text and "support check" not in text, text
    no_match = [r for r in reasons if "no matching paper" in r]
    assert len(no_match) == 2, no_match       # only "not_found" and the old empty code
    assert all("unverified_reason" in item for item in report["items"])
    counts = report["summary_counts"]
    assert counts["skipped"] == 1 and counts["could not verify"] == 7, counts


def check_run_saved() -> None:
    """A finished job is saved as RUNS_DIR/<job_id>.json with the draft text and
    the same report the API returns; the API answers are unchanged."""
    import json
    status, answer = start({"text": FAKE_DRAFT})
    assert status == 200 and set(answer) == {"job_id", "status"}, answer
    report = client().get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()
    saved_file = api.RUNS_DIR / f"{answer['job_id']}.json"
    assert saved_file.exists(), saved_file
    saved = json.loads(saved_file.read_text(encoding="utf-8"))
    assert saved["job_id"] == answer["job_id"] and saved["start_from"] == 1
    assert saved["draft_text"] == FAKE_DRAFT
    assert saved["report"] == report
    # A save that fails does not fail the job: it is only logged.
    old_dir = api.RUNS_DIR
    api.RUNS_DIR = old_dir / "TEST-file.json"      # a folder name that is a file: cannot save
    try:
        api.RUNS_DIR.parent.mkdir(parents=True, exist_ok=True)
        api.RUNS_DIR.write_text("TEST", encoding="utf-8")
        status, answer = start({"text": FAKE_DRAFT})
        job = client().get(f"/api/citecheck/jobs/{answer['job_id']}").json()
        assert job["status"] == "done", job
    finally:
        api.RUNS_DIR = old_dir


CHECKS = [
    ("save run: draft text and report saved per job; API unchanged", check_run_saved),
    ("C7: reason lines for could-not-verify, rate limits and books", check_c7_reason_lines),
    ("text upload: job runs and gives a report", check_text_upload),
    ("U1: table text shown as not checked, with its reason", check_report_not_checked),
    ("F2.1: zero citations give the clear message", check_zero_citations_message),
    ("F2.3: rate-limited or stopped sources are named, with counts", check_sources_named),
    ("F2.4: each citation counted once, in the most important category", check_counted_once),
    ("F2.4: run seconds, model tokens (from a branch), price not set", check_time_tokens_cost),
    ("F2.9: fake demo draft gives every card kind (TEST)", check_fake_demo_draft),
    ("F2.10: /extract returns a file's text; refuses bad files", check_extract_file_text),
    ("F3.3: /extract keeps paragraph breaks and one reference per line", check_extract_keeps_layout),
    (".docx and .txt file upload", check_docx_upload),
    ("empty, too large, wrong type and broken input are refused", check_bad_input),
    ("unknown job id gives 404", check_unknown_job),
    ("one failing record does not fail the job", check_failing_record),
    ("a failed job gives a short error, no traceback", check_whole_job_failure_is_short),
    ("report fields, order, cannot-tell rate, rate-limit warning", check_report_fields),
    ("multipart file upload (.txt, .docx) with the same limits", check_multipart_upload),
    ("CORS preflight: 200 for the 4 local dev origins, 400 for another", check_cors_only_local),
    ("CORS: the CITECHECK_ALLOWED_ORIGINS setting", check_cors_setting),
    ("Part D: start_from is checked; a good one marks the earlier citations",
     check_start_from_request),
]


def run_checks() -> int:
    import tempfile
    from pathlib import Path
    log = logging.getLogger("citecheck")
    old = log.level
    log.setLevel("CRITICAL")
    api.SERVICES = fake_services()
    old_runs_dir = api.RUNS_DIR
    temp = tempfile.TemporaryDirectory()
    api.RUNS_DIR = Path(temp.name) / "runs"   # fake runs are never saved in data/runs
    failed = 0
    try:
        for name, check in CHECKS:
            try:
                check()
                print(f"PASS {name}")
            except Exception as error:
                failed += 1
                print(f"FAIL {name}: {type(error).__name__} {error}")
    finally:
        api.SERVICES = None
        api.RUNS_DIR = old_runs_dir
        temp.cleanup()
        log.setLevel(old)
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return failed


def live_run() -> None:
    start_budget = budget.summary()
    if "groq" in start_budget["stopped"]:
        print("live run NOT RUN (rate limited)")
        return
    if start_budget.get("limits", budget.LIMITS)["groq"] - start_budget["groq"] < MAX_LIVE_CALLS:
        print("live run NOT RUN: not enough Groq budget left")
        return
    api.SERVICES = None   # the REAL services
    print("\n=== live run through the API on the made-up 3-citation draft")
    status, answer = start({"text": LIVE_DRAFT})
    job = client().get(f"/api/citecheck/jobs/{answer['job_id']}").json()
    print(f"POST status {status}; job status {job['status']}; progress {job['progress']}")
    report = client().get(f"/api/citecheck/jobs/{answer['job_id']}/report").json()
    print(f"counts: {report['counts']}  cannot-tell rate: {report['cannot_tell_rate']}")
    print(f"requests used: {report['requests_used']}  warning: {report['warning'] or '-'}")
    for entry in report["items"]:
        paper = entry["matched_paper"]
        print(f"- #{entry['number']} {entry['verdict']} ({entry['confidence']}), "
              f"retracted={entry['retracted']}: {entry['sentence'][:80]}")
        print(f"    paper: {paper['title'] + ' [' + str(paper['source']) + ']' if paper else '-'}")
        print(f"    review: {entry['review_reason'] or '-'}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    failed = run_checks()
    if len(sys.argv) > 1 and sys.argv[1] == "live" and not failed:
        live_run()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
