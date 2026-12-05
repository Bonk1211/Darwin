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

Both builds use contract v2 for backend data. Local scenario schema 1 remains internal. A live backend failure never falls back to local success. Keep credentials out of all `VITE_*` values.

## Shared handoff

Import `useRuntime()` from `src/shared/runtime.tsx`:

| Field | Use |
| --- | --- |
| `dataMode`, `local` | Explicit local-only simulation; never trusted backend facts. |
| `snapshot`, `generation`, `events` | Same authoritative/fixture data for both screens. |
| `connection`, `error`, `isMock`, `health` | Honest connection state and backend feature flags. |
| `sendCommand(command)` | Submit an exact shared command; an accepted receipt is not a successful action. |

`src/shared/api.ts` supplies all HTTP wrappers, including client load reports, interventions and replays. Import shared API types from `../contracts/types.ts`; don't create competing copies. `api.clientResult` must be called only after a real off-scene asset parse succeeds, never from the current preview.

`RuntimeProvider` owns one event connection per frontend. The game creates a session using a persisted command ID so refresh can deduplicate it; the monitor attaches to that session by ID. Initial snapshot cursor and EventSource replay agree; reconnection refreshes the snapshot, then replays from the last accepted event cursor. Ahead-of-server cursors reset explicitly. Snapshot updates reject older revisions and older progress cursors. Event lists are limited to the newest 100 entries. The SSE parser checks envelopes; backend Pydantic models own payload validation.

## Next slices

- **Member 1:** authoritative movement/interaction, GLB preload and acknowledgment, then activation/disposal. Replace prepared preview primitives only with committed world assets.
- **Member 4:** dashboard selection and job detail, judge controls gated by `health.demo_tools_enabled`, one shared captions/audio queue. Goal input lives in the game.
- **Members 1 + 2:** replace fixture transport with real state and prove retry/reconnect semantics. The current backend deliberately rejects unimplemented mutations.
- **Members 1 + 3:** test an asymmetric GLB in the browser; no real Blender round trip is claimed by this scaffold.

## Member 4 monitor controls

The monitor can follow latest or pin a generation; its selection is stored per session. It shows retired generations, actual job records, source/outcome references, and unavailable-history notices using the published contract v2. Judge tools require a live connected backend with `demo_tools_enabled`; the supplied MOCK backend intentionally cannot execute them. Completed/historical encounters use a separate replay link.

The game owns Start Demo Audio, mute and narration. The monitor shows silent caption history. Audio is optional; failures preserve captions. The server-side adapter in `backend/app/narration.py` needs Member 2's approved text, provider and registry callbacks before live use. No credentials belong in frontend environment variables.

Narration browser regression: `tests/browser/member4-narration.js` is a Playwright Page scenario (run with the browser tool's filename option). It requires the MOCK API on 8000 and a separate game server started with `VITE_DATA_MODE=live` on 5175. If the preview server is already running, Vite needs `--bypass-lock` for this test instance. All synthesis/audio and event delivery are controlled by the test; this is not a live generation demo. It verifies historical-audio suppression, caption alignment, serialization, cancellation, branch reset and mute, and closes its test page afterward.

Live deterministic monitor regression: open the monitor origin, then run `tests/browser/member4-live-monitor.js` with the Playwright browser tool's filename option. The origin's `/api` proxy must target Member 2's real command/persistence backend; main's read-only MOCK cannot pass this test. The scenario creates fresh sessions and uses native SSE in a clean browser context. It submits the side-route and distraction commands without a goal, checks committed seal ownership, retries a command, refreshes the monitor, and verifies one stream per load, no monitor mutations and readability at 500px. It also disconnects the monitor while a real gate-close command commits, then verifies retained achievements and replay on reconnect. It closes its browser context but deliberately preserves the test sessions. API-driven actions do not establish graphical gameplay, generation, GLB activation, FPS or a full rehearsal.

The shared runtime responds to the browser's offline event even when an existing SSE socket has not failed yet. It keeps the last snapshot and event cursor, marks the view stale, and resumes snapshot/event recovery when connectivity returns.
