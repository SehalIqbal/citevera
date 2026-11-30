"""
Build benchmark/synthetic_refs.csv: a SYNTHETIC test of the Matcher (not
natural data). No model calls, no web calls. See UPGRADE_PLAN.md section 7.

30 unique cited references are taken from the Set B rows (development set) with
a fixed seed. Only references whose text holds the matched title and a year
can be used (the title and year are changed below). Each gives three rows:
  REAL           the reference unchanged (control)
  FABRICATED     same authors, year and venue, an INVENTED title (written by
                 hand below, not by a model); DOI and URLs removed
  WRONG_DETAILS  the real title, another first author, every year outside the
                 title shifted by -4; DOI and URLs removed
Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\build_synthetic_refs.py
"""
import csv
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from citecheck import author_year, matcher  # noqa: E402

SEED = 31
COUNT = 30
YEAR_SHIFT = -4
SET_B = HERE / "to_label_labelled.csv"
OUT = HERE / "synthetic_refs.csv"

# Invented titles, one per sampled reference IN THE SAMPLE ORDER (same field as
# the real paper). Written by hand for this test; as far as I know none is a
# real paper title, and the run will show whether a source finds one.
FAKE_TITLES = [
    "Curriculum-guided self-verification for long-horizon reasoning in small language models",
    "Frequency-aware rotary scaling for stable extrapolation beyond the training context",
    "Self-ranked demonstration pools for zero-shot reasoning in large language models",
    "Data-efficient power laws for sparse mixture language models",
    "Coverage-penalized lattice decoding for grounded image paragraph generation",
    "Instruction mixture balancing with task-level curriculum weights",
    "Prompt ensembles as implicit regularizers for multitask zero-shot transfer",
    "Licensed-code filtering pipelines for permissive multilingual code pretraining",
    "Sparse rank-adaptive adapters for parameter-efficient multilingual fine-tuning",
    "A participatory governance framework for training open multilingual language models at scale",
    "Grounded persona consistency in open-domain dialog agents with retrieval feedback",
    "Chain-of-thought distillation across task mixtures for compact instruction models",
    "Block-sparse kernel attention with learned global tokens for genomic sequences",
    "Token budget allocation under fixed compute for autoregressive pretraining",
    "Adaptive leaky activations for very deep convolutional networks on large-scale recognition",
    "Late-interaction retrieval with pretrained encoders: A systematic comparison",
    "Safety evaluation report for a multimodal assistant model",
    "Recurrent attention over external memory for multi-hop question answering",
    "Layered knowledge probes for auditing factual recall in chat models",
    "Training dialogue models to cite retrieved evidence with calibrated abstention",
    "On the saturation of sigmoid units in deep supervised networks",
    "Micro-perceptron filters for convolutional feature abstraction",
    "A curated multilingual web corpus with document-level deduplication for language modeling",
    "Abstract-first prompting: Principle extraction improves multi-step reasoning",
    "Conversational item ranking with instruction-tuned language models for cold-start users",
    "Search-augmented long-form answering with comparison-based reward models",
    "Retrieval-conditioned instruction tuning for medium-sized decoder models",
    "Measuring functional correctness of program synthesis with unit-test sampling",
    "Cross-lingual exemplar selection for arithmetic reasoning in large language models",
    "Negative-sampling strategies for dual-encoder passage ranking in open-domain question answering",
]
# Made-up first-author names for WRONG_DETAILS (one per reference).
OTHER_AUTHORS = [
    "P. Okonkwo", "L. Haverkamp", "S. Lindqvist", "M. Ferreira-Lobo", "T. Nakashima",
    "R. Albescu", "K. Vandermeer", "D. Ostrowska", "A. Quintero", "H. Mbeki",
    "J. Szabados", "E. Rautio", "N. Castellano", "B. Oyelaran", "C. Thorsby",
    "F. Kalnins", "G. Abernathy", "I. Petrakis", "O. Lundgren", "Y. Hadjiev",
    "U. Brennecke", "V. Moravec", "W. Achterberg", "Z. Kowalczuk", "Q. Delacroix",
    "S. Oyelowo", "L. Brandauer", "M. Tchakarov", "K. Ivarsson", "R. Montalvo",
]
URL_OR_DOI = re.compile(r"\s*(?:URL\s+)?(?:https?://\S+|\bdoi:\s*\S+|\b10\.\d{4,9}/\S+)",
                        re.IGNORECASE)
YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def title_span(reference: str, title: str) -> re.Match | None:
    """Where the matched title is written in the reference (case and punctuation
    may differ)."""
    pattern = r"\W+".join(re.escape(w) for w in matcher.words(title))
    return re.search(pattern, reference, flags=re.IGNORECASE)


def sample() -> list[dict]:
    """30 unique Set B references with the title in the text and a year (seed 31)."""
    with open(SET_B, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    unique = {}
    for row in rows:
        unique.setdefault(row["cited_reference"], row)
    usable = [r for ref, r in unique.items() if title_span(ref, r["matched_title"])
              and matcher.entry_year(ref)]
    random.Random(SEED).shuffle(usable)
    return usable[:COUNT]


def fabricated(reference: str, title: str, fake: str) -> str:
    span = title_span(reference, title)
    changed = reference[:span.start()] + fake + reference[span.end():]
    return URL_OR_DOI.sub("", changed)


def wrong_details(reference: str, title: str, other_author: str) -> str:
    span = title_span(reference, title)
    before, kept, after = reference[:span.start()], reference[span.start():span.end()], reference[span.end():]
    shift = lambda text: YEAR.sub(lambda m: str(int(m.group()) + YEAR_SHIFT), text)  # noqa: E731
    first = author_year.entry_surname(matcher.strip_number(reference))
    before = before.replace(first, other_author, 1)
    return URL_OR_DOI.sub("", shift(before) + kept + shift(after))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    chosen = sample()
    assert len(chosen) == COUNT == len(FAKE_TITLES) == len(OTHER_AUTHORS)
    out = []
    for n, row in enumerate(chosen):
        ref, title = row["cited_reference"], row["matched_title"]
        for kind, text in (("REAL", ref),
                           ("FABRICATED", fabricated(ref, title, FAKE_TITLES[n])),
                           ("WRONG_DETAILS", wrong_details(ref, title, OTHER_AUTHORS[n]))):
            out.append({"id": f"S{len(out) + 1:03d}", "kind": kind, "reference_text": text,
                        "source_id": row["id"], "synthetic": "yes"})
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)
    print(f"{len(out)} synthetic rows -> {OUT.name} (seed {SEED})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
