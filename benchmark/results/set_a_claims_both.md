Set A labels are AUTOMATIC (by construction), not checked by a human.

### 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 74 | 0.5 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 74 | 0.608 | 0.562 | 0.973 | 0.712 | 0.851 | 0.0 | 0 |
| no_critic | 74 | 0.676 | 0.61 | 0.973 | 0.75 | 0.784 | 0.0 | 0 |
| full | 74 | 0.703 | 0.632 | 0.973 | 0.766 | 0.743 | 0.0 | 0 |
| meaning_only | 74 | 0.635 | 0.583 | 0.946 | 0.721 | 0.797 | 0.0 | 0 |
| keyword_only | 74 | 0.662 | 0.6 | 0.973 | 0.742 | 0.757 | 0.0 | 0 |

### 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 74 | 0.5 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 74 | 0.486 | 0.0 | 0.0 | 0.0 | 0.851 | 0.0 | 0 |
| no_critic | 74 | 0.514 | 1.0 | 0.027 | 0.053 | 0.784 | 0.0 | 0 |
| full | 74 | 0.5 | 0.5 | 0.027 | 0.051 | 0.743 | 0.0 | 0 |
| meaning_only | 74 | 0.514 | 1.0 | 0.027 | 0.053 | 0.797 | 0.0 | 0 |
| keyword_only | 74 | 0.473 | 0.25 | 0.027 | 0.049 | 0.757 | 0.0 | 0 |

### tokens and cost
- existence: 74 examples, tokens {'input': 0, 'output': 0, 'estimated': 0}; price not set
- abstract_only: 74 examples, tokens {'input': 48324, 'output': 17207, 'estimated': 0}; price not set
- no_critic: 74 examples, tokens {'input': 56199, 'output': 19804, 'estimated': 0}; price not set
- full: 74 examples, tokens {'input': 91386, 'output': 31451, 'estimated': 0}; price not set
- meaning_only: 74 examples, tokens {'input': 56003, 'output': 19814, 'estimated': 0}; price not set
- keyword_only: 74 examples, tokens {'input': 56374, 'output': 20732, 'estimated': 0}; price not set
