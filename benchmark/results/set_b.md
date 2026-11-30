Set B labels are AI-labelled (one blind AI pass, compared with a second AI pass, 90% agreement). No human check has been done.

Gold labels: supported 34, cannot tell 26, contradicted 0, paper not found 0.
Note: Set B has 0 'contradicted' rows, so this set cannot measure whether the system finds 'contradicted' citations.
Note: Set B has 0 'paper not found' rows, so this set cannot measure whether the system finds 'paper not found' citations.
Gold positives: 26 of 60 when 'cannot tell' is a flag; 0 of 60 when it is ok.
Each system matches and retrieves passages itself; rows where the Matcher finds a different paper than the labellers saw are errors (not scored).

### 'cannot tell' counted as a flag (positive)
In this table 'cannot tell' counts as a flag (positive) for BOTH the gold label and the system's verdict: a gold 'cannot tell' row is a citation to flag.

| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 60 | 0.567 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 60 | 0.683 | 0.59 | 0.885 | 0.708 | 0.65 | 0.0 | 0 |
| no_critic | 60 | 0.783 | 0.697 | 0.885 | 0.78 | 0.533 | 0.0 | 0 |
| full | 60 | 0.75 | 0.677 | 0.808 | 0.737 | 0.5 | 0.0 | 0 |
| meaning_only | 60 | 0.617 | 0.535 | 0.885 | 0.667 | 0.717 | 0.0 | 0 |
| keyword_only | 60 | 0.667 | 0.583 | 0.808 | 0.677 | 0.583 | 0.0 | 0 |

### 'cannot tell' counted as ok (negative)
In this table 'cannot tell' counts as ok (negative) for BOTH the gold label and the system's verdict. Only 'contradicted' and 'paper not found' gold rows are positive; if there are none, recall and F1 are n/a and accuracy is the share of citations the system does NOT flag.

| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 60 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 60 | 1.0 | n/a | n/a | n/a | 0.65 | 0.0 | 0 |
| no_critic | 60 | 0.983 | 0.0 | n/a | n/a | 0.533 | 0.0 | 0 |
| full | 60 | 0.983 | 0.0 | n/a | n/a | 0.5 | 0.0 | 0 |
| meaning_only | 60 | 1.0 | n/a | n/a | n/a | 0.717 | 0.0 | 0 |
| keyword_only | 60 | 0.983 | 0.0 | n/a | n/a | 0.583 | 0.0 | 0 |

### U1: checked rows only (rows marked 'not checked: table or fragment' left out)
- rows total 60, rows checked 51, rows not checked 9 ['B013', 'B018', 'B025', 'B028', 'B029', 'B032', 'B033', 'B044', 'B060']
- Cross-check: the rule flags exactly the 9 old table ids.
- 'Not checked' rows are never counted as correct or wrong.
- The checked-rows score uses the SAME saved answers on fewer rows. When the rule flags exactly the 9 old ids, it equals the old --no-table-fragments result. This is NOT a model improvement.

#### checked rows only, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 51 | 0.569 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 51 | 0.706 | 0.606 | 0.909 | 0.727 | 0.647 | 0.0 | 0 |
| no_critic | 51 | 0.843 | 0.769 | 0.909 | 0.833 | 0.49 | 0.0 | 0 |
| full | 51 | 0.784 | 0.72 | 0.818 | 0.766 | 0.471 | 0.0 | 0 |
| meaning_only | 51 | 0.647 | 0.556 | 0.909 | 0.69 | 0.706 | 0.0 | 0 |
| keyword_only | 51 | 0.725 | 0.643 | 0.818 | 0.72 | 0.529 | 0.0 | 0 |

#### checked rows only, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 51 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 51 | 1.0 | n/a | n/a | n/a | 0.647 | 0.0 | 0 |
| no_critic | 51 | 0.98 | 0.0 | n/a | n/a | 0.49 | 0.0 | 0 |
| full | 51 | 0.98 | 0.0 | n/a | n/a | 0.471 | 0.0 | 0 |
| meaning_only | 51 | 1.0 | n/a | n/a | n/a | 0.706 | 0.0 | 0 |
| keyword_only | 51 | 0.98 | 0.0 | n/a | n/a | 0.529 | 0.0 | 0 |

### passages compared with what the labellers saw
- abstract_only: same passages as the labellers in 0 of 60 examples
- no_critic: same passages as the labellers in 60 of 60 examples
- full: same passages as the labellers in 26 of 60 examples
- meaning_only: same passages as the labellers in 3 of 60 examples
- keyword_only: same passages as the labellers in 2 of 60 examples

### only rows with the labellers' passages, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| abstract_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |
| no_critic | 60 | 0.783 | 0.697 | 0.885 | 0.78 | 0.533 | 0.0 | 0 |
| full | 26 | 0.846 | 0.75 | 0.5 | 0.6 | 0.115 | 0.0 | 0 |
| meaning_only | 3 | 0.667 | 1.0 | 0.667 | 0.8 | 0.667 | 0.0 | 0 |
| keyword_only | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0 |

### only rows with the labellers' passages, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| abstract_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |
| no_critic | 60 | 0.983 | 0.0 | n/a | n/a | 0.533 | 0.0 | 0 |
| full | 26 | 0.962 | 0.0 | n/a | n/a | 0.115 | 0.0 | 0 |
| meaning_only | 3 | 1.0 | n/a | n/a | n/a | 0.667 | 0.0 | 0 |
| keyword_only | 2 | 1.0 | n/a | n/a | n/a | 1.0 | 0.0 | 0 |

### tokens and cost
- existence: 60 examples, tokens {'input': 0, 'output': 0, 'estimated': 0}; price not set
- abstract_only: 60 examples, tokens {'input': 44672, 'output': 17457, 'estimated': 0}; price not set
- no_critic: 60 examples, tokens {'input': 51295, 'output': 20664, 'estimated': 0}; price not set
- full: 60 examples, tokens {'input': 82843, 'output': 30567, 'estimated': 0}; price not set
- meaning_only: 60 examples, tokens {'input': 51831, 'output': 18325, 'estimated': 0}; price not set
- keyword_only: 60 examples, tokens {'input': 51071, 'output': 23307, 'estimated': 0}; price not set
