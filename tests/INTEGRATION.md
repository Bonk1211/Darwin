# Four-member integration record

This checklist is **not run** against the complete product. Automated scaffold checks do not establish live game/Blender correctness. Member 4 records evidence here as owners complete each boundary.

Scaffold verification on the development Mac: 29 Python tests and 4 frontend tests passed; TypeScript/production build and both schema-drift checks passed. Browser checks covered fixture mode and HTTP mode, one session creation/one SSE connection, Demo → Inspect → Play without new API requests or canvas replacement, saved mode after reload, and no horizontal overflow at a 500px viewport. Direct SSE replay after cursor 6 returned events 7 and 8. No full-engine result below is implied.

Known non-failing toolchain warnings: Three.js bundle size, React Three Fiber's use of deprecated Three.Clock, and Starlette's httpx test-client deprecation. CI is configured but has not run remotely.

| Gate | Owners | Procedure | Evidence / result |
|---|---|---|---|
| Authored scenario | 1 | Reset and replay guarded, distraction and discovered routes using both inputs, stairs/slopes and auto-use. Verify initial/final facts and fresh run identity; no AI needed. | Local replay and browser routes verified. [Rulebook](../docs/scenarios/ruin-v1.md) |
| Simulator/API parity | 1 + 2 | Replay the same scenario actions against local simulation and deterministic endpoints; compare semantic outcomes, rejected actions and recovery. Local success never enters live state as trusted evidence. | Local recipes verified. Deterministic endpoint and cross-language parity pending. |
| Art/guardrail handoff | 1 + 2 + 3 | Publish real browser reference, palette, traversal/clearance rules and placement limits; reject a generated asset/spec outside approved bounds. Numeric performance budgets require measurement. | Local palette, traversal limits, screenshots and prepared bridge documented. All three local route samples are within 33.3 ms p95. Generated asset validation pending. [Rulebook](../docs/scenarios/ruin-v1.md) |
| Scripted/live distinction | 1 + 4 | Scripted continuation is visibly labelled; live generation evidence requires actual model/build events. API outage never silently switches to local simulation. | Scripted bridge verified in local mode. Real generation remains pending. |
| Shared state | 1 + 2 + 4 | Create a real session; both views show the same revision/cursor. Refresh and reconnect without duplicate commands/events. | Pending |
| First GLB | 1 + 3 | Export asymmetric marker; verify metres, Y-up, X-axis bridge span and entry/exit anchors in browser. | Pending |
| Visual/readability target | 1 + 3 + 4 | Fixed angled camera, readable alternate-route cues and minimal game HUD; prepared/generated assets share scale/palette; dashboard remains legible. Verify in browser, not concept art. | Pending |
| Player discovery | 1 + 2 + 4 | Ignore both proposals; use prepared alternate passage/gate, acquire seal without text input; source action/outcome events prove success. | Local gate bypass, passage discovery and one seal pickup verified without goal input. Live milestone derivation pending. |
| Director + selection | 2 + 4 | Committed milestone triggers two fresh next-beat plans from resulting facts; stored checks/ranking reproduce winner; completed retrieval goal is not reissued. | Pending |
| Supersession + deduplication | All | Complete objective during a pending build; late result cannot activate, owned seal persists, one new continuation is scheduled; retries/refresh/ordinary steps do not duplicate work. | Pending |
| Activation | 1 + 2 + 3 | One selected build → manifest → browser load result → backend revalidation → playable route. Failed/superseded output never activates. | Pending |
| Mode lifecycle | All | During real build switch Demo → Inspect → Play; verify one session, request, stream, export, acknowledgment effect and activation. | Pending |
| Judge separation | 2 + 4 | Disabled backend gate rejects direct intervention/replay calls in every display mode. | Scaffold unit check only; full UI pending |
| Causal challenge | 2 + 4 | Change hearing in saved pre-selection replay; dependent candidate fails, unaffected candidate can remain; original history unchanged. | Pending |
| Failure recovery | All | Disconnect Blender/API; keep current scene visible, show honest errors, reject unknown-worker overlap and unconfirmed movement. | Local reset, reload, emulated visibility loss and graphics/storage recovery exercised. Live API and Blender disconnect recovery pending. |
| Input/accessibility | 1 + 4 | Keyboard mode controls, narrow stacking, typing cannot move player; captions available in all views and audio never replays on mode switch. | Local keyboard controls, narrow stacking and CSS zoom verified. The local goal strip has no editable field. Goal typing during live gameplay, native 200% zoom and live audio remain pending. |
| Rehearsal | All | Five fresh trials: first meaningful response, export/load/activation time, FPS, failures and fallback labels. | Pending |

Before merging: `make test`. After schema changes: regenerate with `make contracts`, update all callers/types/fixtures, then run checks again. A mocked or recorded outcome must stay labelled.


## PR #1 integration repair — 5 December 2026

Merged main's v2 contracts, pure backend modules and standalone monitor into the local-play branch. Local mode keeps its local facts/layout controls; backend sessions use the separate monitor and contract v2. Explicit monitor sessions force HTTP even when the game environment selects local mode.

Verification for the repair: 193 backend tests (Python 3.12 and 3.14), 97 frontend tests, both frontend builds, and schema/OpenAPI checks. HTTP 422 OpenAPI description is explicit to remove Python-version reason-phrase drift. Browser smoke on isolated ports verified local mode makes no API requests, switching Inspect/Demo retains the run and one canvas, and the standalone no-session monitor shows v2 MOCK evidence. With a session ID and backend unavailable it attempts HTTP and reports failure rather than starting local simulation. Full gameplay/performance routes were not rerun for this merge; prior captures and benchmarks above remain historical evidence.
