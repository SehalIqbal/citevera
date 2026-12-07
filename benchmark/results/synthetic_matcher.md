# Matcher test with made-up references (SYNTHETIC)

**These are SYNTHETIC tests, not natural data.** 30 real references from Set B (seed 31), each also with an invented title (FABRICATED) and with a changed first author and year (WRONG_DETAILS). Only the Matcher ran (no Retriever, no Judge, no Groq). Expectations were fixed before the run (UPGRADE_PLAN.md section 7). The Matcher was not changed.

External lookups: 41 (cached answers are not counted).

'source skipped' = at least one of the 4 sources was not asked or did not answer (here: Semantic Scholar was rate limited and then stopped; once an arXiv timeout). Then 'could not verify' rests on the sources that answered.

| kind | rows | matched | could not verify | errors | source skipped |
|---|---|---|---|---|---|
| REAL | 30 | 30 | 0 | 0 | 0 |
| FABRICATED | 30 | 0 | 30 | 0 | 0 |
| WRONG_DETAILS | 30 | 1 | 29 | 0 | 0 |

## FABRICATED references that got a match

- none

## WRONG_DETAILS: outcome and the notes the app shows

- S003 (from B005): could not verify; no author/year warning; note: "found a paper with this title in arxiv ('DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning', 2025), but the first author and the year in the reference do not fit; please check the referen"
- S006 (from B037): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2310.05209 is 'Scaling Laws of RoPE-based Extrapolation' in arxiv); please check the reference | found a paper wit"
- S009 (from B015): matched; author/year warning: ['matched paper: first author not found among its first 3 authors']; note: 'matched paper: first author not found among its first 3 authors | year note: the paper found by the ID in your reference has the year 2023, your reference has another or none; its title and first author fit, so this is n'
- S012 (from B034): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Scaling Laws for Neural Language Models', 2020), but the first author and the year in the reference do not fit; please check the reference | no paper in openalex, arxiv, crossr"
- S015 (from B020): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Diverse Beam Search for Improved Description of Complex Scenes', 2018), but the first author and the year in the reference do not fit; please check the reference | no paper in "
- S018 (from B042): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2301.13688 is 'The Flan Collection: Designing Data and Methods for Effective Instruction Tuning' in arxiv); please"
- S021 (from B002): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Multitask Prompted Training Enables Zero-Shot Task Generalization', 2022), but the first author and the year in the reference do not fit; please check the reference | no paper "
- S024 (from B006): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2305.06161 is 'StarCoder: may the source be with you!' in arxiv); please check the reference | found a paper with "
- S027 (from B040): could not verify; no author/year warning; note: "found a paper with this title in openalex ('LoRA: Low-Rank Adaptation of Large Language Models', 2022), but the first author and the year in the reference do not fit; please check the reference | no paper in openalex, cr"
- S030 (from B024): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2211.05100 is 'BLOOM: A 176B-Parameter Open-Access Multilingual Language Model' in arxiv); please check the refere"
- S033 (from B039): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2201.08239 is 'LaMDA: Language Models for Dialog Applications' in arxiv); please check the reference | found a pap"
- S036 (from B049): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2210.11416 is 'Scaling Instruction-Finetuned Language Models' in arxiv); please check the reference | found a pape"
- S039 (from B026): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Big Bird: Transformers for Longer Sequences', 2020), but the first author and the year in the reference do not fit; please check the reference | no paper in openalex, crossref,"
- S042 (from B046): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2203.15556 is 'Training Compute-Optimal Large Language Models' in arxiv); please check the reference | found a pap"
- S045 (from B018): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Delving Deep into Rectifiers: Surpassing Human-Level Performance on ImageNet Classification', 2015), but the first author and the year in the reference do not fit; please check"
- S048 (from B019): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Dense Text Retrieval Based on Pretrained Language Models: A Survey', 2024), but the first author and the year in the reference do not fit; please check the reference | no paper"
- S051 (from B027): could not verify; no author/year warning; note: "found a paper with this title in openalex ('GPT-4 Technical Report', 2023), but the first author and the year in the reference do not fit; please check the reference | no paper in openalex, crossref, arxiv matches well e"
- S054 (from B051): could not verify; no author/year warning; note: "found a paper with this title in openalex ('End-To-End Memory Networks', 2015), but the first author and the year in the reference do not fit; please check the reference | no paper in openalex, crossref, arxiv matches we"
- S057 (from B013): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2306.09296 is 'KoLA: Carefully Benchmarking World Knowledge of Large Language Models' in arxiv); please check the "
- S060 (from B057): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2203.11147 is 'Teaching language models to support answers with verified quotes' in arxiv); please check the refer"
- S063 (from B030): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Understanding the difficulty of training deep feedforward neural networks', 2010), but the first author and the year in the reference do not fit; please check the reference | n"
- S066 (from B028): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (1312.4400 is 'Network In Network' in arxiv); please check the reference | found a paper with this title in openale"
- S069 (from B059): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2101.00027 is 'The Pile: An 800GB Dataset of Diverse Text for Language Modeling' in arxiv); please check the refer"
- S072 (from B012): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2310.06117 is 'Take a Step Back: Evoking Reasoning via Abstraction in Large Language Models' in arxiv); please che"
- S075 (from B014): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2305.07001 is 'Recommendation as Instruction Following: A Large Language Model Empowered Recomm' in arxiv); please"
- S078 (from B031): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2112.09332 is 'WebGPT: Browser-assisted question-answering with human feedback' in arxiv); please check the refere"
- S081 (from B060): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2310.07713 is 'InstructRetro: Instruction Tuning post Retrieval-Augmented Pretraining' in arxiv); please check the"
- S084 (from B044): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2107.03374 is 'Evaluating Large Language Models Trained on Code' in arxiv); please check the reference | found a p"
- S087 (from B045): could not verify; no author/year warning; note: "the arXiv ID in your reference points to this paper, but the first author in your reference does not fit (2210.03057 is 'Language Models are Multilingual Chain-of-Thought Reasoners' in arxiv); please check the reference "
- S090 (from B021): could not verify; no author/year warning; note: "found a paper with this title in openalex ('Dense Passage Retrieval for Open-Domain Question Answering', 2020), but the first author and the year in the reference do not fit; please check the reference | no paper in open"

## REAL references that did not match

- none
