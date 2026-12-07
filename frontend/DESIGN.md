# Emergency Agent Dashboard — Design Plan

## Direction
"Triage Board": a calm, clinical-ops control room where risk is the only loud signal. Dark "night shift" default, light "paper chart" secondary. Canvas-first: the ER floor and graphs fill space; controls are docked toolbars; details live in a right context drawer.

## Palette (tokens)
- Dark: bg #0C1721, surface-1 #132330, surface-2 #1B3243, line #2B4558, ink #E7EFF3, ink-dim #8CA6B5
- Light: bg #EDF2F5, surface-1 #FFFFFF, surface-2 #E3EAEF, line #C4D1DA, ink #10222E, ink-dim #4E6676
- Risk (only loud colors): low #3DB88B/#1E9A6D, medium #E9BB3B/#B98A00, high #F27B3A/#D2601F, critical #EB4B55/#CC2F3A
- Block hues (muted): env #7FA3BF, reasoning #36C2B4, ML #6CA8FF, DL #B794F6, search #E7A04E, planning #D8C46A, adaptation #FF8FA3
- Risk glyphs (never color-only): low ●, medium ▲, high ◆, critical ⬢

## Typography
- Display/UI: "Bricolage Grotesque" (600/700) with fallback "Avenir Next","Segoe UI","Trebuchet MS",sans-serif
- Body: "Instrument Sans" with fallback "Avenir Next","Segoe UI",sans-serif
- Mono/IDs/facts: "JetBrains Mono" with ui-monospace fallback
- Scale: 0.75/0.875/1/1.25/1.625/2.25rem; tabular-nums everywhere numbers appear

## Layout concept
- Slim left rail: view icons + labels on expand/hover; brand mark top.
- Top pipeline strip: 6 block nodes (Know/Reason/Learn/Search/Plan/Adapt) joined by state line; click navigates; hover shows block question.
- Main canvas: fills remaining viewport; each view owns its layout.
- Right context drawer: slides over (no reflow) showing selection details (patient/resource/fact/rule/step). Tabs: Overview, Vitals, Risk, Facts, Actions.
- Global command palette (Ctrl/Cmd+K). Footer disclaimer always visible.

## ASCII wireframe — Floor view (#/floor, landing)
```
+--+---------------------------------------------------------------+------------------+
|RA| [Know●]--[Reason●]--[Learn○]--[Search○]--[Plan○]--[Adapt○]   |  P1  Critical ⬢ |
|  |  Emergency Floor                        [Load scenario] [⟳]   |  --------------- |
|FL| +-------------------+  +------------------+  +-------------+  |  Vitals ring     |
|GR| | WAITING ROOM      |  | ER BAYS          |  | ICU WING    |  |  HR 125  SpO2 88 |
|RS| |  (P1)  (P2) ->    |  | [B1 bed] [B2 bed]|  | [ICU1 bed]  |  |  BP 88/55 T 39.0 |
|LR| |  queue by arrival |  |  (drop patient)  |  |  (drop)     |  |  [sparkline]     |
|SR| +-------------------+  +------------------+  +-------------+  |  Risk: ML High   |
|PL| +-------------------+  +-----------------------------------+  |       DL --      |
|AD| | STAFF STATION     |  | EQUIPMENT RACK                    |  |  Facts:          |
|  | | ◇D1 cardio  ◇D2   |  | ⬡E1 vent  ⬡E2 mon                |  |  LowBP, LowSpO2  |
|  | | ▢N1               |  |                                   |  |  [Explain risk]  |
|  | +-------------------+  +-----------------------------------+  |  [Assign▾][Unassign]|
+--+---------------------------------------------------------------+------------------+
  [Simulated data, not for clinical use]                         backend: ● ok  theme ◐
```

## Visual grammar (consistent everywhere)
- Patient: circle with 5-segment vitals ring (HR/SBP/SpO2/Temp/RR) + risk-colored core; pulse only when Critical.
- Doctor: diamond (specialty glyph). Nurse: rounded square. Bed: bed-rectangle (ICU double border). Equipment: hexagon.
- Fact: pill, border tinted by source family (environment/reasoning/ML/DL). Rule: notched chevron.
- Assignment: curved link with travelling dash (solid active, dashed proposed).

## Motion
- One boot sequence (~1.2s, skippable): pipeline lights 1->6, floor nodes settle.
- Meaningful only: new-fact flash 400ms, assignment link draws, resource dims on unavailable, stale-plan slow pulse 2s, proof-player highlight travels premises->rule->conclusion.
- Easing: cubic-bezier(.2,.8,.2,1) entrances, linear for dashes. Max 3 non-interactive animations. All off under prefers-reduced-motion.

## Key interaction decisions
- Drag patient onto resource -> POST /assignments; invalid target shakes red (409/404 shown). Keyboard: select patient, press A, choose resource from dialog.
- Global selection: selecting P1 highlights P1 in floor, graph, reasoning, learning, search, plan.
- Poll /environment + /adaptation/status every 2.5s; pause when hidden; diff snapshots for animations.
- Learning endpoints may train on demand: skeleton + elapsed timer, 180s timeout; never block other views.
- Missing API (search/plan/adaptation endpoints 404 on this backend build): views render an honest "endpoint not available on this backend" state with the expected contract, while still supporting any data that IS available. No fake data.

## Accessibility / states
- Visible focus, keyboard operable, ARIA labels on SVG nodes, AA contrast both themes.
- Designed states: empty environment (CTA load sample), backend offline (reconnect), loading skeletons, 409 conflict, 400, stale badge, long training, zero-results, narrow (360px: map becomes scrollable canvas + list fallback).
