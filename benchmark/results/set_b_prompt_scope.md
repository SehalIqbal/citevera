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
| no_critic | 51 | 0.843 | 0.818 | 0.818 | 0.818 | 0.412 | 0.0 | 0 |

### 'cannot tell' counted as ok (negative)
In this table 'cannot tell' counts as ok (negative) for BOTH the gold label and the system's verdict. Only 'contradicted' and 'paper not found' gold rows are positive; if there are none, recall and F1 are n/a and accuracy is the share of citations the system does NOT flag.

| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| no_critic | 51 | 0.98 | 0.0 | n/a | n/a | 0.412 | 0.0 | 0 |

### U1: checked rows only (rows marked 'not checked: table or fragment' left out)
- rows total 60, rows checked 51, rows not checked 9 ['B013', 'B018', 'B025', 'B028', 'B029', 'B032', 'B033', 'B044', 'B060']
- Cross-check: the rule flags exactly the 9 old table ids.
- 'Not checked' rows are never counted as correct or wrong.
- The checked-rows score uses the SAME saved answers on fewer rows. When the rule flags exactly the 9 old ids, it equals the old --no-table-fragments result. This is NOT a model improvement.

#### checked rows only, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| no_critic | 51 | 0.843 | 0.818 | 0.818 | 0.818 | 0.412 | 0.0 | 0 |

#### checked rows only, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| no_critic | 51 | 0.98 | 0.0 | n/a | n/a | 0.412 | 0.0 | 0 |

### passages compared with what the labellers saw
- no_critic: same passages as the labellers in 51 of 51 examples

### only rows with the labellers' passages, 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| no_critic | 51 | 0.843 | 0.818 | 0.818 | 0.818 | 0.412 | 0.0 | 0 |

### only rows with the labellers' passages, 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| no_critic | 51 | 0.98 | 0.0 | n/a | n/a | 0.412 | 0.0 | 0 |

### tokens and cost
- no_critic: 60 examples, tokens {'input': 43909, 'output': 18656, 'estimated': 0}; price not set
