# Integration evidence

## Main delivery merge — 5 December 2026

Integrated the routed team with incoming main `e9b061d`, retaining removal of mock previews and ordered input dispatch. Contribution cards use the new `scriptedDirector` runtime field; skipped/coalesced input receipts and heartbeat backpressure are both preserved. Final frontend verification: **136 tests**, both builds, canonical contract checks, Agent Island/team-card browser regression and controlled scene regression passed. Backend/contracts are unchanged from the earlier **354-test** verified tree. No paid provider or hosted database trial was repeated.

## Routed team merged with latest main — 5 December 2026

Merged `origin/main` at `fa27b66` into `codex/routed-agent-team`. Retained Agent Island, route timelines, keyboard/viewport changes and portable PostgreSQL tooling. The actual routed-team contribution cards are available under **Activity View → Overview**. Existing keyboard input backpressure is preserved. Controlled API fixtures explicitly return null for legacy agent traces.

Verification: **354 backend tests**, **134 frontend tests**, both production builds and schema/OpenAPI checks passed. Agent Island browser regression passed with an added four-role contribution-card check and narrow layout assertion. Controlled scene regression passed for awaiting, failed, active and superseded records, retrieval errors, recovery and branch isolation; zero mutations, audio, page errors or overflow. Existing bundle-size warnings remain. No hosted database or paid model trial was repeated for this merge; the earlier deadline failures are unresolved.

## Agent Island and remote dashboard reconciliation — 5 December 2026

Merged upstream `709d7d2` with the local Agent Island implementation, retaining the remote route timelines, game keyboard/viewport fixes and copy cleanup. Resolved the dashboard heading conflict as **Activity View** inside the shared presentation shell. PostgreSQL setup commits are retained in the reconciled history.

Validation: **128 frontend tests**, both production builds, and the Agent Island browser regression passed. Browser coverage includes figure picking, keyboard access, presentation/generation preferences, preserved disclosures, narrow layout, shared reads without mutations, live stage updates, stale-generation isolation, reduced motion, hidden tabs, disconnection and WebGL loss. The existing controlled scene regression now navigates through Activity View to Build tools and scopes the connection status; persisted scene states/errors and unchanged-cursor recovery passed with no mutations, audio, page errors or 500px overflow. Bundle-size warnings remain. These controlled checks do not count toward the five real model/browser rehearsals.

## Native local PostgreSQL — 5 December 2026

At the user's request, testing now uses portable PostgreSQL **17.12** on `127.0.0.1:54329`, without Docker or hosted Supabase. The official EDB archive's published SHA-256 was verified before extraction. The local cluster uses SCRAM authentication and the exact checked-in migration, with a separate restricted `darwin_local_app` login for the `darwin_local` application database. The existing setting remains named `SUPABASE_DB_URL`; no canonical schema or Store implementation was changed.

- **315 backend tests passed, zero skips**, using the existing disposable-database fixtures against the local cluster (222.07 seconds). The original test run emitted a pytest-cache permission warning; the reusable `supabase/test_local_postgres.py` runner now places its cache under ignored `runtime/`. That runner also passed the existing concurrent-creation/idempotency and hosted-test-target rejection checks (2 passed).
- Actual `Store.open()` and runtime ownership checks passed with the restricted local login. The backend health endpoint reports `status: ok`, contract v3, Three.js and configured Director; judge tools remain disabled.
- Game 5173 and monitor 5174 attached to session `s_96465bd43a6d4f10a525` with no alerts. The real Director produced two initial proposals and an active prepared-content continuation. This proves an initial provider response, not a complete generated-scene rehearsal.
- Backend restart preserved the same session, branch, active generation, revision 1 and event cursor 7. Both browser apps reconnected, and monitor refresh retained the session.
- Local binaries, cluster data, generated passwords, prior connection backup and logs are under ignored `runtime/`; the server environment contains the restricted local URL. `supabase/local-postgres.ps1` manages the portable cluster without a Windows service.

This resolves the earlier shared-backend connectivity blocker for local testing. **Five full real-model/browser rehearsals and the successful backup recording remain pending.** Concurrent frontend presentation edits were left untouched; this is database/startup/connection evidence, not a release assertion for that in-progress UI.

## Member 4 hosted setup and shared-backend handoff — 5 December 2026

Based on main `1e5187a`. The live game, trusted renderer and Postgres Store are present; the outstanding dependency is access to the running backend, rather than missing implementation files.

Follow-up integration includes upstream `8d7a85d` (dashboard views/tree, route comparison and explicit rehearsal Director selection). The committed checkout at `314da1a` was verified separately from concurrent uncommitted dashboard work: **118 frontend tests**, both builds, **128 focused backend tests** (one database-dependent test skipped), and both canonical export checks passed. These backend checks cover Director, contracts, Member 4 fixtures and scenes; they are not the full hosted database suite. The scene browser harness now opens **Build tools** before checking scene details. All three controlled scene, judge and narration browser regressions passed against isolated servers on ports 5177/5178; this does not establish a real model/browser rehearsal.

- Hosted Supabase authentication, verified TLS 1.3, restricted runtime privileges and schema version 1 passed the actual backend `Store.open()` check. Credentials and CA configuration are ignored local files. Server settings were moved from the frontend environment into the backend environment; the Director recognizes its configuration, but this is not proof of a successful provider call.
- Actual Windows startup exposed Uvicorn's Proactor loop incompatibility with Psycopg. `make backend` now selects an explicit compatible loop factory. The Uvicorn factory was exercised and startup reached the database ownership check. Another runtime held the single-writer lock, so no second writer was started or forced out. A later database connectivity recheck failed during DNS resolution; current hosted availability is not established by the earlier success.
- Both Vite apps now load `DARWIN_BACKEND_URL` from the same frontend environment directory. A temporary loopback HTTP probe verified both proxies preserve `/api/v1/health` and reach the selected backend. This check is transport configuration evidence, not a live-engine rehearsal.
- All **114 frontend tests** and both production builds passed. Controlled v3 browser scene and judge regressions passed, including unchanged-cursor recovery, persisted failures, wrong-branch rejection, no monitor mutations/audio and narrow layout. The narration harness now selects its explicit fixture session instead of depending on the operator's default data mode; playback/captions, cancellation, branch reset and mute passed. Stale Vite dependency caches were refreshed and the monitor rendered again.
- **Full real model/browser rehearsals: 0/5. Successful live backup recording: pending.** The shared backend's HTTP origin is needed to attach both apps without launching a competing writer. Real proposal quality, graphical continuation, timings, FPS and recording are not proven by these controlled checks.

## Real generated bridge completion after proposal repair

Updated the Director instructions to explain movable-player predicates, minimal simultaneous success conditions, automatic bridge activation, authored references and completed interactions. Semantic failures involving references, reachability or scene fit now get one repair even when the other alternative is eligible; a final safe alternative can still be selected. State-ineligible alternatives remain visible. Added two engine regressions covering successful repair and a still-ineligible alternative after the bounded repair.

Hosted trial session `s_a229a49a263d4c769779`, real OpenRouter model `openai/gpt-4.1-mini`, hosted Supabase, real FastAPI and Three.js:

- Gate opening and seal pickup completed. Both next proposals validated; normal ranking selected the cheaper authored bell objective. Completing that bell objective triggered real generation `gen_66f942ad329746e4b8aa` on the final repair code.
- The selected bridge recipe `scene_f16055a886834fa294d1` prepared in the actual renderer, submitted readiness and activated authoritatively. No candidate override, fake Director or database state edits were used.
- Actual keyboard controls reached the terrace; canvas clicks crossed the bridge to `[18.49890696961922, 2, 12.497076822339068]` in `far_landing`. Objective `o_cross_bridge_to_escape` and its generation completed. Reload preserved the active bridge and player location. The pinned monitor recovered the scene record with zero POSTs; zero page errors.
- Held-key heartbeats initially overloaded the hosted command path. The frontend now skips heartbeats while an input is outstanding, while still sending direction changes/stops immediately. The final traversal passed with that fix. Hosted latency remains noticeable; some requests timed out/retried, and snapshot/SSE aborts also occurred on reload. This is functional evidence, not a latency/FPS acceptance claim.
- Verification: **317 backend tests**, **114 frontend tests**, both frontend builds and diff checks passed. No credentials were changed or committed. Screenshot: `/private/tmp/darwin-hosted-browser.png`; final browser log: `/private/tmp/darwin-real-traversal.log`.
- Harness adjustments: explicit-session lookup, server-acknowledged keyboard stops, coarse keyboard waypoint tolerance, unobstructed ground clicks and pinning the completed generation in the monitor. Interrupted exploratory runs were not counted as passing rehearsals. This establishes one completed real-provider continuation, not five repeatability trials.

## Hosted Supabase and real OpenRouter browser trial — 5 December 2026

Tested main `26a9bbf` with the configured hosted Supabase project and `DARWIN_DIRECTOR=openai` (`openai/gpt-4.1-mini` through OpenRouter). No scripted Director, API stubs, database state edits or candidate-selection overrides were used. Session: `s_5123dc6bc41f4440b0fa`.

- FastAPI health returned 200, contract v3, renderer threejs, Director configured. Actual browser gate opening and seal pickup committed to hosted Postgres; `retrieve_seal` completed at event 16.
- Real proposals were persisted. The bridge candidate in `gen_ca7a884b84724e3c895d` failed OBJECTIVE_REACHABLE because its objective required the static bridge entity to move to cell [18,12]. The eligible alternative reused the authored bell and had no scene recipe.
- The browser rang the bell and clicked back to the requested terrace location. That model-created objective completed at event 47, triggering `gen_308324fa2db8401896d0`.
- The next generation was rejected after two attempts (event 51), including invented interaction `toggle_bridge_1`, unknown barrier `bridge_activated`, invalid dialogue speaker and inconsistent mechanics. The validator retained the existing world.
- **Generated-scene readiness, activation and traversal were not reached. This real-provider trial does not pass the full generated-playability gate.** The earlier successful scripted/local trial is distinct evidence.
- The first continuation harness used sessionStorage for a URL-attached session and requested `/sessions/null`; this harness error was corrected to read the URL session before the successful bell-objective check. No product code was changed.

## Push reconciliation — latest main 666e90d

Merged the newer monitor commits while preserving the Supabase/OpenRouter/live Three.js implementation and game-owned judge controls. The monitor now fetches persisted scene details and linked failure reasons. Failed scene reads recover on reconnect even when the event cursor is unchanged.

- **114 frontend tests**, both production builds and diff checks passed.
- Controlled browser scene, judge and narration regressions passed with zero page errors; scene checks include unchanged-cursor recovery, wrong-branch rejection, no monitor mutations/audio and a 500px layout.
- Backend and canonical contracts were unchanged from the preceding 313-test verification. Hosted Supabase/OpenRouter and five real model/browser trials still await credentials.

## Merge verification — latest main 4b5e55f

Integrated the Supabase/OpenRouter/live-game implementation with the independently developed v3 contracts and monitor/judge changes from main. Preserved route comparison, replay refusal/retry handling and generation refresh after conflict recovery. Added unchanged-cursor reconnect recovery for latest, pinned and retired records. Both v3 template-version error spellings are accepted, and fixture bundles retain upstream's bounded `scenes` list.

- Full merged gates: **313 backend tests** against disposable restricted PostgreSQL 17, **113 frontend tests**, both production builds, schema/OpenAPI checks; zero skips.
- Controlled browser judge checks: active replay, retry ID reuse, planning disabled, activation race, unchanged-cursor recovery and backend gate passed with zero page errors. Narration queue/caption/cancellation/branch-reset/mute checks passed.
- Live merged browser chain (real FastAPI + local Postgres + scripted Director): gate bypass, seal, bridge readiness/activation, reload, keyboard release and crossing to complete the far-landing objective passed. Exactly one readiness callback, zero monitor POSTs and zero page errors.
- Independent merge review and scoped re-review passed after compatibility fixes. Hosted Supabase and paid OpenRouter calls remain untested without credentials.

## Supabase / OpenRouter / Three.js migration — 5 December 2026

Implementation branch: `codex/supabase-threejs-openrouter`, based on `fb02a58`.
The active wire contract is v3; older evidence below refers to historical v2/SQLite checkouts and does not prove this migration.

- OpenRouter adapter: 36 focused offline tests passed, including real SDK serialization to `/api/v1/responses`, strict structured-response parsing, explicit endpoint selection, error redaction and total proposal timeout.
- Hosted Supabase and actual OpenRouter calls: **not run**. The user has no credentials yet; an ignored `backend/.env` is provided to fill in.
- Final reviewed `make test`: **283 backend tests** against local PostgreSQL 17 (31.50 s), **107 frontend tests**, both production builds and schema/OpenAPI checks passed. No skips. The game bundle retains the existing size warning.
- Headless Chrome with software WebGL: real FastAPI + isolated restricted local Postgres + explicitly scripted FakeDirector passed gate opening, seal pickup, procedural bridge preparation/activation, same-session reload, keyboard input/release, a read-only monitor, and an actual canvas click across the generated bridge completing the far-landing objective. Exactly one readiness callback, zero monitor POSTs, zero page errors. This demonstrates transport/rendering, not real model quality.
- Independent final review found four issues (transient DB settling, post-model persistence, shader-link readiness, inherited-scene replay). All were resolved and the scoped re-review found no blocker. Later-stage replay with generated scenery returns `409 REPLAY_UNAVAILABLE` before creating a branch; earlier authored checkpoints work.
- Five real model/browser latency and frame-rate trials: pending credentials and demo-device measurement. No earlier timings transfer to this implementation.

## Historical evidence (superseded architecture)

### Four-member integration record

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

Verification after merging main through 8e6faf9: 198 backend tests on Python 3.12, 100 frontend tests, both frontend builds, and schema/OpenAPI checks. The initial repair also passed its 193-test backend suite and export check on Python 3.14. HTTP 422 OpenAPI description is explicit to remove Python-version reason-phrase drift. Browser smoke on isolated ports verified local mode makes no API requests, switching Inspect/Demo retains the run and one canvas, and the standalone no-session monitor shows v2 MOCK evidence. With a session ID and backend unavailable it attempts HTTP and reports failure rather than starting local simulation. Full gameplay/performance routes were not rerun for this merge; prior captures and benchmarks above remain historical evidence.
## Member 4 implementation checks (2026-12-05, Windows)

- Frontend tests: 7 passed, including caption cancellation, generation supersession, branch/session isolation and future-revision filtering.
- Production builds: game and standalone monitor passed; existing game bundle-size warning remains.
- Browser fixture checks: generation selection survives refresh, MOCK judge controls are disabled, awaiting-client does not imply activation, and no horizontal overflow at 500px.
- Simulated API checks (not live engine evidence): revision-conflict message displayed after intervention; replay action returned a separate URL with original-session reference. Browser automation initially raced disclosure restoration; the replay check was completed after opening the loaded section.
- Python toolchain provisioned in the temporary directory; backend tests now execute. Adapter tests cover registered audio, caption-only fallback, supersession and rejection of non-contract audio URLs.
- Full gameplay, retained-history recovery, real Blender activation, live judge mutation, provider-backed TTS and five rehearsals remain pending on owning members' implementations. No production schema was changed.

For the confirmed standalone architecture, replace the old mode-lifecycle gate with: open/refresh the attached monitor during a build; verify the same backend session, one connection per app, no monitor-issued asset acknowledgment, no duplicate generation, and no monitor audio playback.

Follow-up verification: real FastAPI MOCK HTTP/SSE attachment replayed all 8 fixture events, kept the pinned generation on reload, issued zero POSTs, and used one SSE stream per page load. Controlled browser narration tests verified serial playback, cancellation advancing the queue, and mute stopping playback. These are transport/component tests, not a generated gameplay rehearsal.

Remote handoff audit (2026-12-05): inspected `origin/codex/member-one-local-scenario` at `f0ff8bf` and `origin/codex/member-2-backend` at `f190f6b` without merging. Member 1 has a local simulator and scenario evidence, but its shell differs from the confirmed standalone monitor. Member 2 has deterministic rules/Director/selection modules and a draft contract v2; its `main.py` still describes a read-only MOCK API and retains mutation stubs. Current Member 4 work stays on main's contract v1 per the strict-schema instruction. A coordinated approved contract/runtime integration is required before the real five-run demonstration; these branches do not currently supply that end-to-end service.

Latest validation totals: 8 frontend tests and 34 backend tests pass. Three additional MOCK cycle frames in `frontend/tests/fixtures/evolution-cycle.json` validate as existing `FixtureBundle` values. Browser checks display building/failed/active distinctly, retain superseded-generation access, and never mark building or failed frames active. The backend schema/OpenAPI drift checks pass unchanged. These results supersede the earlier toolchain-unavailable note.

## After main contract-v2 pull

Main is now f190f6b. Member 4 fixtures and consumers were migrated to the exact pulled contract; no local schema/OpenAPI modifications were made. Frontend tests: 8 passed. Backend suite: 198 passed on Python 3.15, with baseline Python 3.11 verification following. Both production builds passed. JSON Schema drift check passed. OpenAPI matched under Python 3.11; Python 3.15 only renamed HTTP 422 descriptions, so the committed contract was preserved. Real v2 MOCK HTTP/SSE browser checks replayed 30 events, retained gen_initial selection after reload, recovered the persisted supersession reason, had no page errors, and no overflow at 500px. Expanded proposal and nested gameplay disclosures now restore after asynchronous record loading.

The remote-branch v2 blocker above is superseded by this pull. Live HTTP mutations, asset publication and combined gameplay integration remain unfinished in the backend; real rehearsals and recording remain pending.

Final contract-v2 verification for this pass: 198 backend tests pass on Python 3.11.18 as well as Python 3.15; all 8 frontend tests and both builds pass. A simulated lost replay response was retried with the same command ID and produced a labelled replay link retaining the original session. No local contract/schema changes were made.

The committed browser narration regression now passes against the actual app tree rather than manually importing a second RuntimeProvider. The initial harness duplicated a hot-reloaded React context and was corrected before committing. It verifies audio received before Start is skipped, batched captions match the playing line, cancellation advances the queue, branch switches require a new Start, and mute stops playback.

## Live deterministic handoff check (2026-12-05)

Tested an isolated, uncommitted integration worktree combining Member 1 `e65c865` and Member 2 `76d58c0`, both including the Member 4 baseline on main `8e6faf9`. The merge retained Member 2's real API and Member 1's explicit HTTP 422 OpenAPI description; no new schema fields were invented. The monitor proxy pointed to the isolated backend on 8002, and the monitor ran on 5184. This merge has **not** been applied to main. Main still has its MOCK API.

The combined checkout passed 100 frontend tests, both frontend builds and 226 backend tests. Its JSON Schema and OpenAPI drift checks passed under Python 3.11.18. Director credentials were not supplied. Health reported `director_status: not_configured`, `builder_status: not_configured` and `demo_tools_enabled: false`.

`tests/browser/member4-live-monitor.js` now provides a repeatable real-HTTP/native-SSE test. It creates fresh sessions, submits exact v2 commands, and waits for committed outcomes rather than interpreting command acceptance as success. No database edits, fixture events, clock overrides, goal submission or candidate selection were used.

| Route | Session | Completed revision / events | First interaction receipt / visible outcome | Seal receipt / visible completion |
|---|---|---|---|---|
| Gate and side passage | `s_8f7ddeef1c2d4ed0b6cd` | 5 / 18 | 156 ms / 2520 ms | 255 ms / 6707 ms |
| Bell distraction | `s_d259113720c244049bff` | 4 / 15 | 111 ms / 1964 ms | 254 ms / 4681 ms |

Both sessions owned the seal, retained the living dragon, and had no active retrieval objective. Only the side-route session recorded side-route entry; only the distraction session recorded distraction. Both reconstructed the same causal evidence on refresh, issued no monitor POSTs, used one SSE stream per normal page load, rejected duplicate command effects, and fit a 500px viewport without horizontal overflow. An empty initial stream may wait for the backend's 15-second heartbeat to flush proxy headers; the test accounts for this separately from action timing.

The network test found and fixed a shared-runtime issue: a browser offline notification could leave the monitor claiming it was connected until the SSE socket failed. The runtime now closes the stream on that notification, keeps its committed state/cursor, marks the view offline, and retries recovery. In the side-route session, a gate-close command committed through a separate online context while the monitor was disconnected. Reconnection recovered all 25 events, including the missed gate close, without duplicating objective completion or losing seal ownership. The final automated run passed with no page errors. Main's eight frontend tests and both production builds also passed after the runtime fix.

Earlier harness attempts were not counted as successful runs: one reused a prior page's mocked EventSource, one expected `accepted` instead of the contract's `duplicate` retry status, and the first disconnect check exposed the runtime issue above. The final harness isolates its browser context, verifies native EventSource, and waits for committed state. These are two deterministic API/monitor integration runs, **not** two of the five required full gameplay/generation rehearsals. No FPS, GLB timing, generated continuation, provider-backed narration or backup recording is claimed.

### V2 handoff gaps observed during this check

This table records the architecture tested at the time. The newer Three.js plan below supersedes its geometry-build dependency and four-member allocation.

| Owner | Missing boundary | Current evidence / next required proof |
|---|---|---|
| Member 1 | Live graphical movement/interactions and asset loading | The inspected branch renders `PlayableWorld` only for local mode; live mode still uses `WorldPreview`. Repeat these action sequences through actual live game controls. |
| Member 2 | Milestone-driven generation, persisted selection/supersession and enabled judge replay | The runtime exposes `commit_listeners`, but scheduling is not wired. Intervention/replay and client-result endpoints still call `not_implemented()`. Produce the complete persisted cycle using the published contracts. |
| Members 2 + 3 | Actual build/export and guarded activation | Builder is not configured. Supply real asset records and exercise load/activation, failure and late-result rejection. |
| Members 2 + 4 | Optional narration publication | The validated adapter exists; approved text, synthesis/asset registration and event publication still need backend wiring. Audio can be cut before the core evidence trail. |
| Member 4 with all owners | Full acceptance and backup | After those boundaries work, run five fresh complete trials, record response/export/load/activation/FPS/fallback evidence, exercise judge replay separately, and capture a labelled recording of a real successful cycle. |

Deterministic transport and recovery are now verified in the isolated combined checkout. The overall Member 4 completion gate remains open because a judge still cannot trace and play a real generated continuation end to end.

### Main advanced to the Supabase / Three.js plan

During the follow-up push, main advanced to `797115b`, merging Member 1 through PR #1 and adopting the [two-developer handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md). The offline fix, live regression and this record were rebased onto that main. The runtime conflict was resolved by retaining Member 1's `dataMode` effect dependency and the new offline-listener cleanup. The SQLite integration backend was not merged. Its results above remain transport evidence for that exact checkout, not Supabase evidence.

Current remaining monitor/demo work follows Dev B task B6. Branch `codex/contract-v3-scenes` lands the v3 scene contracts on SQLite (scene recipes, `scene.prepared`/`scene.failed`/`scene.activated`, monitor scene summaries); the Three.js `GeneratedScene` renderer and Postgres remain later phases. Then migrate monitor stages, rankings and references to the actual scene records/events, removing legacy export progress from the active v3 flow. Validate Postgres-backed action evidence, two real proposals, selected recipe, trusted Three.js readiness, authoritative activation and a playable continuation. Check historical replay, stale readiness, reload/reconnect, renderer failure and silent/read-only monitor behavior. Record five real model/browser trials with DB/model/event/preparation/activation/frame timing and a labelled successful backup recording. Blender, GLB, geometry workers and required Storage are no longer dependencies. Optional TTS remains outside the core proof.

Post-rebase verification: 100 frontend tests, both builds, 198 backend tests on Python 3.11.18, and JSON Schema/OpenAPI drift checks passed. The rebased shared runtime is byte-identical to the runtime used in the passing isolated real-backend browser test. The existing game bundle-size warning remains. No canonical contract files were changed by this follow-up.

## Backend orchestration pull and judge integration (2026-12-05)

Main was pulled to `fb02a58`, which includes Member 2's `6bae44a` engine work. Local monitor fixes were stashed and restored without conflicts. The previous notes about unimplemented judge/orchestration routes are now historical: main has the v2 SQLite engine, generation scheduling, intervention/replay handlers and legacy asset activation. This is not the planned Supabase/Three.js v3 migration.

Before the pull, an isolated combination of that branch and the monitor passed 70 focused API/engine/demo-flow tests. These use real Python handlers/persistence with explicitly fake clocks, Director drafts and builder output; they are not live model/browser rehearsals. The active-encounter endpoint test establishes `409 ENCOUNTER_ALREADY_ACTIVE` and preserves the original facts. Replay tests establish separate session/branch identities and original-history preservation.

That boundary exposed two monitor issues, now fixed. Active encounters previously offered direct intervention, and all 409s were described as revision conflicts. Active/completed/historical or terminal generations now use replay only when the stored pre-selection snapshot and candidate pair exist; planning/unselected generations cannot intervene. Error messages preserve non-revision refusal reasons. The UI also disables controls while a pinned record is still loading or belongs to another branch. Separately, manual conflict recovery used to refresh only the snapshot, leaving the latest generation stale until another SSE event. Latest-generation loading now follows the authoritative snapshot cursor, with abort protection for outdated requests.

`tests/browser/member4-judge.js` passed active replay, idempotent retry after a lost response, planning disablement, the activation-versus-intervention race, and the backend feature gate with zero page errors. Its HTTP/SSE responses are controlled fixtures; this scope is deliberately distinct from the Python endpoint tests above. The narration browser regression also passed after removing its dependency on the retired `session_mock` API. Both scripts now obtain the canonical fixture from the monitor dev server in an isolated browser context.

Post-pull verification: all 261 backend tests, 103 frontend tests, both production builds and JSON Schema/OpenAPI drift checks passed. The existing game bundle-size warning remains. No canonical schema fields, event names or endpoints were added by the monitor fixes. Full completion still needs the coordinated v3 migration and real Supabase/model/Three.js activation trials, including the five-run measurements and backup recording.

## Prepared route versus recorded proposals

The monitor now explicitly compares the committed `route_side_entered` outcome with the latest proposals whose publication event precedes that action. It lists each candidate's declared gate interactions, side-ramp activation and gate-barrier update; it does not label missing fields as proof of surprise or infer the model's intent. The authored passage is distinguished from the generated continuation. Missing publication events or generation records produce an unavailable-history message rather than falling back to unrelated or newer proposals.

All 105 frontend tests pass, including cases where a proposal does declare the gate, the newer proposal record is unavailable, and only facts/another branch's events are present. Both builds pass. The 500px browser fixture check showed the original proposal event #2 and committed route event #9, with no horizontal overflow or page errors. This is MOCK presentation evidence, not a live gameplay rehearsal. Canonical contract files are unchanged; v3 and live graphical activation remain the external handoffs required for the full completion gate.

## Contract v3 handoff and scene-record recovery (2026-12-05)

Pulled main `4b5e55f` (including `e2ed004`). The canonical scene contract blocker is resolved: the published types, endpoints, events, fixtures and backend now use v3. The remote change already migrated the basic monitor status display and removed the legacy build/asset path. It retains SQLite; Supabase is still pending. The live app still renders `WorldPreview`, and there is no `GeneratedScene`/live readiness integration yet, so a full graphical adaptation trial remains unproven.

Member 4 completed the remaining monitor migration: scene details are fetched from the existing read-only endpoint, including the generation's referenced scene when absent from the bounded snapshot summaries. Persisted failure codes and recipe identity/specification survive loss of event-window details. Responses with another branch/generation/scene identity are rejected. An unavailable scene record never becomes a claim of prepared-world reuse; that label requires the selected candidate's null `scene_spec`. The monitor issues no readiness acknowledgments or audio. Failed/rejected generations now show their actual linked error/rejection event on refresh, or an explicit unavailable-history notice.

`tests/browser/member4-scenes.js` passed four scene states, historical record lookup without summaries, persisted failure without events, failed retrieval, wrong-branch rejection, and prepared reuse. The checks recorded no monitor mutations/audio/page errors and no overflow at 500px. Judge and narration browser regressions passed with v3 payloads after correcting leftover v2 health/replay/envelope assumptions. These are controlled UI tests, not proof of real Three.js preparation or model generation.

The old v2 MOCK process on port 8000 was stopped and replaced with the actual v3 backend using a fresh temporary database, `darwin-member4-v3-20261205.sqlite3`; older databases were preserved. This transport test deliberately supplied no model credentials. Real session `s_23f38eaf191a4d6e936d` persisted a failed initial generation `gen_a0a13461613d45a18b68`. The monitor recovered `DIRECTOR_NOT_CONFIGURED` from event #2 after reload, with one native SSE stream, GET requests only, no page errors and no 500px overflow. It did not fabricate proposals or scene activation. That test configuration says nothing about whether credentials are available elsewhere.

All 294 backend tests and both canonical schema/OpenAPI drift checks passed after the pull. No canonical contracts were modified by these follow-up monitor changes. Full completion still requires live controls and trusted Three.js rendering/readiness, Supabase integration, five real model/browser trials with timing evidence, and the labelled recording backup. No complete rehearsal is claimed here.

Final frontend verification for this handoff: 107 tests and both production builds passed. The scene-state browser regression also passed after the generation-failure display change. The existing game bundle-size warning remains; no new build failure or schema drift was introduced.


## Routed team, real OpenRouter + Supabase (5 December 2026)

See [verified results and screenshots](../docs/scenarios/evidence/agent-team/verification.md). The repeatable gate is `tests/browser/agent-team-live.mjs`. Start the backend with `DARWIN_AGENT_TEAM_ENABLED=true`, real ignored credentials and the schema-version-2 migration; start game/monitor Vite servers on 5173/5174. The runner creates an explicit live session, uses actual keyboard/pointer controls and verifies readiness, crossing, objective completion, narrative delivery, persistence and read-only contribution cards.

```sh
PLAYWRIGHT_MODULE=/absolute/path/to/playwright/index.mjs \
DARWIN_EVIDENCE_PATH=/private/tmp/darwin-agent-team.json \
node tests/browser/agent-team-live.mjs
```

Use an already installed Playwright package and local Chrome (`CHROME_PATH` can override its path). Each invocation creates a real session and can incur model charges. Run only against an authorized test backend. `DARWIN_RUN_LABEL=baseline` allows absent team evidence for the legacy single-Director comparison; mock health is always rejected. Unknown costs remain unknown. The test observes event/readiness timing and does not force gameplay selection or write database state.
