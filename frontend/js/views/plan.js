import { api } from '../api.js';
import { getState, setState } from '../store.js';
import { toast } from '../ui/toast.js';
import { esc } from '../core/dom.js';
import { refreshAdaptationStatus, refreshEnvironment, refreshFacts } from '../poller.js';

export function renderPlan(root) {
  const s = getState();
  const plan = s.lastPlan;
  const prev = s.previousPlan;
  const stepIdx = Math.min(root.__step ?? 0, Math.max(0, (plan?.steps?.length || 1) - 1));
  root.__step = stepIdx;
  const threshold = root.__threshold ?? 0.5;
  const maxExp = root.__maxExp ?? 5000;

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Plan Timeline</h2>
        <p class="view-lead">STRIPS-style action plan from <span class="mono">/planning/plan</span>. Scrub steps to see client-side world-state changes (derived from <span class="mono">initial_facts</span> + step effects). This backend build may not expose planning endpoints; real errors are shown.</p>
      </div>
      <div class="toolbar">
        <label style="font-size:0.74rem;color:var(--ink-dim);display:flex;align-items:center;gap:8px;">Threshold <input id="plan-th" type="range" min="0" max="1" step="0.05" value="${threshold}" style="width:120px;accent-color:var(--accent);"><span class="mono" id="plan-th-val">${Number(threshold).toFixed(2)}</span></label>
        <label style="font-size:0.74rem;color:var(--ink-dim);display:flex;align-items:center;gap:8px;">Max expansions <input id="plan-max" type="range" min="100" max="20000" step="100" value="${maxExp}" style="width:120px;accent-color:var(--accent);"><span class="mono" id="plan-max-val">${maxExp}</span></label>
        <button class="btn primary" id="plan-run">Generate plan</button>
      </div>
    </div>

    ${s.planError ? `<div class="callout error" style="margin-bottom:16px;"><strong>Planning endpoint error:</strong> ${esc(s.planError)}</div>` : ''}

    ${plan ? renderPlanBody(plan, prev, stepIdx) : `
      <div class="empty-state">
        <h3>No plan generated</h3>
        <p>Generate a plan from the current environment. The planner uses search/allocation and emits STRIPS-like steps with preconditions and effects.</p>
        <button class="btn primary" id="plan-run-2">Generate plan</button>
      </div>`}
  `;

  root.querySelector('#plan-th')?.addEventListener('input', e => { root.__threshold = Number(e.target.value); root.querySelector('#plan-th-val').textContent = Number(e.target.value).toFixed(2); });
  root.querySelector('#plan-max')?.addEventListener('input', e => { root.__maxExp = Number(e.target.value); root.querySelector('#plan-max-val').textContent = e.target.value; });

  async function run() {
    try {
      const payload = { strategy:'astar', max_expansions: root.__maxExp ?? 5000, confidence_threshold: root.__threshold ?? 0.5, include_clinical_steps: true };
      const r = await api.plan(payload);
      const old = getState().lastPlan;
      setState({ previousPlan: old, lastPlan: r, planError: null });
      root.__step = 0;
      toast('Plan generated', `${(r.steps||[]).length} steps · ${r.validation?.status || 'unknown'}`);
      renderPlan(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) {
      setState({ planError: e.message });
      toast('Planning failed', e.message, 'error', 7000);
      renderPlan(root);
    }
  }
  root.querySelector('#plan-run')?.addEventListener('click', run);
  root.querySelector('#plan-run-2')?.addEventListener('click', run);
  root.querySelector('#plan-scrub')?.addEventListener('input', (e)=>{ root.__step = Number(e.target.value); renderPlan(root); });
  root.querySelectorAll('[data-plan-step]').forEach(btn => btn.addEventListener('click', ()=>{ root.__step = Number(btn.dataset.planStep); renderPlan(root); }));

  root.querySelector('#plan-exec')?.addEventListener('click', async () => {
    await executeAssignments(plan, root);
  });
}

function renderPlanBody(plan, prev, stepIdx) {
  const steps = plan.steps || [];
  const sim = simulateState(plan.initial_facts || [], steps, stepIdx);
  const cur = steps[stepIdx];
  const validation = plan.validation || {};
  return `
    <div class="panel" style="margin-bottom:16px;">
      <div class="panel-head">
        <div>
          <div class="panel-title">Plan validation</div>
          <div class="panel-sub">Status reflects backend validation. Scrubber computes fact-state client-side (labeled derived in browser).</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <span class="chip ${validation.status==='valid'?'risk-low':validation.status==='invalid'?'risk-critical':'risk-medium'}">${esc(validation.status || 'unknown')}</span>
          <span class="chip mono">${steps.length} steps</span>
        </div>
      </div>
      <div class="panel-body">
        <div style="font-size:0.84rem;color:var(--ink-dim);line-height:1.6;margin-bottom:10px;">${esc(validation.message || '')}</div>
        ${(validation.unsatisfied_preconditions||[]).length ? `<div class="callout error"><strong>Unsatisfied preconditions:</strong> ${(validation.unsatisfied_preconditions||[]).map(p=>`<span class="fact-pill">${esc(p)}</span>`).join(' ')}</div>` : ''}
        ${(plan.notes||[]).length ? `<div class="callout" style="margin-top:10px;">${plan.notes.map(n=>`<div>${esc(n)}</div>`).join('')}</div>` : ''}
      </div>
    </div>

    <div class="plan-layout" style="display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);gap:16px;align-items:start;">
      <div class="panel">
        <div class="panel-head">
          <div><div class="panel-title">Action timeline</div><div class="panel-sub">Click a step or scrub. Dependencies are implied by preconditions/effects.</div></div>
          <div class="toolbar"><button class="btn btn-sm" id="plan-exec">Execute assignment steps</button></div>
        </div>
        <div class="panel-body">
          <div style="display:flex;gap:10px;align-items:center;margin-bottom:14px;">
            <input id="plan-scrub" type="range" min="0" max="${Math.max(0,steps.length-1)}" value="${stepIdx}" style="flex:1;accent-color:var(--block-plan);">
            <span class="mono" style="font-size:0.74rem;color:var(--ink-dim);">step ${steps.length?stepIdx+1:0}/${steps.length}</span>
          </div>
          <div class="plan-steps">
            ${steps.map((st, i) => `
              <button class="step-card ${i===stepIdx?'active':''}" data-plan-step="${i}" style="text-align:left;width:100%;cursor:pointer;">
                <div class="step-num">${i+1}</div>
                <div style="min-width:0;">
                  <div class="step-action">${esc(st.action)} <span style="color:var(--ink-muted);font-weight:500">${esc(formatParams(st.parameters))}</span></div>
                  <div class="step-reason">${esc(st.reason || '')}</div>
                  <div class="step-pre">
                    ${(st.preconditions||[]).slice(0,4).map(p => `<span class="fact-pill ${sim.factsBefore.has(p)?'reasoning':'env'}" title="${sim.factsBefore.has(p)?'satisfied before this step':'not present before this step'}">${esc(p)}</span>`).join('')}
                    ${(st.preconditions||[]).length>4?`<span class="chip">+${st.preconditions.length-4} more</span>`:''}
                  </div>
                </div>
              </button>`).join('') || '<div class="empty-hint">Plan has no steps.</div>'}
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">World state (client-side)</div><div class="panel-sub">Computed by applying effects up to selected step. Not an API truth source.</div></div></div>
        <div class="panel-body">
          ${cur ? `
            <div class="drawer-section"><h3>Selected step</h3>
              <div class="kv">
                <div class="k">Action</div><div class="v mono">${esc(cur.action)}</div>
                <div class="k">Parameters</div><div class="v mono">${esc(formatParams(cur.parameters))}</div>
              </div>
            </div>
            <div class="drawer-section"><h3>Preconditions</h3>
              ${(cur.preconditions||[]).map(p=>`<span class="fact-pill ${sim.factsBefore.has(p)?'reasoning':'risk-high'}">${esc(p)}</span>`).join(' ') || '<div class="empty-hint">None</div>'}
            </div>
            <div class="drawer-section"><h3>Effects</h3>
              ${(cur.add_effects||[]).map(p=>`<span class="fact-pill" style="border-color:rgba(61,184,139,.45);">+ ${esc(p)}</span>`).join(' ')}
              ${(cur.delete_effects||[]).map(p=>`<span class="fact-pill" style="border-color:rgba(235,75,85,.45);">− ${esc(p)}</span>`).join(' ')}
              ${!(cur.add_effects||[]).length && !(cur.delete_effects||[]).length ? '<div class="empty-hint">No effects.</div>':''}
            </div>
          ` : '<div class="empty-hint">No step selected.</div>'}
          <div class="drawer-section"><h3>State diff after step ${steps.length?stepIdx+1:0}</h3>
            <div style="margin-bottom:8px;"><span class="chip">facts: <span class="mono">${sim.factsAfter.size}</span></span></div>
            ${sim.added.length ? `<div style="margin-bottom:8px;">${sim.added.slice(0,20).map(f=>`<span class="fact-pill" style="border-color:rgba(61,184,139,.45);">+ ${esc(f)}</span>`).join(' ')}</div>` : ''}
            ${sim.removed.length ? `<div style="margin-bottom:8px;">${sim.removed.slice(0,20).map(f=>`<span class="fact-pill" style="border-color:rgba(235,75,85,.45);">− ${esc(f)}</span>`).join(' ')}</div>` : ''}
            ${!sim.added.length && !sim.removed.length ? '<div class="empty-hint">No net change at this step.</div>' : ''}
          </div>
        </div>
      </div>
    </div>

    ${prev ? renderDiff(prev, plan) : ''}`;
}

function simulateState(initialFacts, steps, uptoIdx) {
  const facts = new Set(initialFacts || []);
  const before = new Set(facts);
  for (let i=0;i<=uptoIdx && i<steps.length;i++) {
    if (i === uptoIdx) { before.clear(); facts.forEach(f=>before.add(f)); }
    const st = steps[i];
    for (const d of (st.delete_effects||[])) facts.delete(d);
    for (const a of (st.add_effects||[])) facts.add(a);
  }
  // if uptoIdx < 0
  if (uptoIdx < 0) { before.clear(); (initialFacts||[]).forEach(f=>before.add(f)); }
  const initial = new Set(initialFacts||[]);
  // show diff from initial to current after step
  const added=[]; const removed=[];
  for (const f of facts) if (!initial.has(f)) added.push(f);
  for (const f of initial) if (!facts.has(f)) removed.push(f);
  return { factsBefore: before, factsAfter: facts, added, removed };
}

function formatParams(params) {
  if (!params || typeof params !== 'object') return '';
  return Object.entries(params).map(([k,v])=>`${k}=${v}`).join(', ');
}

function renderDiff(prev, next) {
  const a = (prev.steps||[]).map(s=>`${s.action}(${formatParams(s.parameters)})`);
  const b = (next.steps||[]).map(s=>`${s.action}(${formatParams(s.parameters)})`);
  const added = b.filter(x=>!a.includes(x));
  const removed = a.filter(x=>!b.includes(x));
  if (!added.length && !removed.length) return '';
  return `<div class="panel section-gap"><div class="panel-head"><div><div class="panel-title">Plan diff (vs previous)</div><div class="panel-sub">Client-side comparison of previous and current plan steps.</div></div></div>
    <div class="panel-body compare-grid">
      <div><div class="drawer-section"><h3>Added / changed in</h3>${added.map(x=>`<div><span class="fact-pill" style="border-color:rgba(61,184,139,.45);">+ ${esc(x)}</span></div>`).join('') || '<div class="empty-hint">None</div>'}</div></div>
      <div><div class="drawer-section"><h3>Removed / changed out</h3>${removed.map(x=>`<div><span class="fact-pill" style="border-color:rgba(235,75,85,.45);">− ${esc(x)}</span></div>`).join('') || '<div class="empty-hint">None</div>'}</div></div>
    </div></div>`;
}

async function executeAssignments(plan, root) {
  const steps = (plan?.steps||[]).filter(s => String(s.action||'').startsWith('Assign') || String(s.action||'').includes('Reserve') || String(s.action||'').includes('Assign'));
  // Try to execute only clear assignment-like steps
  const assignSteps = (plan?.steps||[]).filter(s => ['AssignDoctor','AssignNurse','ReserveICUBed','AssignEmergencyBed','AssignEquipment','TransferToICU'].includes(s.action));
  if (!assignSteps.length) { toast('No assignment steps', 'Plan has no executable assignment steps.', 'warn'); return; }
  if (!confirm(`Execute ${assignSteps.length} assignment step(s) against the real backend? Clinical steps are not executed.`)) return;
  let ok=0, fail=0;
  for (const st of assignSteps) {
    const p = st.parameters || {};
    const patient_id = p.patient_id || p.patient;
    let resource_type = null, resource_id = null;
    if (p.doctor_id) { resource_type='doctor'; resource_id=p.doctor_id; }
    else if (p.nurse_id) { resource_type='nurse'; resource_id=p.nurse_id; }
    else if (p.bed_id) { resource_type='bed'; resource_id=p.bed_id; }
    else if (p.equipment_id) { resource_type='equipment'; resource_id=p.equipment_id; }
    if (!patient_id || !resource_type || !resource_id) { fail++; continue; }
    try { await api.createAssignment({ patient_id, resource_type, resource_id, reason: `plan step ${st.index}: ${st.action}` }); ok++; }
    catch(e) { fail++; toast('Step failed', `${st.action}: ${e.message}`, 'warn', 3500); }
  }
  toast('Plan execution finished', `${ok} succeeded, ${fail} failed/skipped.`);
  await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
  window.dispatchEvent(new CustomEvent('triage:render'));
}
