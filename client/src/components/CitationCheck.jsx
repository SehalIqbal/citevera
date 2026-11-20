import './CitationCheck.css';

export default function CitationCheck({ results }) {
  if (!results || results.length === 0) return null;

  const grounded = results.filter(r => r.grounded).length;
  const total = results.length;
  const percentage = Math.round((grounded / total) * 100);

  return (
    <div className="citation-check animate-fade-in">
      <div className="citation-header">
        <h3>Citation Verification</h3>
        <div className="citation-score">
          <span className={`score-value ${percentage >= 80 ? 'good' : percentage >= 50 ? 'medium' : 'poor'}`}>
            {percentage}%
          </span>
          <span className="score-label">grounded ({grounded}/{total})</span>
        </div>
      </div>

      <div className="citation-list">
        {results.map((r, i) => (
          <div key={i} className={`citation-item ${r.grounded ? 'grounded' : 'ungrounded'}`}>
            <span className={`citation-indicator ${r.grounded ? 'grounded' : 'ungrounded'}`}>
              {r.grounded ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="M5 13l4 4L19 7" /></svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="M12 9v2m0 4h.01M12 3a9 9 0 100 18 9 9 0 000-18z" /></svg>
              )}
            </span>
            <div className="citation-detail">
              <span className="citation-ref">{r.citation}</span>
              {r.source_paper && <span className="citation-source">- {r.source_paper}</span>}
            </div>
            <span className={`badge ${r.grounded ? 'badge-emerald' : 'badge-amber'}`}>
              {r.grounded ? 'Verified' : 'Unverified'}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
