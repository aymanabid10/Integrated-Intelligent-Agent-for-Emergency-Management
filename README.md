# Integrated Intelligent Agent for Emergency Management



## Project objective

The final project is one intelligent agent that progressively combines knowledge representation, logical reasoning, machine learning, deep learning, search, planning, and adaptation to change. The hospital emergency department is only a case study used to make those AI techniques cooperate.

The central questions of the blocks implemented here are:

- **Block 1:** What does the intelligent agent know about its environment, and how can this environment be represented computationally?
- **Block 2:** What can the intelligent agent logically conclude from the knowledge currently available to it?
- **Block 3:** What useful information can the intelligent agent learn automatically from patient data, and how can this learned information become part of its reasoning process?
- **Block 4:** Given inferred needs and scarce resources, which feasible allocation is best?
- **Block 5:** Given a selected allocation, which ordered actions are safe to execute now?
- **Block 6:** When the environment changes, how does the agent detect staleness and adapt decisions?

The answer is a typed world model, a symbolic knowledge base, a dynamic environment manager, a logical reasoner, classical ML and deep-learning sequence predictors, UCS/A* allocation search, an action planner, an adaptation service, and a structured JSON/REST interface.

## What Block 1 implements

- Typed domain model for patients, vital signs, measurements, doctors, nurses, beds, equipment, and assignments.
- Explicit environment state that can be loaded, inspected, copied, and modified over time.
- Symbolic knowledge base that derives predicates such as `Patient(P1)`, `HasSymptom(P1,ChestPain)`, `LowBloodPressure(P1)`, and `Available(ICU1)`.
- Waiting queue derived from patient status and arrival time.
- Resource availability and conflict checks for assignments.
- Partial patient updates, including nested vital-sign updates.
- JSON API with Swagger UI, OpenAPI schema, and ReDoc.
- Structured extension point for facts produced by later ML/DL components.
- Event subscription mechanism for detecting environment changes in later blocks.
- Tests, linting configuration, and strict type checking.

## What Block 2 implements

- A first-order unification algorithm with occurs checks over variables, constants, and nested terms.
- Declarative Horn rules for the PDF examples, Block 1 symptom bridges, and ML/DL risk evidence.
- Forward-chaining deduction that materializes conclusions and records a step-by-step inference trace.
- Resolution refutation for queries, including proof steps and supporting deductions.
- Configurable confidence thresholds for `ML_Risk` and `DL_Risk` evidence.
- Asserted-fact persistence so learning evidence survives environment rebuilds.
- Agent methods, JSON endpoints, and Swagger documentation for all reasoning operations.

## What Block 3 implements

- Reproducible simulated tabular (`1,200` snapshots) and sequential (`900` vital-sign trajectories) emergency triage datasets for educational prototyping.
- Structured preprocessing (`SimpleImputer`, `StandardScaler`, multi-symptom canonicalization, hemodynamic ratios) and mutual-information feature selection (`SelectKBest`).
- Training, 5-fold stratified cross-validation, and evaluation of five classical ML models (`logistic_regression`, `decision_tree`, `random_forest`, `svm`, `knn`).
- PyTorch recurrent sequence models (`GRU` and `LSTM`) trained on variable-length vital-sign trajectories and per-step temporal deltas (`vital_history` + current `vitals`) to distinguish deterioration from recovery.
- Full evaluation reporting (accuracy, macro/weighted precision, recall, F1-score, confusion matrices, log-loss, Brier score, overfitting gap, and structured limitations).
- Direct integration into `EmergencyAgent`, `KnowledgeBase`, and `ReasoningEngine` by emitting `ML_Risk(patient, level, confidence)` and `DL_Risk(patient, level, confidence)` facts that drive `HighRisk`, `CriticalRisk`, `RequiresUrgentEvaluation`, and `RequiresICU`.
- REST endpoints under `/learning/*` for model inspection, evaluation reports, retraining, standalone prediction, and environment patient risk assessment.

## What Block 4 implements

- Requirement derivation from reasoning outputs (`RequiresICU`, `RequiresUrgentEvaluation`, `CriticalRisk`, `HighRisk`) and patient context.
- Feasible allocation problem over available doctors/nurses/beds/equipment with conflict prevention (one resource per assignment, no double allocation).
- Admissible A* heuristic and cost model (priority/urgency/ICU-mismatch/resource usage) plus UCS baseline.
- `SearchService` with `allocate` and `compare` (UCS vs A*) and agent methods `allocate_resources` / `compare_search_strategies`.
- REST endpoints `POST /search/allocate` and `POST /search/compare`.

## What Block 5 implements

- STRIPS-style action templates with explicit preconditions and add/delete effects (`AssignDoctor`, `AssignNurse`, `ReserveICUBed`, `AssignEmergencyBed`, `AssignEquipment`, `PerformUrgentEvaluation`, `TransferToICU`, `StartMonitoring`, `PerformReevaluation`).
- `PlannerService` that orders search-selected assignments and appends clinical steps, validating each step against current symbolic facts.
- `EmergencyAgent.plan_actions()` composes reasoning + search + planning (search selects configuration, planning orders executable actions).
- REST endpoint `POST /planning/plan` returning an ordered, validated action plan.

## What Block 6 implements

- Environment-change classification (`patient_updated`, `resource_availability_changed`, assignment changes, etc.) to detect when predictions/plans may be stale.
- `AdaptationService` policy + status/history (`auto_derive`, `auto_predict`, `auto_plan`) and a manual `run_adaptation_cycle()` that reruns reasoning/search/planning.
- Agent integration: environment events mark plans stale; `plan_actions()` stores latest plan and clears staleness; knowledge insertion marks replan needed.
- REST endpoints `GET /adaptation/status`, `POST /adaptation/policy`, `POST /adaptation/run`.

## Architecture

```text
src/emergency_agent/
├── agent.py                    # Facade over environment, knowledge, reasoning, and learning
├── domain/
│   ├── enums.py                # Shared enumerations
│   ├── entities.py             # Typed entity models
│   └── state.py                # Environment snapshot and objectives
├── knowledge/
│   ├── facts.py                # Immutable symbolic Fact model
│   └── knowledge_base.py       # Asserted/derived fact storage and state conversion
├── environment/
│   └── manager.py              # Dynamic updates and consistency rules
├── learning/
│   ├── models.py               # Typed prediction and evaluation report models
│   ├── dataset.py              # Simulated datasets, symptom normalization, feature builders
│   ├── metrics.py              # Shared classification and calibration metrics
│   ├── tabular.py              # Preprocessing, feature selection, and 5 ML models
│   ├── sequence.py             # PyTorch GRU/LSTM temporal vital-sign sequence models
│   └── service.py              # Unified training, artifact persistence, and KB conversion
├── reasoning/
│   ├── terms.py                # Variables, substitutions, and term rendering
│   ├── unification.py          # Unification algorithm
│   ├── rules.py                # Default emergency-domain rule set
│   ├── resolution.py           # Resolution refutation and proof trace
│   ├── models.py               # Serializable inference results
│   └── engine.py               # Forward chaining and query orchestration
└── api/
    ├── app.py                  # App factory and router registration
    ├── metadata.py             # OpenAPI metadata and shared responses
    ├── dependencies.py         # Agent dependency injection
    ├── schemas.py              # Request/response schemas with examples
    ├── routers/
    │   ├── meta.py
    │   ├── environment.py
    │   ├── knowledge.py
    │   ├── reasoning.py
    │   ├── learning.py
    │   ├── patients.py
    │   ├── resources.py
    │   └── assignments.py
    └── __init__.py

data/datasets/                    # Simulated tabular CSV and sequence JSON datasets
data/examples/initial_state.json  # Complete sample environment
tests/test_block1.py              # Block 1 verification tests
tests/test_block2.py              # Block 2 verification tests
tests/test_block3.py              # Block 3 verification tests
```

The API was decomposed into small routers by concern. `app.py` only creates the FastAPI application, stores one `EmergencyAgent` in `app.state`, and mounts the routers. Each router receives the agent through `AgentDep`, so route modules remain stateless and easy to extend.

## Domain representation

The environment is represented with Pydantic models, which gives validation, clear typing, JSON serialization, and automatic API documentation.

| Concept | Model | Main information |
| --- | --- | --- |
| Patient | `Patient` | id, age, symptoms, current vitals, vital history, arrival time, status, severity, assignments |
| Measurements | `VitalSigns`, `VitalMeasurement` | heart rate, blood pressure, oxygen saturation, temperature, respiratory rate, timestamp |
| Doctor | `Doctor` | id, name, specialty, availability, status |
| Nurse | `Nurse` | id, name, availability, status |
| Bed | `Bed` | id, emergency/ICU type, availability, location |
| Equipment | `Equipment` | id, name, type, availability |
| Assignment | `Assignment` | patient, resource type, resource id, active flag, reason |
| Objectives | `AgentObjectives` | priority, requirements, waiting time, conflicts, efficiency |
| Environment | `EmergencyEnvironmentState` | timestamp, all entity collections, assignments, waiting queue, objectives |

Validation examples:

- `heart_rate` must be between 1 and 300.
- `oxygen_saturation` must be between 0 and 100.
- Patient, doctor, nurse, bed, and equipment ids cannot be empty.
- Duplicate patient ids are rejected when loading a complete state.
- An assignment cannot reference an unknown patient.
- The same resource cannot be assigned to two active assignments.

## Environment state

`EmergencyEnvironmentState` is a snapshot of the simulated department at a particular moment.

It contains:

- a timestamp;
- dictionaries of patients, doctors, nurses, beds, and equipment keyed by id;
- active/inactive assignments;
- a derived `waiting_queue` sorted by arrival time;
- the agent objectives.

The state is dynamic. `EnvironmentManager` updates the state and then:

1. recalculates the waiting queue;
2. updates the timestamp;
3. rebuilds the symbolic knowledge base;
4. notifies subscribed listeners with an event name and the new state.

That last point prepares Block 6, where a change in the environment must invalidate an old decision and trigger new reasoning, search, and planning.

## Symbolic knowledge representation

Every state change is converted into symbolic facts.

Examples derived from the sample patient `P1`:

```text
Patient(P1)
Age(P1,72)
HeartRate(P1,125)
BloodPressure(P1,88,55)
OxygenSaturation(P1,88.0)
Temperature(P1,39.0)
RespiratoryRate(P1,28)
HasSymptom(P1,ChestPain)
HasSymptom(P1,ShortnessOfBreath)
LowBloodPressure(P1)
LowOxygenSaturation(P1)
HighTemperature(P1)
Waiting(P1)
ArrivalTime(P1,2026-12-01T11:58:00+00:00)
```

Resource and objective examples:

```text
Doctor(D1)
Specialty(D1,cardiology)
Available(D2)
Type(ICU1,icu)
Available(ICU1)
EquipmentType(E1,ventilator)
Assigned(P1,bed,ICU1)
Objective(prioritize_critical_patients,True)
Objective(avoid_resource_conflicts,True)
```

Temporal measurements are also represented:

```text
VitalMeasurement(P1,2026-12-01T12:00:00+00:00,105,110,70,95.0,38.1)
```

`Fact` is immutable and hashable, with a predicate name, ordered arguments, a source, and an optional confidence. This makes it a stable base for unification, deduction, and resolution.

The knowledge base distinguishes two categories:

- **Asserted facts** come from users or future ML/DL components and survive environment rebuilds.
- **Derived facts** come from the environment or from reasoning; they are regenerated whenever the state changes.

Conclusions such as `HighRisk(P1)`, `RequiresUrgentEvaluation(P1)`, and `RequiresICU(P1)` are not stored as raw environment data. Block 2 derives them with `source="reasoning"`.

## Logical reasoning

`ReasoningEngine` combines three formal mechanisms:

1. **Unification** matches rule patterns with facts. Variables are represented by `Variable` objects in Python and by strings beginning with `?` in JSON. The algorithm performs occurs checks, so `?x = f(?x)` is rejected.
2. **Forward chaining** repeatedly applies rules until no new atom can be concluded. Every application records the rule, matched premises, substitution, conclusion, confidence, and iteration.
3. **Resolution** proves or refutes a query from clauses derived from facts and unguarded rules. The result contains the ordered resolution steps and the supporting deductions.

The default rule set includes:

```text
HasSymptom(x,ChestPain) -> ChestPain(x)
ChestPain(x) AND LowBloodPressure(x) -> HighRisk(x)
HighRisk(x) -> RequiresUrgentEvaluation(x)
CriticalRisk(x) -> RequiresICU(x)
CriticalRisk(x) -> HighRisk(x)
ML_Risk(x,High,c) [c>=threshold] -> HighRisk(x)
DL_Risk(x,Critical,c) [c>=threshold] -> CriticalRisk(x)
```

Severity and predicted-risk labels from Block 1 are also bridged into the reasoning vocabulary. The threshold defaults to `0.5` and can be supplied per request. Confidence is propagated as the minimum confidence among matched evidence, guard values, and rule confidence.

Given the sample patient P1, forward chaining produces this trace excerpt:

```text
chest_pain_bridge:
  HasSymptom(P1,ChestPain) -> ChestPain(P1)
chest_pain_low_blood_pressure:
  ChestPain(P1) AND LowBloodPressure(P1) -> HighRisk(P1)
high_risk_urgent_evaluation:
  HighRisk(P1) -> RequiresUrgentEvaluation(P1)
```

Injecting `DL_Risk(P1,Critical,0.91)` adds `CriticalRisk(P1)` and then `RequiresICU(P1)`. A query for `RequiresICU(P1)` returns `entailed: true`, the answer substitution, and a resolution trace ending in `EMPTY`.

`EmergencyAgent` keeps reasoning synchronized with the environment: every environment event rebuilds state-derived facts and reruns deduction. The latest deduction is available as `agent.last_deduction`.

## Agent objectives

The objectives are explicitly represented and available to later search and planning components:

- prioritize critical patients;
- satisfy resource requirements;
- reduce waiting time;
- avoid conflicts between resource assignments;
- use available resources efficiently;
- custom objectives supplied as strings.

They are stored in `AgentObjectives` and also inserted into the knowledge base as `Objective(...)` facts.

## Structured interface

The interface uses FastAPI. All input and output is JSON, validated by Pydantic schemas before it reaches the internal models.

Swagger documentation:

- Swagger UI: <http://127.0.0.1:8000/docs>
- OpenAPI JSON: <http://127.0.0.1:8000/openapi.json>
- ReDoc: <http://127.0.0.1:8000/redoc>

Main endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Basic API information |
| `GET` | `/health` | Health check |
| `GET` | `/environment` | Get the current environment state |
| `POST` | `/environment/load` | Replace the environment with a complete JSON state |
| `GET` | `/knowledge/facts` | List symbolic facts, optionally filtered by predicate |
| `POST` | `/knowledge/facts` | Add a symbolic fact manually or from a future ML/DL model |
| `GET` | `/reasoning/rules` | List active rules and their confidence guards |
| `POST` | `/reasoning/unify` | Unify two patterns and return the substitution |
| `POST` | `/reasoning/derive` | Run deduction and return new facts plus a trace |
| `POST` | `/reasoning/query` | Prove a query by resolution and return its trace |
| `GET` | `/learning/models` | List trained ML/DL models and selected features |
| `GET` | `/learning/evaluation` | Return ML/DL metrics, confusion matrices, and limitations |
| `POST` | `/learning/train` | Retrain and benchmark ML and DL models |
| `POST` | `/learning/predict` | Predict risk from standalone features and vital sequence |
| `POST` | `/learning/patients/{patient_id}/predict` | Predict patient risk and feed `ML_Risk`/`DL_Risk` into reasoning |
| `POST` | `/learning/assess-all` | Assess all patients in the environment and update KB deductions |
| `POST` | `/patients` | Add a new patient |
| `PATCH` | `/patients/{patient_id}` | Apply a partial patient update |
| `POST` | `/resources/doctors` | Add a doctor |
| `POST` | `/resources/nurses` | Add a nurse |
| `POST` | `/resources/beds` | Add an emergency or ICU bed |
| `POST` | `/resources/equipment` | Add equipment |
| `PATCH` | `/resources/availability` | Mark a resource available or unavailable |
| `POST` | `/assignments` | Assign a resource to a patient |
| `DELETE` | `/assignments` | Remove an assignment and release the resource |

The Swagger UI includes tags, endpoint descriptions, request examples, response models, and documented `404`/`409` errors.

## Setup and commands

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

Run the API:

```bash
uvicorn emergency_agent.api.app:app --reload
```

Run verification:

```bash
python3 -m ruff check .
python3 -m pytest -q
python3 -m mypy
```

## Example usage

Load the sample environment:

```bash
curl -X POST http://127.0.0.1:8000/environment/load \
  -H 'Content-Type: application/json' \
  -d @data/examples/initial_state.json
```

List all facts about symptoms:

```bash
curl 'http://127.0.0.1:8000/knowledge/facts?predicate=HasSymptom'
```

Make the ICU bed unavailable:

```bash
curl -X PATCH http://127.0.0.1:8000/resources/availability \
  -H 'Content-Type: application/json' \
  -d '{"resource_id": "ICU1", "available": false}'
```

Assign a doctor to a patient:

```bash
curl -X POST http://127.0.0.1:8000/assignments \
  -H 'Content-Type: application/json' \
  -d '{"patient_id": "P1", "resource_type": "doctor", "resource_id": "D1", "reason": "Urgent evaluation"}'
```

Update patient vitals after deterioration:

```bash
curl -X PATCH http://127.0.0.1:8000/patients/P1 \
  -H 'Content-Type: application/json' \
  -d '{"vitals": {"heart_rate": 140, "oxygen_saturation": 84}}'
```

Insert a future machine-learning prediction:

```bash
curl -X POST http://127.0.0.1:8000/knowledge/facts \
  -H 'Content-Type: application/json' \
  -d '{"predicate": "ML_Risk", "args": ["P1", "High", 0.87], "source": "machine_learning", "confidence": 0.87}'
```

Derive all logical conclusions:

```bash
curl -X POST http://127.0.0.1:8000/reasoning/derive \
  -H 'Content-Type: application/json' \
  -d '{"confidence_threshold": 0.5}'
```

Prove a query by resolution:

```bash
curl -X POST http://127.0.0.1:8000/reasoning/query \
  -H 'Content-Type: application/json' \
  -d '{"predicate": "RequiresICU", "args": ["P1"], "confidence_threshold": 0.5}'
```

Demonstrate unification with a variable:

```bash
curl -X POST http://127.0.0.1:8000/reasoning/unify \
  -H 'Content-Type: application/json' \
  -d '{
    "left": {"predicate": "RequiresSpecialist", "args": ["?x", "Cardiology"]},
    "right": {"predicate": "RequiresSpecialist", "args": ["P1", "Cardiology"]}
  }'
```

## Verification coverage

`tests/test_block1.py` verifies:

- Swagger, ReDoc, and OpenAPI schema availability;
- loading a complete environment from JSON;
- conversion of patients, resources, symptoms, vitals, and measurements into symbolic facts;
- waiting queue construction;
- availability changes and their effect on the knowledge base;
- assignment creation, conflict prevention, status changes, and release;
- patient updates that update the derived symbolic knowledge.

`tests/test_block2.py` verifies:

- forward chaining from Block 1 symptoms and vitals to `HighRisk(P1)` and `RequiresUrgentEvaluation(P1)`;
- unification of `?x` with a concrete patient identifier;
- variable queries through resolution;
- `DL_Risk` propagation to `CriticalRisk` and `RequiresICU` with a proof trace;
- confidence-threshold enforcement;
- persistence of asserted learning evidence across environment updates;
- all four Block 2 REST endpoints.

`tests/test_block3.py` verifies:

- deterministic tabular and sequential dataset construction, symptom normalization, and missing-value handling;
- training and evaluating all 5 ML models plus GRU/LSTM sequence models with artifact persistence;
- complementary DL temporal sensitivity on diverging vital trajectories with identical final snapshots;
- end-to-end integration of `ML_Risk` and `DL_Risk` into `KnowledgeBase`, forward chaining, resolution, and stale-fact replacement on patient deterioration;
- all Block 3 `/learning/*` REST endpoints.

## How Blocks 1-6 work together

- **Block 3:** `vital_history` feeds the GRU/LSTM temporal predictor while structured patient fields feed the classical ML classifier; `ML_Risk` and `DL_Risk` facts flow into the reasoner.
- **Block 4:** derived `RequiresICU`/`RequiresUrgentEvaluation` facts and `EmergencyEnvironmentState` define the allocation problem; UCS/A* selects a feasible configuration.
- **Block 5:** the selected allocation becomes an ordered, precondition-validated action plan; assignments/availability are modeled as action effects.
- **Block 6:** environment events mark decisions stale and can trigger a new reasoning/search/planning cycle.
