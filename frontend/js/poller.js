import { api } from './api.js';
import { getState, setState, pushEventLog } from './store.js';
import { toast } from './ui/toast.js';

let timer = null;
let inFlight = false;
let lastEnvSig = null;
let lastAdaptSig = null;

function sig(obj) { try { return JSON.stringify(obj); } catch { return ''; } }

export async function refreshEnvironment({ silent=false } = {}) {
  try {
    setState({ loading: { ...getState().loading, env: true } });
    const env = await api.getEnvironment();
    const nextSig = sig({ t: env.timestamp, p: Object.keys(env.patients||{}).length, a: (env.assignments||[]).length, w: (env.waiting_queue||[]).length });
    const changed = nextSig !== lastEnvSig;
    lastEnvSig = nextSig;
    setState({ environment: env, connected: true, error: null, lastUpdated: new Date().toISOString(), loading: { ...getState().loading, env: false } });
    if (changed && !silent) refreshFacts({ silent:true });
    return env;
  } catch (err) {
    setState({ connected: false, loading: { ...getState().loading, env: false }, error: err.message });
    if (!silent) toast('Backend unavailable', err.message, 'error');
    return null;
  }
}

export async function refreshFacts({ silent=false } = {}) {
  try {
    setState({ loading: { ...getState().loading, facts: true } });
    const facts = await api.getFacts();
    setState({ facts: Array.isArray(facts) ? facts : [], loading: { ...getState().loading, facts: false } });
    return facts;
  } catch (err) {
    setState({ loading: { ...getState().loading, facts: false } });
    if (!silent) toast('Could not load facts', err.message, 'error');
    return null;
  }
}

export async function refreshAdaptationStatus({ silent=true } = {}) {
  try {
    const st = await api.adaptationStatus();
    const nextSig = sig(st);
    const changed = nextSig !== lastAdaptSig;
    lastAdaptSig = nextSig;
    setState({ adaptationStatus: st, adaptationStatusError: null });
    return st;
  } catch (err) {
    // adaptation endpoint may not exist on this backend build: record but don't spam
    setState({ adaptationStatus: null, adaptationStatusError: err });
    if (!silent) toast('Adaptation status unavailable', err.message, 'warn');
    return null;
  }
}

export async function tick() {
  if (inFlight || document.hidden) return;
  inFlight = true;
  try {
    await refreshEnvironment({ silent: true });
    await refreshAdaptationStatus({ silent: true });
  } finally {
    inFlight = false;
  }
}

export function startPolling(ms = 2500) {
  stopPolling();
  tick();
  timer = setInterval(tick, ms);
  document.addEventListener('visibilitychange', onVis);
}
export function stopPolling() { if (timer) clearInterval(timer); timer = null; document.removeEventListener('visibilitychange', onVis); }
function onVis() { if (!document.hidden) tick(); }
