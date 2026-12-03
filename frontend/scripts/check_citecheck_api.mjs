// Check that the dashboard's service module works with the REAL citecheck app
// running with FAKE services (no network, no Groq). Run from frontend/:
//   node scripts/check_citecheck_api.mjs
// It starts the app on a test port, posts a draft through src/services/citecheck.js
// (the same module the page uses), and checks the JSON fields the cards need.
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  extractFileText, getJob, getReport, startTextJob, wait, ServerDownError,
} from '../src/services/citecheck.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const backend = path.resolve(here, '..', '..', 'backend');
const python = path.join(backend, 'venv', 'Scripts', 'python.exe');
const PORT = 8011;
const BASE = `http://127.0.0.1:${PORT}`;

// The same made-up draft as backend/citecheck/fakes.py (TEST text).
const DRAFT = `TEST DRAFT (made up, for checking the dashboard)

The TEST method is supported by its paper [1].
The TEST method is said to be slow [2].
The TEST paper says nothing about this point [3].
This TEST reference does not exist [4].
This TEST paper was retracted [5].

References
[1] Anna Example. A supported TEST paper. Test Venue, 2020.
[2] Bob Example. A contradicting TEST paper. Test Venue, 2019.
[3] Cara Example. A silent TEST paper. Test Venue, 2018.
[4] Dan Example. A missing TEST paper. Test Venue, 2017.
[5] Eve Example. A retracted TEST paper. Test Venue, 2016.
`;

let failed = 0;
function check(name, ok) {
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}`);
  if (!ok) failed += 1;
}

const server = spawn(python, ['-m', 'uvicorn', 'citecheck_app:app', '--port', String(PORT)], {
  cwd: backend, env: { ...process.env, CITECHECK_FAKE_SERVICES: '1' }, stdio: 'ignore',
});

try {
  // 1. A clear message while the server is not up yet (or not running at all).
  try {
    await getJob('x', 'http://127.0.0.1:8019');
    check('server down gives a clear message', false);
  } catch (problem) {
    check('server down gives a clear message',
      problem instanceof ServerDownError && problem.message.includes('uvicorn citecheck_app:app'));
  }

  // 2. Wait for the test server.
  let up = false;
  for (let i = 0; i < 120 && !up; i += 1) {
    try { up = (await fetch(`${BASE}/api/citecheck/health`)).ok; } catch { await wait(1000); }
  }
  check('test server started', up);

  // 3. Empty draft: a short error message.
  try {
    await startTextJob('   ', BASE);
    check('empty draft is refused', false);
  } catch (problem) {
    check('empty draft is refused', problem.message === 'the draft is empty');
  }

  // 4. A full job through the service module.
  const job = await startTextJob(DRAFT, BASE);
  let status = await getJob(job.job_id, BASE);
  for (let i = 0; i < 60 && status.status !== 'done' && status.status !== 'failed'; i += 1) {
    await wait(500);
    status = await getJob(job.job_id, BASE);
  }
  check('job finishes', status.status === 'done');
  check('progress done/total', status.progress.done === 5 && status.progress.total === 5);
  check('one event per citation', status.events.length === 5);
  // Part E: the agent panel data comes through the same module, finished at the end.
  const agentKeys = ['finder', 'matcher', 'retraction', 'retriever', 'judge', 'critic', 'reporter'];
  check('agent panel data: 7 agents, none still working, Matcher 5 of 5',
    Boolean(status.agents) && Object.keys(status.agents).join() === agentKeys.join()
    && Object.values(status.agents).every((a) => a.state !== 'working' && a.now.length === 0)
    && status.agents.matcher.done === 5 && status.agents.matcher.total === 5);

  const report = await getReport(job.job_id, BASE);
  check('report is marked as test mode', report.test_mode === true);
  check('human-review notice', report.notice.startsWith('These results are automatic flags'));
  const countKeys = ['supported', 'contradicted', 'cannot tell', 'could not verify', 'retracted',
    'retraction not checked', 'error'];
  check('all count fields', countKeys.every((key) => key in report.counts));
  check('cannot-tell rate and requests', 'cannot_tell_rate' in report && 'requests_used' in report);
  const cardFields = ['number', 'sentence', 'verdict', 'confidence', 'evidence_quote',
    'matched_paper', 'retracted', 'retraction_notice', 'notes', 'rounds', 'review_reason'];
  check('every card field', report.items.every((item) => cardFields.every((key) => key in item)));
  const first = report.items[0];
  check('review order: retracted first', first.retracted === true
    && first.retraction_notice === '10.0000/fake.notice');
  const paper = report.items.find((item) => item.matched_paper).matched_paper;
  check('paper fields and links', ['title', 'authors', 'year', 'source'].every((k) => k in paper)
    && paper.links.doi && paper.links.openalex && paper.links.arxiv);
  check('every verdict kind present', ['supported', 'contradicted', 'cannot tell', 'could not verify']
    .every((v) => report.items.some((item) => item.verdict === v)));

  // 5. F2 point 10: a file's text comes back for the text box (no check is started).
  const extracted = await extractFileText(
    new File(['A TEST claim [1].'], 'draft.txt', { type: 'text/plain' }), BASE);
  check('file text comes back for the box', extracted.text === 'A TEST claim [1].'
    && extracted.filename === 'draft.txt');
  try {
    await extractFileText(new File(['%PDF TEST'], 'draft.pdf'), BASE);
    check('a .pdf file is refused with a short message', false);
  } catch (problem) {
    check('a .pdf file is refused with a short message',
      problem.message === 'only .txt and .docx files are accepted');
  }
} finally {
  server.kill();
}

console.log(`\n${failed === 0 ? 'ALL PASSED' : `${failed} FAILED`}`);
process.exit(failed === 0 ? 0 : 1);
