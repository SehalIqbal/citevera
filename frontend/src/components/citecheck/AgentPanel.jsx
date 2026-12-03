import AgentStep from './AgentStep';
import { AGENTS, agentInfo, hasAgentPanel, panelTitle } from './agents';
import './AgentPanel.css';

// Agent panel (Part E): the 7 agents in pipeline order, joined by short lines,
// with their live state from the polled job status. Hidden when the server
// sends no "agents" (an older server). After the run it stays, quiet (no pulse).
export default function AgentPanel({ agents, running }) {
  if (!hasAgentPanel(agents)) return null;
  return (
    <aside className={`agent-panel ${running ? 'is-running' : 'is-finished'}`}
      aria-labelledby="agent-panel-title">
      <h2 id="agent-panel-title" className="agent-panel-title">{panelTitle(running)}</h2>
      <p className="agent-panel-hint">Hover, focus or tap a step to see what it does.</p>
      <ol className="agent-flow">
        {AGENTS.map((agent) => (
          <AgentStep key={agent.key} agent={agent} info={agentInfo(agents, agent.key)} />
        ))}
      </ol>
    </aside>
  );
}
