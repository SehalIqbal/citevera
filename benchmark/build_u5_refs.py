"""
Build the U5 test references (UPGRADE_PLAN.md section 8). No model calls.
  benchmark/u5_dev.csv      DEVELOPMENT: the references of arXiv 2307.00610
                            (natural) + the 30 synthetic REAL references (seed 31)
                            rewritten in 3 styles
  benchmark/u5_heldout.csv  HELD-OUT (run once, after the fix): the other 20
                            usable Set B references (seed 32) in the same 3 styles
The 3 styles (rewritten from the parts of the real reference):
  unquoted  "Authors. Title. Venue, Year."
  apa       "Surname, I., Surname, I., & Surname, I. (Year). Title. Venue."
  springer  "Surname, I., Surname, I.: Title. In: Venue (Year)"
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\build_u5_refs.py
"""
import csv
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "backend"))

import build_set_b2  # noqa: E402  (candidates: the numbered citing sentences of a paper)
import build_synthetic_refs as synth  # noqa: E402
from citecheck import matcher  # noqa: E402

HELDOUT_SEED = 32
NATURAL_PAPER = "2307.00610"
STYLES = ["unquoted", "apa", "springer"]
COLUMNS = ["id", "data", "style", "reference_text", "expected_title", "source_id"]
YEAR = re.compile(r"\b(?:19|20)\d\d\b")
URL_OR_DOI = synth.URL_OR_DOI


def parts(reference: str, title: str) -> dict:
    """Authors, title (as written), venue and year of one reference."""
    span = synth.title_span(reference, title)
    authors = matcher.strip_number(reference[:span.start()]).strip(" “”\"',.")
    venue = URL_OR_DOI.sub("", reference[span.end():])
    venue = YEAR.sub("", venue)
    venue = re.sub(r"^[\s“”\"',.]+", "", venue)          # the end of the old title
    venue = re.sub(r"^In\s+", "", venue)                  # "In ICCV" -> "ICCV"
    venue = re.sub(r"[\s,.;:()]+$", "", re.sub(r"\s+", " ", venue))
    names = [n.strip() for n in re.split(r",\s*(?:and\s+)?|\s+and\s+", authors) if n.strip()]
    return {"authors": authors, "names": names, "title": reference[span.start():span.end()],
            "venue": venue or "arXiv", "year": matcher.entry_year(reference)}


def inverted(name: str) -> str:
    """"Xiao Liu" or "X. Liu" -> "Liu, X."; a one-word name (an organisation) stays."""
    tokens = name.split()
    if len(tokens) == 1:
        return name
    initials = " ".join(t if t.endswith(".") else t[0] + "." for t in tokens[:-1])
    return f"{tokens[-1]}, {initials}"


def styled(p: dict, style: str) -> str:
    names = [inverted(n) for n in p["names"]]
    if style == "unquoted":
        return f"{p['authors']}. {p['title']}. {p['venue']}, {p['year']}."
    if style == "apa":
        authors = names[0] if len(names) == 1 else ", ".join(names[:-1]) + ", & " + names[-1]
        return f"{authors} ({p['year']}). {p['title']}. {p['venue']}."
    return f"{', '.join(names)}: {p['title']}. In: {p['venue']} ({p['year']})"   # springer


def set_b_split() -> tuple[list[dict], list[dict]]:
    """(the 30 synthetic REAL references, the other 20 usable ones, seed 32)."""
    with open(synth.SET_B, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    unique = {}
    for row in rows:
        unique.setdefault(row["cited_reference"], row)
    usable = [r for ref, r in unique.items() if synth.title_span(ref, r["matched_title"])
              and matcher.entry_year(ref)]
    dev = synth.sample()
    dev_refs = {r["cited_reference"] for r in dev}
    rest = [r for r in usable if r["cited_reference"] not in dev_refs]
    random.Random(HELDOUT_SEED).shuffle(rest)
    return dev, rest


def restyled(rows: list[dict], data: str, start: int) -> list[dict]:
    out = []
    for row in rows:
        p = parts(row["cited_reference"], row["matched_title"])
        for style in STYLES:
            out.append({"id": f"{data[0].upper()}{start + len(out):03d}", "data": data,
                        "style": style, "reference_text": styled(p, style),
                        "expected_title": row["matched_title"], "source_id": row["id"]})
    return out


def natural_rows() -> list[dict]:
    """The unique references of 2307.00610's usable numbered sentences (as written)."""
    found = build_set_b2.candidates(NATURAL_PAPER)
    refs = list(dict.fromkeys(record.reference_text for _, record in found))
    return [{"id": f"N{n:03d}", "data": "dev", "style": "natural (2307.00610)",
             "reference_text": ref, "expected_title": "", "source_id": NATURAL_PAPER}
            for n, ref in enumerate(refs, start=1)]


def write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    dev, heldout = set_b_split()
    assert len(dev) == 30 and len(heldout) == 20, (len(dev), len(heldout))
    natural = natural_rows()
    write(HERE / "u5_dev.csv", natural + restyled(dev, "dev", 1))
    write(HERE / "u5_heldout.csv", restyled(heldout, "heldout", 1))
    print(f"dev: {len(natural)} natural + {3 * len(dev)} restyled; heldout: {3 * len(heldout)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
