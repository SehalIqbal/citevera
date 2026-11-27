"""
Make review.csv from candidates.csv so that a person can check the rows by hand.
Only rows with an abstract are kept. Each row gets a "problem_hint" (what may be
wrong with it), a column "cited paper is only background" ("yes" if the sentence
says "we" or "our"), a column "claim_style" ("likely" if it sounds like a claim
about the cited work) and an empty "keep" column for y or n.
Order: "likely" rows with no hints first, then the other rows with fewest hints.
No network use.

Run:  python pilot/make_review_file.py      candidates.csv   -> review.csv
      python pilot/make_review_file.py 2    candidates_2.csv -> review_2.csv
"""
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATES_FILE = HERE / "candidates.csv"
REVIEW_FILE = HERE / "review.csv"

# A sentence with "we"/"our" is mostly about the authors' own work, so the cited
# paper may be only background. This is a rough hint: read the sentence.
BACKGROUND_COLUMN = "cited paper is only background"

# Words often used to say what another paper did.
CLAIM_WORDS = re.compile(
    r"\b(propose[sd]?|introduce[sd]?|show(s|ed|n)?|demonstrate[sd]?|report(s|ed)?"
    r"|achieve[sd]?|present(s|ed)?|obtain(s|ed)?|outperform(s|ed)?|found|developed)\b",
    flags=re.IGNORECASE)

# The columns you check come first.
REVIEW_COLUMNS = ["keep", "problem_hint", BACKGROUND_COLUMN, "claim_style",
                  "sentence", "abstract", "matched_title", "reference_text",
                  "citing_paper_id", "similarity", "lookup_method"]

# "=" , Greek letters, math operators and math letters.
EQUATION_SYMBOL = re.compile(r"[=Ͱ-Ͽ∀-⋿\U0001d400-\U0001d7ff]")

# The sentence starts with a section number ("2.2 Retriever") or a heading word.
GLUED_HEADING = re.compile(
    r"^(\d+(\.\d+)*\.?\s+[A-Z]"
    r"|(Abstract|Introduction|Related Work|Background|Method|Experiments|Conclusion)\s+[A-Z])")

# Very common words that do not say what the claim is about.
COMMON_WORDS = {"the", "and", "for", "are", "was", "were", "that", "this", "these",
                "those", "with", "from", "have", "has", "been", "which", "such",
                "also", "can", "our", "see", "use", "used", "using", "more", "than",
                "its", "their", "they", "not", "but", "all", "one", "two", "like",
                "similar", "shown", "show", "shows", "table", "figure", "details"}
MIN_CLAIM_WORDS = 5   # our own starting values; a hint only
MAX_LENGTH = 350      # characters


def find_problems(sentence: str) -> list[str]:
    """Return a list of hints about what may be wrong with a sentence.
    An empty list means no hint was found. It does NOT prove the row is good."""
    hints = []
    if EQUATION_SYMBOL.search(sentence):
        hints.append("equation symbol")
    if GLUED_HEADING.search(sentence):
        hints.append("heading glued to the front")

    without_citation = re.sub(r"\[[^\]]*\]", "", sentence)  # remove [7]
    words = re.findall(r"[A-Za-z]{3,}", without_citation)
    claim_words = [w for w in words if w.lower() not in COMMON_WORDS]
    if len(claim_words) < MIN_CLAIM_WORDS:
        hints.append("few real claim words")

    if re.search(r"https?:|www\.", sentence):
        hints.append("web link (footnote mixed in?)")
    if re.search(r"\b(Table|Figure|Fig\.|Section|Sec\.)\s*\(?\d", sentence):
        hints.append("points to a table, figure or section")
    if len(sentence) > MAX_LENGTH:
        hints.append("very long (mixed-up text?)")
    return hints


def background_hint(sentence: str) -> str:
    """Return "yes" if the sentence says "we" or "our", else ""."""
    return "yes" if re.search(r"\b(we|our)\b", sentence, flags=re.IGNORECASE) else ""


def claim_style(sentence: str) -> str:
    """Return "likely" if the sentence has a claim word and no "we"/"our",
    else "". A rough hint: it does NOT check that the claim is about the cited
    paper, or that the abstract supports it."""
    if CLAIM_WORDS.search(sentence) and not background_hint(sentence):
        return "likely"
    return ""


def sort_key(row: dict) -> tuple[bool, int]:
    """Smaller comes first. First part: False for "likely" rows with no hints.
    Second part: the number of hints ("yes" in the background column counts)."""
    hints = len(find_problems(row["sentence"])) + (row[BACKGROUND_COLUMN] == "yes")
    top = row["claim_style"] == "likely" and hints == 0
    return (not top, hints)


def has_answers(path: Path) -> bool:
    """True if review.csv already exists and must not be overwritten: it has
    something in "keep", or we cannot find the "keep" column at all."""
    if not path.exists():
        return False
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        if "keep" not in (reader.fieldnames or []):
            return True
        return any((row["keep"] or "").strip() for row in reader)


def make_review_file(candidates_file: Path, review_file: Path) -> None:
    """Read a candidates file and write a review file."""
    if has_answers(review_file):
        print(f"Stopping: {review_file.name} already exists and may hold your answers.")
        print("Rename or delete it first if you really want a new one.")
        sys.exit(1)

    with open(candidates_file, encoding="utf-8-sig", newline="") as f:
        candidates = [row for row in csv.DictReader(f) if row["abstract"].strip()]

    review = []
    for row in candidates:
        hints = find_problems(row["sentence"])
        review.append({**row, "keep": "", "problem_hint": "; ".join(hints),
                       BACKGROUND_COLUMN: background_hint(row["sentence"]),
                       "claim_style": claim_style(row["sentence"])})
    review.sort(key=sort_key)  # rows with the same key keep their old order

    # "utf-8-sig" lets Excel show accents and symbols correctly.
    with open(review_file, "w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(review)

    clean = sum(1 for row in review
                if not row["problem_hint"] and not row[BACKGROUND_COLUMN])
    background = sum(1 for row in review if row[BACKGROUND_COLUMN])
    print(f"Saved {review_file.name}: {len(review)} rows")
    print(f"  clean (no hint at all): {clean}")
    print(f"  with at least one hint: {len(review) - clean}")
    print(f"  of all rows, '{BACKGROUND_COLUMN}': {background}")
    likely = [row for row in review if row["claim_style"] == "likely"]
    print(f"  claim_style 'likely': {len(likely)}, of these with no hints (top rows): "
          f"{sum(1 for row in likely if not row['problem_hint'])}")


if __name__ == "__main__":
    if sys.argv[1:] == ["2"]:
        make_review_file(HERE / "candidates_2.csv", HERE / "review_2.csv")
    elif not sys.argv[1:]:
        make_review_file(CANDIDATES_FILE, REVIEW_FILE)
    else:
        print("Usage: python make_review_file.py [2]")
