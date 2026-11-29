Set A labels are AUTOMATIC (by construction), not checked by a human.

### 'cannot tell' counted as a flag (positive)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 64 | 0.5 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 64 | 0.562 | 0.534 | 0.969 | 0.689 | 0.891 | 0.0 | 0 |
| no_critic | 64 | 0.625 | 0.574 | 0.969 | 0.721 | 0.828 | 0.0 | 0 |
| full | 64 | 0.656 | 0.596 | 0.969 | 0.738 | 0.781 | 0.0 | 0 |
| meaning_only | 64 | 0.594 | 0.554 | 0.969 | 0.705 | 0.859 | 0.0 | 0 |
| keyword_only | 64 | 0.609 | 0.564 | 0.969 | 0.713 | 0.797 | 0.0 | 0 |

### 'cannot tell' counted as ok (negative)
| system | n | accuracy | precision | recall | F1 | cannot tell | could not verify | errors |
|---|---|---|---|---|---|---|---|---|
| existence | 64 | 0.5 | n/a | 0.0 | n/a | 0.0 | 0.0 | 0 |
| abstract_only | 64 | 0.484 | 0.0 | 0.0 | 0.0 | 0.891 | 0.0 | 0 |
| no_critic | 64 | 0.516 | 1.0 | 0.031 | 0.06 | 0.828 | 0.0 | 0 |
| full | 64 | 0.5 | 0.5 | 0.031 | 0.058 | 0.781 | 0.0 | 0 |
| meaning_only | 64 | 0.516 | 1.0 | 0.031 | 0.06 | 0.859 | 0.0 | 0 |
| keyword_only | 64 | 0.469 | 0.25 | 0.031 | 0.055 | 0.797 | 0.0 | 0 |

### tokens and cost
- existence: 64 examples, tokens {'input': 0, 'output': 0, 'estimated': 0}; price not set
- abstract_only: 64 examples, tokens {'input': 41827, 'output': 14971, 'estimated': 0}; price not set
- no_critic: 64 examples, tokens {'input': 48646, 'output': 17060, 'estimated': 0}; price not set
- full: 64 examples, tokens {'input': 80802, 'output': 27644, 'estimated': 0}; price not set
- meaning_only: 64 examples, tokens {'input': 48543, 'output': 16990, 'estimated': 0}; price not set
- keyword_only: 64 examples, tokens {'input': 48485, 'output': 17709, 'estimated': 0}; price not set
