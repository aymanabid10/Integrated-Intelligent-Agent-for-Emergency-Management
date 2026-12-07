const listeners = new Set();
const state = {
  route: 'floor',
  connected: false,
  loading: { boot: true, env: false, facts: false, models: false },
  error: null,
  environment: null,
  facts: [],
  rules: [],
  learningModels: null,
  learningEvaluation: null,
  lastDerivation: null,
  lastQuery: null,
  lastAllocation: null,
  lastSearchComparison: null,
  lastPlan: null,
  previousPlan: null,
  adaptationStatus: null,
  adaptationStatusError: null,
  eventLog: [], // client-side only
  selection: null, // {type:'patient'|'resource'|'fact'|'rule'|'step', id, ...}
  drawerOpen: true,
  drawerTab: 'overview',
  toasts: [],
  lastUpdated: null,
  bootDone: false,
};

export function getState() { return state; }
export function setState(patch) {
  Object.assign(state, patch);
  for (const fn of listeners) fn(state);
}
export function subscribe(fn) { listeners.add(fn); return () => listeners.delete(fn); }
export function update(fn) { setState(fn(state) || {}); }

export function select(item) { setState({ selection: item, drawerOpen: true }); }
export function clearSelection() { setState({ selection: null }); }

export function pushEventLog(entry) {
  const next = [entry, ...state.eventLog].slice(0, 80);
  setState({ eventLog: next });
}
export function setLastPlan(plan) {
  setState({ previousPlan: state.lastPlan, lastPlan: plan });
}
