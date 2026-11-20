import { useState } from 'react';
import { useResearch } from '../hooks/useResearch';
import QueryInput from '../components/QueryInput';
import AgentPipeline from '../components/AgentPipeline';
import PaperGrid from '../components/PaperGrid';
import CritiquePanel from '../components/CritiquePanel';
import FinalReport from '../components/FinalReport';
import CitationCheck from '../components/CitationCheck';
import StatsPanel from '../components/StatsPanel';
import './ResearchPage.css';

const TABS = [
  { id: 'report', label: 'Report' },
  { id: 'papers', label: 'Papers' },
  { id: 'critique', label: 'Critique' },
  { id: 'citations', label: 'Citations' },
  { id: 'stats', label: 'Stats' },
];

export default function ResearchPage() {
  const { pipelineStatus, agents, result, error, startResearch, reset } = useResearch();
  const [activeTab, setActiveTab] = useState('report');

  const isRunning = pipelineStatus === 'running';
  const isCompleted = pipelineStatus === 'completed';

  return (
    <div className="research-page">
      <div className="page-header">
        <h2>Research Assistant</h2>
        <p>Ask a complex research question and get a comprehensive, AI-synthesized answer grounded in academic literature.</p>
      </div>

      <QueryInput onSubmit={startResearch} disabled={isRunning} />

      {(isRunning || isCompleted || error) && (
        <div className="pipeline-section">
          <AgentPipeline agents={agents} />

          {error && (
            <div className="error-banner">
              <span>Warning:</span>
              <p>{error}</p>
              <button onClick={reset} className="reset-btn">Try Again</button>
            </div>
          )}
        </div>
      )}

      {!isRunning && !isCompleted && !error && (
        <div className="info-banner">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
            <path d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p>ResearchFlow uses multiple specialized agents to conduct in-depth research and deliver high-quality, evidence-based answers.</p>
        </div>
      )}

      {isCompleted && result && (
        <div className="results-section animate-fade-in">
          <div className="results-header">
            <h3>Results</h3>
            <button onClick={reset} className="new-query-btn">+ New Query</button>
          </div>

          <div className="tabs">
            {TABS.map(tab => (
              <button
                key={tab.id}
                className={`tab-btn ${activeTab === tab.id ? 'active' : ''}`}
                onClick={() => setActiveTab(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="tab-content">
            {activeTab === 'report' && (
              <FinalReport content={result.final_answer} references={result.references} />
            )}
            {activeTab === 'papers' && (
              <PaperGrid papers={result.papers} />
            )}
            {activeTab === 'critique' && (
              <CritiquePanel critique={result.critique} consensus={result.consensus} />
            )}
            {activeTab === 'citations' && (
              <CitationCheck results={result.citation_results} />
            )}
            {activeTab === 'stats' && (
              <StatsPanel result={result} />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
