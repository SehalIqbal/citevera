import { useState } from 'react';
import { runEvaluation } from '../services/api';
import './EvaluationPage.css';

const BENCHMARK_QUERIES = [
  {
    query: 'How does Retrieval-Augmented Generation reduce hallucination in large language models?',
    ground_truth: 'Retrieval-Augmented Generation (RAG) reduces hallucination by grounding LLM outputs in retrieved documents from external knowledge bases. Instead of relying solely on parametric memory, the model conditions its generation on retrieved evidence, making outputs factually verifiable and traceable to sources.',
  },
  {
    query: 'What are the advantages of multi-agent AI systems over single LLM approaches for complex reasoning?',
    ground_truth: 'Multi-agent AI systems outperform single LLMs on complex reasoning by decomposing tasks into specialized subtasks handled by role-specific agents. This mirrors human team collaboration where different experts handle planning, execution, and critique.',
  },
  {
    query: 'How does Chain-of-Thought prompting improve LLM performance on reasoning tasks?',
    ground_truth: 'Chain-of-Thought prompting improves LLM reasoning by encouraging the model to generate intermediate reasoning steps before producing a final answer. This elicits step-by-step problem solving that mirrors human cognitive processes.',
  },
];

export default function EvaluationPage() {
  const [results, setResults] = useState([]);
  const [running, setRunning] = useState(false);
  const [currentIdx, setCurrentIdx] = useState(-1);

  const runBenchmark = async (idx) => {
    const item = BENCHMARK_QUERIES[idx];
    setRunning(true);
    setCurrentIdx(idx);

    try {
      const result = await runEvaluation(item.query, item.ground_truth);
      setResults(prev => {
        const updated = [...prev];
        updated[idx] = result;
        return updated;
      });
    } catch (e) {
      console.error('Evaluation error:', e);
    } finally {
      setRunning(false);
      setCurrentIdx(-1);
    }
  };

  const getBarWidth = (value) => `${Math.round((value || 0) * 100)}%`;

  return (
    <div className="evaluation-page">
      <div className="page-header">
        <h2>Evaluation Benchmark</h2>
        <p>Compare ResearchFlow multi-agent output vs single-LLM baseline using ROUGE and BLEU metrics.</p>
      </div>

      <div className="benchmark-list">
        {BENCHMARK_QUERIES.map((item, idx) => (
          <div key={idx} className="benchmark-card glass-card">
            <div className="benchmark-header">
              <p className="benchmark-query">{item.query}</p>
              <button
                className="eval-btn"
                onClick={() => runBenchmark(idx)}
                disabled={running}
              >
                {running && currentIdx === idx ? (
                  <><span className="spinner" /> Running...</>
                ) : (
                  'Evaluate'
                )}
              </button>
            </div>

            {results[idx] && (
              <div className="eval-results animate-fade-in">
                <div className="metrics-comparison">
                  <h4>ROUGE & BLEU Scores</h4>
                  {['rouge1_f', 'rouge2_f', 'rougeL_f', 'bleu'].map(metric => (
                    <div key={metric} className="metric-row">
                      <span className="metric-name">{metric.replace('_f', '').toUpperCase()}</span>
                      <div className="metric-bars">
                        <div className="bar-group">
                          <span className="bar-label">RF</span>
                          <div className="bar-track">
                            <div className="bar-fill researchflow" style={{ width: getBarWidth(results[idx].researchflow_metrics?.[metric]) }} />
                          </div>
                          <span className="bar-value">{((results[idx].researchflow_metrics?.[metric] || 0) * 100).toFixed(1)}%</span>
                        </div>
                        <div className="bar-group">
                          <span className="bar-label">Base</span>
                          <div className="bar-track">
                            <div className="bar-fill baseline" style={{ width: getBarWidth(results[idx].baseline_metrics?.[metric]) }} />
                          </div>
                          <span className="bar-value">{((results[idx].baseline_metrics?.[metric] || 0) * 100).toFixed(1)}%</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="eval-meta">
                  <span>{results[idx].papers_retrieved} papers</span>
                  <span>ResearchFlow: {results[idx].researchflow_answer?.split(/\s+/).length} words</span>
                  <span>Baseline: {results[idx].baseline_answer?.split(/\s+/).length} words</span>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
