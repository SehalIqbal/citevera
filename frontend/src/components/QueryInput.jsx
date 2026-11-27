import { useState } from 'react';
import './QueryInput.css';

const EXAMPLES = [
  'How does Retrieval-Augmented Generation reduce hal...',
  'What are the advantages of multi-agent AI systems ...',
  'How does Chain-of-Thought prompting improve LLM pe...',
];

const FULL_EXAMPLES = [
  'How does Retrieval-Augmented Generation reduce hallucination in LLMs?',
  'What are the advantages of multi-agent AI systems for complex reasoning?',
  'How does Chain-of-Thought prompting improve LLM performance?',
];

export default function QueryInput({ onSubmit, disabled }) {
  const [query, setQuery] = useState('');
  const [deepResearch, setDeepResearch] = useState(false);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (query.trim() && !disabled) {
      onSubmit(query.trim(), deepResearch);
    }
  };

  return (
    <div className="query-input-container">
      <div className="examples-row">
        <span className="examples-label">Try:</span>
        {EXAMPLES.map((ex, i) => (
          <button
            key={i}
            className="example-chip"
            onClick={() => setQuery(FULL_EXAMPLES[i])}
            disabled={disabled}
          >
            <span className="chip-dot" />
            {ex}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="query-form">
        <div className="input-card glass-card">
          <textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Enter your research question..."
            rows={3}
            disabled={disabled}
            className="query-textarea"
          />
          <div className="input-footer">
            <label className="deep-toggle">
              <input
                type="checkbox"
                checked={deepResearch}
                onChange={(e) => setDeepResearch(e.target.checked)}
                disabled={disabled}
              />
              <span className="toggle-check" />
              <span className="toggle-icon">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="11" cy="11" r="8" /><path d="M21 21l-4.35-4.35" />
                </svg>
              </span>
              <span className="toggle-label">Deep Research</span>
            </label>
            <button type="submit" className="submit-btn" disabled={disabled || !query.trim()}>
              {disabled ? (
                <><span className="spinner" /> Running...</>
              ) : (
                <>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z" />
                  </svg>
                  Run ResearchFlow
                </>
              )}
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}
