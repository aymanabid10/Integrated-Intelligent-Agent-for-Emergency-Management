# Demo Scenario (Professor Tutorial)

This scenario demonstrates the Integrated Intelligent Agent for Emergency Management through the dashboard.

## 0. Setup (once)

```bash
cd Integrated-Intelligent-Agent-for-Emergency-Management
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

## 1. Start the application

```bash
uvicorn emergency_agent.api.app:app --reload
```

Open:
- Dashboard: `http://127.0.0.1:8000/ui/`
- API docs (optional): `http://127.0.0.1:8000/docs`

> Note: backend state is in-memory. Restarting the server clears the environment.

---

## 2. Step-by-step demo

### Scene A — Block 1: Environment / Knowledge representation
**Goal:** show what the agent knows.

1. Open **Floor** (`#/floor`).
2. Click **Reload sample** (or press `Ctrl+K` → “Load sample scenario”).
3. Explain what is loaded (from `data/examples/initial_state.json`):
   - Patients: `P1` (72, chest pain, shortness of breath, abnormal vitals), `P2` (45, fever, stable).
   - Staff: `D1` cardiology, `D2` general, `N1` nurse.
   - Resources: `B1/B2` emergency beds, `ICU1` ICU bed, `E1` ventilator, `E2` monitor.
4. Click **P1** (map or queue). In the drawer show:
   - **Overview** (identity, symptoms, status)
   - **Vitals** (HR 125, BP 88/55, SpO2 88, Temp 39°C, RR 28)

**Talking point:** the emergency department is modeled as structured entities and a dynamic state.

### Scene B — Block 1/2: Symbolic facts
**Goal:** show how the state becomes symbolic knowledge.

1. Open **Graph** (`#/graph`).
2. Filter/search for `P1`.
3. Show facts such as:
   - `HasSymptom(P1,ChestPain)`
   - `LowBloodPressure(P1)`
   - `LowOxygenSaturation(P1)`
   - `Available(ICU1)`
4. (Optional live edit) Add a fact:
   - Predicate: `HasSymptom`
   - Args: `P2,Cough`
   - Click **Add fact** (calls `POST /knowledge/facts`)

**Talking point:** environment facts are explicit and inspectable; they are the input to reasoning.

### Scene C — Block 2: Logical reasoning
**Goal:** show explainable conclusions.

1. Open **Reasoning** (`#/reasoning`).
2. Keep threshold `0.5` and click **Run derivation**.
3. Step through the trace and highlight:
   - symptoms/abnormal vitals produce risk-related facts
   - `HighRisk(P1)` is derived
   - `RequiresUrgentEvaluation(P1)` is derived
4. In **Resolution proof**, query:
   - Predicate: `RequiresUrgentEvaluation`
   - Args: `?x`
   - Click **Query** → result is **ENTAILED** (answer includes `P1`).
5. In **Unification playground**, test:
   - Left: `RequiresSpecialist(?x,Cardiology)` / `?x,Cardiology`
   - Right: `RequiresSpecialist(P1,Cardiology)` / `P1,Cardiology`
   - Click **Unify** → substitution `?x -> P1`.

**Talking point:** the agent explains *why* using forward chaining + resolution + unification.

### Scene D — Block 3: ML/DL prediction integrated with KB
**Goal:** show learning feeding reasoning.

1. Open **Learning** (`#/learning`).
2. Click **Load models** (or **Load evaluation**).  
   *First call may take time if models train/load on demand.*
3. Select `P1` and click **Predict patient**.
4. Show:
   - ML prediction (risk + probabilities)
   - DL prediction (sequence model, when available)
   - inserted facts (`ML_Risk(...)`, `DL_Risk(...)`)
   - derived conclusions (e.g., urgent evaluation / ICU need)
5. (Optional) Move **What-if** sliders (lower SpO2 / BP, raise HR) to show risk change.

**Talking point:** ML/DL provide evidence; symbolic reasoning uses that evidence to produce decisions.

### Scene E — Action / resource assignment
**Goal:** show the agent/system state can be acted on.

1. Return to **Floor**.
2. Use **Quick assign** (keyboard-friendly):
   - Patient `P1`
   - Resource `bed:ICU1`
   - Click **Assign**
3. Repeat for `doctor:D1` and `nurse:N1`.
4. Show assignment links on the map and updated patient/resource state.
5. (Optional) open a resource in drawer and toggle availability; show conflict/error handling if a conflicting assignment is attempted.

**Talking point:** actions update the real backend state and are reflected immediately in the UI.

### Scene F — Change / adaptation (and backend scope)
**Goal:** show reaction to change.

1. Open **Adaptation** (`#/adaptation`).
2. Click **1. Deteriorate P1 vitals**.
3. Click **2. Mark ICU1 unavailable**.
4. Click **3. Add critical patient**.
5. Show the **Event log (client-side)** records each real API action.
6. Click **Refresh status** / **Run adaptation cycle**.

**Expected on a backend that implements Blocks 4–6:** status shows stale/pending replanning and cycle results.  
**Expected on a Blocks 1–3-only backend:** `/search/*`, `/planning/*`, `/adaptation/*` may return 404; the UI reports the real error (no simulated output). You can confirm available endpoints in `/docs`.

**Talking point:** the architecture supports closed-loop adaptation; UI remains honest about backend capabilities.

---

## 3. What to capture as evidence

- Floor with sample scenario loaded (P1/P2 visible).
- Graph facts for P1 (symptoms/vitals/availability).
- Reasoning derivation trace + entailed query for `RequiresUrgentEvaluation(?x)`.
- Learning prediction for P1 (ML/DL + inserted facts).
- Floor after assigning `P1` to `ICU1`/staff.
- Adaptation event log (and endpoint availability note if 404).

## 4. Quick reset

- Click **Reload sample** on Floor (or Reset in Adaptation).
- Restart `uvicorn` to fully clear in-memory state.
