"""
Make a claim-only version of Set A: drop "method-use" sentences such as
"We used beam search ... [38]", where the cited paper may say nothing about
the citing authors' own settings.

Rule-based only: no model calls, and no verdicts or results were used to
choose the rules. (The rules WERE shaped by reading the 100 Set A sentences;
see DECISIONS.md. They must not be changed after seeing any verdicts.)

Run from the project root:
  backend\\venv\\Scripts\\python.exe benchmark\\filter_set_a.py

Reads  benchmark/set_a_auto_pairs.csv (left unchanged)
Writes benchmark/set_a_claims.csv: the same columns plus
  about_cited_work  yes/no (the strict rule: the cited work is the subject)
  filter_reason     why the sentence was kept
Both rows of a pair (supported + wrong) are kept or dropped together.
The labels are still AUTOMATIC and not checked by a human.
"""
import csv
import random
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "set_a_auto_pairs.csv"
TARGET = HERE / "set_a_claims.csv"
NEW_COLUMNS = ["about_cited_work", "filter_reason"]
SAMPLE_SEED = 44

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

# A citation marker: [12], [3, 4], [5-7], (Smith et al., 2020), (Smith, 2020)
MARK = r"(?:\[\d+(?:\s*[,–—-]\s*\d+)*\]|\([A-Z][^()]{0,60}?\d{4}[a-z]?\))"
# An author named in the text, optionally with its year: "Smith et al. (2014)"
AUTHOR = r"(?:[A-Z][^\s()]+ et al\.?(?:\s*\(\d{4}[a-z]?\))?)"
CITED = r"(?:" + MARK + r"|" + AUTHOR + r")"

# Verbs that report what the cited work did or found.
CLAIM = (r"(?:show|shows|showed|shown|propose|proposes|proposed|introduce|introduces|"
         r"introduced|find|finds|found|report|reports|reported|achieve|achieves|achieved|"
         r"demonstrate|demonstrates|demonstrated|present|presents|presented|observe|"
         r"observes|observed|argue|argues|argued|prove|proves|proved|suggest|suggests|"
         r"suggested|develop|develops|developed)")
# Verbs that describe what the cited method or dataset IS or DOES.
DESCRIBE = (r"(?:is|are|was|were|uses|utilizes|generates|learns|requires|applies|apply|"
            r"applied|builds|combines|employs|consists|computes|relies|maps|performs)")

# Strict rule 1: the cited work is the subject of a claim/description verb,
# e.g. "Self-RAG [25] introduces", "Goodfellow et al. (2014) applied".
# At most 1 word in between, and that word is not "and", "to", "or" or "we".
SUBJECT = re.compile(CITED + r"\s+(?:(?!and\b|to\b|we\b|or\b)[a-z]+\s+)?(?:"
                     + CLAIM + r"|" + DESCRIBE + r")\b")
# A citation right after one of these words is NOT the subject
# ("the network described in (Szegedy et al., 2014) is ..." -> the subject
# of "is" is "the network", not the citation).
NOT_SUBJECT_BEFORE = {"in", "by", "of", "from", "to", "with", "on", "for", "as", "than",
                      "see", "described", "like", "unlike"}
STRICT_OTHER = [
    re.compile(r"\b" + CLAIM + r"\s+(?:in|by)\s+" + CITED),          # "as shown in [12]"
    re.compile(r"\b(?:has|have)\s+been\s+(?:shown|found|reported|demonstrated)\b", re.I),
    re.compile(r"^In\s+" + CITED + r"\s*,"),                         # "In [44], ..."
]

FIRST_PERSON = re.compile(r"\b(?:we|our|us)\b", re.I)
# "we used", "we also trained", "our model is evaluated" (up to 3 words in between)
METHOD_VERB = (r"(?:use|used|uses|using|adopt|adopted|follow|followed|set|train|trained|"
               r"evaluate|evaluated|compare|compared|employ|employed|apply|applied|"
               r"initiali[sz]e|initiali[sz]ed|run|ran|conduct|conducted|experiment|"
               r"experimented|build|built|share|replace|compute|minimi[sz]e|implement|"
               r"implemented|test|tested|choose|chose|fine-tune|fine-tuned)")
FIRST_PERSON_USE = re.compile(r"\b(?:we|our|us)\b\s+(?:\S+\s+){0,3}?" + METHOD_VERB + r"\b", re.I)
# Passive use by the citing authors: "is used", "was adopted", "were trained with".
# (Only is/are/was/were: "has been used in ..." usually reports earlier work.)
PASSIVE_USE = re.compile(r"\b(?:is|are|was|were)\s+(?:\w+\s+)?(?:used|adopted|employed|"
                         r"trained|initiali[sz]ed|encoded|implemented|utili[sz]ed|"
                         r"followed|carried out)\b", re.I)
# "as in [x]", "following [x]", "similar to [x]", "as done by X", "based on X [x]"
AS_IN = re.compile(r"\b(?:as in|following|similar to|as done (?:in|by)|follows|"
                   r"(?:is|are) based on)\s+(?:\S+\s+){0,2}?" + CITED)


# ---------------------------------------------------------------------------
# The decision for one sentence
# ---------------------------------------------------------------------------

def about_cited_work(sentence: str) -> bool:
    """Strict rule: the sentence makes a claim ABOUT the cited work itself."""
    s = " ".join(sentence.split())
    for match in SUBJECT.finditer(s):
        words_before = s[:match.start()].split()
        before = words_before[-1].lower().strip(",.;:(") if words_before else ""
        if before not in NOT_SUBJECT_BEFORE:
            return True
    return any(p.search(s) for p in STRICT_OTHER)


def mostly_formula(sentence: str) -> bool:
    """True when fewer than 60% of the tokens are ordinary words."""
    tokens = sentence.split()
    words = [t for t in tokens if re.fullmatch(r"[A-Za-z][a-z\-’']+[,.;:]?", t)]
    return len(words) < 0.6 * len(tokens)


def decide(sentence: str) -> tuple[bool, str, str]:
    """Return (keep?, about_cited_work yes/no, reason). The drop rules come first."""
    s = " ".join(sentence.split())
    strict = "yes" if about_cited_work(s) else "no"
    without_marks = re.sub(CITED, " ", s)
    if re.match(r"^\s*(?:see|cf\.?)\b", without_marks, re.I) or len(re.findall(r"[A-Za-z]{2,}", without_marks)) < 3:
        return False, strict, "drop: citation-only fragment"
    if len(s.split()) < 8:
        return False, strict, "drop: under 8 words"
    if mostly_formula(s):
        return False, strict, "drop: mostly formula or numbers"
    if FIRST_PERSON_USE.search(s):
        return False, strict, "drop: first-person method use"
    if PASSIVE_USE.search(s):
        return False, strict, "drop: passive method use"
    if AS_IN.search(s):
        return False, strict, "drop: method use ('as in [x]', 'following [x]', ...)"
    if FIRST_PERSON.search(s) and strict == "no":
        return False, strict, "drop: first person, about the citing authors' own work"
    if strict == "yes":
        return True, strict, "keep: claim about the cited work"
    return True, strict, "keep: background or factual claim"


# ---------------------------------------------------------------------------
# The whole file
# ---------------------------------------------------------------------------

def pair_key(row: dict) -> tuple:
    """Both rows of a pair share the paper and the sentence number."""
    return (row["paper_id"], row["sentence_number"])


def filter_rows(rows: list[dict]) -> tuple[list[dict], dict]:
    """Return (kept rows with the 2 new columns, {pair key: (keep, strict, reason)})."""
    decisions = {}
    for row in rows:
        if pair_key(row) not in decisions:
            decisions[pair_key(row)] = decide(row["sentence"])
    kept = []
    for row in rows:
        keep, strict, reason = decisions[pair_key(row)]
        if keep:
            kept.append(dict(row, about_cited_work=strict, filter_reason=reason))
    return kept, decisions


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(HERE))
    import load   # the same validator as for the full Set A

    with open(SOURCE, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        columns = list(reader.fieldnames)
        rows = list(reader)
    kept, decisions = filter_rows(rows)
    load.validate_set_a(kept)
    with open(TARGET, "w", encoding="utf-8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=columns + NEW_COLUMNS)
        writer.writeheader()
        writer.writerows(kept)

    first_row = {}
    for row in rows:
        first_row.setdefault(pair_key(row), row)
    kept_keys = [k for k, d in decisions.items() if d[0]]
    dropped_keys = [k for k, d in decisions.items() if not d[0]]
    print("NOTE: the labels are still AUTOMATIC and not checked by a human.\n")
    print(f"sentences kept: {len(kept_keys)} of {len(decisions)} "
          f"({len(kept)} rows written to {TARGET.name})")
    print(f"about_cited_work = yes: {sum(decisions[k][1] == 'yes' for k in kept_keys)} of the kept")
    print("\nper paper (kept / all):")
    all_per_paper = Counter(k[0] for k in decisions)
    kept_per_paper = Counter(k[0] for k in kept_keys)
    for paper, total in all_per_paper.items():
        print(f"  {paper:12} {kept_per_paper[paper]:3} / {total}")
    print("\nreasons:")
    for reason, n in Counter(d[2] for d in decisions.values()).most_common():
        print(f"  {n:3}  {reason}")

    rng = random.Random(SAMPLE_SEED)
    for name, keys in (("KEPT", kept_keys), ("DROPPED", dropped_keys)):
        print(f"\n10 random {name} sentences (seed {SAMPLE_SEED}):")
        for key in rng.sample(keys, min(10, len(keys))):
            row = first_row[key]
            text = " ".join(row["sentence"].split())[:90]
            print(f"  {row['id']} [{decisions[key][1]}] {decisions[key][2]} | {text}")
    if "--all" in sys.argv:
        print("\nall decisions:")
        for key, (keep, strict, reason) in decisions.items():
            row = first_row[key]
            print(f"  {row['id']} {strict:3} {reason} | {' '.join(row['sentence'].split())[:100]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
