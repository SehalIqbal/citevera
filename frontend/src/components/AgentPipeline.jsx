import './AgentPipeline.css';

const AGENT_ICONS = {
  planner: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
    </svg>
  ),
  searcher: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <circle cx="11" cy="11" r="8" />
      <path d="M21 21l-4.35-4.35" />
    </svg>
  ),
  rag: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M4 7v10c0 2 1 3 3 3h10c2 0 3-1 3-3V7c0-2-1-3-3-3H7C5 4 4 5 4 7z" />
      <path d="M8 8h8M8 12h8M8 16h4" />
    </svg>
  ),
  summarizer: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
    </svg>
  ),
  critic: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
    </svg>
  ),
  writer: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M15.232 5.232l3.536 3.536m-2.036-5.036a2.5 2.5 0 113.536 3.536L6.5 21.036H3v-3.572L16.732 3.732z" />
    </svg>
  ),
  citation_validator: (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
      <path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
    </svg>
  ),
};

const STATUS_COLORS = {
  pending: 'status-pending',
  running: 'status-running',
  completed: 'status-completed',
  failed: 'status-failed',
};

const STATUS_LABELS = {
  pending: 'Waiting',
  running: 'Processing',
  completed: 'Done',
  failed: 'Failed',
};

export default function AgentPipeline({ agents }) {
  if (!agents || agents.length === 0) return null;

  return (
    <div className="agent-pipeline">
      <h4 className="pipeline-title">AGENT PIPELINE</h4>
      <div className="pipeline-track">
        {agents.map((agent, idx) => (
          <div key={agent.id} className="pipeline-step">
            <div className={`agent-card ${STATUS_COLORS[agent.status]}`}>
              <span className="step-number">{idx + 1}</span>
              <div className="agent-icon-wrap">
                {AGENT_ICONS[agent.id]}
              </div>
              <div className="agent-info">
                <span className="agent-name">{agent.label}</span>
                <span className={`agent-status ${STATUS_COLORS[agent.status]}`}>
                  <span className="status-dot" />
                  {STATUS_LABELS[agent.status]}
                </span>
              </div>
            </div>
            {idx < agents.length - 1 && (
              <div className={`pipeline-arrow ${agents[idx + 1].status !== 'pending' ? 'active' : ''}`}>
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M9 5l7 7-7 7" />
                </svg>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
