import { getState, select } from '../store.js';
import { parseFact, factFamily } from '../core/fact-parser.js';
import { esc } from '../core/dom.js';
import { api } from '../api.js';
import { toast } from '../ui/toast.js';
import { refreshFacts } from '../poller.js';

export function renderGraph(root) {
  const s = getState();
  const rawFacts = s.facts || [];
  const parsed = rawFacts.map(parseFact);
  const predicates = [...new Set(parsed.map(f=>f.predicate))].sort();
  const selectedPreds = root.__predFilter || new Set(predicates);
  // keep filter in sync when new predicates appear
  for (const p of predicates) if (!root.__predFilterInit) selectedPreds.add(p);
  root.__predFilterInit = true;
  root.__predFilter = selectedPreds;
  const q = (root.__q || '').toLowerCase();
  const filtered = parsed.filter(f => selectedPreds.has(f.predicate) && (!q || f.raw.toLowerCase().includes(q)));

  const { nodes, links } = buildGraph(filtered);
  const sel = s.selection;

  root.innerHTML = `
    <div class="view-header">
      <div>
        <h2 class="view-title">Knowledge Graph</h2>
        <p class="view-lead">Facts from <span class="mono">/knowledge/facts</span> parsed into an explorable graph. Unary facts become badges, binary facts become edges, n-ary facts attach as pills. Derived-vs-asserted provenance is not exposed by the API, so nodes are colored by predicate family (environment / reasoning / ML / DL).</p>
      </div>
      <div class="toolbar">
        <input class="input" id="graph-q" placeholder="Filter facts..." value="${esc(root.__q||'')}" style="width:220px;">
        <button class="btn" id="graph-refresh">Refresh</button>
      </div>
    </div>
    <div class="graph-layout">
      <div class="graph-canvas panel">
        <div class="panel-head">
          <div><div class="panel-title">Fact graph</div><div class="panel-sub">${nodes.length} nodes · ${links.length} links · ${filtered.length} facts shown</div></div>
          <div class="legend">
            <span class="legend-item"><span class="swatch" style="background:var(--block-env)"></span>env</span>
            <span class="legend-item"><span class="swatch" style="background:var(--block-reason)"></span>reasoning</span>
            <span class="legend-item"><span class="swatch" style="background:var(--block-ml)"></span>ML</span>
            <span class="legend-item"><span class="swatch" style="background:var(--block-dl)"></span>DL</span>
          </div>
        </div>
        <svg id="graph-svg" viewBox="0 0 1000 620" role="img" aria-label="Knowledge graph of facts">
          <g id="graph-links">${links.map(l => {
            const a = nodes.find(n=>n.id===l.source), b = nodes.find(n=>n.id===l.target);
            if (!a||!b) return '';
            const fam = factFamily(l.predicate);
            const col = famColor(fam);
            return `<g>
              <line class="graph-link" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${col}" />
              <text class="graph-link-label" x="${(a.x+b.x)/2}" y="${(a.y+b.y)/2 - 4}" text-anchor="middle">${esc(l.predicate)}</text>
            </g>`;
          }).join('')}</g>
          <g id="graph-nodes">${nodes.map(n => {
            const isSel = sel && ((sel.type==='fact' && sel.raw===n.factRaw) || (sel.id===n.id));
            const col = famColor(n.family);
            const r = n.kind==='entity' ? 20 : 10;
            if (n.kind === 'entity') {
              return `<g class="entity graph-node" data-node-id="${esc(n.id)}" tabindex="0" role="button" aria-label="Node ${esc(n.id)}">
                <circle cx="${n.x}" cy="${n.y}" r="${r+4}" fill="transparent" stroke="${isSel?'var(--accent)':'transparent'}" stroke-width="2"/>
                <circle cx="${n.x}" cy="${n.y}" r="${r}" fill="color-mix(in srgb, ${col} 16%, var(--surface-2))" stroke="${col}"/>
                <text x="${n.x}" y="${n.y+4}" text-anchor="middle" font-size="9" font-family="var(--font-mono)" fill="var(--ink)">${esc(n.label)}</text>
                ${n.badges.slice(0,3).map((b,i)=>`<text x="${n.x}" y="${n.y + 34 + i*12}" text-anchor="middle" font-size="7.5" font-family="var(--font-mono)" fill="${famColor(factFamily(b))}">${esc(b)}</text>`).join('')}
              </g>`;
            }
            return `<g class="entity graph-node" data-fact="${esc(n.factRaw||'')}" tabindex="0" role="button" aria-label="Fact ${esc(n.factRaw||n.id)}">
              <rect x="${n.x-34}" y="${n.y-10}" width="68" height="20" rx="8" fill="color-mix(in srgb, ${col} 12%, var(--surface-2))" stroke="${col}"/>
              <text x="${n.x}" y="${n.y+3}" text-anchor="middle" font-size="7.5" font-family="var(--font-mono)" fill="var(--ink-dim)">${esc(n.label)}</text>
            </g>`;
          }).join('')}</g>
        </svg>
      </div>
      <div class="graph-side">
        <div class="panel">
          <div class="panel-head"><div><div class="panel-title">Predicates</div><div class="panel-sub">Toggle to focus the graph.</div></div><button class="btn btn-sm" id="graph-all">All</button></div>
          <div class="panel-body" style="display:flex;flex-wrap:wrap;gap:6px;max-height:260px;overflow:auto;">
            ${predicates.map(p => {
              const on = selectedPreds.has(p);
              const fam = factFamily(p);
              return `<button class="chip predicate-chip ${on?'':'off'}" data-pred="${esc(p)}" style="border-color:color-mix(in srgb, ${famColor(fam)} 40%, var(--line));">${esc(p)}</button>`;
            }).join('') || '<div class="empty-hint">No facts loaded.</div>'}
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><div><div class="panel-title">Facts (${filtered.length})</div><div class="panel-sub">Click to inspect. Add a fact via the real API.</div></div></div>
          <div class="panel-body" style="max-height:260px;overflow:auto;">
            ${filtered.slice(0,120).map(f => `<div style="margin-bottom:4px;"><button class="fact-pill ${factFamily(f.predicate)}" data-fact-raw="${esc(f.raw)}" style="cursor:pointer;">${esc(f.raw)}</button></div>`).join('') || '<div class="empty-hint">No matching facts.</div>'}
            ${filtered.length>120 ? `<div class="empty-hint">Showing 120 of ${filtered.length}.</div>`:''}
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><div><div class="panel-title">Add fact</div><div class="panel-sub">POST /knowledge/facts</div></div></div>
          <div class="panel-body">
            <div class="field" style="margin-bottom:8px;"><label>Predicate</label><input class="input" id="af-pred" placeholder="HasSymptom"></div>
            <div class="field" style="margin-bottom:8px;"><label>Args (comma separated)</label><input class="input" id="af-args" placeholder="P1,ChestPain"></div>
            <div class="field-row" style="margin-bottom:8px;">
              <div class="field" style="flex:1;"><label>Source</label><input class="input" id="af-source" value="manual" placeholder="manual"></div>
              <div class="field" style="width:110px;"><label>Confidence</label><input class="input" id="af-conf" type="number" min="0" max="1" step="0.05" value="1"></div>
            </div>
            <button class="btn primary" id="af-submit">Add fact</button>
          </div>
        </div>
      </div>
    </div>`;

  root.querySelector('#graph-refresh')?.addEventListener('click', async ()=>{ await refreshFacts(); renderGraph(root); });
  root.querySelector('#graph-q')?.addEventListener('input', (e)=>{ root.__q = e.target.value; renderGraph(root); const inp=root.querySelector('#graph-q'); inp?.focus(); inp?.setSelectionRange(inp.value.length, inp.value.length); });
  root.querySelector('#graph-all')?.addEventListener('click', ()=>{ root.__predFilter = new Set(predicates); renderGraph(root); });
  root.querySelectorAll('[data-pred]').forEach(btn => btn.addEventListener('click', ()=>{ const p=btn.dataset.pred; const set=root.__predFilter; if(set.has(p)) set.delete(p); else set.add(p); renderGraph(root); }));
  root.querySelectorAll('[data-fact-raw]').forEach(btn => btn.addEventListener('click', ()=>{
    const raw = btn.dataset.factRaw; const f = parseFact(raw);
    select({ type:'fact', id: raw, raw, predicate:f.predicate, args:f.args, family: factFamily(f.predicate), label: raw });
    window.dispatchEvent(new CustomEvent('triage:selection'));
  }));
  root.querySelectorAll('[data-node-id]').forEach(btn => btn.addEventListener('click', ()=>{
    const id = btn.dataset.nodeId;
    const s2 = getState();
    if (s2.environment?.patients?.[id]) { select({type:'patient', id, label:`Patient ${id}`}); }
    else { select({type:'resource', id, label:id}); }
    window.dispatchEvent(new CustomEvent('triage:selection'));
  }));
  root.querySelector('#af-submit')?.addEventListener('click', async ()=>{
    const predicate = root.querySelector('#af-pred').value.trim();
    const args = root.querySelector('#af-args').value.split(',').map(s=>s.trim()).filter(Boolean).map(coerceArg);
    const source = root.querySelector('#af-source').value.trim() || 'manual';
    const confidence = Number(root.querySelector('#af-conf').value);
    if (!predicate || !args.length) { toast('Invalid fact', 'Predicate and at least one arg are required.', 'warn'); return; }
    try {
      await api.addFact({ predicate, args, source, confidence: Number.isFinite(confidence)?confidence:1 });
      toast('Fact added', `${predicate}(${args.join(',')})`);
      await refreshFacts(); renderGraph(root);
    } catch(e) { toast('Add fact failed', e.message, 'error', 6000); }
  });
}

function coerceArg(s) {
  if (/^-?\d+(\.\d+)?$/.test(s)) return Number(s);
  if (s === 'true') return true;
  if (s === 'false') return false;
  return s;
}

function buildGraph(facts) {
  const nodeMap = new Map();
  const links = [];
  const ensureNode = (id, kind='entity') => {
    if (!nodeMap.has(id)) nodeMap.set(id, { id, label: id.length>14?id.slice(0,12)+'…':id, kind, family:'environment', badges:[], factRaw:null, x:0, y:0 });
    return nodeMap.get(id);
  };
  for (const f of facts) {
    const fam = factFamily(f.predicate);
    if (f.arity === 1) {
      const n = ensureNode(String(f.args[0].value));
      n.badges.push(f.predicate);
      if (fam !== 'environment') n.family = fam;
    } else if (f.arity === 2) {
      const a = ensureNode(String(f.args[0].value));
      const b = ensureNode(String(f.args[1].value));
      links.push({ source: a.id, target: b.id, predicate: f.predicate, family: fam });
      if (fam !== 'environment') { a.family = a.family==='environment'?fam:a.family; b.family = b.family==='environment'?fam:b.family; }
    } else if (f.arity > 2) {
      const a = ensureNode(String(f.args[0].value));
      const id = `fact:${f.raw}`;
      nodeMap.set(id, { id, label: f.predicate, kind:'fact', family:fam, badges:[], factRaw:f.raw, x:0,y:0 });
      links.push({ source: a.id, target: id, predicate: f.predicate, family: fam });
    }
  }
  // deterministic layout: place entity nodes on a circle, fact nodes near linked entity
  const nodes = [...nodeMap.values()];
  const entities = nodes.filter(n=>n.kind==='entity');
  const factNodes = nodes.filter(n=>n.kind==='fact');
  const cx=500, cy=310, R=Math.max(120, Math.min(260, 40 + entities.length*18));
  entities.forEach((n,i) => { const a = (Math.PI*2*i)/Math.max(1,entities.length) - Math.PI/2; n.x = cx + R*Math.cos(a); n.y = cy + R*Math.sin(a); });
  factNodes.forEach((n,i) => {
    const link = links.find(l=>l.target===n.id);
    const anchor = link ? nodeMap.get(link.source) : null;
    const base = anchor || {x:cx,y:cy};
    const ang = (Math.PI*2*i)/Math.max(1,factNodes.length);
    n.x = base.x + Math.cos(ang)*70;
    n.y = base.y + Math.sin(ang)*45;
    // clamp
    n.x = Math.max(60, Math.min(940, n.x)); n.y = Math.max(30, Math.min(590, n.y));
  });
  return { nodes, links };
}

function famColor(fam) {
  return ({ environment:'var(--block-env)', reasoning:'var(--block-reason)', ml:'var(--block-ml)', dl:'var(--block-dl)', other:'var(--ink-muted)' })[fam] || 'var(--ink-muted)';
}
