import { initRouter, routeTitle, navigate } from './router.js';
import { getState, setState, subscribe, select } from './store.js';
import { startPolling, refreshEnvironment, refreshFacts, refreshAdaptationStatus } from './poller.js';
import { initToasts, toast } from './ui/toast.js';
import { api } from './api.js';
import { esc } from './core/dom.js';
import { fmtTime } from './core/format.js';
import { renderFloor } from './views/floor.js';
import { renderGraph } from './views/graph.js';
import { renderReasoning } from './views/reasoning.js';
import { renderLearning } from './views/learning.js';
import { renderSearch } from './views/search.js';
import { renderPlan } from './views/plan.js';
import { renderAdaptation } from './views/adaptation.js';

const views = {
  floor: renderFloor,
  graph: renderGraph,
  reasoning: renderReasoning,
  learning: renderLearning,
  search: renderSearch,
  plan: renderPlan,
  adaptation: renderAdaptation,
};

function $(id) { return document.getElementById(id); }

function renderPipeline() {
  const el = $('pipeline');
  const s = getState();
  const env = s.environment;
  const hasEnv = !!(env && Object.keys(env.patients || {}).length > 0);
  const facts = s.facts || [];
  const hasFacts = facts.length > 0;
  const derived = facts.some(f => /^(HighRisk|CriticalRisk|MediumRisk|LowRisk|RequiresUrgentEvaluation|RequiresICU|ChestPain)\(/.test(f));
  const hasModels = !!s.learningModels || !!s.learningEvaluation;
  const hasAlloc = !!s.lastSearchComparison || !!s.lastAllocation;
  const hasPlan = !!s.lastPlan;
  const stale = !!(s.adaptationStatus && s.adaptationStatus.stale_plan);
  const adaptErr = !!s.adaptationStatusError;
  const nodes = [
    { id:'floor', label:'Know', state: hasEnv ? 'ready' : 'idle', q:'What does the agent know?' },
    { id:'reasoning', label:'Reason', state: derived ? 'ready' : (hasFacts ? 'ready' : 'idle'), q:'What can it conclude?' },
    { id:'learning', label:'Learn', state: hasModels ? 'ready' : 'idle', q:'What can it predict from data?' },
    { id:'search', label:'Search', state: hasAlloc ? 'ready' : 'idle', q:'How should resources be allocated?' },
    { id:'plan', label:'Plan', state: stale ? 'stale' : (hasPlan ? 'ready' : 'idle'), q:'What actions should be taken?' },
    { id:'adaptation', label:'Adapt', state: stale ? 'stale' : (adaptErr ? 'idle' : (s.adaptationStatus ? 'ready' : 'idle')), q:'How does it react to change?' },
  ];
  el.innerHTML = nodes.map((n, i) => `
    ${i>0 ? `<span class="pipe-line ${nodes[i-1].state==='ready'?'ready':''}" aria-hidden="true"></span>` : ''}
    <button class="pipe-node" data-route="${n.id}" data-state="${n.state}" title="${esc(n.q)}" aria-label="${esc(n.label)}: ${esc(n.state)}. ${esc(n.q)}">
      <span class="pipe-dot" aria-hidden="true"></span><span>${n.label}</span>
    </button>
  `).join('');
  el.querySelectorAll('.pipe-node').forEach(btn => btn.addEventListener('click', () => navigate(btn.dataset.route)));
}

function renderHealth() {
  const s = getState();
  const dot = $('health-dot'); const text = $('health-text');
  dot.className = 'health-dot ' + (s.connected ? 'ok' : 'err');
  text.textContent = s.connected ? 'backend ok' : 'offline';
  $('health-pill').title = s.connected ? `Connected. Last update: ${fmtTime(s.lastUpdated)}` : (s.error || 'Backend unavailable');
  $('footer-meta').textContent = s.lastUpdated ? `updated ${fmtTime(s.lastUpdated)}` : 'no data loaded';
}

function renderDrawer() {
  const s = getState();
  const drawer = $('drawer');
  const sel = s.selection;
  drawer.classList.toggle('open', !!s.drawerOpen && !!sel);
  drawer.setAttribute('aria-hidden', sel ? 'false' : 'true');
  $('drawer-kicker').textContent = sel ? sel.type : 'Selection';
  $('drawer-title').textContent = sel ? (sel.label || sel.id || 'Details') : 'Nothing selected';
  // tabs
  $('drawer-tabs').querySelectorAll('.tab').forEach(t => {
    const active = t.dataset.tab === s.drawerTab;
    t.classList.toggle('active', active);
    t.setAttribute('aria-selected', String(active));
    t.onclick = () => { setState({ drawerTab: t.dataset.tab }); renderDrawerBody(); };
  });
  renderDrawerBody();
}

function renderDrawerBody() {
  const s = getState();
  const body = $('drawer-body');
  const sel = s.selection;
  if (!sel) { body.innerHTML = `<div class="empty-hint"><p>Select a patient, resource, fact, or rule to inspect it here. Selection is shared across all views.</p></div>`; return; }
  const tab = s.drawerTab || 'overview';
  if (sel.type === 'patient') return renderPatientDrawer(body, sel, tab);
  if (sel.type === 'resource') return renderResourceDrawer(body, sel, tab);
  if (sel.type === 'fact') return renderFactDrawer(body, sel, tab);
  if (sel.type === 'rule') return renderRuleDrawer(body, sel, tab);
  body.innerHTML = `<div class="empty-hint"><p>No details for this selection.</p></div>`;
}

function findPatient(id) { return getState().environment?.patients?.[id] || null; }
function patientFacts(id) { return (getState().facts||[]).filter(f => typeof f === 'string' && f.includes(`(${id},`) || f.includes(`(${id})`)); }

function renderPatientDrawer(body, sel, tab) {
  const p = findPatient(sel.id);
  if (!p) { body.innerHTML = `<div class="callout warn">Patient <strong>${esc(sel.id)}</strong> not found in current environment.</div>`; return; }
  const facts = patientFacts(p.id);
  const vit = p.vitals || {};
  const status = (getState().lastDerivation?.new_facts || getState().facts || []).filter(f => f.includes(`(${p.id}`));
  if (tab === 'overview') {
    body.innerHTML = `
      <div class="drawer-section"><h3>Identity</h3>
        <div class="kv">
          <div class="k">ID</div><div class="v mono">${esc(p.id)}</div>
          <div class="k">Name</div><div class="v">${esc(p.name || '—')}</div>
          <div class="k">Age / Sex</div><div class="v">${esc(p.age)} ${esc(p.sex || '')}</div>
          <div class="k">Status</div><div class="v"><span class="chip">${esc(p.status)}</span></div>
          <div class="k">Severity</div><div class="v">${esc(p.severity || 'unset')}</div>
          <div class="k">Arrival</div><div class="v mono">${esc(fmtTime(p.arrival_time))}</div>
        </div>
      </div>
      <div class="drawer-section"><h3>Symptoms</h3>
        <div>${(p.symptoms||[]).length ? p.symptoms.map(s=>`<span class="chip">${esc(s)}</span>`).join(' ') : '<span class="empty-hint">None recorded</span>'}</div>
      </div>
      <div class="drawer-section"><h3>Assignments</h3>
        <div class="kv">
          <div class="k">Doctor</div><div class="v mono">${esc(p.assigned_doctor_id || '—')}</div>
          <div class="k">Nurse</div><div class="v mono">${esc(p.assigned_nurse_id || '—')}</div>
          <div class="k">Bed</div><div class="v mono">${esc(p.assigned_bed_id || '—')}</div>
        </div>
      </div>`;
    return;
  }
  if (tab === 'vitals') {
    const rows = [['Heart rate', vit.heart_rate, 'bpm'], ['Systolic BP', vit.systolic_bp, 'mmHg'], ['Diastolic BP', vit.diastolic_bp, 'mmHg'], ['SpO₂', vit.oxygen_saturation, '%'], ['Temperature', vit.temperature_c, '°C'], ['Respiratory rate', vit.respiratory_rate, '/min']];
    body.innerHTML = `
      <div class="drawer-section"><h3>Current vitals</h3>
        <div class="kv">${rows.map(([k,v,u])=>`<div class="k">${k}</div><div class="v mono">${v==null?'—':esc(v)} <span style="color:var(--ink-muted)">${u}</span></div>`).join('')}</div>
      </div>
      <div class="drawer-section"><h3>History (${(p.vital_history||[]).length} points)</h3>
        ${renderSparklineBlock(p)}
      </div>`;
    return;
  }
  if (tab === 'risk') {
    const preds = (getState().facts||[]).filter(f => f.startsWith('ML_Risk(' + p.id + ',') || f.startsWith('DL_Risk(' + p.id + ','));
    const conclusions = (getState().facts||[]).filter(f => /^(HighRisk|CriticalRisk|MediumRisk|LowRisk|RequiresUrgentEvaluation|RequiresICU|ChestPain)\(/.test(f) && f.includes(`(${p.id})`));
    body.innerHTML = `
      <div class="drawer-section"><h3>Prediction facts</h3>
        ${preds.length ? preds.map(f=>`<span class="fact-pill ${f.startsWith('ML_')?'ml':'dl'}">${esc(f)}</span>`).join('') : '<div class="empty-hint">No ML/DL prediction facts yet. Run prediction from the Learning view.</div>'}
      </div>
      <div class="drawer-section"><h3>Derived conclusions</h3>
        ${conclusions.length ? conclusions.map(f=>`<span class="fact-pill reasoning">${esc(f)}</span>`).join('') : '<div class="empty-hint">No derived conclusions for this patient. Run derivation in the Reasoning view.</div>'}
      </div>
      <div class="drawer-section"><h3>Explain risk (derived in browser)</h3>
        ${renderExplanationChain(p.id, getState().facts||[])}
      </div>`;
    return;
  }
  if (tab === 'facts') {
    body.innerHTML = `<div class="drawer-section"><h3>Facts mentioning ${esc(p.id)} (${facts.length})</h3>
      ${facts.length ? facts.map(f=>`<div><span class="fact-pill">${esc(f)}</span></div>`).join('') : '<div class="empty-hint">No facts for this patient.</div>'}
    </div>`;
    return;
  }
  if (tab === 'actions') {
    body.innerHTML = `
      <div class="drawer-section"><h3>Actions</h3>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <button class="btn" id="act-predict-patient">Predict risk (ML/DL)</button>
          <button class="btn" id="act-deteriorate">Simulate deterioration</button>
          <button class="btn" id="act-improve">Simulate improvement</button>
        </div>
        <p style="margin-top:10px;color:var(--ink-muted);font-size:0.74rem;line-height:1.6;">Actions call the real backend and will trigger adaptation/polling updates.</p>
      </div>`;
    body.querySelector('#act-predict-patient')?.addEventListener('click', async () => {
      try { toast('Predicting...', `Running ML/DL for ${p.id}`, 'info', 2000); const r = await api.predictPatient(p.id, { apply_to_kb:true, confidence_threshold:0.5 }); toast('Prediction complete', `${p.id}: ML=${r.ml_prediction?.risk_level} DL=${r.dl_prediction?.risk_level||'n/a'}`); await refreshFacts({silent:true}); await refreshEnvironment({silent:true}); renderDrawerBody(); renderCurrentView(); }
      catch(e){ toast('Prediction failed', e.message, 'error', 6000); }
    });
    body.querySelector('#act-deteriorate')?.addEventListener('click', () => simulateVitals(p, 'worse'));
    body.querySelector('#act-improve')?.addEventListener('click', () => simulateVitals(p, 'better'));
  }
}

async function simulateVitals(p, mode) {
  const v = { ...(p.vitals||{}) };
  if (mode === 'worse') { v.heart_rate = Math.min(180, (v.heart_rate||90)+12); v.oxygen_saturation = Math.max(70, (v.oxygen_saturation||98)-4); v.systolic_bp = Math.max(70, (v.systolic_bp||120)-10); v.diastolic_bp = Math.max(40, (v.diastolic_bp||80)-6); v.temperature_c = Math.min(41, (v.temperature_c||37)+0.2); v.respiratory_rate = Math.min(45, (v.respiratory_rate||18)+3); }
  else { v.heart_rate = Math.max(60, (v.heart_rate||90)-10); v.oxygen_saturation = Math.min(100, (v.oxygen_saturation||90)+3); v.systolic_bp = Math.min(130, (v.systolic_bp||100)+8); v.diastolic_bp = Math.min(85, (v.diastolic_bp||60)+5); v.temperature_c = Math.max(36.5, (v.temperature_c||38)-0.2); v.respiratory_rate = Math.max(12, (v.respiratory_rate||24)-2); }
  try {
    await api.updatePatient(p.id, { vitals: v });
    pushEventLog({ time: new Date().toISOString(), kind:'manual', event:'patient_updated', detail:`${p.id} vitals simulated (${mode})` });
    toast('Vitals updated', `${p.id} ${mode === 'worse' ? 'deteriorated' : 'improved'}.`);
    await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
    renderDrawer(); renderCurrentView(); renderPipeline();
  } catch(e) { toast('Update failed', e.message, 'error', 6000); }
}

function renderSparklineBlock(p) {
  const hist = [...(p.vital_history||[])].map(h => ({ t: h.timestamp, ...h.vitals }));
  hist.push({ t: new Date().toISOString(), ...(p.vitals||{}) });
  const keys = [['heart_rate','HR','bpm'],['systolic_bp','SBP','mmHg'],['oxygen_saturation','SpO₂','%'],['temperature_c','Temp','°C']];
  return `<div style="display:flex;flex-direction:column;gap:10px;">${keys.map(([k,label,unit]) => {
    const vals = hist.map(h => Number(h[k])).filter(Number.isFinite);
    if (!vals.length) return '';
    const min = Math.min(...vals), max = Math.max(...vals), span = (max-min)||1;
    const w=260,h=44,pad=4;
    const pts = vals.map((v,i)=>{ const x=pad + (i*(w-pad*2)/Math.max(1,vals.length-1)); const y=h-pad - ((v-min)/span)*(h-pad*2); return `${x.toFixed(1)},${y.toFixed(1)}`; }).join(' ');
    const last = vals[vals.length-1]; const prev = vals[vals.length-2] ?? last; const delta = last-prev;
    return `<div style="display:grid;grid-template-columns:52px 1fr auto;gap:8px;align-items:center;">
      <div style="font-size:0.72rem;color:var(--ink-muted)">${label}</div>
      <svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-label="${label} trend" role="img" style="width:100%;height:44px;">
        <polyline points="${pts}" fill="none" stroke="var(--accent)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
        ${vals.length?`<circle cx="${pts.split(' ').slice(-1)[0].split(',')[0]}" cy="${pts.split(' ').slice(-1)[0].split(',')[1]}" r="2.5" fill="var(--accent)"/>`:''}
      </svg>
      <div class="mono" style="font-size:0.72rem;color:var(--ink-dim);text-align:right;">${esc(last)} <span style="color:${delta>0?'var(--risk-high)':delta<0?'var(--risk-low)':'var(--ink-muted)'}">${delta>0?'↑':delta<0?'↓':'→'}</span></div>
    </div>`;
  }).join('')}</div>`;
}

function renderExplanationChain(patientId, facts) {
  const has = (p) => facts.includes(`${p}(${patientId})`) || facts.some(f => f.startsWith(`${p}(${patientId},`));
  // Build a simple chain from available facts
  const chain = [];
  if (has('HasSymptom') || facts.some(f=>f.startsWith(`HasSymptom(${patientId},`))) chain.push({label:'Symptoms recorded', facts: facts.filter(f=>f.startsWith(`HasSymptom(${patientId},`))});
  const vitFlags = ['LowBloodPressure','LowOxygenSaturation','HighTemperature','Tachycardia','Hypoxia'].filter(p=>has(p));
  if (vitFlags.length) chain.push({label:'Abnormal vital flags', facts: vitFlags.map(p=>`${p}(${patientId})`)});
  if (has('ChestPain')) chain.push({label:'Reasoning bridge', facts:[`ChestPain(${patientId})`]});
  const risks = ['CriticalRisk','HighRisk','MediumRisk','LowRisk'].filter(p=>has(p));
  if (risks.length) chain.push({label:'Risk conclusion', facts: risks.map(p=>`${p}(${patientId})`)});
  const acts = ['RequiresUrgentEvaluation','RequiresICU'].filter(p=>has(p));
  if (acts.length) chain.push({label:'Recommended action', facts: acts.map(p=>`${p}(${patientId})`)});
  if (!chain.length) return '<div class="empty-hint">No derived chain yet. Load facts and run derivation.</div>';
  return `<div style="display:flex;flex-direction:column;gap:8px;">${chain.map((step,i)=>`
    <div style="display:flex;gap:10px;align-items:flex-start;">
      <div style="width:22px;height:22px;border-radius:50%;background:var(--accent-soft);border:1px solid color-mix(in srgb,var(--accent) 35%,transparent);display:flex;align-items:center;justify-content:center;font-size:0.65rem;color:var(--accent);flex:0 0 auto;">${i+1}</div>
      <div><div style="font-size:0.74rem;font-weight:600;margin-bottom:4px;">${esc(step.label)}</div>${step.facts.map(f=>`<span class="fact-pill reasoning">${esc(f)}</span>`).join('')}</div>
    </div>`).join('')}</div>`;
}

function renderResourceDrawer(body, sel, tab) {
  const env = getState().environment || {};
  let res = null; let kind = sel.kind || sel.resourceType;
  const pools = { doctor: env.doctors, nurse: env.nurses, bed: env.beds, equipment: env.equipment };
  for (const [k,pool] of Object.entries(pools)) { if (pool && pool[sel.id]) { res = pool[sel.id]; kind = k; break; } }
  if (!res) { body.innerHTML = `<div class="callout warn">Resource not found.</div>`; return; }
  body.innerHTML = `
    <div class="drawer-section"><h3>Resource</h3>
      <div class="kv">
        <div class="k">ID</div><div class="v mono">${esc(res.id)}</div>
        <div class="k">Kind</div><div class="v">${esc(kind)}</div>
        <div class="k">Name</div><div class="v">${esc(res.name || '—')}</div>
        <div class="k">Status</div><div class="v"><span class="chip">${esc(res.status || (res.available?'available':'unavailable'))}</span></div>
        <div class="k">Available</div><div class="v">${res.available ? '<span class="chip risk-low">yes</span>' : '<span class="chip risk-critical">no</span>'}</div>
        ${res.specialty ? `<div class="k">Specialty</div><div class="v">${esc(res.specialty)}</div>`:''}
        ${res.bed_type ? `<div class="k">Bed type</div><div class="v">${esc(res.bed_type)}</div>`:''}
        ${res.equipment_type ? `<div class="k">Equipment type</div><div class="v">${esc(res.equipment_type)}</div>`:''}
        ${res.location ? `<div class="k">Location</div><div class="v">${esc(res.location)}</div>`:''}
      </div>
    </div>
    <div class="drawer-section"><h3>Actions</h3>
      <button class="btn" id="act-toggle-avail">${res.available ? 'Mark unavailable' : 'Mark available'}</button>
    </div>`;
  body.querySelector('#act-toggle-avail')?.addEventListener('click', async () => {
    try {
      await api.patchAvailability(res.id, !res.available);
      pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'resource_availability_changed', detail:`${res.id} available=${!res.available}` });
      toast('Resource updated', `${res.id} is now ${!res.available ? 'available' : 'unavailable'}.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderDrawer(); renderCurrentView(); renderPipeline();
    } catch(e) { toast('Update failed', e.message, 'error', 6000); }
  });
}

function renderFactDrawer(body, sel) {
  body.innerHTML = `
    <div class="drawer-section"><h3>Fact</h3>
      <div class="fact-pill" style="font-size:0.8rem; padding:8px 10px;">${esc(sel.raw || sel.id)}</div>
    </div>
    <div class="drawer-section"><h3>Parsed</h3>
      <div class="kv">
        <div class="k">Predicate</div><div class="v mono">${esc(sel.predicate || '—')}</div>
        <div class="k">Args</div><div class="v mono">${esc((sel.args||[]).map(a=>a.raw ?? a).join(', '))}</div>
        <div class="k">Family</div><div class="v">${esc(sel.family || '—')}</div>
      </div>
    </div>`;
}

function renderRuleDrawer(body, sel) {
  const rule = (getState().rules||[]).find(r => r.name === sel.id) || sel.rule;
  if (!rule) { body.innerHTML = `<div class="empty-hint">Rule not found.</div>`; return; }
  body.innerHTML = `
    <div class="drawer-section"><h3>Rule</h3>
      <div class="kv">
        <div class="k">Name</div><div class="v mono">${esc(rule.name)}</div>
        <div class="k">Conclusion</div><div class="v mono">${esc(rule.conclusion)}</div>
      </div>
    </div>
    <div class="drawer-section"><h3>Premises</h3>
      ${(rule.premises||[]).map(p=>`<div><span class="fact-pill env">${esc(p)}</span></div>`).join('') || '<div class="empty-hint">None</div>'}
    </div>
    <div class="drawer-section"><h3>Guards / Description</h3>
      <div class="kv">
        <div class="k">Guards</div><div class="v mono">${esc((rule.guards||[]).join(', ') || '—')}</div>
      </div>
      <p style="margin-top:10px;color:var(--ink-dim);line-height:1.6;">${esc(rule.description || '')}</p>
    </div>`;
}

function renderCurrentView() {
  const s = getState();
  const main = $('main-canvas');
  const fn = views[s.route] || views.floor;
  fn(main, { navigate, refreshEnvironment, refreshFacts, refreshAdaptationStatus, renderPipeline, renderDrawer, renderCurrentView });
  renderHealth();
  renderPipeline();
}

function setupChrome() {
  $('btn-theme').addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    localStorage.setItem('triage-theme', next);
    $('theme-icon').innerHTML = next === 'dark'
      ? '<svg viewBox="0 0 24 24"><path d="M12 3a7 7 0 1 0 9 9 9 9 0 0 1-9-9z"/></svg>'
      : '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2.5M12 19.5V22M4.22 4.22l1.77 1.77M17.01 17.01l1.77 1.77M2 12h2.5M19.5 12H22M4.22 19.78l1.77-1.77M17.01 6.99l1.77-1.77"/></svg>';
  });
  const saved = localStorage.getItem('triage-theme');
  if (saved) { document.documentElement.dataset.theme = saved; }
  // mobile nav
  const rail = document.querySelector('.rail');
  $('btn-mobile-nav').addEventListener('click', () => { rail.classList.toggle('open'); });
  document.addEventListener('click', (e) => { if (window.innerWidth <= 860 && rail.classList.contains('open') && !rail.contains(e.target) && e.target.id !== 'btn-mobile-nav') rail.classList.remove('open'); });
  // drawer close
  $('drawer-close').addEventListener('click', () => { setState({ drawerOpen: false, selection: null }); renderDrawer(); });
  // keyboard shortcut palette
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); togglePalette(true); }
    if (e.key === 'Escape') { togglePalette(false); closeMobileNav(); }
  });
  setupPalette();
}

function closeMobileNav(){ document.querySelector('.rail')?.classList.remove('open'); }

function setupPalette() {
  const overlay = $('palette-overlay');
  const input = $('palette-input');
  const list = $('palette-list');
  const actions = () => {
    const s = getState();
    const items = [
      { label:'Go to Floor', meta:'#/floor', run:()=>navigate('floor') },
      { label:'Go to Knowledge Graph', meta:'#/graph', run:()=>navigate('graph') },
      { label:'Go to Reasoning Lab', meta:'#/reasoning', run:()=>navigate('reasoning') },
      { label:'Go to Learning Lab', meta:'#/learning', run:()=>navigate('learning') },
      { label:'Go to Search Arena', meta:'#/search', run:()=>navigate('search') },
      { label:'Go to Plan Timeline', meta:'#/plan', run:()=>navigate('plan') },
      { label:'Go to Adaptation Loop', meta:'#/adaptation', run:()=>navigate('adaptation') },
      { label:'Load sample scenario', meta:'POST /environment/load', run:()=>loadSampleScenario() },
      { label:'Refresh environment', meta:'GET /environment', run:()=>{ refreshEnvironment(); refreshFacts(); toast('Refreshing...'); } },
      { label:'Run adaptation cycle', meta:'POST /adaptation/run', run:()=>runAdaptationCycle() },
    ];
    const patients = Object.values(s.environment?.patients || {});
    for (const p of patients) items.push({ label:`Patient ${p.id}`, meta:p.name || p.status, run:()=>{ select({type:'patient', id:p.id, label:`Patient ${p.id}`}); navigate('floor'); renderDrawer(); } });
    for (const r of (s.rules||[])) items.push({ label:`Rule ${r.name}`, meta:'reasoning', run:()=>{ select({type:'rule', id:r.name, label:r.name, rule:r}); navigate('reasoning'); renderDrawer(); } });
    return items;
  };
  let active = 0;
  function renderList() {
    const q = input.value.trim().toLowerCase();
    const items = actions().filter(it => !q || it.label.toLowerCase().includes(q) || (it.meta||'').toLowerCase().includes(q)).slice(0, 12);
    if (!items.length) { list.innerHTML = `<li class="palette-empty">No matches.</li>`; return; }
    active = Math.min(active, items.length-1);
    list.innerHTML = items.map((it,i)=>`<li class="palette-item ${i===active?'active':''}" role="option" data-idx="${i}"><span>${esc(it.label)}</span><span class="meta">${esc(it.meta||'')}</span></li>`).join('');
    list.querySelectorAll('.palette-item').forEach((el, i) => {
      el.addEventListener('mouseenter', ()=>{ active=i; renderList(); });
      el.addEventListener('click', ()=>{ items[i].run(); togglePalette(false); });
    });
    input.onkeydown = (e) => {
      if (e.key === 'ArrowDown') { e.preventDefault(); active = Math.min(items.length-1, active+1); renderList(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); active = Math.max(0, active-1); renderList(); }
      if (e.key === 'Enter') { e.preventDefault(); items[active]?.run(); togglePalette(false); }
    };
  }
  input.addEventListener('input', ()=>{ active=0; renderList(); });
  overlay.addEventListener('click', (e)=>{ if (e.target === overlay) togglePalette(false); });
  $('btn-palette').addEventListener('click', ()=>togglePalette(true));
  window.__renderPalette = renderList;
}

function togglePalette(open) {
  const overlay = $('palette-overlay');
  overlay.classList.toggle('open', open);
  overlay.setAttribute('aria-hidden', String(!open));
  if (open) { $('palette-input').value=''; $('palette-input').focus(); window.__renderPalette?.(); }
}

async function loadSampleScenario() {
  try {
    const res = await fetch('./sample-scenario.json');
    if (!res.ok) throw new Error('Could not fetch sample-scenario.json');
    const data = await res.json();
    await api.loadEnvironment(data);
    pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'environment_loaded', detail:'Loaded sample scenario' });
    toast('Scenario loaded', 'Sample emergency environment loaded.');
    await refreshEnvironment(); await refreshFacts(); await refreshAdaptationStatus({silent:true});
    renderCurrentView(); renderDrawer();
  } catch (e) {
    toast('Load failed', e.message, 'error', 7000);
  }
}

async function runAdaptationCycle() {
  try {
    const r = await api.adaptationRun({ plan: false, predict: false, reason: 'manual-ui' });
    pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'adaptation_run', detail:`derived=${r.derived} predicted=${(r.predicted_patients||[]).length} replanned=${r.replanned}` });
    toast('Adaptation cycle complete', `derived=${r.derived}, predicted=${(r.predicted_patients||[]).length}, replanned=${r.replanned}`);
    await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
    renderCurrentView();
  } catch (e) {
    toast('Adaptation unavailable', e.message, 'warn', 6000);
  }
}

async function boot() {
  initToasts();
  setupChrome();
  initRouter();
  subscribe(() => { /* lightweight: views render explicitly */ });
  window.addEventListener('hashchange', () => { closeMobileNav(); renderCurrentView(); renderPipeline(); });
  window.addEventListener('triage:render', () => { renderCurrentView(); renderDrawer(); renderPipeline(); });

  window.addEventListener('triage:selection', () => { renderDrawer(); renderPipeline(); });

  renderPipeline();
  renderHealth();
  renderDrawer();
  renderCurrentView();

  // initial load
  await refreshEnvironment({ silent: true });
  await refreshFacts({ silent: true });
  await refreshAdaptationStatus({ silent: true });
  // lazy-load rules (small)
  try { const rules = await api.getRules(); setState({ rules: Array.isArray(rules)?rules:[] }); } catch { /* ignore */ }
  setState({ loading: { ...getState().loading, boot:false } });
  renderPipeline();
  renderCurrentView();
  startPolling(2500);
}

boot().catch(err => {
  console.error(err);
  toast('Startup error', err.message, 'error', 8000);
});
