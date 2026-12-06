import { useEffect, useRef, useState } from 'react';
import AgentPanel from '../components/citecheck/AgentPanel';
import { hasAgentPanel } from '../components/citecheck/agents';
import HowToRead from '../components/citecheck/HowToRead';
import ResultCard from '../components/citecheck/ResultCard';
import StopSummary from '../components/citecheck/StopSummary';
import SummaryPanel from '../components/citecheck/SummaryPanel';
import {
  budgetWarning, filterButtons, filterKey, runCostLine,
} from '../components/citecheck/verdicts';
import { faviconDot, showFaviconDot } from '../components/citecheck/favicon';
import { BRAND } from '../brand';
import { extractFileText, getJob, getReport, startTextJob, wait } from '../services/citecheck';
import './CheckPage.css';

const NOTICE = 'These results are automatic flags for a human to review. They are not a '
  + 'judgement about any author, and a flag can be wrong.';
const PLACEHOLDER = 'Paste your draft with its reference list here, or upload a file.';
const PAGE_SIZE = 20;          // cards shown at first; "Show more" adds more
const POLL_MS = 1500;

function wordCount(text) {
  return text.trim() ? text.trim().split(/\s+/).length : 0;
}

export default function CheckPage() {
  const [text, setText] = useState('');
  const [fileName, setFileName] = useState('');   // the label of a chosen file
  const [reading, setReading] = useState(false);   // a file is being read
  const [phase, setPhase] = useState('idle');   // idle | running | done | failed
  const [error, setError] = useState('');
  const [progress, setProgress] = useState({ done: 0, total: null });
  const [events, setEvents] = useState([]);
  const [report, setReport] = useState(null);
  const [filter, setFilter] = useState('all');
  const [shown, setShown] = useState(PAGE_SIZE);
  // Part D: the exact text of the last run, for "Check the rest" (never read again
  // from the box, so citation numbers cannot shift if the box was changed).
  const [runText, setRunText] = useState('');
  // Part E: the live agent panel data from the last poll (null = none, or an
  // older server that does not send "agents").
  const [agents, setAgents] = useState(null);
  const busy = useRef(false);      // true while a check runs: blocks a double click
  const stopped = useRef(false);   // set when the page is left, so polling stops
  const fileInput = useRef(null);  // the hidden file input behind the upload button

  // Tab icon dot from the job state: green while running, blue when done, red when
  // failed. The blue dot goes away when the tab gets focus after the run (doneSeen)
  // or when a new run starts (then it is green).
  const [doneSeen, setDoneSeen] = useState(false);
  const dot = phase === 'done' && doneSeen ? null : faviconDot(phase);

  useEffect(() => {
    stopped.current = false;
    return () => { stopped.current = true; };
  }, []);

  useEffect(() => { showFaviconDot(dot); }, [dot]);

  useEffect(() => {
    const onFocus = () => setDoneSeen(true);
    window.addEventListener('focus', onFocus);
    return () => {
      window.removeEventListener('focus', onFocus);
      showFaviconDot(null);   // leaving the page: back to the plain icon
    };
  }, []);

  // A chosen file is read on the server and its text is put INTO the box (with
  // its paragraph breaks), so the user can see and edit it before checking.
  async function chooseFile(event) {
    const chosen = event.target.files[0];
    if (!chosen) return;
    setError('');
    setReading(true);
    try {
      const answer = await extractFileText(chosen);
      setText(answer.text);
      setFileName(chosen.name);
    } catch (problem) {
      setError(problem.message);   // short messages only, never a traceback
    } finally {
      setReading(false);
      if (fileInput.current) fileInput.current.value = '';   // the same file can be chosen again
    }
  }

  // "Clear" starts again: it empties the box and the file label, and removes the
  // previous results and error message.
  function clearAll() {
    setText('');
    setFileName('');
    setError('');
    setReport(null);
    setEvents([]);
    setProgress({ done: 0, total: null });
    setFilter('all');
    setShown(PAGE_SIZE);
    setPhase('idle');
    setRunText('');
    setAgents(null);
  }

  async function start(event) {
    event.preventDefault();
    if (busy.current) return;       // a check is already running
    if (!text.trim()) {
      setError('Please paste a draft or choose a .txt or .docx file.');
      return;
    }
    setReport(null);                // a new draft: the old results go at once
    setRunText(text);
    await runCheck(text);
  }

  // Part D: "Check the rest": the SAME text as the last run, from citation "from".
  // The old results stay on screen (button shows "Checking…") until the new ones come.
  async function checkRest(from) {
    await runCheck(runText, from);
  }

  // One check (the whole draft, or Part D: from a citation on).
  async function runCheck(draft, startFrom) {
    if (busy.current) return;       // a second click while a check runs does nothing
    busy.current = true;
    setError('');
    setEvents([]);
    setProgress({ done: 0, total: null });
    setFilter('all');
    setShown(PAGE_SIZE);
    setPhase('running');
    try {
      const job = await startTextJob(draft, undefined, startFrom);
      // Poll the job until it is done or failed.
      while (!stopped.current) {
        const status = await getJob(job.job_id);
        setProgress(status.progress);
        setEvents(status.events);
        setAgents(status.agents || null);   // Part E: kept after the run ends
        if (status.status === 'failed') throw new Error(status.error || 'the check failed');
        if (status.status === 'done') break;
        await wait(POLL_MS);
      }
      if (stopped.current) return;
      setReport(await getReport(job.job_id));
      setFilter('all');
      setShown(PAGE_SIZE);
      setDoneSeen(false);           // show the blue dot until the tab gets focus
      setPhase('done');
    } catch (problem) {
      setError(problem.message);   // short messages only, never a traceback
      setPhase('failed');
    } finally {
      busy.current = false;
    }
  }

  // The items keep the backend's order (needs attention first).
  const allItems = report ? report.items : [];
  const items = allItems.filter((item) => filter === 'all' || filterKey(item) === filter);
  const running = phase === 'running';
  const empty = !text.trim();
  const showPanel = hasAgentPanel(agents);   // Part E: hidden for older servers

  return (
    <div className="check-page">
      <h1 className="page-title">{BRAND.title}</h1>
      <p className="page-intro">{BRAND.intro}</p>

      {/* Part E: form at the top left, the agent panel on the right (below the
          form on small screens), everything else under the form. */}
      <div className={`check-layout ${showPanel ? 'has-panel' : ''}`}>
        <div className="check-top">
          <form className="draft-form" onSubmit={start}>
            <label htmlFor="draft-text" className="visually-hidden">Your draft and its reference list</label>
            <textarea id="draft-text" className="draft-box" value={text}
              onChange={(e) => setText(e.target.value)} placeholder={PLACEHOLDER}
              disabled={running || reading} />
            <input ref={fileInput} id="draft-file" className="visually-hidden" type="file"
              accept=".txt,.docx" disabled={running || reading} onChange={chooseFile} tabIndex={-1} />
            {reading && <p className="file-note" aria-live="polite">Reading the file…</p>}
            {fileName && !reading && (
              <p className="file-note">Text from <strong>{fileName}</strong> is in the box. You can edit it.</p>
            )}
            <div className="draft-actions">
              <div className="draft-actions-left">
                <button type="button" className="btn btn-secondary" disabled={running || reading}
                  onClick={() => fileInput.current && fileInput.current.click()}>
                  Upload .docx or .txt
                </button>
                {/* Shown whenever the box has text or a file label. */}
                {(text || fileName) && !reading && (
                  <button type="button" className="btn-text" onClick={clearAll} disabled={running}>
                    Clear
                  </button>
                )}
                <span className="word-count" aria-live="polite">
                  {wordCount(text)} word{wordCount(text) === 1 ? '' : 's'}
                </span>
              </div>
              {/* Disabled only when the box is empty (and while a check runs). */}
              <button type="submit" className="btn btn-primary" disabled={empty || running || reading}>
                {running ? 'Checking…' : 'Check citations'}
              </button>
            </div>
          </form>
          <p className="page-notice">{NOTICE}</p>
        </div>
        {showPanel && <AgentPanel agents={agents} running={running} />}
        <div className="check-main">

          {error && <p className="error-notice" role="alert">{error}</p>}

          {running && (
            <section className="progress" aria-live="polite">
              <p>Checked {progress.done} of {progress.total ?? '…'} citations</p>
              <ul>
                {events.map((e) => (
                  <li key={e.citation}>citation {e.citation}: {e.verdict || e.status}</li>
                ))}
              </ul>
            </section>
          )}

          {report && (
            <section className="results" aria-labelledby="results-title">
              <h2 id="results-title" className="results-title">Results</h2>
              {report.test_mode && (
                <p className="notice" role="alert">
                  TEST MODE: these results come from FAKE services and are made up.
                </p>
              )}
              {/* Part C: the run's own requests and the budget left (numbers only). */}
              {runCostLine(report) && <p className="run-cost">{runCostLine(report)}</p>}
              {budgetWarning(report) && <p className="notice" role="alert">{budgetWarning(report)}</p>}
              {/* Part C: the "where we stopped" block replaces the older one-line
                  limit message; reports without stop_summary still show that line. */}
              {report.stop_summary
                ? <StopSummary stop={report.stop_summary} running={running}
                    onCheckRest={checkRest} />
                : report.limit_message && <p className="notice" role="alert">{report.limit_message}</p>}
              {report.citations === 0 ? (
                <p className="notice" role="alert">{report.message}</p>
              ) : (
                <>
                  <SummaryPanel report={report} />
                  <div className="filters" role="group" aria-label="Show citations">
                    {filterButtons(allItems).map(([value, label, count]) => (
                      <button key={value} type="button" aria-pressed={filter === value}
                        className={`filter ${filter === value ? 'active' : ''}`}
                        onClick={() => { setFilter(value); setShown(PAGE_SIZE); }}>
                        {label} ({count})
                      </button>
                    ))}
                  </div>
                  <HowToRead />
                  {items.length === 0 && <p>No citations with this label.</p>}
                  {items.slice(0, shown).map((item) => <ResultCard key={item.number} item={item} />)}
                  {items.length > shown && (
                    <button type="button" className="btn btn-secondary"
                      onClick={() => setShown(shown + PAGE_SIZE)}>
                      Show {Math.min(PAGE_SIZE, items.length - shown)} more of {items.length - shown}
                    </button>
                  )}
                </>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
