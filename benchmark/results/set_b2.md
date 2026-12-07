Set B2 labels are AI labels: two separate AI passes (pass 1 = the working label), agreement 45/50. No human check has been done.

Gold labels: supported 31, cannot tell 19, contradicted 0, paper not found 0.
Note: Set B2 has 0 'contradicted' rows, so this set cannot measure whether the system finds 'contradicted' citations.
Note: Set B2 has 0 'paper not found' rows, so this set cannot measure whether the system finds 'paper not found' citations.
Gold positives: 19 of 50 when 'cannot tell' is a flag; 0 of 50 when it is ok.
Each system matches and retrieves passages itself; rows where the Matcher finds a different paper than the labellers saw are errors (not scored).

### 'cannot tell' counted as a flag (positive)
In this table 'cannot tell' counts as a flag (positive) for BOTH the gold label and the system's verdict: a gold 'cannot tell' row is a citation to flag.

| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 50 | 0.62 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 0.62 | 0.5 | 0.947 | 0.654 | 0.72 | 0.0 | 0 |
| no_critic | 50 | 0.56 | 0.463 | 1.0 | 0.633 | 0.82 | 0.0 | 0 |
| full | 50 | 0.58 | 0.474 | 0.947 | 0.632 | 0.76 | 0.0 | 0 |
| meaning_only | 50 | 0.6 | 0.487 | 1.0 | 0.655 | 0.78 | 0.0 | 0 |
| keyword_only | 50 | 0.64 | 0.514 | 0.947 | 0.666 | 0.7 | 0.0 | 0 |

### 'cannot tell' counted as ok (negative)
In this table 'cannot tell' counts as ok (negative) for BOTH the gold label and the system's verdict. Only 'contradicted' and 'paper not found' gold rows are positive; if there are none, recall and F1 are n/a and accuracy is the share of citations the system does NOT flag.

| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 50 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 1.0 | n/a | n/a | n/a | 0.72 | 0.0 | 0 |
| no_critic | 50 | 1.0 | n/a | n/a | n/a | 0.82 | 0.0 | 0 |
| full | 50 | 1.0 | n/a | n/a | n/a | 0.76 | 0.0 | 0 |
| meaning_only | 50 | 1.0 | n/a | n/a | n/a | 0.78 | 0.0 | 0 |
| keyword_only | 50 | 1.0 | n/a | n/a | n/a | 0.7 | 0.0 | 0 |

### rows where both label passes agree (45 of 50)

#### agreed rows only, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 45 | 0.689 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 45 | 0.6 | 0.438 | 1.0 | 0.609 | 0.711 | 0.0 | 0 |
| no_critic | 45 | 0.511 | 0.389 | 1.0 | 0.56 | 0.8 | 0.0 | 0 |
| full | 45 | 0.533 | 0.394 | 0.929 | 0.553 | 0.733 | 0.0 | 0 |
| meaning_only | 45 | 0.556 | 0.412 | 1.0 | 0.584 | 0.756 | 0.0 | 0 |
| keyword_only | 45 | 0.6 | 0.433 | 0.929 | 0.591 | 0.667 | 0.0 | 0 |

#### agreed rows only, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 45 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 45 | 1.0 | n/a | n/a | n/a | 0.711 | 0.0 | 0 |
| no_critic | 45 | 1.0 | n/a | n/a | n/a | 0.8 | 0.0 | 0 |
| full | 45 | 1.0 | n/a | n/a | n/a | 0.733 | 0.0 | 0 |
| meaning_only | 45 | 1.0 | n/a | n/a | n/a | 0.756 | 0.0 | 0 |
| keyword_only | 45 | 1.0 | n/a | n/a | n/a | 0.667 | 0.0 | 0 |

### U1: checked rows only (rows marked 'not checked: table or fragment' left out)
- rows total 50, rows checked 50, rows not checked 0 []
- Cross-check: the rule flags exactly the 0 old table ids.
- 'Not checked' rows are never counted as correct or wrong.
- The checked-rows score uses the SAME saved answers on fewer rows. When the rule flags exactly the 9 old ids, it equals the old --no-table-fragments result. This is NOT a model improvement.

#### checked rows only, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 50 | 0.62 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 0.62 | 0.5 | 0.947 | 0.654 | 0.72 | 0.0 | 0 |
| no_critic | 50 | 0.56 | 0.463 | 1.0 | 0.633 | 0.82 | 0.0 | 0 |
| full | 50 | 0.58 | 0.474 | 0.947 | 0.632 | 0.76 | 0.0 | 0 |
| meaning_only | 50 | 0.6 | 0.487 | 1.0 | 0.655 | 0.78 | 0.0 | 0 |
| keyword_only | 50 | 0.64 | 0.514 | 0.947 | 0.666 | 0.7 | 0.0 | 0 |

#### checked rows only, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 50 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 1.0 | n/a | n/a | n/a | 0.72 | 0.0 | 0 |
| no_critic | 50 | 1.0 | n/a | n/a | n/a | 0.82 | 0.0 | 0 |
| full | 50 | 1.0 | n/a | n/a | n/a | 0.76 | 0.0 | 0 |
| meaning_only | 50 | 1.0 | n/a | n/a | n/a | 0.78 | 0.0 | 0 |
| keyword_only | 50 | 1.0 | n/a | n/a | n/a | 0.7 | 0.0 | 0 |

### passages compared with what the labellers saw
- abstract_only: same passages as the labellers in 5 of 50 examples
- no_critic: same passages as the labellers in 49 of 50 examples
- full: same passages as the labellers in 24 of 50 examples
- meaning_only: same passages as the labellers in 11 of 50 examples
- keyword_only: same passages as the labellers in 5 of 50 examples

### only rows with the labellers' passages, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| abstract_only | 5 | 0.6 | 0.5 | 1.0 | 0.667 | 0.8 | 0.0 | 0 |
| no_critic | 49 | 0.571 | 0.475 | 1.0 | 0.644 | 0.816 | 0.0 | 0 |
| full | 24 | 0.75 | 0.625 | 1.0 | 0.769 | 0.667 | 0.0 | 0 |
| meaning_only | 11 | 0.727 | 0.727 | 1.0 | 0.842 | 1.0 | 0.0 | 0 |
| keyword_only | 5 | 0.4 | 0.4 | 1.0 | 0.571 | 1.0 | 0.0 | 0 |

### only rows with the labellers' passages, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| abstract_only | 5 | 1.0 | n/a | n/a | n/a | 0.8 | 0.0 | 0 |
| no_critic | 49 | 1.0 | n/a | n/a | n/a | 0.816 | 0.0 | 0 |
| full | 24 | 1.0 | n/a | n/a | n/a | 0.667 | 0.0 | 0 |
| meaning_only | 11 | 1.0 | n/a | n/a | n/a | 1.0 | 0.0 | 0 |
| keyword_only | 5 | 1.0 | n/a | n/a | n/a | 1.0 | 0.0 | 0 |

### tokens and cost
- existence: 50 examples, tokens {'input': 0, 'output': 0, 'estimated': 0}; price not set
- abstract_only: 50 examples, tokens {'input': 36941, 'output': 16997, 'estimated': 0}; price not set
- no_critic: 50 examples, tokens {'input': 40537, 'output': 19373, 'estimated': 0}; price not set
- full: 50 examples, tokens {'input': 63177, 'output': 29790, 'estimated': 0}; price not set
- meaning_only: 50 examples, tokens {'input': 40415, 'output': 18864, 'estimated': 0}; price not set
- keyword_only: 50 examples, tokens {'input': 40960, 'output': 21153, 'estimated': 0}; price not set
