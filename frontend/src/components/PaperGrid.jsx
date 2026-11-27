import PaperCard from './PaperCard';
import './PaperGrid.css';

export default function PaperGrid({ papers }) {
  if (!papers || papers.length === 0) {
    return <div className="empty-state">No papers retrieved yet.</div>;
  }

  return (
    <div className="paper-grid">
      <div className="paper-grid-header">
        <h3>Retrieved Papers</h3>
        <span className="badge badge-blue">{papers.length} papers</span>
      </div>
      <div className="paper-list">
        {papers.map((paper, idx) => (
          <PaperCard key={paper.id || idx} paper={paper} index={idx} />
        ))}
      </div>
    </div>
  );
}
