# Triage Board (Frontend)

Vanilla HTML/CSS/JS dashboard for the Integrated Intelligent Agent for Emergency Management. No framework, no build step, no npm.

## Run

From the project root:

```bash
# 1) create/activate venv and install project (if needed)
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]

# 2) start backend (serves API + UI on same origin)
uvicorn emergency_agent.api.app:app --reload
```

Open: **http://127.0.0.1:8000/ui/**

The backend also serves:
- Swagger: http://127.0.0.1:8000/docs
- OpenAPI: http://127.0.0.1:8000/openapi.json

## What this UI covers

- **Floor (`#/floor`)**: ER map with patient nodes (vitals rings), resource nodes, assignment links, queue, drag-to-assign, keyboard assignment, patient drawer (overview/vitals/risk/facts/actions), simulate deterioration/improvement.
- **Knowledge graph (`#/graph`)**: fact parsing/visualization from `GET /knowledge/facts`, predicate filters, search, node selection, add-fact form (`POST /knowledge/facts`).
- **Reasoning (`#/reasoning`)**: rule list/network from `GET /reasoning/rules`, forward-chaining derivation player (`POST /reasoning/derive`), resolution query (`POST /reasoning/query`), unification playground (`POST /reasoning/unify`), confidence threshold.
- **Learning (`#/learning`)**: model summary, ML/DL per-patient prediction (`POST /learning/patients/{id}/predict`), assess-all, evaluation leaderboard/confusion matrices (`GET /learning/evaluation`), what-if standalone prediction (`POST /learning/predict`).
- **Search (`#/search`)**: UCS vs A* compare / allocate UI wired to `/search/compare` and `/search/allocate` (shows real backend errors if unavailable).
- **Plan (`#/plan`)**: plan generation (`POST /planning/plan`), step scrubber, client-side fact-state simulation from preconditions/effects, plan diff, assignment-step execution.
- **Adaptation (`#/adaptation`)**: adaptation status/policy/run (when available), scenario injector (real API calls), client-side event log, stale/pending loop visualization.

## Notes

- Polls `GET /environment` and `GET /adaptation/status` every 2.5s (paused when tab hidden).
- The API currently has no event-history endpoint and no search-expansion trace; the UI keeps a local event log and labels client-side derived state.
- Learning endpoints may train models on demand (slow on first call). The UI uses long timeouts and shows loading/busy states.
- Some backends may not expose `/search/*`, `/planning/*`, or `/adaptation/*`; the UI surfaces real API errors instead of faking data.

## Files

- `index.html` — shell
- `css/` — tokens, base, components, views
- `js/api.js` — only network module
- `js/store.js` — tiny app state
- `js/poller.js` — polling/diff refresh
- `js/views/` — one module per view
- `sample-scenario.json` — copy of example scenario for reset/load
