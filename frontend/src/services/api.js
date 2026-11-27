const BASE_URL = '';

export async function fetchHealth() {
  const res = await fetch(`${BASE_URL}/api/health`);
  return res.json();
}

export async function startResearch(query, deepResearch = false) {
  const res = await fetch(`${BASE_URL}/api/research`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, deep_research: deepResearch }),
  });
  return res.json();
}

export async function getResearchResult(sessionId) {
  const res = await fetch(`${BASE_URL}/api/research/${sessionId}`);
  return res.json();
}

export async function getResearchStatus(sessionId) {
  const res = await fetch(`${BASE_URL}/api/research/${sessionId}/status`);
  return res.json();
}

export async function listSessions(limit = 10) {
  const res = await fetch(`${BASE_URL}/api/sessions?limit=${limit}`);
  return res.json();
}

export async function runEvaluation(query, groundTruth = null) {
  const res = await fetch(`${BASE_URL}/api/evaluate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, ground_truth: groundTruth }),
  });
  return res.json();
}
