import { useEffect, useState } from 'react';
import {
  NO_DETAIL, STATE_ICONS, TIP_NOW, TIP_WHAT, activeText, countText, detailLine, stateWord,
} from './agents';

// One agent in the panel: icon + state word, the count, the citations it works on
// now, and a two-part tip. The tip opens on hover, keyboard focus and tap, and
// Escape closes it. (Text rules: agents.js.)
export default function AgentStep({ agent, info }) {
  const [open, setOpen] = useState(false);
  const tipId = `agent-tip-${agent.key}`;
  const count = countText(info);
  const active = activeText(info);
  const detail = detailLine(info);

  // While the tip is open, Escape closes it (also when it was opened by hover).
  useEffect(() => {
    if (!open) return undefined;
    const closeOnEscape = (event) => { if (event.key === 'Escape') setOpen(false); };
    document.addEventListener('keydown', closeOnEscape);
    return () => document.removeEventListener('keydown', closeOnEscape);
  }, [open]);

  return (
    <li className={`agent-step state-${info.state}`}
      onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      {/* A button so keyboard users can reach it; a tap focuses and clicks it. */}
      <button type="button" className="agent-row" aria-describedby={tipId}
        onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        onClick={() => setOpen(true)}>
        <span className="agent-icon" aria-hidden="true">{STATE_ICONS[info.state] || '○'}</span>
        <span className="agent-text">
          <span className="agent-name">
            {agent.name}
            {agent.model && <span className="agent-tag">AI model</span>}
          </span>
          <span className="agent-state">{stateWord(info)}</span>
          {(count || active) && (
            <span className="agent-count">{[count, active].filter(Boolean).join(' · ')}</span>
          )}
        </span>
      </button>
      {/* Always in the page (for aria-describedby), shown only when open. */}
      <div role="tooltip" id={tipId} className="agent-tip" hidden={!open}>
        <div className="agent-tip-part">
          <p className="agent-tip-title">{TIP_WHAT}</p>
          <p>{agent.what}</p>
          {agent.note && <p>{agent.note}</p>}
        </div>
        <div className="agent-tip-part">
          <p className="agent-tip-title">{TIP_NOW}</p>
          <p className={detail === NO_DETAIL ? 'agent-tip-empty' : ''}>{detail}</p>
        </div>
      </div>
    </li>
  );
}
