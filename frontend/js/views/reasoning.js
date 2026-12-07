import { api } from '../api.js';
import { getState, setState, select } from '../store.js';
import { toast } from '../ui/toast.js';
import { esc } from '../core/dom.js';
import { refreshFacts } from '../poller.js';

export function renderReasoning(root) {
  const s = getState();
  const rules = s.rules || [];
  const derivation = s.lastDerivation;
  const query = s.lastQuery;
  const threshold = root.__threshold ?? 0.5;
  root.__threshold = threshold;
  const step = Math.min(root.__step ?? 0, Math.max(0, (derivation?.trace?.length || 1) - 1));
  root.__step = step;

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Reasoning Lab</h2>
        <p class="view-lead">Rules from <span class="mono">/reasoning/rules</span>, forward chaining via <span class="mono">/reasoning/derive</span>, proof by resolution via <span class="mono">/reasoning/query</span>, and unification via <span class="mono">/reasoning/unify</span>. The player steps through the real trace.</p>
      </div>
      <div class="toolbar">
        <label style="font-size:0.74rem;color:var(--ink-dim);display:flex;align-items:center;gap:8px;">Confidence
          <input id="reason-threshold" type="range" min="0" max="1" step="0.05" value="${threshold}" style="width:140px;accent-color:var(--accent);">
          <span class="mono" id="reason-threshold-val" style="min-width:34px;">${Number(threshold).toFixed(2)}</span>
        </label>
        <button class="btn primary" id="reason-derive">Run derivation</button>
      </div>
    </div>

    <div class="reason-layout">
      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Rule network</div><div class="panel-sub">${rules.length} rules. Click a rule to inspect it; hover mental model: premises feed conclusion.</div></div></div>
        <div class="panel-body"><div class="rule-list" id="rule-list">
          ${rules.map(r => {
            const isSel = s.selection?.type==='rule' && s.selection.id===r.name;
            return `<button class="rule-card ${isSel?'selected':''}" data-rule="${esc(r.name)}" style="text-align:left;width:100%;">
              <div class="rule-name">${esc(r.name)}</div>
              <div class="rule-desc">${esc(r.description||'')}</div>
              <div class="rule-flow">
                ${(r.premises||[]).map(p=>`<span class="fact-pill env">${esc(p)}</span>`).join('<span class="arrow">+</span>')}
                <span class="arrow">→</span>
                <span class="fact-pill reasoning">${esc(r.conclusion)}</span>
                ${(r.guards||[]).length?`<span class="chip">${esc(r.guards.join(', '))}</span>`:''}
              </div>
            </button>`;
          }).join('') || '<div class="empty-hint">No rules loaded. The backend should provide them at /reasoning/rules.</div>'}
        </div></div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <div><div class="panel-title">Forward-chaining player</div><div class="panel-sub">Real trace from the last derivation. Step through premise matches to conclusions.</div></div>
          <div class="toolbar">
            <button class="btn btn-sm" id="trace-prev">Prev</button>
            <button class="btn btn-sm" id="trace-play">Play</button>
            <button class="btn btn-sm" id="trace-next">Next</button>
          </div>
        </div>
        <div class="panel-body">
          ${derivation ? `
            <div style="display:flex;gap:10px;align-items:center;margin-bottom:12px;flex-wrap:wrap;">
              <span class="chip">iterations: <span class="mono">${derivation.iterations}</span></span>
              <span class="chip">trace steps: <span class="mono">${(derivation.trace||[]).length}</span></span>
              <span class="chip">new facts: <span class="mono">${(derivation.new_facts||[]).length}</span></span>
              <input id="trace-scrub" type="range" min="0" max="${Math.max(0,(derivation.trace||[]).length-1)}" value="${step}" style="flex:1;min-width:120px;accent-color:var(--block-reason);">
              <span class="mono" style="font-size:0.74rem;color:var(--ink-dim);">step ${Math.min(step+1,(derivation.trace||[]).length)}/${(derivation.trace||[]).length || 0}</span>
            </div>
            <div id="trace-view">
              ${renderTraceStep(derivation.trace||[], step)}
            </div>
            <div class="drawer-section" style="margin-top:14px;"><h3>New facts</h3>
              ${(derivation.new_facts||[]).length ? derivation.new_facts.map(f=>`<span class="fact-pill reasoning">${esc(f)}</span>`).join(' ') : '<div class="empty-hint">No new facts derived.</div>'}
            </div>
          ` : `<div class="empty-hint">No derivation yet. Click <strong>Run derivation</strong> to execute forward chaining on the current knowledge base.</div>`}
        </div>
      </div>
    </div>

    <div class="section-gap compare-grid">
      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Resolution proof</div><div class="panel-sub">Query the knowledge base. Shows entailment, substitutions, and resolution trace.</div></div></div>
        <div class="panel-body">
          <div class="field-row" style="margin-bottom:10px;">
            <div class="field" style="flex:1;"><label>Predicate</label><input class="input" id="q-pred" value="${esc(root.__qPred || 'RequiresUrgentEvaluation')}" placeholder="RequiresUrgentEvaluation"></div>
            <div class="field" style="flex:1;"><label>Args (comma-separated, use ?x for variables)</label><input class="input" id="q-args" value="${esc(root.__qArgs || '?x')}" placeholder="?x"></div>
            <button class="btn primary" id="q-run" style="align-self:end;">Query</button>
          </div>
          <div id="query-result">
            ${query ? renderQueryResult(query) : '<div class="empty-hint">Run a query to see proof steps.</div>'}
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Unification playground</div><div class="panel-sub">Test first-order unification. Variables start with <span class="mono">?</span>.</div></div></div>
        <div class="panel-body">
          <div class="field-row" style="margin-bottom:10px;">
            <div class="field" style="flex:1;"><label>Left predicate</label><input class="input" id="u-lp" value="${esc(root.__uLp || 'RequiresSpecialist')}" /></div>
            <div class="field" style="flex:1;"><label>Left args</label><input class="input" id="u-la" value="${esc(root.__uLa || '?x,Cardiology')}" /></div>
          </div>
          <div class="field-row" style="margin-bottom:10px;">
            <div class="field" style="flex:1;"><label>Right predicate</label><input class="input" id="u-rp" value="${esc(root.__uRp || 'RequiresSpecialist')}" /></div>
            <div class="field" style="flex:1;"><label>Right args</label><input class="input" id="u-ra" value="${esc(root.__uRa || 'P1,Cardiology')}" /></div>
          </div>
          <button class="btn" id="u-run">Unify</button>
          <div id="unify-result" style="margin-top:12px;">${root.__unifyResult ? renderUnifyResult(root.__unifyResult) : '<div class="empty-hint">Try unifying two atoms.</div>'}</div>
        </div>
      </div>
    </div>`;

  // handlers
  root.querySelectorAll('[data-rule]').forEach(btn => btn.addEventListener('click', () => {
    const name = btn.dataset.rule;
    const rule = rules.find(r=>r.name===name);
    select({ type:'rule', id:name, label:name, rule });
    window.dispatchEvent(new CustomEvent('triage:selection'));
    renderReasoning(root);
  }));

  const thresholdInput = root.querySelector('#reason-threshold');
  thresholdInput?.addEventListener('input', (e) => {
    root.__threshold = Number(e.target.value);
    root.querySelector('#reason-threshold-val').textContent = Number(e.target.value).toFixed(2);
  });
  thresholdInput?.addEventListener('change', async (e) => {
    root.__threshold = Number(e.target.value);
    await runDerive(root);
  });

  root.querySelector('#reason-derive')?.addEventListener('click', () => runDerive(root));

  root.querySelector('#trace-prev')?.addEventListener('click', () => { root.__step = Math.max(0, (root.__step||0)-1); renderReasoning(root); });
  root.querySelector('#trace-next')?.addEventListener('click', () => { const max = Math.max(0,(getState().lastDerivation?.trace?.length||1)-1); root.__step = Math.min(max,(root.__step||0)+1); renderReasoning(root); });
  root.querySelector('#trace-scrub')?.addEventListener('input', (e)=>{ root.__step = Number(e.target.value); renderReasoning(root); });
  root.querySelector('#trace-play')?.addEventListener('click', () => playTrace(root));

  root.querySelector('#q-run')?.addEventListener('click', async () => {
    const predicate = root.querySelector('#q-pred').value.trim();
    const args = root.querySelector('#q-args').value.split(',').map(s=>s.trim()).filter(Boolean).map(coerceArg);
    root.__qPred = predicate; root.__qArgs = root.querySelector('#q-args').value;
    try {
      const result = await api.query({ predicate, args, confidence_threshold: root.__threshold ?? 0.5 });
      setState({ lastQuery: result });
      renderReasoning(root);
    } catch(e) { toast('Query failed', e.message, 'error', 6000); }
  });

  root.querySelector('#u-run')?.addEventListener('click', async () => {
    root.__uLp = root.querySelector('#u-lp').value.trim();
    root.__uLa = root.querySelector('#u-la').value;
    root.__uRp = root.querySelector('#u-rp').value.trim();
    root.__uRa = root.querySelector('#u-ra').value;
    try {
      const payload = {
        left: { predicate: root.__uLp, args: root.__uLa.split(',').map(s=>s.trim()).filter(Boolean).map(coerceArg) },
        right:{ predicate: root.__uRp, args: root.__uRa.split(',').map(s=>s.trim()).filter(Boolean).map(coerceArg) },
      };
      root.__unifyResult = await api.unify(payload);
      renderReasoning(root);
    } catch(e) { toast('Unify failed', e.message, 'error', 6000); }
  });
}

async function runDerive(root) {
  try {
    const t = root.__threshold ?? 0.5;
    const result = await api.derive(t);
    setState({ lastDerivation: result });
    root.__step = 0;
    await refreshFacts({ silent: true });
    toast('Derivation complete', `${(result.new_facts||[]).length} new facts, ${(result.trace||[]).length} trace steps.`);
    renderReasoning(root);
    window.dispatchEvent(new CustomEvent('triage:render'));
  } catch(e) { toast('Derivation failed', e.message, 'error', 6000); }
}

function renderTraceStep(trace, step) {
  if (!trace.length) return '<div class="empty-hint">Trace is empty.</div>';
  const t = trace[Math.max(0, Math.min(step, trace.length-1))];
  return `
    <div class="trace-step" style="border-left-color:var(--block-reason);">
      <div class="meta">iteration ${esc(t.iteration)} · rule <span style="color:var(--block-reason)">${esc(t.rule)}</span> · confidence ${esc(t.confidence)}</div>
      <div style="margin-bottom:8px;">
        ${(t.premises||[]).map(p=>`<span class="fact-pill env">${esc(p)}</span>`).join(' <span class="arrow">+</span> ')}
      </div>
      <div style="margin-bottom:8px;"><span class="arrow">↓ substitution</span> ${renderSubstitution(t.substitution)}</div>
      <div><span class="arrow">⇒</span> <span class="fact-pill reasoning" style="font-size:0.76rem;">${esc(t.conclusion)}</span></div>
    </div>
    <div style="display:flex;flex-direction:column;gap:6px;max-height:260px;overflow:auto;">
      ${trace.map((x,i)=>`
        <button data-jump="${i}" style="text-align:left;padding:8px 10px;border-radius:6px;border:1px solid ${i===step?'color-mix(in srgb,var(--block-reason) 40%, var(--line))':'var(--line)'};background:${i===step?'color-mix(in srgb,var(--block-reason) 8%, var(--surface-2))':'transparent'};color:var(--ink);cursor:pointer;font-size:0.72rem;">
          <span class="mono" style="color:var(--ink-muted)">${i+1}.</span> <span class="mono" style="color:var(--block-reason)">${esc(x.rule)}</span> <span style="color:var(--ink-muted)">→</span> <span class="mono">${esc(x.conclusion)}</span>
        </button>`).join('')}
    </div>`;
}

function renderSubstitution(sub) {
  const entries = Object.entries(sub || {});
  if (!entries.length) return '<span class="chip">empty</span>';
  return entries.map(([k,v]) => `<span class="chip"><span class="mono">${esc(k)}</span> → <span class="mono">${esc(v)}</span></span>`).join(' ');
}

function renderQueryResult(q) {
  return `
    <div style="margin-bottom:10px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
      <span class="chip ${q.entailed ? 'risk-low' : 'risk-high'}">${q.entailed ? 'ENTAILED' : 'NOT ENTAILED'}</span>
      <span class="chip mono">${esc(q.query || '')}</span>
    </div>
    <div style="font-size:0.8rem;color:var(--ink-dim);margin-bottom:10px;line-height:1.6;">${esc(q.message || '')}</div>
    ${q.answers?.length ? `<div class="drawer-section"><h3>Answers</h3>${q.answers.map(a=>`<div style="margin-bottom:4px;">${renderSubstitution(a)}</div>`).join('')}</div>`:''}
    <div class="drawer-section"><h3>Resolution trace</h3>
      ${(q.resolution_trace||[]).length ? q.resolution_trace.map((step,i)=>`
        <div class="trace-step" style="border-left-color:var(--block-plan);">
          <div class="meta">step ${i+1} · parents ${esc((step.parents||[]).join(', '))}</div>
          <div><span class="fact-pill env">${esc(step.left_clause)}</span> <span class="arrow">×</span> <span class="fact-pill env">${esc(step.right_clause)}</span></div>
          <div style="margin-top:6px;"><span class="arrow">subst</span> ${renderSubstitution(step.substitution)}</div>
          <div style="margin-top:6px;"><span class="arrow">resolvent</span> <span class="fact-pill reasoning">${esc(step.resolvent)}</span></div>
        </div>`).join('') : '<div class="empty-hint">No resolution steps (direct fact match or no proof).</div>'}
    </div>
    <div class="drawer-section"><h3>Supporting derivations</h3>
      ${(q.supporting_derivations||[]).length ? q.supporting_derivations.map(d=>`<div class="event-item"><div class="e mono" style="font-size:0.72rem;">${esc(d.rule)}</div><div class="d mono">${esc(d.conclusion)}</div></div>`).join('') : '<div class="empty-hint">None.</div>'}
    </div>`;
}

function renderUnifyResult(r) {
  return `
    <div style="display:flex;gap:8px;align-items:center;margin-bottom:10px;">
      <span class="chip ${r.unified ? 'risk-low':'risk-high'}">${r.unified ? 'UNIFIED' : 'FAILED'}</span>
    </div>
    <div class="kv">
      <div class="k">Left</div><div class="v mono">${esc(r.left || '')}</div>
      <div class="k">Right</div><div class="v mono">${esc(r.right || '')}</div>
    </div>
    <div style="margin-top:10px;"><div style="font-size:0.7rem;color:var(--ink-muted);text-transform:uppercase;letter-spacing:.05em;font-weight:700;margin-bottom:6px;">Substitution</div>${renderSubstitution(r.substitution)}</div>`;
}

function playTrace(root) {
  const trace = getState().lastDerivation?.trace || [];
  if (!trace.length) return;
  let i = root.__step || 0;
  const btn = root.querySelector('#trace-play');
  if (root.__playing) { clearInterval(root.__playing); root.__playing = null; if(btn) btn.textContent='Play'; return; }
  if (btn) btn.textContent = 'Pause';
  root.__playing = setInterval(() => {
    i++;
    if (i >= trace.length) { clearInterval(root.__playing); root.__playing = null; const b=root.querySelector('#trace-play'); if(b) b.textContent='Play'; return; }
    root.__step = i;
    renderReasoning(root);
  }, 900);
}

function coerceArg(s) {
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  if (s === 'true') return true;
  if (s === 'false') return false;
  return s;
}
