// Talks to the citation-check API (backend/citecheck_app.py, port 8001).
// The address comes from the Vite variable VITE_CITECHECK_API, with this default.
// The Node check script passes its own address as "base".
const ENV = import.meta.env || {};
export const API_BASE = ENV.VITE_CITECHECK_API || 'http://localhost:8001';

export const START_COMMAND = 'cd backend  then  uvicorn citecheck_app:app --port 8001';

// A clear error when the server cannot be reached at all.
export class ServerDownError extends Error {}

async function call(path, options = {}, base = API_BASE) {
  let response;
  try {
    response = await fetch(`${base}${path}`, options);
  } catch {
    throw new ServerDownError(
      `The citation-check server is not running at ${base}. Start it with: ${START_COMMAND}`);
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
export function startTextJob(text, base) {
  return call('/api/citecheck/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  }, base);
}

// Start a check from a .txt or .docx file (a normal file upload).
export function startFileJob(file, base) {
  const form = new FormData();
  form.append('file', file);
  return call('/api/citecheck/jobs/upload', { method: 'POST', body: form }, base);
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
