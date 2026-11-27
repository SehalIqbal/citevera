import { useState, useEffect } from 'react';
import { listSessions, getResearchResult } from '../services/api';
import './HistoryPage.css';

export default function HistoryPage() {
  const [sessions, setSessions] = useState([]);
  const [selectedResult, setSelectedResult] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadSessions();
  }, []);

  const loadSessions = async () => {
    try {
      const data = await listSessions(20);
      setSessions(data);
    } catch (e) {
      console.error('Failed to load sessions:', e);
    } finally {
      setLoading(false);
    }
  };

  const viewSession = async (sessionId) => {
    try {
      const data = await getResearchResult(sessionId);
      setSelectedResult(data);
    } catch (e) {
      console.error('Failed to load session:', e);
    }
  };

  return (
    <div className="history-page">
      <div className="page-header">
        <h2>Research History</h2>
        <p>Browse your recent research sessions (stored in-memory).</p>
      </div>

      {loading ? (
        <div className="loading-state">
          <div className="skeleton" style={{ height: 60, marginBottom: 8 }} />
          <div className="skeleton" style={{ height: 60, marginBottom: 8 }} />
          <div className="skeleton" style={{ height: 60 }} />
        </div>
      ) : sessions.length === 0 ? (
        <div className="empty-state">
          <p>No research sessions yet. Run a query to get started!</p>
        </div>
      ) : (
        <div className="history-layout">
          <div className="session-list">
            {sessions.map((s) => (
              <div
                key={s.session_id}
                className={`session-card glass-card ${selectedResult?.session_id === s.session_id ? 'selected' : ''}`}
                onClick={() => viewSession(s.session_id)}
              >
                <div className="session-query">{s.query}</div>
                <div className="session-meta">
                  <span className={`badge ${s.status === 'completed' ? 'badge-emerald' : s.status === 'running' ? 'badge-blue' : 'badge-red'}`}>
                    {s.status}
                  </span>
                  <span className="session-time">{new Date(s.created_at).toLocaleString()}</span>
                </div>
              </div>
            ))}
          </div>

          {selectedResult?.result && (
            <div className="session-detail glass-card animate-fade-in">
              <h3>Query</h3>
              <p className="detail-query">{selectedResult.query}</p>
              <h3>Answer Preview</h3>
              <p className="detail-answer">{selectedResult.result.final_answer?.slice(0, 800)}...</p>
              <div className="detail-stats">
                <span>{selectedResult.result.papers?.length || 0} papers</span>
                <span>{selectedResult.result.final_answer?.split(/\s+/).length || 0} words</span>
                <span>{Math.round((selectedResult.result.confidence_score || 0) * 100)}% confidence</span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
