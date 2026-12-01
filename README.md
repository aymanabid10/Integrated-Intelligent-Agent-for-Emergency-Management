# Integrated Intelligent Agent for Emergency Management



## Project objective

The final project is one intelligent agent that progressively combines knowledge representation, logical reasoning, machine learning, deep learning, search, planning, and adaptation to change. The hospital emergency department is only a case study used to make those AI techniques cooperate.

The central question of **Block 1** is:

> What does the intelligent agent know about its environment, and how can this environment be represented computationally?

The answer implemented here is a typed world model plus a symbolic knowledge base, a dynamic environment manager, and a structured JSON/REST interface that converts external information into internal facts.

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

## Architecture

```text
src/emergency_agent/
├── agent.py                    # Thin agent wrapper around the environment
├── domain/
│   ├── enums.py                # Shared enumerations
│   ├── entities.py             # Typed entity models
│   └── state.py                # Environment snapshot and objectives
├── knowledge/
│   ├── facts.py                # Immutable symbolic Fact model
│   └── knowledge_base.py       # Fact storage and state-to-facts conversion
├── environment/
│   └── manager.py              # Dynamic updates and consistency rules
└── api/
    ├── app.py                  # App factory and router registration
    ├── metadata.py             # OpenAPI metadata and shared responses
    ├── dependencies.py         # Agent dependency injection
    ├── schemas.py              # Request/response schemas with examples
    ├── routers/
    │   ├── meta.py
    │   ├── environment.py
    │   ├── knowledge.py
    │   ├── patients.py
    │   ├── resources.py
    │   └── assignments.py
    └── __init__.py

data/examples/initial_state.json  # Complete sample environment
tests/test_block1.py              # Block 1 verification tests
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

`Fact` is immutable and hashable, with a predicate name, ordered arguments, a source, and an optional confidence. This makes it a stable base for Block 2 unification, deduction, and resolution.

Block 1 deliberately does **not** derive conclusions such as `HighRisk(P1)` or `RequiresICU(P1)`. Those belong to the logical reasoning block.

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

## Verification coverage

`tests/test_block1.py` verifies:

- Swagger, ReDoc, and OpenAPI schema availability;
- loading a complete environment from JSON;
- conversion of patients, resources, symptoms, vitals, and measurements into symbolic facts;
- waiting queue construction;
- availability changes and their effect on the knowledge base;
- assignment creation, conflict prevention, status changes, and release;
- patient updates that update the derived symbolic knowledge.

## How Block 1 supports later blocks

- **Block 2:** `Fact` objects are ready for rules, unification, deduction, and resolution. `POST /knowledge/facts` can inject `ML_Risk` or `DL_Risk` evidence.
- **Block 3:** `vital_history` stores temporal measurements for deep-learning models; predictions can be inserted as facts.
- **Block 4:** `EmergencyEnvironmentState`, assignments, resources, and objectives define the initial state and constraints for resource-allocation search.
- **Block 5:** typed assignments and availability changes provide the state transitions needed by a planner.
- **Block 6:** `EnvironmentManager` updates, event notifications, and the agent wrapper allow the system to reconsider decisions after the environment changes.
