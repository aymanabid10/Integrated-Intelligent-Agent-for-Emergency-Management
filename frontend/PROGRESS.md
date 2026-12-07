# Progress

## M1-M8 (implemented in one pass)
- Done: shell, tokens (dark/light), hash router, store, API module, poller (2.5s, pauses on hidden), pipeline strip, toasts, command palette, drawer, responsive rail.
- Done: Floor view (ER zones, patient vitals rings, resource nodes, assignment links, queue, drag-to-assign, keyboard quick-assign, patient/resource drawer actions, load sample).
- Done: Knowledge graph (fact parsing, predicate filters, search, graph layout, fact list, add-fact form).
- Done: Reasoning lab (rules, derive trace player/scrub, query/resolution, unification playground, confidence threshold).
- Done: Learning lab (model summary, patient ML/DL prediction, assess-all, evaluation leaderboard/confusion matrices, what-if sliders with debounced standalone prediction).
- Done: Search arena (wired to /search/allocate and /search/compare; shows real 404/error when backend lacks endpoints).
- Done: Plan timeline (wired to /planning/plan, step scrubber, client-side fact-state simulation, precondition/effect diff, plan diff, assignment-step execution).
- Done: Adaptation loop (status/policy/run wired; scenario injector uses real env/patient/resource endpoints; client-side event log; stale/pending loop SVG).

## Verification
- `node --input-type=module` syntax check passed for all JS modules.
- FastAPI `TestClient` confirmed `/ui/` serves index.html and JS/CSS assets (200).
- API flow smoke via TestClient: load scenario, facts, derive, query all OK.
- Smoke test (`scripts/smoke_test.sh`) run: core endpoints 200; `/search/compare`, `/planning/plan`, `/adaptation/*` return 404 on this backend build (expected; UI handles with real error states).
- Could not take browser screenshots (no Playwright/Chrome installed in environment). No interactive browser console verification.

## Known issues / gaps
- Search/Plan/Adaptation backend endpoints are absent in this backend build (404). UI is wired and shows real errors; will work when endpoints exist.
- No real browser screenshot/a11y runtime audit performed.
- Graph layout is deterministic/static (not force-animated) for stability/perf; supports selection/filtering.
- Drag-to-assign targets resource by pointer hit-test; keyboard alternative provided via quick-assign panel.
- Learning calls may be slow on cold backend (long timeouts set; UI shows busy state).
