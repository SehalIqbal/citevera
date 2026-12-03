// Talks to the citation-check API (backend/citecheck_app.py, port 8001).
// The address comes from the Vite variable VITE_CITECHECK_API, with this default.
// The Node check script passes its own address as "base".
const ENV = import.meta.env || {};
export const API_BASE = ENV.VITE_CITECHECK_API || 'http://localhost:8001';

export const START_COMMAND = 'cd backend  then  uvicorn citecheck_app:app --port 8001';

// A clear error when the server cannot be reached at all.
export class ServerDownError extends Error {}
// The server answers, but refuses this page address (CORS).
export class ServerRefusedError extends Error {}

const SETTING = 'CITECHECK_ALLOWED_ORIGINS';

// Is the server there at all? A browser blocks a normal request from a page
// address the server does not allow (CORS), and then fetch fails exactly as if
// the server were down. A "no-cors" request is not checked that way: it succeeds
// whenever the server answers, so it tells the two cases apart.
// Returns true / false, or null when it cannot be asked (not in a browser).
async function serverAnswers(base) {
  if (typeof window === 'undefined') return null;
  try {
    await fetch(`${base}/api/citecheck/health`, { mode: 'no-cors', cache: 'no-store' });
    return true;
  } catch {
    return false;
  }
}

// The error for a fetch that failed before any answer could be read.
async function unreachableError(base) {
  const answers = await serverAnswers(base);
  if (answers === true) {
    const page = window.location.origin;
    return new ServerRefusedError(
      `The citation-check server at ${base} is running, but it refused this page (CORS): `
      + `the page address ${page} is not allowed. Add it to ${SETTING} (comma-separated) `
      + 'and restart the server.');
  }
  if (answers === false) {
    return new ServerDownError(
      `Could not reach the citation-check server at ${base}. Start it with: ${START_COMMAND}`);
  }
  return new ServerDownError(
    `Could not reach the citation-check server at ${base}, or it refused this page: check `
    + `that it is running (${START_COMMAND}) and that the page address is allowed (${SETTING}).`);
}

async function call(path, options = {}, base = API_BASE) {
  let response;
  try {
    response = await fetch(`${base}${path}`, options);
  } catch {
    throw await unreachableError(base);
  }
  let body;
  try {
    body = await response.json();
  } catch {
    body = {};   // no JSON in the answer
  }
  if (!response.ok) {
    // The server sends short messages in "detail"; never show anything else.
    const message = typeof body.detail === 'string' ? body.detail : `request failed (${response.status})`;
    throw new Error(message);
  }
  return body;
}

// Start a check from pasted text. Returns { job_id, status }.
// Part D: "startFrom" (optional) skips citations 1 to startFrom-1.
export function startTextJob(text, base, startFrom) {
  const body = startFrom ? { text, start_from: startFrom } : { text };
  return call('/api/citecheck/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }, base);
}

// Start a check from a .txt or .docx file (a normal file upload).
export function startFileJob(file, base) {
  const form = new FormData();
  form.append('file', file);
  return call('/api/citecheck/jobs/upload', { method: 'POST', body: form }, base);
}

// Read a .txt or .docx file on the server and get its text back (no check is
// started). Returns { filename, text }. F2: the page puts the text in the box.
export function extractFileText(file, base) {
  const form = new FormData();
  form.append('file', file);
  return call('/api/citecheck/extract', { method: 'POST', body: form }, base);
}

// Status and progress: { status, progress: { done, total }, events, error }.
export function getJob(jobId, base) {
  return call(`/api/citecheck/jobs/${jobId}`, {}, base);
}

// The final report (only when the job is done).
export function getReport(jobId, base) {
  return call(`/api/citecheck/jobs/${jobId}/report`, {}, base);
}

export function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
