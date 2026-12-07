// Parses fact strings like "HasSymptom(P1,ChestPain)" or "BloodPressure(P1,88,55)".
// Args may be numbers, ISO timestamps, or identifiers.
export function parseFact(str) {
  const s = String(str ?? '').trim();
  const m = s.match(/^([A-Za-z_][A-Za-z0-9_]*)\((.*)\)$/);
  if (!m) return { raw: s, predicate: s, args: [], arity: 0 };
  const predicate = m[1];
  const inner = m[2].trim();
  const args = inner ? splitArgs(inner) : [];
  return { raw: s, predicate, args, arity: args.length };
}

function splitArgs(inner) {
  // top-level comma split (facts don't contain nested parens in this project, but be safe)
  const out = []; let depth = 0; let cur = '';
  for (let i = 0; i < inner.length; i++) {
    const ch = inner[i];
    if (ch === '(') { depth++; cur += ch; }
    else if (ch === ')') { depth = Math.max(0, depth - 1); cur += ch; }
    else if (ch === ',' && depth === 0) { out.push(cur.trim()); cur = ''; }
    else cur += ch;
  }
  if (cur.trim()) out.push(cur.trim());
  return out.map(parseArg);
}

function parseArg(token) {
  const t = token.trim();
  if (t === '') return { raw: t, value: t, kind: 'empty' };
  if (/^-?\d+(\.\d+)?$/.test(t)) return { raw: t, value: Number(t), kind: 'number' };
  // ISO-ish timestamp
  if (/^\d{4}-\d{2}-\d{2}T/.test(t)) return { raw: t, value: t, kind: 'time' };
  return { raw: t, value: t, kind: 'symbol' };
}

const ENV_PREDICATES = new Set([
  'Patient','Age','HeartRate','BloodPressure','OxygenSaturation','Temperature','RespiratoryRate',
  'HasSymptom','Doctor','Nurse','Specialty','Type','EquipmentType','Available','Waiting',
  'Assigned','ArrivalTime','VitalMeasurement','Objective','LowBloodPressure','LowOxygenSaturation',
  'HighTemperature','Bed','Equipment','Status'
]);
const ML_PREDICATES = new Set(['ML_Risk']);
const DL_PREDICATES = new Set(['DL_Risk']);
const REASONING_PREDICATES = new Set([
  'ChestPain','HighRisk','CriticalRisk','MediumRisk','LowRisk','RequiresUrgentEvaluation','RequiresICU',
  'HighFever','Hypoxia','Tachycardia','NeedsMonitoring','UnstableVitals'
]);

export function factFamily(predicate) {
  if (ML_PREDICATES.has(predicate)) return 'ml';
  if (DL_PREDICATES.has(predicate)) return 'dl';
  if (REASONING_PREDICATES.has(predicate)) return 'reasoning';
  if (ENV_PREDICATES.has(predicate)) return 'environment';
  return 'other';
}

export function factFamilyLabel(family) {
  return { ml:'ML', dl:'DL', reasoning:'Reasoning', environment:'Environment', other:'Other' }[family] || 'Other';
}

export function isEntityId(value) {
  return typeof value === 'string' && /^[A-Z]+[A-Za-z0-9_-]*\d*$/.test(value) && value.length <= 20;
}
