# Darwin frontend scaffold

Member 1 owns the app shell, `src/game/`, `src/shared/`, dependencies and lockfile. Member 4 owns `monitor/` and the Evolution Monitor in `src/evolution/`. Both frontends use the shared runtime and API contract.

## Run

Use Node 22.18+ and run `npm ci` once in this directory. Start the two apps in separate terminals:

- `npm run dev` opens the game server at [port 5173](http://127.0.0.1:5173).
- `npm run dev:monitor` opens the dashboard server at [port 5174](http://127.0.0.1:5174).

Start FastAPI on port 8000 and set `VITE_DATA_MODE=live` for the game to use HTTP. Once the game has a session, **Open Evolution Monitor** opens the dashboard with that ID in the URL. The dashboard reads the session snapshot and event stream. The dashboard opens a mock preview if the URL has no session ID.

`npm test` runs the shared frontend tests. `npm run build` type-checks both frontends and builds the game into `dist/` and the monitor into `monitor/dist/`. For a separate deployment, set the game's `VITE_MONITOR_URL` to the dashboard address and route `/api` on each origin to FastAPI. Keep credentials server-side.

## Local playable scenario (no backend)

Run `VITE_DATA_MODE=local npm run dev` with the backend stopped. Focus the game and use WASD/arrows, click ground to move, or click objects to approach and use them. E uses the nearby action; Escape cancels; Reset scenario starts a fresh run. See the [ruin rulebook](../docs/scenarios/ruin-v1.md) for the guarded, bell and gate routes and labelled scripted bridge.

Local mode retains Play/Inspect/Demo layouts and an in-page facts monitor fed only by the local simulation. Inspect releases held keys and pending auto-use; the visible-tab clock continues. Tab hiding suspends local simulation. Local state stays in sessionStorage and is never uploaded as authoritative state.

The standalone Evolution Monitor is for backend sessions: an explicit session ID forces HTTP mode even if `VITE_DATA_MODE=local`; without a session it shows the labelled MOCK preview. Local run IDs are not backend session IDs. Live/fixture game mode retains main's separate monitor link and does not render a second embedded dashboard.

Both builds use contract v3 for backend data. Local scenario schema 1 remains internal. A live backend failure never falls back to local success. Keep credentials out of all `VITE_*` values.

## Shared handoff

Import `useRuntime()` from `src/shared/runtime.tsx`:

| Field | Use |
| --- | --- |
| `dataMode`, `local` | Explicit local-only simulation; never trusted backend facts. |
| `snapshot`, `generation`, `events` | Same authoritative/fixture data for both screens. |
| `connection`, `error`, `isMock`, `health` | Honest connection state and backend feature flags. |
| `sendCommand(command)` | Submit an exact shared command; an accepted receipt is not a successful action. |

`src/shared/api.ts` supplies all HTTP wrappers, including scene records, readiness reports, interventions and replays. Import shared API types from `../contracts/types.ts`; don't create competing copies. Only the game may call `api.sceneClientResult`, after actual Three.js preparation succeeds or fails. The current preview and the monitor never acknowledge readiness.

`RuntimeProvider` owns one event connection per frontend. The game creates a session using a persisted command ID so refresh can deduplicate it; the monitor attaches to that session by ID. Initial snapshot cursor and EventSource replay agree; reconnection refreshes the snapshot, then replays from the last accepted event cursor. Ahead-of-server cursors reset explicitly. Snapshot updates reject older revisions and older progress cursors. Event lists are limited to the newest 100 entries. The SSE parser checks envelopes; backend Pydantic models own payload validation.

## Current integration

Main `4b5e55f` includes the canonical v3 scene contracts, recipe persistence, generation orchestration and judge endpoints. The schema blocker is resolved. Persistence is currently SQLite; Supabase and the live graphical controls/Three.js readiness connection remain separate work. Follow the [current two-developer handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md). Older schema-1 SQLite files are refused by v3; use a fresh `DARWIN_DB_PATH` and preserve the older database when testing the migration.

## Member 4 monitor controls

The monitor can follow latest or pin a generation; its selection is stored per session. It shows retired generations, persisted scene records, source/outcome references, and unavailable-history notices using the published contract v3. Scene details are loaded through the existing scene endpoint, including a generation's referenced scene even when it falls outside the bounded snapshot summaries. Failed scene reasons come from the persisted record; failed/rejected generation reasons come from their linked retained events. Missing data is explicit. Prepared-world reuse is shown only when the selected candidate actually has `scene_spec: null`. Judge tools require a live connected backend with `demo_tools_enabled`; MOCK evidence never enables them. Active, completed and historical encounters use a separate replay link backed by a recorded pre-selection snapshot. Only selected pending work allows direct intervention. Conflict recovery refreshes both the authoritative snapshot and its latest generation record.

The game owns Start Demo Audio, mute and narration. The monitor shows silent caption history. Audio is optional; failures preserve captions. The server-side adapter in `backend/app/narration.py` needs Member 2's approved text, provider and registry callbacks before live use. No credentials belong in frontend environment variables.

Narration browser regression: `tests/browser/member4-narration.js` is a Playwright Page scenario (run with the browser tool's filename option). It requires the monitor dev server on 5174 and a separate game server started with `VITE_DATA_MODE=live` on 5175. If the preview server is already running, Vite needs `--bypass-lock` for this test instance. The test loads the canonical MOCK fixture through Vite; it does not need the removed `session_mock` backend route. All API, synthesis/audio and event delivery are controlled by the test. It verifies historical-audio suppression, caption alignment, serialization, cancellation, branch reset and mute, then closes its isolated browser context. This is not a live generation demo.

Judge browser regression: `tests/browser/member4-judge.js` needs only the monitor dev server on 5174. It loads the same canonical fixture and stubs API/SSE responses. It verifies active-encounter replay, reuse of the command ID after a lost response, disabled planning/backend-gated controls, and recovery from activation racing with an intervention. It reports controlled UI evidence, not a live model/replay rehearsal.

Scene browser regression: `tests/browser/member4-scenes.js` needs only the monitor dev server on 5174. Its v3 fixture responses cover awaiting-client, active, failed and superseded records without a snapshot summary or retained scene events; retrieval failure; wrong-branch rejection; and prepared reuse. It verifies persisted failure details, no readiness/mutation requests, no audio, one event connection and layout at 500px. These are controlled presentation checks, not renderer or live-model activation evidence.

Live deterministic monitor regression: open the monitor origin, then run `tests/browser/member4-live-monitor.js` with the Playwright browser tool's filename option. The origin's `/api` proxy must target a real command/persistence backend with generation scheduling disabled so these checks isolate deterministic transport. The scenario creates fresh sessions and uses native SSE in a clean browser context. It submits the side-route and distraction commands without a goal, checks committed seal ownership, retries a command, refreshes the monitor, and verifies one stream per load, no monitor mutations and readability at 500px. It also disconnects the monitor while a real gate-close command commits, then verifies retained achievements and replay on reconnect. It closes its browser context but deliberately preserves the test sessions. API-driven actions do not establish graphical gameplay, generation, scene activation, FPS or a full rehearsal.

The shared runtime responds to the browser's offline event even when an existing SSE socket has not failed yet. It keeps the last snapshot and event cursor, marks the view stale, and resumes snapshot/event recovery when connectivity returns.
