// Agent panel (Part E, step 2B): the fixed words and the text rules of the live
// agent panel. Plain functions, so scripts/check_display.mjs can test them.
// The data comes from the polled job status: job.agents[key] =
//   { state, now, done, total, detail, problems }   (older servers: no "agents").

// The 7 agents in pipeline order. "model": true = uses an AI model (gets a tag).
export const AGENTS = [
  { key: 'finder', name: 'Finder', model: false,
    what: 'Reads your draft and finds every sentence that points to a source, and the list '
      + 'of sources at the end.',
    note: 'AI model only as a backup.' },
  { key: 'matcher', name: 'Matcher', model: false,
    what: 'Takes each source from your list and looks for the real paper in public libraries '
      + 'of research papers.' },
  { key: 'retraction', name: 'Retraction checker', model: false,
    what: 'Checks if the paper was officially withdrawn. Papers only posted on arXiv cannot be '
      + 'checked this way.' },
  { key: 'retriever', name: 'Retriever', model: false,
    what: 'Gets the text of the paper and picks the few parts most related to your sentence.' },
  { key: 'judge', name: 'Judge', model: true,
    what: 'An AI model reads those parts and decides if the paper really says what your '
      + 'sentence claims.' },
  { key: 'critic', name: 'Critic', model: true,
    what: 'If the Judge is unsure, it asks for a second look at more parts of the paper.' },
  { key: 'reporter', name: 'Reporter', model: false,
    what: 'Collects all the answers and shows them on this page. These are hints for a human '
      + 'to check, not a final judgement.' },
];

export const TIP_WHAT = 'What it does';
export const TIP_NOW = 'Right now, for your draft';
export const NO_DETAIL = 'No detail available';

// An icon AND a word for each state (never colour alone). Icons are decoration only.
export const STATE_ICONS = {
  waiting: '○', working: '●', done: '✓', skipped: '–', error: '✕',
};

// What the panel uses when the server sent nothing for an agent.
const EMPTY = { state: 'waiting', now: [], done: null, total: null, detail: '', problems: 0 };

export function agentInfo(agents, key) {
  return { ...EMPTY, ...((agents && agents[key]) || {}) };
}

// The panel is shown only when the server sends "agents" (older servers do not).
export function hasAgentPanel(agents) {
  return Boolean(agents) && typeof agents === 'object' && Object.keys(agents).length > 0;
}

function plural(count, word) {
  return `${count} ${word}${count === 1 ? '' : 's'}`;
}

// "waiting", "working", "done", "skipped", "error", or "done · 1 problem".
export function stateWord(info) {
  if (info.state === 'done' && info.problems > 0) {
    return `done · ${plural(info.problems, 'problem')}`;
  }
  return info.state;
}

// "5 of 15" ("" when there is no count: Finder, Reporter, or not known yet).
export function countText(info) {
  if (info.done === null || info.done === undefined || !info.total) return '';
  return `${info.done} of ${info.total}`;
}

// "citation 6" or "citations 4, 5, 6" ("" when it works on none).
export function activeText(info) {
  const now = info.now || [];
  if (now.length === 0) return '';
  if (now.length === 1) return `citation ${now[0]}`;
  return `citations ${now.join(', ')}`;
}

// The right part of the tip. With several citations at once, the detail may
// belong to any of them, so it is called the "latest update".
export function detailLine(info) {
  const detail = (info.detail || '').trim();
  if (!detail) return NO_DETAIL;
  return (info.now || []).length > 1 ? `Latest update: ${detail}` : detail;
}

export function panelTitle(running) {
  return running ? 'How your draft is being checked' : 'How your draft was checked';
}
