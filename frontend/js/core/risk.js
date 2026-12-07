export function normalizeRisk(level) {
  if (!level) return null;
  const v = String(level).toLowerCase();
  if (v === 'low') return 'low';
  if (v === 'medium') return 'medium';
  if (v === 'high') return 'high';
  if (v === 'critical') return 'critical';
  return null;
}
export function riskLabel(level) {
  const n = normalizeRisk(level);
  return n ? n.charAt(0).toUpperCase() + n.slice(1) : 'Unknown';
}
export function riskGlyph(level) {
  const n = normalizeRisk(level);
  return { low:'●', medium:'▲', high:'◆', critical:'⬢' }[n] || '○';
}
export function riskRank(level) {
  return { low:1, medium:2, high:3, critical:4 }[normalizeRisk(level)] || 0;
}
export function riskColor(level) {
  const n = normalizeRisk(level);
  if (!n) return 'var(--ink-muted)';
  return `var(--risk-${n})`;
}
export function riskBg(level) {
  const n = normalizeRisk(level);
  if (!n) return 'var(--surface-2)';
  return `var(--risk-${n}-bg)`;
}

export const VITAL_SIGNS = [
  { key:'heart_rate',       label:'HR',   unit:'bpm',  min:50, max:110, low:50, high:110, fmt:v=>`${Math.round(v)}` },
  { key:'systolic_bp',      label:'SBP',  unit:'mmHg', min:90, max:140, low:90, high:140, fmt:v=>`${Math.round(v)}` },
  { key:'oxygen_saturation',label:'SpO₂', unit:'%',    min:92, max:100, low:92, high:100, fmt:v=>`${Number(v).toFixed(0)}` },
  { key:'temperature_c',    label:'Temp', unit:'°C',   min:36, max:38,  low:36, high:38,  fmt:v=>`${Number(v).toFixed(1)}` },
  { key:'respiratory_rate', label:'RR',   unit:'/min', min:12, max:22,  low:12, high:22,  fmt:v=>`${Math.round(v)}` },
];

export function vitalStatus(key, value) {
  if (value == null || !Number.isFinite(Number(value))) return 'unknown';
  const def = VITAL_SIGNS.find(v => v.key === key);
  if (!def) return 'normal';
  const v = Number(value);
  // clinical danger thresholds (aligned with reasoning rules where relevant)
  if (key === 'oxygen_saturation') return v < 90 ? 'critical' : v < 92 ? 'high' : v <= 100 ? 'normal' : 'high';
  if (key === 'systolic_bp') return v < 80 ? 'critical' : v < 90 ? 'high' : v > 160 ? 'high' : 'normal';
  if (key === 'heart_rate') return (v > 130 || v < 45) ? 'critical' : (v > 110 || v < 50) ? 'high' : 'normal';
  if (key === 'temperature_c') return v >= 39.5 ? 'critical' : v >= 38 ? 'high' : v < 35 ? 'high' : 'normal';
  if (key === 'respiratory_rate') return (v > 30 || v < 8) ? 'critical' : (v > 22 || v < 12) ? 'high' : 'normal';
  return (v < def.low || v > def.high) ? 'high' : 'normal';
}

export function vitalNorm(key, value) {
  const def = VITAL_SIGNS.find(v => v.key === key);
  if (!def || value == null || !Number.isFinite(Number(value))) return 0.5;
  const v = Number(value);
  const span = def.max - def.min;
  // map into 0..1 with a little headroom outside normal
  const pad = span * 0.6;
  const lo = def.min - pad;
  const hi = def.max + pad;
  return Math.max(0, Math.min(1, (v - lo) / (hi - lo)));
}

export function topRiskFromFacts(facts) {
  // facts: string[] or parsed
  let best = null;
  for (const f of (facts || [])) {
    const raw = typeof f === 'string' ? f : f.raw;
    const m = String(raw).match(/^(CriticalRisk|HighRisk|MediumRisk|LowRisk)\(([^)]+)\)$/);
    if (m) {
      const lvl = m[1].replace('Risk','').toLowerCase();
      if (riskRank(lvl) > riskRank(best)) best = lvl;
    }
  }
  return best;
}
