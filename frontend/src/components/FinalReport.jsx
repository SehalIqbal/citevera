import ReactMarkdown from 'react-markdown';
import './FinalReport.css';

export default function FinalReport({ content, references }) {
  if (!content) return null;

  return (
    <div className="final-report animate-fade-in">
      <div className="report-card glass-card">
        <div className="report-header">
          <h3>Research Synthesis</h3>
          <span className="badge badge-emerald">{content.split(/\s+/).length} words</span>
        </div>
        <div className="report-body">
          <ReactMarkdown>{content}</ReactMarkdown>
        </div>
      </div>

      {references && (
        <div className="references-card glass-card">
          <h4>References</h4>
          <pre className="references-text">{references}</pre>
        </div>
      )}
    </div>
  );
}
