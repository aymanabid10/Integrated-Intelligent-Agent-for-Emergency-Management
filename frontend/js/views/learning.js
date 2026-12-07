import { api } from '../api.js';
import { getState, setState } from '../store.js';
import { toast } from '../ui/toast.js';
import { esc } from '../core/dom.js';
import { fmtPct, fmtNum } from '../core/format.js';
import { riskColor, riskLabel, normalizeRisk, VITAL_SIGNS } from '../core/risk.js';
import { refreshFacts, refreshEnvironment } from '../poller.js';

export function renderLearning(root) {
  const s = getState();
  const models = s.learningModels;
  const report = s.learningEvaluation;
  const sel = s.selection?.type === 'patient' ? s.selection.id : (Object.keys(s.environment?.patients||{})[0] || 'P1');
  const assess = root.__assessment || s.lastAssessment || null;

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Learning Lab</h2>
        <p class="view-lead">Classical ML and sequence DL risk prediction. First load may train models on demand (slow). Predictions are <strong>simulated-data prototypes</strong>, not clinical advice.</p>
      </div>
      <div class="toolbar">
        <button class="btn" id="learn-load-models">Load models</button>
        <button class="btn" id="learn-load-report">Load evaluation</button>
        <button class="btn primary" id="learn-assess-all">Assess all patients</button>
      </div>
    </div>

    <div class="callout warn" style="margin-bottom:16px;">
      <strong>Prototype disclaimer:</strong> ${esc(models?.disclaimer || report?.disclaimer || 'Models are trained on simulated emergency-department data for educational prototyping. Not for clinical use.')}
    </div>

    <div class="learning-grid">
      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Model summary</div><div class="panel-sub">From <span class="mono">/learning/models</span> and evaluation report.</div></div></div>
        <div class="panel-body" id="learn-models-area">
          ${models ? renderModelsSummary(models) : '<div class="empty-hint">Model summary not loaded yet. Click <strong>Load models</strong>. This may take time on a cold backend.</div>'}
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Patient risk duel (ML vs DL)</div><div class="panel-sub">Runs <span class="mono">POST /learning/patients/{id}/predict</span> and writes facts to KB.</div></div></div>
        <div class="panel-body">
          <div class="field-row" style="margin-bottom:12px;">
            <div class="field" style="flex:1;"><label>Patient</label>
              <select class="input" id="learn-patient">${Object.keys(s.environment?.patients||{}).map(id=>`<option value="${esc(id)}" ${id===sel?'selected':''}>${esc(id)}</option>`).join('') || '<option value="P1">P1</option>'}</select>
            </div>
            <button class="btn primary" id="learn-predict-one" style="align-self:end;">Predict patient</button>
          </div>
          <div id="learn-assess-result">${assess ? renderAssessment(assess) : '<div class="empty-hint">No prediction yet. Select a patient and run prediction.</div>'}</div>
        </div>
      </div>
    </div>

    <div class="section-gap learning-grid">
      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">Evaluation leaderboard</div><div class="panel-sub">ML and DL metrics from the evaluation report. Bars show macro F1.</div></div></div>
        <div class="panel-body">
          ${report ? renderLeaderboard(report) : '<div class="empty-hint">Load evaluation to see model comparison, confusion matrices, and feature scores.</div>'}
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><div><div class="panel-title">What-if prediction</div><div class="panel-sub">Adjust vitals and call <span class="mono">POST /learning/predict</span> (debounced).</div></div></div>
        <div class="panel-body">
          ${renderWhatIf(root)}
          <div id="whatif-result" style="margin-top:14px;">${root.__whatifResult ? renderStandalone(root.__whatifResult) : '<div class="empty-hint">Move a slider to predict.</div>'}</div>
        </div>
      </div>
    </div>

    <div class="section-gap panel">
      <div class="panel-head"><div><div class="panel-title">Confusion matrices / details</div><div class="panel-sub">Selected model details from report (when available).</div></div></div>
      <div class="panel-body" id="learn-details">
        ${report ? renderDetails(report) : '<div class="empty-hint">No evaluation report loaded.</div>'}
      </div>
    </div>
  `;

  wireLearning(root);
}

function renderModelsSummary(m) {
  return `
    <div class="stat-grid" style="margin-bottom:14px;">
      <div class="stat"><div class="stat-label">Selected ML</div><div class="stat-value sm mono">${esc(m.selected_ml_model)}</div></div>
      <div class="stat"><div class="stat-label">Selected DL</div><div class="stat-value sm mono">${esc(m.selected_dl_model)}</div></div>
      <div class="stat"><div class="stat-label">Auto predict</div><div class="stat-value sm">${m.auto_predict ? 'on' : 'off'}</div></div>
    </div>
    <div class="drawer-section"><h3>Available ML models</h3><div style="display:flex;flex-wrap:wrap;gap:6px;">${(m.available_ml_models||[]).map(x=>`<span class="chip ${x===m.selected_ml_model?'risk-low':''}">${esc(x)}</span>`).join('')}</div></div>
    <div class="drawer-section"><h3>Available DL models</h3><div style="display:flex;flex-wrap:wrap;gap:6px;">${(m.available_dl_models||[]).map(x=>`<span class="chip ${x===m.selected_dl_model?'risk-low':''}">${esc(x)}</span>`).join('')}</div></div>
    <div class="drawer-section"><h3>Selected features (${(m.selected_features||[]).length})</h3><div style="display:flex;flex-wrap:wrap;gap:6px;">${(m.selected_features||[]).map(x=>`<span class="fact-pill env">${esc(x)}</span>`).join('')}</div></div>`;
}

function renderAssessment(a) {
  const ml = a.ml_prediction; const dl = a.dl_prediction;
  return `
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px;">
      <span class="chip">patient <span class="mono">${esc(a.patient_id)}</span></span>
      ${a.requires_urgent_evaluation ? '<span class="chip risk-high">RequiresUrgentEvaluation</span>' : ''}
      ${a.requires_icu ? '<span class="chip risk-critical">RequiresICU</span>' : ''}
    </div>
    <div class="compare-grid" style="gap:12px;">
      ${renderPredCard('ML prediction', ml, 'var(--block-ml)')}
      ${renderPredCard('DL prediction', dl, 'var(--block-dl)')}
    </div>
    <div class="drawer-section" style="margin-top:12px;"><h3>Inserted facts</h3>${(a.inserted_facts||[]).map(f=>`<span class="fact-pill ${f.startsWith('ML_')?'ml':'dl'}">${esc(f)}</span>`).join(' ') || '<div class="empty-hint">None</div>'}</div>
    <div class="drawer-section"><h3>Derived conclusions</h3>${(a.derived_conclusions||[]).map(f=>`<span class="fact-pill reasoning">${esc(f)}</span>`).join(' ') || '<div class="empty-hint">None</div>'}</div>`;
}

function renderPredCard(title, pred, color) {
  if (!pred) return `<div class="alloc-card"><div class="alloc-title">${esc(title)}</div><div class="empty-hint">No prediction.</div></div>`;
  const probs = pred.probabilities || {};
  const order = ['Low','Medium','High','Critical'];
  return `
    <div class="alloc-card">
      <div class="alloc-head">
        <div class="alloc-title">${esc(title)}</div>
        <span class="chip risk-chip risk-${normalizeRisk(pred.risk_level)||'low'}">${esc(pred.risk_level)}</span>
      </div>
      <div class="alloc-meta" style="margin-bottom:10px;">
        model: <span class="mono">${esc(pred.model_name)}</span> · confidence <span class="mono">${fmtPct(pred.confidence,0)}</span>
        ${pred.sequence_length ? ` · seq ${esc(pred.sequence_length)}` : ''}
      </div>
      <div class="prob-bars">
        ${order.map(k => {
          const v = Number(probs[k] ?? probs[k.toLowerCase()] ?? 0);
          return `<div class="prob-row">
            <span style="color:${riskColor(k)}">${esc(k)}</span>
            <div class="prob-track"><div class="prob-fill" style="width:${Math.max(0,Math.min(100,v*100))}%;background:${riskColor(k)};"></div></div>
            <span class="mono" style="text-align:right;color:var(--ink-dim);">${fmtPct(v,0)}</span>
          </div>`;
        }).join('')}
      </div>
    </div>`;
}

function renderLeaderboard(report) {
  const rows = [
    ...(report.ml_models||[]).map(m => ({...m, kind:'ML'})),
    ...(report.dl_models||[]).map(m => ({...m, kind:'DL'})),
  ];
  if (!rows.length) return '<div class="empty-hint">No models in report.</div>';
  return `<div class="table-wrap"><table>
    <thead><tr><th>Model</th><th>Kind</th><th>Accuracy</th><th>Macro F1</th><th>Precision</th><th>Recall</th><th>F1 bar</th></tr></thead>
    <tbody>${rows.map(m => `
      <tr>
        <td class="mono">${esc(m.model_name)} ${m.selected?'<span class="chip risk-low" style="margin-left:6px;">selected</span>':''}</td>
        <td>${esc(m.kind)}</td>
        <td class="num">${fmtPct(m.accuracy,1)}</td>
        <td class="num">${fmtPct(m.macro_f1 ?? m.f1_macro ?? m.f1_score,1)}</td>
        <td class="num">${fmtPct(m.precision_macro ?? m.precision,1)}</td>
        <td class="num">${fmtPct(m.recall_macro ?? m.recall,1)}</td>
        <td style="min-width:120px;"><div class="metric-bar ${m.kind==='DL'?'dl':''}"><span style="width:${Math.max(0,Math.min(100,(m.macro_f1 ?? m.f1_macro ?? m.f1_score ?? 0)*100))}%"></span></div></td>
      </tr>`).join('')}</tbody>
  </table></div>`;
}

function renderDetails(report) {
  const ml = (report.ml_models||[]).find(m=>m.selected) || (report.ml_models||[])[0];
  const dl = (report.dl_models||[]).find(m=>m.selected) || (report.dl_models||[])[0];
  return `
    <div class="compare-grid">
      <div>${renderConfusion('ML confusion matrix', ml)}</div>
      <div>${renderConfusion('DL confusion matrix', dl)}</div>
    </div>
    ${report.explanation ? `<div class="callout" style="margin-top:14px;"><strong>Why this model:</strong> ${esc(typeof report.explanation === 'string' ? report.explanation : JSON.stringify(report.explanation))}</div>`:''}
  `;
}

function renderConfusion(title, model) {
  if (!model) return `<div class="alloc-card"><div class="alloc-title">${esc(title)}</div><div class="empty-hint">No model.</div></div>`;
  const labels = model.labels || ['Low','Medium','High','Critical'];
  const matrix = model.confusion_matrix || [];
  const flat = matrix.flat().map(Number).filter(Number.isFinite);
  const max = Math.max(1, ...flat);
  return `
    <div class="alloc-card">
      <div class="alloc-title" style="margin-bottom:10px;">${esc(title)} <span style="color:var(--ink-muted);font-weight:500">(${esc(model.model_name)})</span></div>
      ${matrix.length ? `
        <div class="cm-grid" style="grid-template-columns: 70px repeat(${labels.length}, 1fr);">
          <div class="cm-cell cm-head"></div>
          ${labels.map(l=>`<div class="cm-cell cm-head">Pred<br>${esc(l)}</div>`).join('')}
          ${matrix.map((row,i)=>`
            <div class="cm-cell cm-head" style="display:flex;align-items:center;justify-content:center;">True ${esc(labels[i]||i)}</div>
            ${row.map((v,j)=>{
              const n=Number(v)||0; const intensity=n/max; const isDiag=i===j;
              const bg = isDiag ? `rgba(61,184,139,${0.12 + intensity*0.55})` : `rgba(127,163,191,${0.06 + intensity*0.45})`;
              return `<div class="cm-cell" title="True ${esc(labels[i])} / Pred ${esc(labels[j])}: ${n}" style="background:${bg};${isDiag?'outline:1px solid rgba(61,184,139,.45);':''}">${n}</div>`;
            }).join('')}
          `).join('')}
        </div>` : '<div class="empty-hint">Confusion matrix not available.</div>'}
    </div>`;
}

function renderWhatIf(root) {
  const v = root.__whatif || { age:72, heart_rate:125, systolic_bp:88, diastolic_bp:55, oxygen_saturation:88, temperature_c:39, respiratory_rate:28, sex:'M', symptoms:['ChestPain'] };
  root.__whatif = v;
  const row = (key,label,min,max,step) => `
    <div class="slider-row">
      <label for="wi-${key}">${label}</label>
      <input id="wi-${key}" data-wi="${key}" type="range" min="${min}" max="${max}" step="${step}" value="${v[key]}">
      <span class="slider-val" id="wi-val-${key}">${v[key]}</span>
    </div>`;
  return `
    ${row('age','Age',18,100,1)}
    ${row('heart_rate','Heart rate',35,190,1)}
    ${row('systolic_bp','Systolic BP',70,200,1)}
    ${row('diastolic_bp','Diastolic BP',40,130,1)}
    ${row('oxygen_saturation','SpO₂',70,100,1)}
    ${row('temperature_c','Temperature',35,41,0.1)}
    ${row('respiratory_rate','Resp. rate',8,45,1)}
    <div class="field" style="margin-top:10px;"><label>Symptoms (comma-separated)</label><input class="input" id="wi-symptoms" value="${esc((v.symptoms||[]).join(','))}" placeholder="ChestPain,ShortnessOfBreath"></div>
  `;
}

function renderStandalone(r) {
  return `<div class="compare-grid" style="gap:12px;">${renderPredCard('ML prediction', r.ml_prediction, 'var(--block-ml)')}${renderPredCard('DL prediction', r.dl_prediction, 'var(--block-dl)')}</div>`;
}

function wireLearning(root) {
  const setBusy = (btn, busy, label) => { if (!btn) return; btn.disabled = busy; btn.textContent = busy ? 'Working…' : label; };

  root.querySelector('#learn-load-models')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget; setBusy(btn, true, 'Load models');
    try { const m = await api.getLearningModels(); setState({ learningModels: m }); toast('Models loaded', `ML=${m.selected_ml_model}, DL=${m.selected_dl_model}`); renderLearning(root); window.dispatchEvent(new CustomEvent('triage:render')); }
    catch(err){ toast('Failed to load models', err.message, 'error', 7000); }
    finally { setBusy(btn, false, 'Load models'); }
  });

  root.querySelector('#learn-load-report')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget; setBusy(btn, true, 'Load evaluation');
    try { const r = await api.getLearningEvaluation(); setState({ learningEvaluation: r, learningModels: { selected_ml_model:r.selected_ml_model, selected_dl_model:r.selected_dl_model, available_ml_models:(r.ml_models||[]).map(x=>x.model_name), available_dl_models:(r.dl_models||[]).map(x=>x.model_name), selected_features:r.tabular_dataset?.selected_features||[], auto_predict:false, disclaimer:r.disclaimer } }); toast('Evaluation loaded', 'Model report ready.'); renderLearning(root); window.dispatchEvent(new CustomEvent('triage:render')); }
    catch(err){ toast('Failed to load evaluation', err.message, 'error', 7000); }
    finally { setBusy(btn, false, 'Load evaluation'); }
  });

  root.querySelector('#learn-predict-one')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget; const pid = root.querySelector('#learn-patient').value;
    setBusy(btn, true, 'Predict patient');
    try {
      const r = await api.predictPatient(pid, { apply_to_kb:true, confidence_threshold:0.5 });
      root.__assessment = r; setState({ lastAssessment: r });
      toast('Prediction complete', `${pid}: ML ${r.ml_prediction?.risk_level || '—'} / DL ${r.dl_prediction?.risk_level || '—'}`);
      await refreshFacts({silent:true}); await refreshEnvironment({silent:true});
      renderLearning(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(err){ toast('Prediction failed', err.message, 'error', 7000); }
    finally { setBusy(btn, false, 'Predict patient'); }
  });

  root.querySelector('#learn-assess-all')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget; setBusy(btn, true, 'Assess all patients');
    try {
      const r = await api.assessAll({ apply_to_kb:true, confidence_threshold:0.5 });
      toast('All patients assessed', `${r.length} patient(s) scored.`);
      if (r.length) { root.__assessment = r[0]; setState({ lastAssessment: r[0] }); }
      await refreshFacts({silent:true}); await refreshEnvironment({silent:true});
      renderLearning(root); window.dispatchEvent(new CustomEvent('triage:render'));
    } catch(err){ toast('Assessment failed', err.message, 'error', 7000); }
    finally { setBusy(btn, false, 'Assess all patients'); }
  });

  // what-if
  let t = null;
  const schedule = () => { clearTimeout(t); t = setTimeout(runWhatIf, 450); };
  async function runWhatIf() {
    const v = root.__whatif;
    const symptoms = root.querySelector('#wi-symptoms')?.value.split(',').map(s=>s.trim()).filter(Boolean) || [];
    v.symptoms = symptoms;
    const payload = {
      structured: { age:Number(v.age), heart_rate:Number(v.heart_rate), systolic_bp:Number(v.systolic_bp), diastolic_bp:Number(v.diastolic_bp), oxygen_saturation:Number(v.oxygen_saturation), temperature_c:Number(v.temperature_c), respiratory_rate:Number(v.respiratory_rate), sex:v.sex||'M', symptoms },
      sequence: buildSequence(v)
    };
    try {
      const r = await api.predictStandalone(payload);
      root.__whatifResult = r;
      const target = root.querySelector('#whatif-result');
      if (target) target.innerHTML = renderStandalone(r);
    } catch(err) {
      const target = root.querySelector('#whatif-result');
      if (target) target.innerHTML = `<div class="callout error"><strong>Prediction failed:</strong> ${esc(err.message)}</div>`;
    }
  }
  root.querySelectorAll('[data-wi]').forEach(inp => inp.addEventListener('input', (e) => {
    const k = e.target.dataset.wi; root.__whatif[k] = Number(e.target.value);
    const val = root.querySelector(`#wi-val-${k}`); if (val) val.textContent = e.target.value;
    schedule();
  }));
  root.querySelector('#wi-symptoms')?.addEventListener('input', schedule);
}

function buildSequence(v) {
  // simple 3-point trajectory ending at current values (derived in browser for demo)
  const base = { ...v };
  return [0,1,2].map(i => {
    const f = 0.9 + i*0.05;
    return {
      timestamp: new Date(Date.now() - (2-i)*5*60000).toISOString(),
      vitals: {
        heart_rate: Math.round(base.heart_rate * (1.08 - i*0.04)),
        systolic_bp: Math.round(base.systolic_bp * (1.08 - i*0.04)),
        diastolic_bp: Math.round(base.diastolic_bp * (1.05 - i*0.025)),
        oxygen_saturation: Math.max(70, Math.min(100, base.oxygen_saturation + (2-i)*2)),
        temperature_c: Number((base.temperature_c - (2-i)*0.2).toFixed(1)),
        respiratory_rate: Math.round(base.respiratory_rate * (1.08 - i*0.04)),
      }
    };
  });
}
