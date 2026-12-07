# Integrated Intelligent Agent for Emergency Management

A small academic project that builds one intelligent agent for an emergency-department case study.  
The agent combines **knowledge representation, logical reasoning, ML/DL risk prediction, search, planning, and adaptation**.

> Educational prototype with simulated data — **not for clinical use**.

## What the agent does

| Block | Question | Main implementation |
|---|---|---|
| 1. Knowledge | What does the agent know? | Typed environment state (patients, vitals, staff, beds, equipment), symbolic facts, JSON API |
| 2. Reasoning | What can it conclude? | Unification, forward chaining, resolution/refutation, explainable traces |
| 3. Learning | What can it learn from data? | Classical ML + GRU/LSTM DL risk prediction, inserted as `ML_Risk`/`DL_Risk` facts |
| 4. Search | How to allocate resources? | UCS and A* allocation over emergency requirements |
| 5. Planning | What actions to take? | STRIPS-style action plan with preconditions/effects |
| 6. Adaptation | How to react to change? | Event-driven re-derive/re-predict/replan policy and status |

## Quick start

```bash
# 1) Setup
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]

# 2) Run backend + dashboard
uvicorn emergency_agent.api.app:app --reload
```

Open:
- Dashboard: `http://127.0.0.1:8000/ui/`
- Swagger: `http://127.0.0.1:8000/docs`
- OpenAPI: `http://127.0.0.1:8000/openapi.json`

### Live demo (Render)
- Frontend (dashboard): https://emergency-agent-prod.onrender.com/ui/
- Swagger API docs: https://emergency-agent-prod.onrender.com/docs

> Note: Render free tier may sleep when idle; first load can take 30-60s (cold start).

### Run with Docker (production image)

```bash
docker build --network=host -t aymenabid10/emergency-agent:prod .
docker run --rm -p 8000:8000 -e PORT=8000 aymenabid10/emergency-agent:prod
```

Then open `http://localhost:8000/ui/` (health: `http://localhost:8000/health`).

The backend starts with an **empty in-memory environment**. Load the sample scenario from the dashboard or POST `data/examples/initial_state.json` to `/environment/load`.

## Dashboard (frontend)

The `frontend/` is a vanilla HTML/CSS/JS dashboard (no build step) served by FastAPI at `/ui`.

Views:
- **Floor**: ER map, vitals, drag/keyboard assignment, patient drawer.
- **Graph**: symbolic facts graph/filter/add-fact.
- **Reasoning**: rules, forward-chaining trace, query/resolution, unification.
- **Learning**: ML/DL evaluation, patient risk prediction, what-if.
- **Search**: UCS vs A* allocation comparison.
- **Plan**: plan timeline and step state simulation.
- **Adaptation**: scenario injector, event log, adaptation status/cycle.

For a step-by-step professor demo, see [`docs/DEMO_SCENARIO.md`](docs/DEMO_SCENARIO.md).

## How it works (simple flow)

1. **Perceive**: environment state is loaded/updated (patients, resources, assignments).
2. **Represent**: `KnowledgeBase` converts state into symbolic facts.
3. **Reason**: `ReasoningEngine` derives conclusions (`HighRisk`, `RequiresICU`, etc.).
4. **Learn**: ML/DL predicts patient risk and writes evidence facts to the KB.
5. **Decide**: search/planner compute allocations and action plans.
6. **Adapt**: new events can trigger derive/predict/replan according to policy.

## Project structure

```text
src/emergency_agent/
  agent.py                 # EmergencyAgent facade (main entry point)
  domain/                  # Typed entities, enums, environment state
  environment/             # Dynamic state updates + validation
  knowledge/               # Fact model + KnowledgeBase
  reasoning/               # Unification, rules, forward chaining, resolution
  learning/                # Dataset, ML/DL models, evaluation, KB integration
  search/                  # UCS/A* resource allocation
  planning/                # STRIPS-like planner
  adaptation/              # Event handling / adaptation policy
  api/                     # FastAPI app + routers
frontend/                  # Vanilla dashboard served at /ui
data/examples/             # Sample environment JSON
docs/DEMO_SCENARIO.md      # Tutorial/demo script
docs/diagrams/             # PlantUML class/activity diagrams (.pml)
tests/                     # Pytest suite
```

## Main API endpoints

- `GET /health` — health check
- `GET/POST /environment/*` — inspect/load environment
- `GET/POST /knowledge/facts` — inspect/add facts
- `GET /reasoning/rules`, `POST /reasoning/derive`, `POST /reasoning/query`, `POST /reasoning/unify`
- `GET/POST /learning/*` — model info, evaluation, training, prediction
- `POST /search/allocate`, `POST /search/compare` — resource allocation (when available)
- `POST /planning/plan` — action plan (when available)
- `GET/POST /adaptation/*` — adaptation status/policy/cycle (when available)

## Demo scenario

See the full professor tutorial: [`docs/DEMO_SCENARIO.md`](docs/DEMO_SCENARIO.md).

## Diagrams

PlantUML sources are in `docs/diagrams/` (`.pml`). Rendered images:

### Class diagram
![Class diagram](docs/diagrams/class-diagram.png)

### Overall activity
![Overall activity](docs/diagrams/activity-overall.png)

### Reasoning activity
![Reasoning activity](docs/diagrams/activity-reasoning.png)

### Learning integration activity
![Learning integration activity](docs/diagrams/activity-learning-integration.png)

### Adaptation activity
![Adaptation activity](docs/diagrams/activity-adaptation.png)

## Tests

```bash
source .venv/bin/activate
pytest -q
```

## Notes

- The agent uses a single in-memory state (restart = reset).
- ML/DL models are trained on simulated data and may take time on first run.
- Some running builds may not expose Block 4–6 endpoints; the dashboard shows real API errors instead of fake results.
