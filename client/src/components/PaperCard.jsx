import { useState } from 'react';
import './PaperCard.css';

const SOURCE_BADGES = {
  arxiv: { label: 'ArXiv', className: 'badge-blue' },
  semantic_scholar: { label: 'S2', className: 'badge-violet' },
  citation_graph: { label: 'Cited', className: 'badge-amber' },
};

export default function PaperCard({ paper, index }) {
  const [expanded, setExpanded] = useState(false);
  const badge = SOURCE_BADGES[paper.source] || { label: paper.source, className: 'badge-blue' };

  return (
    <div className="paper-card glass-card animate-fade-in" style={{ animationDelay: `${index * 0.06}s` }}>
      <div className="paper-header" onClick={() => setExpanded(!expanded)}>
        <div className="paper-index">{index + 1}</div>
        <div className="paper-meta">
          <h4 className="paper-title">{paper.title}</h4>
          <div className="paper-details">
            <span className="paper-authors">{(paper.authors || []).join(', ')}</span>
            <span className="paper-year">{paper.year}</span>
            <span className={`badge ${badge.className}`}>{badge.label}</span>
          </div>
        </div>
        <span className={`expand-icon ${expanded ? 'open' : ''}`}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 9l6 6 6-6" /></svg>
        </span>
      </div>

      {expanded && (
        <div className="paper-body">
          {paper.summary && (
            <div className="paper-section">
              <h5>Summary</h5>
              <p>{paper.summary}</p>
            </div>
          )}
          {paper.abstract && !paper.summary && (
            <div className="paper-section">
              <h5>Abstract</h5>
              <p>{paper.abstract}</p>
            </div>
          )}
          {paper.url && (
            <a href={paper.url} target="_blank" rel="noopener noreferrer" className="paper-link">
              View Paper
            </a>
          )}
        </div>
      )}
    </div>
  );
}
