const DEFAULT_TIMEOUT = 15000;
const LONG_TIMEOUT = 180000; // learning endpoints may train

let reqSeq = 0;

export class ApiError extends Error {
  constructor(message, { status=0, detail=null, path='', body=null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.path = path;
    this.body = body;
  }
}

async function request(path, { method='GET', body, timeout=DEFAULT_TIMEOUT, signal } = {}) {
  const id = ++reqSeq;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(new Error('timeout')), timeout);
  const onAbort = () => controller.abort(signal?.reason);
  if (signal) {
    if (signal.aborted) controller.abort(signal.reason);
    else signal.addEventListener('abort', onAbort, { once: true });
  }
  try {
    const res = await fetch(path, {
      method,
      headers: body === undefined ? { 'Accept': 'application/json' } : { 'Accept': 'application/json', 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const text = await res.text();
    let data = null;
    if (text) { try { data = JSON.parse(text); } catch { data = text; } }
    if (!res.ok) {
      const detail = data && typeof data === 'object' && 'detail' in data ? data.detail : data;
      const msg = formatDetail(detail) || `${res.status} ${res.statusText}`;
      throw new ApiError(msg, { status: res.status, detail, path, body: data });
    }
    return { data, status: res.status, id };
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err?.name === 'AbortError') {
      const reason = controller.signal.reason;
      const isTimeout = reason instanceof Error && reason.message === 'timeout';
      throw new ApiError(isTimeout ? `Request timed out (${Math.round(timeout/1000)}s): ${path}` : 'Request cancelled', { status: 0, detail: String(reason || 'aborted'), path });
    }
    throw new ApiError(err?.message || 'Network error', { status: 0, detail: String(err), path });
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onAbort);
  }
}

export function formatDetail(detail) {
  if (detail == null) return '';
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map(d => d?.msg || d?.message || JSON.stringify(d)).join('; ');
  if (typeof detail === 'object') return detail.message || detail.msg || JSON.stringify(detail);
  return String(detail);
}

const get = (p, opts) => request(p, { ...opts, method: 'GET' }).then(r => r.data);
const post = (p, body, opts) => request(p, { ...opts, method: 'POST', body }).then(r => r.data);
const patch = (p, body, opts) => request(p, { ...opts, method: 'PATCH', body }).then(r => r.data);
const del = (p, body, opts) => request(p, { ...opts, method: 'DELETE', body }).then(r => r.data);

export const api = {
  health: () => get('/health', { timeout: 5000 }),
  meta: () => get('/'),
  getEnvironment: () => get('/environment'),
  loadEnvironment: (state) => post('/environment/load', state, { timeout: 30000 }),
  getFacts: (predicate) => get(predicate ? `/knowledge/facts?predicate=${encodeURIComponent(predicate)}` : '/knowledge/facts'),
  addFact: (payload) => post('/knowledge/facts', payload),
  getRules: (confidenceThreshold) => get(confidenceThreshold != null ? `/reasoning/rules?confidence_threshold=${encodeURIComponent(confidenceThreshold)}` : '/reasoning/rules'),
  derive: (confidenceThreshold=0.5) => post('/reasoning/derive', { confidence_threshold: confidenceThreshold }),
  query: (payload) => post('/reasoning/query', payload),
  unify: (payload) => post('/reasoning/unify', payload),
  getLearningModels: () => get('/learning/models', { timeout: LONG_TIMEOUT }),
  getLearningEvaluation: () => get('/learning/evaluation', { timeout: LONG_TIMEOUT }),
  trainModels: (payload) => post('/learning/train', payload, { timeout: LONG_TIMEOUT }),
  predictStandalone: (payload) => post('/learning/predict', payload, { timeout: 60000 }),
  predictPatient: (patientId, payload={}) => post(`/learning/patients/${encodeURIComponent(patientId)}/predict`, payload, { timeout: 120000 }),
  assessAll: (payload={}) => post('/learning/assess-all', payload, { timeout: 180000 }),
  searchAllocate: (payload) => post('/search/allocate', payload),
  searchCompare: (payload) => post('/search/compare', payload),
  plan: (payload) => post('/planning/plan', payload),
  adaptationStatus: () => get('/adaptation/status'),
  adaptationPolicy: (payload) => post('/adaptation/policy', payload),
  adaptationRun: ({ predict=false, plan=false, reason='' } = {}) => post(`/adaptation/run?predict=${predict}&plan=${plan}&reason=${encodeURIComponent(reason)}`, undefined, { timeout: 120000 }),
  addPatient: (patient) => post('/patients', patient),
  updatePatient: (id, patchBody) => patch(`/patients/${encodeURIComponent(id)}`, patchBody),
  addResource: (kind, body) => post(`/resources/${kind}`, body),
  patchAvailability: (resource_id, available) => patch('/resources/availability', { resource_id, available }),
  createAssignment: (payload) => post('/assignments', payload),
  deleteAssignment: (payload) => del('/assignments', payload),
};
