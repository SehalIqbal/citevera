import { useState, useCallback, useEffect, useRef } from 'react';
import { useWebSocket } from './useWebSocket';

const AGENT_NAMES = {
  planner: { label: 'Planner', icon: 'P', color: 'violet' },
  searcher: { label: 'Searcher', icon: 'S', color: 'blue' },
  rag: { label: 'RAG Engine', icon: 'R', color: 'blue' },
  summarizer: { label: 'Summarizer', icon: 'M', color: 'amber' },
  critic: { label: 'Critic', icon: 'C', color: 'amber' },
  writer: { label: 'Writer', icon: 'W', color: 'emerald' },
  citation_validator: { label: 'Validator', icon: 'V', color: 'emerald' },
};

const INITIAL_AGENTS = Object.keys(AGENT_NAMES).map(id => ({
  id,
  ...AGENT_NAMES[id],
  status: 'pending',
  message: '',
}));

export function useResearch() {
  const [pipelineStatus, setPipelineStatus] = useState('idle'); // idle | running | completed | error
  const [agents, setAgents] = useState(INITIAL_AGENTS);
  const [query, setQuery] = useState('');
  const processedCountRef = useRef(0);
  const { status: wsStatus, events, result, error, connect, disconnect } = useWebSocket();

  const updateAgentStatus = useCallback((agentId, status, message) => {
    setAgents(prev => prev.map(a =>
      a.id === agentId ? { ...a, status, message } : a
    ));
  }, []);

  // Process new WebSocket events in useEffect (NOT during render)
  useEffect(() => {
    if (events.length > processedCountRef.current) {
      const newEvents = events.slice(processedCountRef.current);
      newEvents.forEach(event => {
        const { type, agent, message } = event;
        if (!agent || !AGENT_NAMES[agent]) return;

        if (type === 'agent_start') {
          updateAgentStatus(agent, 'running', message);
        } else if (type === 'agent_complete') {
          updateAgentStatus(agent, 'completed', message);
        } else if (type === 'agent_progress') {
          updateAgentStatus(agent, 'running', message);
        } else if (type === 'error') {
          updateAgentStatus(agent, 'failed', message);
        } else if (type === 'refinement') {
          updateAgentStatus('critic', 'running', message);
          updateAgentStatus('searcher', 'pending', 'Re-searching...');
        }
      });
      processedCountRef.current = events.length;
    }
  }, [events, updateAgentStatus]);

  // Start a new research query
  const startResearch = useCallback((q, deepResearch = false) => {
    setQuery(q);
    setAgents(INITIAL_AGENTS);
    setPipelineStatus('running');
    processedCountRef.current = 0;
    connect(q, deepResearch);
  }, [connect]);

  const reset = useCallback(() => {
    setQuery('');
    setAgents(INITIAL_AGENTS);
    setPipelineStatus('idle');
    processedCountRef.current = 0;
    disconnect();
  }, [disconnect]);

  // Derive pipeline status from WS state
  let derivedStatus = pipelineStatus;
  if (result) derivedStatus = 'completed';
  if (error) derivedStatus = 'error';

  return {
    query,
    pipelineStatus: derivedStatus,
    agents,
    result,
    error,
    wsStatus,
    events,
    startResearch,
    reset,
  };
}
