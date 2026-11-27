"""
ResearchFlow Server — Evaluation Module
ROUGE and BLEU scoring comparing multi-agent vs single-LLM baseline.
"""
from __future__ import annotations
import json
from typing import Dict, List, Optional
import nltk
from nltk.translate.bleu_score import sentence_bleu, SmoothingFunction
from rouge_score import rouge_scorer

try:
    nltk.data.find("tokenizers/punkt")
except LookupError:
    nltk.download("punkt", quiet=True)
try:
    nltk.data.find("tokenizers/punkt_tab")
except LookupError:
    nltk.download("punkt_tab", quiet=True)


def compute_rouge(hypothesis: str, reference: str) -> Dict[str, float]:
    scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2", "rougeL"], use_stemmer=True)
    scores = scorer.score(reference, hypothesis)
    return {
        "rouge1_f": round(scores["rouge1"].fmeasure, 4),
        "rouge2_f": round(scores["rouge2"].fmeasure, 4),
        "rougeL_f": round(scores["rougeL"].fmeasure, 4),
    }


def compute_bleu(hypothesis: str, reference: str) -> float:
    ref_tokens = nltk.word_tokenize(reference.lower())
    hyp_tokens = nltk.word_tokenize(hypothesis.lower())
    smoother = SmoothingFunction().method4
    return round(sentence_bleu([ref_tokens], hyp_tokens, smoothing_function=smoother), 4)


def evaluate_response(hypothesis: str, reference: str) -> Dict[str, float]:
    rouge = compute_rouge(hypothesis, reference)
    bleu = compute_bleu(hypothesis, reference)
    return {**rouge, "bleu": bleu, "response_length_words": len(hypothesis.split())}


def get_single_llm_baseline(query: str) -> str:
    """Direct single-LLM answer for comparison."""
    from core.config import settings
    from langchain_core.messages import HumanMessage, SystemMessage

    llm = settings.get_llm(temperature=0.3)
    messages = [
        SystemMessage(content="You are a helpful academic assistant. Answer the research question thoroughly."),
        HumanMessage(content=query),
    ]
    response = llm.invoke(messages)
    return (getattr(response, "content", None) or getattr(response, "text", "") or "").strip()


class EvaluationRunner:
    def __init__(self):
        from .orchestrator import PipelineOrchestrator
        self.pipeline = PipelineOrchestrator()

    async def evaluate_single_query(self, query: str, ground_truth: Optional[str] = None) -> Dict:
        import asyncio
        result = await self.pipeline.run(query)
        researchflow_answer = result.final_answer

        loop = asyncio.get_event_loop()
        baseline_answer = await loop.run_in_executor(None, get_single_llm_baseline, query)

        output = {
            "query": query,
            "researchflow_answer": researchflow_answer,
            "baseline_answer": baseline_answer,
            "papers_retrieved": len(result.papers),
        }

        if ground_truth:
            output["ground_truth"] = ground_truth
            output["researchflow_metrics"] = evaluate_response(researchflow_answer, ground_truth)
            output["baseline_metrics"] = evaluate_response(baseline_answer, ground_truth)
            output["comparison"] = {
                k: round(output["researchflow_metrics"][k] - output["baseline_metrics"][k], 4)
                for k in output["researchflow_metrics"]
            }
        return output
