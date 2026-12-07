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
| abstract_only | 50 | 0.64 | 0.543 | 0.905 | 0.679 | 0.7 | 0.0 | 1 |
| no_critic | 50 | 0.76 | 0.655 | 0.905 | 0.76 | 0.58 | 0.0 | 1 |
| full | 50 | 0.74 | 0.643 | 0.857 | 0.735 | 0.56 | 0.0 | 1 |
| meaning_only | 50 | 0.68 | 0.568 | 1.0 | 0.724 | 0.74 | 0.0 | 1 |
| keyword_only | 50 | 0.7 | 0.607 | 0.81 | 0.694 | 0.56 | 0.0 | 1 |

### 'cannot tell' counted as ok (negative)
In this table 'cannot tell' counts as ok (negative) for BOTH the gold label and the system's verdict. Only 'contradicted' and 'paper not found' gold rows are positive; if there are none, recall and F1 are n/a and accuracy is the share of citations the system does NOT flag.

| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 60 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 1.0 | n/a | n/a | n/a | 0.7 | 0.0 | 1 |
| no_critic | 50 | 1.0 | n/a | n/a | n/a | 0.58 | 0.0 | 1 |
| full | 50 | 1.0 | n/a | n/a | n/a | 0.56 | 0.0 | 1 |
| meaning_only | 50 | 1.0 | n/a | n/a | n/a | 0.74 | 0.0 | 1 |
| keyword_only | 50 | 1.0 | n/a | n/a | n/a | 0.56 | 0.0 | 1 |

### U1: checked rows only (rows marked 'not checked: table or fragment' left out)
- rows total 60, rows checked 51, rows not checked 9 ['B013', 'B018', 'B025', 'B028', 'B029', 'B032', 'B033', 'B044', 'B060']
- Cross-check: the rule flags exactly the 9 old table ids.
- 'Not checked' rows are never counted as correct or wrong.
- The checked-rows score uses the SAME saved answers on fewer rows. When the rule flags exactly the 9 old ids, it equals the old --no-table-fragments result. This is NOT a model improvement.

#### checked rows only, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 51 | 0.569 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 0.64 | 0.543 | 0.905 | 0.679 | 0.7 | 0.0 | 1 |
| no_critic | 50 | 0.76 | 0.655 | 0.905 | 0.76 | 0.58 | 0.0 | 1 |
| full | 50 | 0.74 | 0.643 | 0.857 | 0.735 | 0.56 | 0.0 | 1 |
| meaning_only | 50 | 0.68 | 0.568 | 1.0 | 0.724 | 0.74 | 0.0 | 1 |
| keyword_only | 50 | 0.7 | 0.607 | 0.81 | 0.694 | 0.56 | 0.0 | 1 |

#### checked rows only, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 51 | 1.0 | n/a | n/a | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 50 | 1.0 | n/a | n/a | n/a | 0.7 | 0.0 | 1 |
| no_critic | 50 | 1.0 | n/a | n/a | n/a | 0.58 | 0.0 | 1 |
| full | 50 | 1.0 | n/a | n/a | n/a | 0.56 | 0.0 | 1 |
| meaning_only | 50 | 1.0 | n/a | n/a | n/a | 0.74 | 0.0 | 1 |
| keyword_only | 50 | 1.0 | n/a | n/a | n/a | 0.56 | 0.0 | 1 |

### passages compared with what the labellers saw
- abstract_only: same passages as the labellers in 0 of 50 examples
- no_critic: same passages as the labellers in 45 of 50 examples
- full: same passages as the labellers in 15 of 50 examples
- meaning_only: same passages as the labellers in 2 of 50 examples
- keyword_only: same passages as the labellers in 0 of 50 examples

### only rows with the labellers' passages, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| abstract_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |
| no_critic | 45 | 0.778 | 0.654 | 0.944 | 0.773 | 0.578 | 0.0 | 0 |
| full | 15 | 0.867 | 0.0 | 0.0 | 0.0 | 0.067 | 0.0 | 0 |
| meaning_only | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0 |
| keyword_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |

### only rows with the labellers' passages, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| abstract_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |
| no_critic | 45 | 1.0 | n/a | n/a | n/a | 0.578 | 0.0 | 0 |
| full | 15 | 1.0 | n/a | n/a | n/a | 0.067 | 0.0 | 0 |
| meaning_only | 2 | 1.0 | n/a | n/a | n/a | 1.0 | 0.0 | 0 |
| keyword_only | 0 | n/a | n/a | n/a | n/a | n/a | n/a | 0 |

### tokens and cost
- existence: 60 examples, tokens {'input': 0, 'output': 0, 'estimated': 0}; price not set
- abstract_only: 60 examples, tokens {'input': 37129, 'output': 18126, 'estimated': 0}; price not set
- no_critic: 60 examples, tokens {'input': 43059, 'output': 23008, 'estimated': 0}; price not set
- full: 60 examples, tokens {'input': 70929, 'output': 34808, 'estimated': 0}; price not set
- meaning_only: 60 examples, tokens {'input': 43710, 'output': 19397, 'estimated': 0}; price not set
- keyword_only: 60 examples, tokens {'input': 42758, 'output': 22375, 'estimated': 0}; price not set
