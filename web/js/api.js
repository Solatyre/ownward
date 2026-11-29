/**
 * VivaPrep AI Fetch + SSE API Client
 * Exact backend routes on http://127.0.0.1:8005
 */

export class ApiError extends Error {
  constructor(message, status, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, options = {}) {
  const { method = 'GET', body = undefined, headers = {}, signal = undefined } = options;
  const reqHeaders = { Accept: 'application/json', ...headers };
  let payload;
  if (body !== undefined) {
    reqHeaders['Content-Type'] = 'application/json';
    payload = JSON.stringify(body);
  }

  const res = await fetch(path, {
    method,
    headers: reqHeaders,
    body: payload,
    signal,
    credentials: 'same-origin',
  });

  const text = await res.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { raw: text };
    }
  }

  if (!res.ok) {
    const msg =
      (data && (data.detail || data.error || data.message)) ||
      `Request failed (${res.status})`;
    throw new ApiError(typeof msg === 'string' ? msg : JSON.stringify(msg), res.status, data);
  }
  return data;
}

export const api = {
  // Core health & assignments
  health: () => request('/api/health'),
  llmStatus: () => request('/api/llm/status'),
  testLlm: (sampleText) => request('/api/llm/test', { method: 'POST', body: sampleText ? { sample_text: sampleText } : {} }),
  sttStatus: () => request('/api/stt/status'),
  resetDemo: () => request('/api/demo/reset', { method: 'POST', body: {} }),
  listAssignments: () => request('/api/assignments'),

  // Vivas
  createViva: (payload) => request('/api/vivas', { method: 'POST', body: payload }),
  listVivas: () => request('/api/vivas'),
  getViva: (vivaId) => request(`/api/vivas/${encodeURIComponent(vivaId)}`),
  submitTurn: (vivaId, payload) =>
    request(`/api/vivas/${encodeURIComponent(vivaId)}/turns`, {
      method: 'POST',
      body: payload,
    }),
  completeViva: (vivaId, payload = {}) =>
    request(`/api/vivas/${encodeURIComponent(vivaId)}/complete`, {
      method: 'POST',
      body: payload,
    }),

  // Teaching → Learning → Assessment
  redefend: (vivaId, payload = {}) =>
    request(`/api/vivas/${encodeURIComponent(vivaId)}/redefend`, {
      method: 'POST',
      body: payload,
    }),
  lecturerAnalytics: (synthetic = false) =>
    request(`/api/lecturer/analytics?synthetic=${synthetic ? 'true' : 'false'}`),
  // Engine switcher. The api_key is sent once and never stored client-side.
  configureLlm: (payload) => request('/api/llm/configure', { method: 'POST', body: payload }),

  // Lecturer HITL
  listReviews: () => request('/api/lecturer/reviews'),
  getReview: (reviewId) => request(`/api/lecturer/reviews/${encodeURIComponent(reviewId)}`),
  resumeReview: (reviewId, payload) =>
    request(`/api/lecturer/reviews/${encodeURIComponent(reviewId)}/resume`, {
      method: 'POST',
      body: payload,
    }),
  createAssignment: (payload) =>
    request('/api/lecturer/assignments', { method: 'POST', body: payload }),

  // Blackboard MCP
  mcpStatus: () => request('/api/mcp/blackboard/status'),
  mcpCourses: (payload) =>
    request('/api/mcp/blackboard/courses', { method: 'POST', body: payload }),
  mcpExtract: (payload) =>
    request('/api/mcp/blackboard/extract', { method: 'POST', body: payload }),
  mcpSync: (payload) =>
    request('/api/mcp/blackboard/sync', { method: 'POST', body: payload }),
  listBlackboardCourses: (payload) =>
    request('/api/mcp/blackboard/courses', { method: 'POST', body: payload }),
  extractBlackboardPack: (payload) =>
    request('/api/mcp/blackboard/extract', { method: 'POST', body: payload }),
  syncBlackboardPack: (payload) =>
    request('/api/mcp/blackboard/sync', { method: 'POST', body: payload }),

  // Telemetry & Evals
  telemetry: () => request('/api/telemetry'),
  runEvals: () => request('/api/evals/run', { method: 'POST', body: {} }),
};

/**
 * Subscribe to SSE turn events (`GET /api/vivas/{id}/turns/{tid}/events`).
 * Handles standard named SSE events AND unnamed default message events gracefully.
 */
export function subscribeTurnEvents(vivaId, turnId, handlers = {}) {
  const url = `/api/vivas/${encodeURIComponent(vivaId)}/turns/${encodeURIComponent(turnId)}/events`;
  const source = new EventSource(url);
  let closed = false;

  const close = () => {
    if (closed) return;
    closed = true;
    source.close();
  };

  const dispatch = (eventType, rawData) => {
    let parsed = rawData;
    if (typeof rawData === 'string') {
      try {
        parsed = JSON.parse(rawData);
      } catch {
        parsed = { text: rawData };
      }
    }
    if (handlers.onEvent) {
      handlers.onEvent(eventType, parsed);
    }
    const specific = handlers[`on_${eventType}`];
    if (typeof specific === 'function') {
      specific(parsed);
    }
    if (eventType === 'turn_complete' || eventType === 'done' || eventType === 'complete' || eventType === 'paused') {
      if (handlers.onTerminal) {
        handlers.onTerminal(eventType, parsed);
      }
      close();
    }
  };

  const knownEvents = [
    'agent_step',
    'guardrail',
    'mode_change',
    'token',
    'delta',
    'chunk',
    'rubric_update',
    'citations',
    'focus_lines',
    'examiner_message',
    'message',
    'paused',
    'blocked',
    'turn_complete',
    'done',
    'complete',
    'error',
  ];

  for (const name of knownEvents) {
    source.addEventListener(name, (ev) => {
      if (closed) return;
      dispatch(name, ev.data);
    });
  }

  source.onmessage = (ev) => {
    if (closed) return;
    let parsed = ev.data;
    try {
      parsed = JSON.parse(ev.data);
    } catch {
      parsed = { text: ev.data };
    }
    const inferredType = (parsed && (parsed.event || parsed.type)) || 'message';
    dispatch(inferredType, parsed);
  };

  source.onerror = (err) => {
    if (closed) return;
    close();
    if (handlers.onError) {
      handlers.onError(err);
    }
  };

  return { close };
}
