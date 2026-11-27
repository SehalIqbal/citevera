Set A labels are AUTOMATIC (by construction), not checked by a human.

### 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 3 | 0.667 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 3 | 0.333 | 0.333 | 1.0 | 0.5 | 1.0 | 0.0 | 0 |
| no_critic | 3 | 0.333 | 0.333 | 1.0 | 0.5 | 1.0 | 0.0 | 0 |
| full | 3 | 0.333 | 0.333 | 1.0 | 0.5 | 1.0 | 0.0 | 0 |
| meaning_only | 3 | 0.333 | 0.333 | 1.0 | 0.5 | 1.0 | 0.0 | 0 |
| keyword_only | 3 | 0.333 | 0.333 | 1.0 | 0.5 | 1.0 | 0.0 | 0 |

### 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 3 | 0.667 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 3 | 0.667 | n/a | 0.0 | n/a | 1.0 | 0.0 | 0 |
| no_critic | 3 | 0.667 | n/a | 0.0 | n/a | 1.0 | 0.0 | 0 |
| full | 3 | 0.667 | n/a | 0.0 | n/a | 1.0 | 0.0 | 0 |
| meaning_only | 3 | 0.667 | n/a | 0.0 | n/a | 1.0 | 0.0 | 0 |
| keyword_only | 3 | 0.667 | n/a | 0.0 | n/a | 1.0 | 0.0 | 0 |

### tokens and cost
- existence: 3 examples, tokens {'input': 0, 'output': 0, 'estimated': 0}; price not set
- abstract_only: 3 examples, tokens {'input': 2029, 'output': 466, 'estimated': 0}; price not set
- no_critic: 3 examples, tokens {'input': 2269, 'output': 901, 'estimated': 0}; price not set
- full: 3 examples, tokens {'input': 4576, 'output': 1866, 'estimated': 0}; price not set
- meaning_only: 3 examples, tokens {'input': 2387, 'output': 693, 'estimated': 0}; price not set
- keyword_only: 3 examples, tokens {'input': 2333, 'output': 797, 'estimated': 0}; price not set
