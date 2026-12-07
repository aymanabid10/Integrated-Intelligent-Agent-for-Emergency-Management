import { api } from '../api.js';
import { getState, setState, pushEventLog } from '../store.js';
import { toast } from '../ui/toast.js';
import { esc } from '../core/dom.js';
import { fmtTime } from '../core/format.js';
import { refreshAdaptationStatus, refreshEnvironment, refreshFacts } from '../poller.js';

export function renderAdaptation(root) {
  const s = getState();
  const st = s.adaptationStatus;
  const err = s.adaptationStatusError;
  const log = s.eventLog || [];

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Adaptation Loop</h2>
        <p class="view-lead">Observe how the agent reacts to changes. Status comes from <span class="mono">/adaptation/status</span> when available. Event history is kept client-side (the API exposes only <span class="mono">history_count</span>).</p>
      </div>
      <div class="toolbar">
        <button class="btn" id="adapt-refresh">Refresh status</button>
        <button class="btn primary" id="adapt-run">Run adaptation cycle</button>
      </div>
    </div>

    ${err ? `<div class="callout warn" style="margin-bottom:16px;"><strong>Adaptation endpoint not fully available:</strong> ${esc(err.message)}. The scenario injector below still works by calling real environment/patient/resource endpoints and logging events locally.</div>` : ''}

    <div class="loop-layout">
      <div class="loop-diagram panel">
        <div class="panel-head"><div><div class="panel-title">Closed loop</div><div class="panel-sub">Event → classify → derive → predict → search → plan → fresh. Stale plan pulses; pending replans orbit.</div></div></div>
        <div class="panel-body">
          ${renderLoopSvg(st)}
          <div style="margin-top:14px;display:flex;gap:8px;flex-wrap:wrap;">
            <span class="chip">stale plan: <span class="mono" style="color:${st?.stale_plan?'var(--risk-medium)':'var(--ink-dim)'}">${esc(String(st?.stale_plan ?? 'unknown'))}</span></span>
            <span class="chip">pending replan: <span class="mono">${esc(String(st?.pending_replan ?? 'unknown'))}</span></span>
            <span class="chip">history count: <span class="mono">${esc(String(st?.history_count ?? log.length))}</span></span>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Scenario injector</div><div class="panel-sub">Each scenario calls real backend endpoints in sequence and logs the event.</div></div></div>
        <div class="panel-body" style="display:flex;flex-direction:column;gap:10px;">
          <button class="btn" id="sc-deteriorate">1. Deteriorate P1 vitals</button>
          <button class="btn" id="sc-icu-offline">2. Mark ICU1 unavailable</button>
          <button class="btn" id="sc-new-critical">3. Add critical patient</button>
          <button class="btn" id="sc-doctor-out">4. Mark doctor unavailable</button>
          <button class="btn" id="sc-reset">5. Reset sample scenario</button>
          <p style="font-size:0.74rem;color:var(--ink-muted);line-height:1.6;margin-top:4px;">After a scenario, refresh status and optionally run the adaptation cycle. On this backend build, cycle/status endpoints may return 404.</p>
        </div>
      </div>
    </div>

    <div class="section-gap compare-grid">
      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Last record</div><div class="panel-sub">From <span class="mono">/adaptation/status.last_record</span> when present.</div></div></div>
        <div class="panel-body">
          ${st?.last_record ? `<pre class="mono" style="font-size:0.72rem;color:var(--ink-dim);white-space:pre-wrap;">${esc(JSON.stringify(st.last_record, null, 2))}</pre>` : '<div class="empty-hint">No last record available.</div>'}
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Event log (client-side)</div><div class="panel-sub">Local record of actions taken from this UI. Not persisted by backend.</div></div></div>
        <div class="panel-body">
          <div class="event-log">
            ${log.length ? log.map(e => `
              <div class="event-item">
                <div class="t">${esc(fmtTime(e.time))}</div>
                <div class="e">${esc(e.event || e.kind || 'event')}</div>
                <div class="d">${esc(e.detail || '')}</div>
              </div>`).join('') : '<div class="empty-hint">No events yet. Use a scenario injector or make changes from other views.</div>'}
          </div>
        </div>
      </div>
    </div>

    <div class="section-gap panel">
      <div class="panel-head"><div><div class="panel-title">Policy (API contract)</div><div class="panel-sub">POST /adaptation/policy is wired; may be unavailable on this backend build.</div></div></div>
      <div class="panel-body">
        <div class="callout" style="margin-bottom:12px;">Default policy (per skill): <span class="mono">auto_derive=true, auto_predict=false, auto_plan=false, strategy=astar, max_expansions=5000</span>.</div>
        <div class="field-row">
          <label class="chip"><input type="checkbox" id="pol-derive" ${root.__pol?.auto_derive ?? true ? 'checked':''}> auto_derive</label>
          <label class="chip"><input type="checkbox" id="pol-predict" ${root.__pol?.auto_predict ?? false ? 'checked':''}> auto_predict</label>
          <label class="chip"><input type="checkbox" id="pol-plan" ${root.__pol?.auto_plan ?? false ? 'checked':''}> auto_plan</label>
          <button class="btn" id="pol-apply">Apply policy</button>
        </div>
      </div>
    </div>
  `;

  wire(root);
}

function renderLoopSvg(st) {
  const stale = !!st?.stale_plan;
  const pending = !!st?.pending_replan;
  const last = st?.last_record || {};
  // simple circular layout
  const cx=210, cy=180, R=120;
  const nodes = [
    {id:'event', label:'Event', a:-90},
    {id:'classify', label:'Classify', a:-38},
    {id:'derive', label:'Derive', a:14},
    {id:'predict', label:'Predict', a:66},
    {id:'search', label:'Search', a:118},
    {id:'plan', label:'Plan', a:170},
    {id:'fresh', label:'Fresh', a:222},
  ];
  const active = new Set(['event','classify']);
  if (last.derived) active.add('derive');
  if ((last.predicted_patients||[]).length || last.predicted) active.add('predict');
  if (last.replanned) { active.add('search'); active.add('plan'); active.add('fresh'); }
  if (st && !stale && st.last_record) active.add('fresh');

  const pos = Object.fromEntries(nodes.map(n => { const r=(n.a*Math.PI/180); return [n.id, {x:cx+R*Math.cos(r), y:cy+R*Math.sin(r), ...n}]; }));
  const ring = nodes.map((n,i)=>{ const a=pos[n.id], b=pos[nodes[(i+1)%nodes.length].id]; return {a,b, key:n.id}; });

  return `<svg viewBox="0 0 420 360" role="img" aria-label="Adaptation loop diagram">
    <defs>
      <filter id="glow"><feGaussianBlur stdDeviation="2.5" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    </defs>
    <circle cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="var(--line)" stroke-width="1.2" stroke-dasharray="5 6"/>
    ${ring.map(seg => {
      const a = seg.a, b = seg.b;
      const mx = (a.x+b.x)/2 + (cx - (a.x+b.x)/2)*0.12;
      const my = (a.y+b.y)/2 + (cy - (a.y+b.y)/2)*0.12;
      const isStaleArc = stale && (seg.key==='plan' || seg.key==='fresh');
      return `<path d="M ${a.x} ${a.y} Q ${mx} ${my} ${b.x} ${b.y}" fill="none" stroke="${isStaleArc?'var(--risk-medium)':'var(--line-strong)'}" stroke-width="${isStaleArc?2:1.2}" stroke-dasharray="${isStaleArc?'6 5':'none'}" opacity="${isStaleArc?0.9:0.7}"/>`;
    }).join('')}
    ${pending ? `<circle r="5" fill="var(--risk-medium)"><animateMotion dur="3.2s" repeatCount="indefinite" path="M ${cx+R} ${cy} a ${R} ${R} 0 1 1 -0.01 0" /></circle>` : ''}
    ${nodes.map(n => {
      const p = pos[n.id]; const isActive = active.has(n.id);
      const isStaleNode = stale && (n.id==='plan' || n.id==='fresh');
      const fill = isStaleNode ? 'var(--risk-medium-bg)' : isActive ? 'color-mix(in srgb, var(--block-adapt) 16%, var(--surface-2))' : 'var(--surface-2)';
      const stroke = isStaleNode ? 'var(--risk-medium)' : isActive ? 'var(--block-adapt)' : 'var(--line-strong)';
      return `<g>
        <circle cx="${p.x}" cy="${p.y}" r="28" fill="${fill}" stroke="${stroke}" stroke-width="${isActive||isStaleNode?1.8:1.2}" ${isStaleNode?'filter="url(#glow)"':''}>
          ${isStaleNode?'<animate attributeName="opacity" values="1;0.45;1" dur="2s" repeatCount="indefinite" />':''}
        </circle>
        <text x="${p.x}" y="${p.y+4}" text-anchor="middle" font-size="10" font-family="var(--font-body)" font-weight="700" fill="var(--ink)">${esc(n.label)}</text>
      </g>`;
    }).join('')}
    <text x="${cx}" y="${cy-6}" text-anchor="middle" font-size="11" font-family="var(--font-display)" fill="var(--ink)" font-weight="700">Agent loop</text>
    <text x="${cx}" y="${cy+12}" text-anchor="middle" font-size="9" font-family="var(--font-mono)" fill="var(--ink-muted)">${stale ? 'STALE PLAN' : 'monitoring'}</text>
  </svg>`;
}

function wire(root) {
  root.querySelector('#adapt-refresh')?.addEventListener('click', async () => { await refreshAdaptationStatus({silent:false}); await refreshEnvironment({silent:true}); renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render')); });
  root.querySelector('#adapt-run')?.addEventListener('click', async () => {
    try {
      const r = await api.adaptationRun({ plan:false, predict:false, reason:'manual-ui' });
      pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'adaptation_run', detail:`derived=${r.derived} predicted=${(r.predicted_patients||[]).length} replanned=${r.replanned}` });
      toast('Adaptation cycle complete', `derived=${r.derived}, predicted=${(r.predicted_patients||[]).length}, replanned=${r.replanned}`);
      await refreshAdaptationStatus({silent:true}); await refreshEnvironment({silent:true}); await refreshFacts({silent:true});
      renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { toast('Adaptation cycle failed', e.message, 'error', 7000); pushEventLog({ time:new Date().toISOString(), kind:'error', event:'adaptation_run_failed', detail:e.message }); renderAdaptation(root); }
  });

  root.querySelector('#sc-deteriorate')?.addEventListener('click', async () => {
    const env = getState().environment; const pid = env?.patients?.P1 ? 'P1' : Object.keys(env?.patients||{})[0];
    if (!pid) { toast('No patient', 'Load scenario first.', 'warn'); return; }
    try {
      await api.updatePatient(pid, { vitals: { heart_rate: 140, oxygen_saturation: 84, systolic_bp: 82, diastolic_bp: 48, temperature_c: 39.4, respiratory_rate: 32 } });
      pushEventLog({ time:new Date().toISOString(), kind:'scenario', event:'patient_updated', detail:`${pid} deteriorated (HR 140, SpO2 84, SBP 82)` });
      toast('Scenario applied', `${pid} vitals deteriorated.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { toast('Scenario failed', e.message, 'error', 7000); }
  });

  root.querySelector('#sc-icu-offline')?.addEventListener('click', async () => {
    const env = getState().environment; const icu = Object.values(env?.beds||{}).find(b=>b.bed_type==='icu') || env?.beds?.ICU1;
    const id = icu?.id || 'ICU1';
    try {
      await api.patchAvailability(id, false);
      pushEventLog({ time:new Date().toISOString(), kind:'scenario', event:'resource_availability_changed', detail:`${id} marked unavailable` });
      toast('Scenario applied', `${id} is now unavailable.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { toast('Scenario failed', e.message, 'error', 7000); }
  });

  root.querySelector('#sc-new-critical')?.addEventListener('click', async () => {
    const id = `P${Math.floor(Date.now()/1000)%10000}`;
    const patient = { id, name:`Injected ${id}`, age:58, sex:'F', symptoms:['ChestPain','ShortnessOfBreath'], vitals:{ heart_rate:145, systolic_bp:78, diastolic_bp:45, oxygen_saturation:83, temperature_c:38.9, respiratory_rate:34 }, arrival_time:new Date().toISOString(), status:'waiting' };
    try {
      await api.addPatient(patient);
      pushEventLog({ time:new Date().toISOString(), kind:'scenario', event:'patient_added', detail:`${id} added as critical arrival` });
      toast('Scenario applied', `${id} added.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { toast('Scenario failed', e.message, 'error', 7000); }
  });

  root.querySelector('#sc-doctor-out')?.addEventListener('click', async () => {
    const env = getState().environment; const doc = Object.values(env?.doctors||{}).find(d=>d.available) || Object.values(env?.doctors||{})[0];
    if (!doc) { toast('No doctor', 'Load scenario first.', 'warn'); return; }
    try {
      await api.patchAvailability(doc.id, false);
      pushEventLog({ time:new Date().toISOString(), kind:'scenario', event:'resource_availability_changed', detail:`${doc.id} marked unavailable` });
      toast('Scenario applied', `${doc.id} marked unavailable.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { toast('Scenario failed', e.message, 'error', 7000); }
  });

  root.querySelector('#sc-reset')?.addEventListener('click', async () => {
    try {
      const res = await fetch('./sample-scenario.json');
      const data = await res.json();
      await api.loadEnvironment(data);
      pushEventLog({ time:new Date().toISOString(), kind:'scenario', event:'environment_loaded', detail:'Sample scenario reset' });
      toast('Scenario reset', 'Sample environment reloaded.');
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderAdaptation(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(e) { toast('Reset failed', e.message, 'error', 7000); }
  });

  root.querySelector('#pol-apply')?.addEventListener('click', async () => {
    const policy = { auto_derive: root.querySelector('#pol-derive').checked, auto_predict: root.querySelector('#pol-predict').checked, auto_plan: root.querySelector('#pol-plan').checked, strategy:'astar', max_expansions:5000 };
    root.__pol = policy;
    try {
      await api.adaptationPolicy(policy);
      pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'policy_updated', detail:JSON.stringify(policy) });
      toast('Policy updated', 'Adaptation policy saved.');
      await refreshAdaptationStatus({silent:true}); renderAdaptation(root);
    } catch(e) { toast('Policy update failed', e.message, 'error', 7000); }
  });
}
