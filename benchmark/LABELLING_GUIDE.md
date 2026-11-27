# Labelling guide for `to_label.csv` (Set B)

This file holds real citing sentences from published papers, each with
short passages from the paper it cites. Your job: decide, as a careful human
reader, whether the passages support the sentence. Nobody has labelled these
rows yet, and the file contains **no answer from the system**, so you are not
influenced by it.

## How to read one row

| Column | What it is |
|---|---|
| `id` | The row number (B001, B002, ...). |
| `paper_id` | The arXiv paper the sentence comes from. |
| `sentence` | The citing sentence, as the tool read it from the PDF (small text errors are possible). |
| `claim_checked` | The part of the sentence about THIS citation (only different from `sentence` when the sentence cites several works). Judge this part. |
| `cited_reference` | The reference entry, as written in the paper. |
| `matched_title`, `matched_year`, `matched_doi` | The real paper the tool matched to that reference. |
| `evidence_passages` | Up to 5 short passages from that paper, separated by ` || `. |
| `label_person_1`, `label_person_2` | Your label (one person per column). |
| `notes` | Anything worth knowing (why you were unsure, a text error, ...). |

## The labels (write exactly one of these)

- **supported**: the passages clearly say what the claim says about the cited paper.
- **contradicted**: the passages clearly say the opposite of the claim.
- **cannot tell**: the passages do not mention the claim, or are not clear enough.
  This is NOT the same as "unsupported": the full paper may still support it.
- **paper not found**: the matched paper is clearly NOT the paper in
  `cited_reference` (wrong title, wrong authors).

## Rules

1. Use only the passages in the row. Do not use what you know about the paper.
2. If you are unsure between two labels, choose **cannot tell** and write why
   in `notes`.
3. Small PDF errors in the sentence (a missing hyphen, a joined word) do not
   matter; judge the meaning.
4. Do not look at the system's output for these rows before you finish.

## Two people

- Person 1 labels all rows in `label_person_1`.
- Person 2 labels at least 20 rows (for example B001 to B020) in
  `label_person_2`, **without looking at person 1's labels**.
- Report the agreement on those rows: how many labels are the same, and
  where you disagreed. Then agree on one final label per row and write it
  in `label_person_1`.

## When you are done

Run `backend\venv\Scripts\python.exe benchmark\load.py`. It checks that every
label is one of the four words above and prints the counts.
