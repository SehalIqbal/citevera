import './StatsPanel.css';

export default function StatsPanel({ result }) {
  if (!result) return null;

  const stats = [
    { label: 'Papers', value: result.papers?.length || 0, icon: '' },
    { label: 'Keywords', value: result.keywords?.length || 0, icon: '' },
    { label: 'Words', value: result.final_answer?.split(/\s+/).length || 0, icon: '' },
    { label: 'Confidence', value: `${Math.round((result.confidence_score || 0) * 100)}%`, icon: '' },
    { label: 'Iterations', value: (result.iteration || 0) + 1, icon: '' },
    { label: 'Citations', value: result.citation_results?.length || 0, icon: '' },
  ];

  return (
    <div className="stats-panel animate-fade-in">
      <h3 className="stats-title">Pipeline Statistics</h3>
      <div className="stats-grid">
        {stats.map((s, i) => (
          <div key={i} className="stat-card glass-card">
            <span className="stat-icon">{s.icon}</span>
            <span className="stat-value">{s.value}</span>
            <span className="stat-label">{s.label}</span>
          </div>
        ))}
      </div>

      {result.keywords?.length > 0 && (
        <div className="keywords-section">
          <h4>Search Keywords</h4>
          <div className="keyword-chips">
            {result.keywords.map((kw, i) => (
              <span key={i} className="keyword-chip">{kw}</span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
