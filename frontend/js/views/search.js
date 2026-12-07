import { api } from '../api.js';
import { getState, setState } from '../store.js';
import { toast } from '../ui/toast.js';
import { esc } from '../core/dom.js';
import { fmtNum } from '../core/format.js';

export function renderSearch(root) {
  const s = getState();
  const cmp = s.lastSearchComparison;
  const alloc = s.lastAllocation;
  const threshold = root.__threshold ?? 0.5;
  const maxExp = root.__maxExp ?? 5000;

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Search Arena</h2>
        <p class="view-lead">Resource allocation via UCS and A*. This backend build does not expose <span class="mono">/search/*</span> endpoints (smoke test returned 404). The view is wired to the documented API contract and shows real errors/results when the endpoint exists.</p>
      </div>
      <div class="toolbar">
        <label style="font-size:0.74rem;color:var(--ink-dim);display:flex;align-items:center;gap:8px;">Max expansions <input id="search-max" type="range" min="100" max="20000" step="100" value="${maxExp}" style="width:140px;accent-color:var(--accent);"><span class="mono" id="search-max-val">${maxExp}</span></label>
        <label style="font-size:0.74rem;color:var(--ink-dim);display:flex;align-items:center;gap:8px;">Threshold <input id="search-th" type="range" min="0" max="1" step="0.05" value="${threshold}" style="width:120px;accent-color:var(--accent);"><span class="mono" id="search-th-val">${Number(threshold).toFixed(2)}</span></label>
        <button class="btn" id="search-alloc">Run A*</button>
        <button class="btn primary" id="search-compare">Compare UCS vs A*</button>
      </div>
    </div>

    ${s.searchError ? `<div class="callout error" style="margin-bottom:16px;"><strong>Search endpoint error:</strong> ${esc(s.searchError)}</div>` : ''}

    ${cmp ? renderComparison(cmp) : alloc ? renderSingle(alloc) : `
      <div class="empty-state">
        <h3>No allocation run yet</h3>
        <p>Run a comparison to see UCS and A* side-by-side. If the backend does not implement <span class="mono">/search/compare</span>, the real API error will be shown here.</p>
        <button class="btn primary" id="search-compare-2">Compare UCS vs A*</button>
      </div>`}
  `;

  const maxEl = root.querySelector('#search-max');
  const thEl = root.querySelector('#search-th');
  maxEl?.addEventListener('input', e => { root.__maxExp = Number(e.target.value); root.querySelector('#search-max-val').textContent = e.target.value; });
  thEl?.addEventListener('input', e => { root.__threshold = Number(e.target.value); root.querySelector('#search-th-val').textContent = Number(e.target.value).toFixed(2); });

  async function runCompare() {
    try {
      const payload = { strategy: 'astar', max_expansions: root.__maxExp ?? 5000, confidence_threshold: root.__threshold ?? 0.5 };
      const r = await api.searchCompare(payload);
      setState({ lastSearchComparison: r, searchError: null });
      toast('Search comparison complete', `Same assignments: ${r.same_assignments}`);
      renderSearch(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { setState({ searchError: e.message }); toast('Search failed', e.message, 'error', 7000); renderSearch(root); }
  }
  async function runAlloc() {
    try {
      const payload = { strategy: 'astar', max_expansions: root.__maxExp ?? 5000, confidence_threshold: root.__threshold ?? 0.5 };
      const r = await api.searchAllocate(payload);
      setState({ lastAllocation: r, searchError: null });
      toast('Allocation complete', `cost=${r.total_cost} goal=${r.goal_reached}`);
      renderSearch(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { setState({ searchError: e.message }); toast('Allocation failed', e.message, 'error', 7000); renderSearch(root); }
  }
  root.querySelector('#search-compare')?.addEventListener('click', runCompare);
  root.querySelector('#search-compare-2')?.addEventListener('click', runCompare);
  root.querySelector('#search-alloc')?.addEventListener('click', runAlloc);
}

function renderComparison(c) {
  return `
    <div class="panel" style="margin-bottom:16px;">
      <div class="panel-head"><div><div class="panel-title">Comparison result</div><div class="panel-sub">Same assignments: <strong>${c.same_assignments ? 'yes' : 'no'}</strong>. Requirements: ${(c.requirements||[]).length}. Waiting patients: ${(c.initial_waiting_patients||[]).join(', ') || '—'}.</div></div></div>
      <div class="panel-body">
        ${renderMetricCompare(c.uniform_cost?.metrics, c.astar?.metrics)}
        ${(c.notes||[]).length ? `<div class="callout" style="margin-top:14px;">${c.notes.map(n=>`<div>${esc(n)}</div>`).join('')}</div>` : ''}
      </div>
    </div>
    <div class="compare-grid">
      ${renderAllocPanel('Uniform Cost Search', c.uniform_cost)}
      ${renderAllocPanel('A* Search', c.astar)}
    </div>`;
}

function renderSingle(a) {
  return `<div class="panel"><div class="panel-head"><div><div class="panel-title">Allocation (${esc(a.strategy)})</div><div class="panel-sub">goal=${a.goal_reached} · cost=${a.total_cost}</div></div></div><div class="panel-body">${renderAllocPanelBody(a)}</div></div>`;
}

function renderAllocPanel(title, plan) {
  return `<div class="panel">
    <div class="panel-head"><div><div class="panel-title">${esc(title)}</div><div class="panel-sub">${plan ? `cost ${esc(plan.total_cost)} · ${plan.goal_reached ? 'goal reached' : 'goal not reached'}` : 'No result'}</div></div></div>
    <div class="panel-body">${plan ? renderAllocPanelBody(plan) : '<div class="empty-hint">No data.</div>'}</div>
  </div>`;
}

function renderAllocPanelBody(plan) {
  return `
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
      <span class="chip">assignments <span class="mono">${(plan.assignments||[]).length}</span></span>
      <span class="chip">unmet <span class="mono">${(plan.unmet_requirements||[]).length}</span></span>
      <span class="chip">cost <span class="mono">${esc(plan.total_cost)}</span></span>
    </div>
    <div class="drawer-section"><h3>Assignments</h3>
      ${(plan.assignments||[]).length ? plan.assignments.map(a => `
        <div class="alloc-card">
          <div class="alloc-head"><div class="alloc-title">${esc(a.patient_id)} → ${esc(a.resource_id)}</div><span class="chip mono">cost ${esc(a.cost)}</span></div>
          <div class="alloc-meta">${esc(a.resource_type)} · ${esc(a.reason || '')}</div>
        </div>`).join('') : '<div class="empty-hint">No assignments.</div>'}
    </div>
    <div class="drawer-section"><h3>Unmet requirements</h3>
      ${(plan.unmet_requirements||[]).length ? plan.unmet_requirements.map(r => `<div class="callout warn" style="margin-bottom:8px;"><strong>${esc(r.patient_id)}</strong> needs ${esc(r.kind)} ${esc(r.resource_type||'')} <div style="margin-top:4px;">${esc(r.reason||'')}</div></div>`).join('') : '<div class="empty-hint">None.</div>'}
    </div>`;
}

function renderMetricCompare(ucs, astar) {
  const rows = [
    ['Expanded nodes','expanded_nodes'],
    ['Generated nodes','generated_nodes'],
    ['Frontier max','frontier_max_size'],
    ['Explored states','explored_states'],
    ['Runtime (ms)','runtime_ms'],
    ['Solution cost','solution_cost'],
  ];
  const maxFor = (k) => Math.max(Number(ucs?.[k]||0), Number(astar?.[k]||0), 1);
  return `
    <div class="metric-compare">
      <div class="metric-name" style="font-weight:700;color:var(--ink-muted)">Metric</div>
      <div class="metric-name hide-sm">UCS</div><div class="metric-name" style="text-align:right">UCS</div>
      <div class="metric-name hide-sm">A*</div><div class="metric-name" style="text-align:right">A*</div>
      ${rows.map(([label,key]) => {
        const u = Number(ucs?.[key] ?? 0); const a = Number(astar?.[key] ?? 0); const m = maxFor(key);
        return `
          <div class="metric-name">${esc(label)}</div>
          <div class="metric-track hide-sm"><div class="metric-fill ucs" style="width:${(u/m*100).toFixed(1)}%"></div></div>
          <div class="metric-val">${fmtNum(u, key==='runtime_ms'?2:0)}</div>
          <div class="metric-track hide-sm"><div class="metric-fill astar" style="width:${(a/m*100).toFixed(1)}%"></div></div>
          <div class="metric-val">${fmtNum(a, key==='runtime_ms'?2:0)}</div>`;
      }).join('')}
    </div>`;
}
