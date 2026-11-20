import './CritiquePanel.css';

export default function CritiquePanel({ critique, consensus }) {
  if (!critique && !consensus) {
    return null;
  }

  return (
    <div className="critique-panel animate-fade-in">
      <div className="critique-grid">
        <div className="critique-section glass-card">
          <h3>Critical Analysis</h3>
          <div className="critique-content">
            {critique ? (
              critique.split('\n').map((line, i) => {
                if (line.startsWith('##') || line.startsWith('**')) {
                  return <h4 key={i}>{line.replace(/[#*]/g, '').trim()}</h4>;
                }
                if (line.trim()) {
                  return <p key={i}>{line}</p>;
                }
                return null;
              })
            ) : (
              <p className="empty-text">No critique available.</p>
            )}
          </div>
        </div>

        <div className="critique-section glass-card">
          <h3>Consensus & Conflicts</h3>
          <div className="critique-content">
            {consensus ? (
              consensus.split('\n').map((line, i) => {
                if (line.startsWith('##') || line.startsWith('**') || line.startsWith('-')) {
                  return <h4 key={i}>{line.replace(/[#*\-]/g, '').trim()}</h4>;
                }
                if (line.trim()) {
                  return <p key={i}>{line}</p>;
                }
                return null;
              })
            ) : (
              <p className="empty-text">No consensus analysis available.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
