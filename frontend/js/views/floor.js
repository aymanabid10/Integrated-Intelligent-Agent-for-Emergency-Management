import { api } from '../api.js';
import { getState, setState, select } from '../store.js';
import { toast } from '../ui/toast.js';
import { esc } from '../core/dom.js';
import { fmtTime, fmtAgeSeconds } from '../core/format.js';
import { riskColor, riskLabel, riskGlyph, normalizeRisk, VITAL_SIGNS, vitalStatus } from '../core/risk.js';
import { pushEventLog } from '../store.js';
import { refreshEnvironment, refreshFacts, refreshAdaptationStatus } from '../poller.js';

export function renderFloor(root, ctx) {
  const s = getState();
  const env = s.environment;
  if (!env || Object.keys(env.patients||{}).length === 0) {
    root.innerHTML = `
      <div class="view-header">
        <div><h2 class="view-title">Emergency Floor</h2><p class="view-lead">A live map of the emergency department. Patients, staff, beds and equipment become nodes you can inspect and connect.</p></div>
      </div>
      <div class="empty-state">
        <h3>No environment loaded</h3>
        <p>The agent starts with an empty world. Load the sample scenario to populate patients, staff, beds, and equipment.</p>
        <button class="btn primary" id="floor-load-sample">Load sample scenario</button>
      </div>`;
    root.querySelector('#floor-load-sample')?.addEventListener('click', () => window.loadSampleScenario?.() || loadSample());
    return;
  }

  const patients = Object.values(env.patients||{}).sort((a,b)=>new Date(a.arrival_time)-new Date(b.arrival_time));
  const doctors = Object.values(env.doctors||{});
  const nurses = Object.values(env.nurses||{});
  const beds = Object.values(env.beds||{});
  const equipment = Object.values(env.equipment||{});
  const assignments = env.assignments || [];
  const waiting = env.waiting_queue || [];
  const sel = s.selection;

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Emergency Floor</h2>
        <p class="view-lead">Live ER map derived from <span class="mono">/environment</span>. Drag a patient onto a compatible resource to assign it, or use the action buttons below. Selection syncs across all views.</p>
      </div>
      <div class="toolbar">
        <button class="btn" id="floor-refresh">Refresh</button>
        <button class="btn" id="floor-load-sample">Reload sample</button>
      </div>
    </div>
    <div class="floor-layout">
      <div class="floor-map panel">
        <div class="panel-head">
          <div><div class="panel-title">Department map</div><div class="panel-sub">Zones: waiting room, ER bays, ICU wing, staff station, equipment rack.</div></div>
          <div class="legend">
            <span class="legend-item"><span class="swatch" style="background:var(--risk-low)"></span>low</span>
            <span class="legend-item"><span class="swatch" style="background:var(--risk-medium)"></span>medium</span>
            <span class="legend-item"><span class="swatch" style="background:var(--risk-high)"></span>high</span>
            <span class="legend-item"><span class="swatch" style="background:var(--risk-critical)"></span>critical</span>
          </div>
        </div>
        <svg id="floor-svg" viewBox="0 0 1100 620" role="img" aria-label="Emergency department floor map showing patients and resources">
          <defs>
            <marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="var(--accent)" opacity="0.8"/></marker>
          </defs>
          ${renderZones()}
          ${renderAssignmentLinks(assignments, env)}
          ${renderBeds(beds, sel)}
          ${renderEquipment(equipment, sel)}
          ${renderStaff(doctors, nurses, sel)}
          ${renderPatients(patients, waiting, sel, s.facts)}
        </svg>
      </div>
      <div class="floor-side">
        <div class="panel">
          <div class="panel-head"><div><div class="panel-title">Waiting queue</div><div class="panel-sub">Ordered by arrival time from <span class="mono">waiting_queue</span>.</div></div><span class="chip">${waiting.length} waiting</span></div>
          <div class="panel-body">
            <div class="queue-list" id="queue-list">
              ${waiting.length ? waiting.map((id, i) => {
                const p = env.patients[id]; if (!p) return '';
                const risk = patientRisk(p.id, s.facts, p);
                const isSel = sel?.type==='patient' && sel.id===id;
                return `<button class="queue-item ${isSel?'selected':''}" data-patient="${esc(id)}">
                  <span class="queue-rank">${i+1}</span>
                  <span style="min-width:0">
                    <div class="queue-name">${esc(id)} ${p.name?`<span style="color:var(--ink-muted);font-weight:500">· ${esc(p.name)}</span>`:''}</div>
                    <div class="queue-meta">arrived ${esc(fmtTime(p.arrival_time))} · ${esc(fmtAgeSeconds(Date.now()-new Date(p.arrival_time).getTime()))} ago</div>
                  </span>
                  <span class="chip risk-chip ${risk?`risk-${risk}`:''}">${riskGlyph(risk)} ${esc(riskLabel(risk))}</span>
                </button>`;
              }).join('') : '<div class="empty-hint">No patients waiting.</div>'}
            </div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><div><div class="panel-title">Quick assign</div><div class="panel-sub">Keyboard-accessible alternative to drag/drop.</div></div></div>
          <div class="panel-body">
            <div class="field" style="margin-bottom:10px;"><label for="qa-patient">Patient</label><select class="input" id="qa-patient"><option value="">Select patient…</option>${patients.map(p=>`<option value="${esc(p.id)}">${esc(p.id)} ${esc(p.name||'')}</option>`).join('')}</select></div>
            <div class="field" style="margin-bottom:10px;"><label for="qa-resource">Resource</label><select class="input" id="qa-resource"><option value="">Select resource…</option>
              <optgroup label="Doctors">${doctors.map(d=>`<option value="doctor:${esc(d.id)}">${esc(d.id)} ${esc(d.name||'')} (${esc(d.specialty)}) ${d.available?'':'[unavailable]'}</option>`).join('')}</optgroup>
              <optgroup label="Nurses">${nurses.map(n=>`<option value="nurse:${esc(n.id)}">${esc(n.id)} ${esc(n.name||'')} ${n.available?'':'[unavailable]'}</option>`).join('')}</optgroup>
              <optgroup label="Beds">${beds.map(b=>`<option value="bed:${esc(b.id)}">${esc(b.id)} ${esc(b.bed_type)} ${b.available?'':'[unavailable]'}</option>`).join('')}</optgroup>
              <optgroup label="Equipment">${equipment.map(e=>`<option value="equipment:${esc(e.id)}">${esc(e.id)} ${esc(e.equipment_type)} ${e.available?'':'[unavailable]'}</option>`).join('')}</optgroup>
            </select></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn primary" id="qa-assign">Assign</button>
              <button class="btn" id="qa-unassign">Unassign</button>
            </div>
            <p style="margin-top:10px;font-size:0.72rem;color:var(--ink-muted);line-height:1.6;">Conflicts return a real 409 from the backend and are shown as toasts.</p>
          </div>
        </div>
      </div>
    </div>`;

  root.querySelector('#floor-refresh')?.addEventListener('click', async () => { await refreshEnvironment(); await refreshFacts(); renderFloor(root, ctx); });
  root.querySelector('#floor-load-sample')?.addEventListener('click', loadSample);
  root.querySelectorAll('[data-patient]').forEach(el => el.addEventListener('click', () => {
    const id = el.dataset.patient;
    select({ type:'patient', id, label:`Patient ${id}` });
    renderFloor(root, ctx);
    window.dispatchEvent(new CustomEvent('triage:selection'));
  }));

  root.querySelector('#qa-assign')?.addEventListener('click', async () => {
    const pid = root.querySelector('#qa-patient').value;
    const rv = root.querySelector('#qa-resource').value;
    if (!pid || !rv) { toast('Missing selection', 'Choose a patient and a resource.', 'warn'); return; }
    const [resource_type, resource_id] = rv.split(':');
    try {
      await api.createAssignment({ patient_id: pid, resource_type, resource_id, reason: 'manual assignment from dashboard' });
      pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'assignment_created', detail:`${pid} -> ${resource_type}:${resource_id}` });
      toast('Assigned', `${pid} assigned to ${resource_id}.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderFloor(root, ctx); ctx.renderPipeline?.(); ctx.renderDrawer?.();
    } catch(e) { toast('Assignment failed', e.message, 'error', 6000); }
  });
  root.querySelector('#qa-unassign')?.addEventListener('click', async () => {
    const pid = root.querySelector('#qa-patient').value;
    const rv = root.querySelector('#qa-resource').value;
    if (!pid || !rv) { toast('Missing selection', 'Choose a patient and a resource.', 'warn'); return; }
    const [resource_type, resource_id] = rv.split(':');
    try {
      await api.deleteAssignment({ patient_id: pid, resource_type, resource_id });
      pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'assignment_removed', detail:`${pid} -/-> ${resource_type}:${resource_id}` });
      toast('Unassigned', `${pid} unassigned from ${resource_id}.`);
      await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
      renderFloor(root, ctx); ctx.renderPipeline?.(); ctx.renderDrawer?.();
    } catch(e) { toast('Unassign failed', e.message, 'error', 6000); }
  });

  // click handlers for SVG entities
  root.querySelectorAll('[data-sel-type]').forEach(el => {
    el.addEventListener('click', (e) => {
      e.stopPropagation();
      const type = el.dataset.selType;
      const id = el.dataset.selId;
      const label = el.dataset.selLabel || id;
      const kind = el.dataset.selKind;
      select({ type, id, label, kind, resourceType: kind });
      renderFloor(root, ctx);
      window.dispatchEvent(new CustomEvent('triage:selection'));
    });
    el.addEventListener('keydown', (e) => { if (e.key==='Enter' || e.key===' ') { e.preventDefault(); el.click(); } });
  });

  setupDragAssign(root, ctx);
}

function patientRisk(patientId, facts, patient) {
  // prefer derived facts, then ML/DL facts, then patient.severity/predicted_risk
  let best = null;
  for (const f of (facts||[])) {
    const m = String(f).match(/^(CriticalRisk|HighRisk|MediumRisk|LowRisk)\(([^)]+)\)$/);
    if (m && m[2] === patientId) { const r = m[1].replace('Risk','').toLowerCase(); if (rank(r) > rank(best)) best = r; }
    const ml = String(f).match(/^(?:ML_Risk|DL_Risk)\(([^,]+),([^,]+),/);
    if (ml && ml[1] === patientId) { const r = normalizeRisk(ml[2]); if (rank(r) > rank(best)) best = r; }
  }
  if (!best) best = normalizeRisk(patient?.severity) || normalizeRisk(patient?.predicted_risk);
  return best;
}
function rank(r){ return ({low:1,medium:2,high:3,critical:4})[r]||0; }

function renderZones() {
  return `
    <g class="zone">
      <rect class="zone-box" x="30" y="40" width="300" height="260" rx="10"/>
      <text class="zone-label" x="46" y="62">Waiting room</text>
      <rect class="zone-box" x="360" y="40" width="430" height="260" rx="10"/>
      <text class="zone-label" x="376" y="62">ER bays</text>
      <rect class="zone-box icu" x="820" y="40" width="250" height="260" rx="10"/>
      <text class="zone-label" x="836" y="62">ICU wing</text>
      <rect class="zone-box" x="30" y="340" width="500" height="240" rx="10"/>
      <text class="zone-label" x="46" y="362">Staff station</text>
      <rect class="zone-box" x="560" y="340" width="510" height="240" rx="10"/>
      <text class="zone-label" x="576" y="362">Equipment rack</text>
    </g>`;
}

function renderAssignmentLinks(assignments, env) {
  // draw simple curved links using known positions by id; we recompute positions deterministically
  const pos = entityPositions(env);
  return `<g class="links" aria-label="Assignments">${assignments.filter(a=>a.active !== false).map(a => {
    const p1 = pos[`patient:${a.patient_id}`];
    const p2 = pos[`${a.resource_type}:${a.resource_id}`];
    if (!p1 || !p2) return '';
    const mx = (p1.x+p2.x)/2; const my = (p1.y+p2.y)/2 - 30;
    return `<path class="assignment-link active link-flow" d="M ${p1.x} ${p1.y} Q ${mx} ${my} ${p2.x} ${p2.y}" marker-end="url(#arrow)"><title>${esc(a.patient_id)} → ${esc(a.resource_type)} ${esc(a.resource_id)}</title></path>`;
  }).join('')}</g>`;
}

function entityPositions(env) {
  const pos = {};
  const patients = Object.values(env.patients||{}).sort((a,b)=>new Date(a.arrival_time)-new Date(b.arrival_time));
  patients.forEach((p,i) => { const col=i%3; const row=Math.floor(i/3); pos[`patient:${p.id}`] = {x: 90 + col*90, y: 120 + row*90}; });
  const beds = Object.values(env.beds||{});
  const erBeds = beds.filter(b=>b.bed_type==='emergency');
  const icuBeds = beds.filter(b=>b.bed_type==='icu');
  erBeds.forEach((b,i)=>{ pos[`bed:${b.id}`] = {x: 430 + (i%3)*120, y: 120 + Math.floor(i/3)*110}; });
  icuBeds.forEach((b,i)=>{ pos[`bed:${b.id}`] = {x: 890 + (i%2)*110, y: 130 + Math.floor(i/2)*110}; });
  const docs = Object.values(env.doctors||{}); docs.forEach((d,i)=>{ pos[`doctor:${d.id}`]={x:100+i*120,y:430}; });
  const nurses = Object.values(env.nurses||{}); nurses.forEach((n,i)=>{ pos[`nurse:${n.id}`]={x:100+i*120,y:530}; });
  const eq = Object.values(env.equipment||{}); eq.forEach((e,i)=>{ pos[`equipment:${e.id}`]={x:640+(i%4)*110,y:430+Math.floor(i/4)*100}; });
  return pos;
}

function renderPatients(patients, waiting, sel, facts) {
  const pos = {};
  patients.forEach((p,i) => { const col=i%3; const row=Math.floor(i/3); pos[p.id] = {x: 90 + col*90, y: 120 + row*90}; });
  return `<g aria-label="Patients">${patients.map(p => {
    const {x,y} = pos[p.id];
    const risk = patientRisk(p.id, facts, p);
    const color = riskColor(risk);
    const isSel = sel?.type==='patient' && sel.id===p.id;
    const inQueue = waiting.includes(p.id);
    return `<g class="entity patient-node ${isSel?'selected':''}" data-sel-type="patient" data-sel-id="${esc(p.id)}" data-sel-label="Patient ${esc(p.id)}" tabindex="0" role="button" aria-label="Patient ${esc(p.id)} ${esc(riskLabel(risk))}" transform="translate(${x},${y})">
      <circle class="focus-ring" r="34" fill="transparent" stroke="${isSel?'var(--accent)':'transparent'}" stroke-width="2"/>
      ${renderVitalsRing(p.vitals||{}, 28)}
      <circle class="patient-core" r="20" fill="${risk?`color-mix(in srgb, ${color} 22%, var(--surface-1))`:'var(--surface-2)'}" stroke="${color}"/>
      <text text-anchor="middle" y="4" font-size="11" font-family="var(--font-mono)" fill="var(--ink)" font-weight="600">${esc(p.id)}</text>
      <text class="node-sub" y="46">${esc(inQueue ? 'waiting' : (p.status||''))}</text>
      <title>${esc(p.id)} ${esc(p.name||'')} — ${esc(riskLabel(risk))} — HR ${esc(p.vitals?.heart_rate)} SpO2 ${esc(p.vitals?.oxygen_saturation)}</title>
    </g>`;
  }).join('')}</g>`;
}

function renderVitalsRing(vitals, r) {
  const segs = VITAL_SIGNS;
  const gap = 6;
  const total = 360 - gap*segs.length;
  const segAngle = total / segs.length;
  let a = -90;
  return `<g class="vitals-ring" aria-hidden="true">${segs.map((def) => {
    const val = vitals[def.key];
    const status = vitalStatus(def.key, val);
    const color = status==='critical'? 'var(--risk-critical)': status==='high'? 'var(--risk-high)': 'color-mix(in srgb, var(--risk-low) 65%, var(--line))';
    const start = a + gap/2; const end = a + segAngle; a += segAngle + gap;
    const large = segAngle > 180 ? 1 : 0;
    const p1 = polar(0,0,r,start); const p2 = polar(0,0,r,end);
    return `<path class="vital-track" d="M ${p1.x} ${p1.y} A ${r} ${r} 0 ${large} 1 ${p2.x} ${p2.y}" />
      <path class="vital-arc" d="M ${p1.x} ${p1.y} A ${r} ${r} 0 ${large} 1 ${p2.x} ${p2.y}" stroke="${color}"><title>${def.label}: ${val ?? '—'} ${def.unit} (${status})</title></path>`;
  }).join('')}</g>`;
}
function polar(cx,cy,r,deg){ const a=deg*Math.PI/180; return {x:cx+r*Math.cos(a), y:cy+r*Math.sin(a)}; }

function renderBeds(beds, sel) {
  const erBeds = beds.filter(b=>b.bed_type==='emergency');
  const icuBeds = beds.filter(b=>b.bed_type==='icu');
  return `<g aria-label="Beds">
    ${erBeds.map((b,i)=>bedNode(b, 430 + (i%3)*120, 120 + Math.floor(i/3)*110, sel)).join('')}
    ${icuBeds.map((b,i)=>bedNode(b, 890 + (i%2)*110, 130 + Math.floor(i/2)*110, sel)).join('')}
  </g>`;
}
function bedNode(b, x, y, sel) {
  const isSel = sel?.type==='resource' && sel.id===b.id;
  const avail = b.available;
  return `<g class="entity bed-node" data-sel-type="resource" data-sel-id="${esc(b.id)}" data-sel-kind="bed" data-sel-label="Bed ${esc(b.id)}" tabindex="0" role="button" aria-label="Bed ${esc(b.id)} ${avail?'available':'unavailable'}" transform="translate(${x},${y})">
    <rect class="focus-ring" x="-34" y="-24" width="68" height="48" rx="8" fill="transparent" stroke="${isSel?'var(--accent)':'transparent'}"/>
    <rect class="resource-shape ${avail?'':'unavailable'} ${b.bed_type==='icu'?'icu':''}" x="-30" y="-18" width="60" height="36" rx="7"/>
    ${b.bed_type==='icu'?`<rect x="-26" y="-14" width="52" height="28" rx="5" fill="none" stroke="var(--risk-critical)" stroke-opacity=".35"/>`:''}
    <rect x="-22" y="-8" width="18" height="10" rx="2" fill="var(--surface-3)" stroke="var(--line)"/>
    <text class="node-label" y="5">${esc(b.id)}</text>
    <text class="node-sub" y="32">${esc(b.bed_type)}</text>
    <title>${esc(b.id)} (${esc(b.bed_type)}) ${avail?'available':'unavailable'} ${esc(b.location||'')}</title>
  </g>`;
}

function renderEquipment(items, sel) {
  return `<g aria-label="Equipment">${items.map((e,i)=>{
    const x=640+(i%4)*110, y=430+Math.floor(i/4)*100; const isSel=sel?.type==='resource' && sel.id===e.id;
    const pts = hex(0,0,26);
    return `<g class="entity equip-node" data-sel-type="resource" data-sel-id="${esc(e.id)}" data-sel-kind="equipment" data-sel-label="Equipment ${esc(e.id)}" tabindex="0" role="button" aria-label="Equipment ${esc(e.id)}" transform="translate(${x},${y})">
      <circle class="focus-ring" r="32" fill="transparent" stroke="${isSel?'var(--accent)':'transparent'}"/>
      <polygon class="resource-shape ${e.available?'':'unavailable'}" points="${pts}"/>
      <text class="node-label" y="4">${esc(e.id)}</text>
      <text class="node-sub" y="38">${esc(e.equipment_type||'equip')}</text>
      <title>${esc(e.id)} ${esc(e.name||'')} (${esc(e.equipment_type)}) ${e.available?'available':'unavailable'}</title>
    </g>`;
  }).join('')}</g>`;
}
function hex(cx,cy,r){ const pts=[]; for(let i=0;i<6;i++){ const a=Math.PI/180*(60*i-30); pts.push(`${(cx+r*Math.cos(a)).toFixed(1)},${(cy+r*Math.sin(a)).toFixed(1)}`);} return pts.join(' '); }

function renderStaff(doctors, nurses, sel) {
  return `<g aria-label="Staff">
    ${doctors.map((d,i)=>{ const x=100+i*130,y=430; const isSel=sel?.type==='resource'&&sel.id===d.id; return `
      <g class="entity" data-sel-type="resource" data-sel-id="${esc(d.id)}" data-sel-kind="doctor" data-sel-label="Doctor ${esc(d.id)}" tabindex="0" role="button" aria-label="Doctor ${esc(d.id)} ${esc(d.specialty)}" transform="translate(${x},${y})">
        <circle class="focus-ring" r="32" fill="transparent" stroke="${isSel?'var(--accent)':'transparent'}"/>
        <polygon class="resource-shape ${d.available?'':'unavailable'}" points="0,-26 26,0 0,26 -26,0"/>
        <text class="node-label" y="4">${esc(d.id)}</text>
        <text class="node-sub" y="38">${esc(d.specialty||'doctor')}</text>
        <title>${esc(d.id)} ${esc(d.name||'')} (${esc(d.specialty)}) ${d.available?'available':'unavailable'}</title>
      </g>`; }).join('')}
    ${nurses.map((n,i)=>{ const x=100+i*130,y=530; const isSel=sel?.type==='resource'&&sel.id===n.id; return `
      <g class="entity" data-sel-type="resource" data-sel-id="${esc(n.id)}" data-sel-kind="nurse" data-sel-label="Nurse ${esc(n.id)}" tabindex="0" role="button" aria-label="Nurse ${esc(n.id)}" transform="translate(${x},${y})">
        <circle class="focus-ring" r="30" fill="transparent" stroke="${isSel?'var(--accent)':'transparent'}"/>
        <rect class="resource-shape ${n.available?'':'unavailable'}" x="-22" y="-22" width="44" height="44" rx="10"/>
        <text class="node-label" y="4">${esc(n.id)}</text>
        <text class="node-sub" y="38">nurse</text>
        <title>${esc(n.id)} ${esc(n.name||'')} ${n.available?'available':'unavailable'}</title>
      </g>`; }).join('')}
  </g>`;
}

function setupDragAssign(root, ctx) {
  const svg = root.querySelector('#floor-svg');
  if (!svg) return;
  let drag = null;
  const patientNodes = svg.querySelectorAll('.patient-node');
  patientNodes.forEach(node => {
    node.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      const id = node.dataset.selId;
      drag = { id, startX: e.clientX, startY: e.clientY, active:false };
      node.setPointerCapture(e.pointerId);
    });
    node.addEventListener('pointermove', (e) => {
      if (!drag || drag.id !== node.dataset.selId) return;
      if (Math.abs(e.clientX-drag.startX)+Math.abs(e.clientY-drag.startY) > 8) drag.active = true;
    });
    node.addEventListener('pointerup', async (e) => {
      if (!drag || drag.id !== node.dataset.selId) return;
      if (drag.active) {
        // find drop target under pointer
        const el = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('[data-sel-kind]');
        if (el) {
          const resource_type = el.dataset.selKind;
          const resource_id = el.dataset.selId;
          if (resource_type && resource_id) {
            try {
              await api.createAssignment({ patient_id: drag.id, resource_type, resource_id, reason: 'drag assignment from floor map' });
              pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'assignment_created', detail:`${drag.id} -> ${resource_type}:${resource_id} (drag)` });
              toast('Assigned', `${drag.id} -> ${resource_id}`);
              await refreshEnvironment({silent:true}); await refreshFacts({silent:true}); await refreshAdaptationStatus({silent:true});
              renderFloor(root, ctx); ctx.renderPipeline?.(); ctx.renderDrawer?.();
            } catch(err) { toast('Assignment failed', err.message, 'error', 6000); }
          }
        }
      }
      drag = null;
    });
  });
}

async function loadSample() {
  try {
    const res = await fetch('./sample-scenario.json');
    const data = await res.json();
    await api.loadEnvironment(data);
    pushEventLog({ time:new Date().toISOString(), kind:'manual', event:'environment_loaded', detail:'Loaded sample scenario' });
    toast('Scenario loaded', 'Sample emergency environment loaded.');
    await refreshEnvironment(); await refreshFacts(); await refreshAdaptationStatus({silent:true});
    window.dispatchEvent(new CustomEvent('triage:render'));
  } catch (e) { toast('Load failed', e.message, 'error', 7000); }
}

// expose for palette
window.loadSampleScenario = loadSample;
