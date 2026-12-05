# Darwin frontend scaffold

Member 1 owns the app shell, `src/game/`, `src/shared/`, dependencies and lockfile. Member 4 owns `monitor/` and the Evolution Monitor in `src/evolution/`. Both frontends use the shared runtime and API contract.

## Run

Use Node 22.18+ and run `npm ci` once in this directory. Start the two apps in separate terminals:

- `npm run dev` opens the game server at [port 5173](http://127.0.0.1:5173).
- `npm run dev:monitor` opens the dashboard server at [port 5174](http://127.0.0.1:5174).

Start FastAPI on port 8000. The game defaults to live mode and connects over HTTP. Select the session ID on the game page to open its Evolution Monitor in a new tab. The dashboard reads the session snapshot and event stream. Select **Open game** in the dashboard header to play the same session in the current tab. Opening the dashboard directly still lets you enter a session ID.

To use a teammate's running backend, set `DARWIN_BACKEND_URL` in `frontend/.env` to its HTTP origin (for example `http://192.168.1.20:8000`) and restart both Vite servers. Both apps proxy `/api` to that origin, including the event stream. Omit `/docs` or `/api` from the value. This setting is only for development; deployed frontends still need their `/api` reverse proxy. Put database and OpenRouter credentials only in `backend/.env` on the machine running the backend. One backend owns the shared database; connecting more frontends does not require another backend process.

`npm test` runs the shared frontend tests. `npm run build` type-checks both frontends and builds the game into `dist/` and the monitor into `monitor/dist/`. For a separate deployment, set the game's `VITE_MONITOR_URL` to the dashboard address and the monitor build's `VITE_GAME_URL` to the game address (including its path) and route `/api` on each origin to FastAPI. Keep credentials server-side.

## Local playable scenario (no backend)

Run `VITE_DATA_MODE=local npm run dev` with the backend stopped. Use WASD or the arrow keys anywhere on the game page outside editable fields. Click the ground to move or click an object to approach and use it. E uses the nearby action, Escape cancels it, and Reset scenario starts a fresh run. See the [ruin rulebook](../docs/scenarios/ruin-v1.md) for the guarded, bell and gate routes and labelled scripted bridge.

Local mode retains Play/Inspect/Demo layouts and an in-page facts monitor fed only by the local simulation. Inspect releases held keys and pending auto-use; the visible-tab clock continues. Tab hiding suspends local simulation. Local state stays in sessionStorage and is never uploaded as authoritative state.

The standalone Evolution Monitor connects to backend sessions by ID. An explicit session ID selects HTTP mode even if `VITE_DATA_MODE=local`. The offline simulator uses its own local run IDs and an embedded monitor.

Both builds use contract v3 for backend data. Local scenario schema 1 remains internal. A live backend failure never falls back to local success. Keep credentials out of all `VITE_*` values.

## Shared handoff

Import `useRuntime()` from `src/shared/runtime.tsx`:

| Field | Use |
| --- | --- |
| `dataMode`, `local` | Explicit local-only simulation; never trusted backend facts. |
| `snapshot`, `generation`, `events` | Same authoritative/fixture data for both screens. |
| `connection`, `error`, `scriptedDirector`, `health` | Connection state and backend feature flags. |
| `sendCommand(command)` | Submit an exact shared command; an accepted receipt is not a successful action. |

`src/shared/api.ts` supplies all HTTP wrappers, including scene records, readiness reports, interventions and replays. Import shared API types from `../contracts/types.ts`. The live game validates scene recipes, builds Three.js geometry and checks shader linking before reporting ready. Preparation errors report a bounded failure code. Only the game reports preparation results; the monitor never acknowledges readiness. Only the server activates the scene.

`RuntimeProvider` owns one event connection per frontend. The game creates a session using a persisted command ID so refresh can deduplicate it; the monitor attaches to that session by ID. Initial snapshot cursor and EventSource replay agree; reconnection refreshes the snapshot, then replays from the last accepted event cursor. Ahead-of-server cursors reset explicitly. Snapshot updates reject older revisions and older progress cursors. Event lists are limited to the newest 100 entries. The SSE parser checks envelopes; backend Pydantic models own payload validation.

## Current integration

The live game sends sequenced movement and interaction commands to FastAPI, displays committed world state and prepares versioned bridge and bell scenes. The backend owns persistence and generation. See the [project README](../README.md) for backend configuration.

During generation, decorative bricks orbit near the player while planning is pending. Prepared scene pieces then fly into place when the server activates them. The effect never changes readiness reports or navigation; the supporting base appears immediately on activation. Reduced motion skips the flight, and restored active scenes stay assembled. The local scripted bridge uses the same effect and exposes **Replay build animation** after construction for visual rehearsal.

## Generation history and judge controls

The evolution tree restores all persisted generation proposals, including completed, failed and superseded scenarios. Solid paths continue through the selected proposal; dashed paths preserve alternatives and rejected proposals. Click any proposal to inspect its recorded evidence. Agent context includes compact summaries of the latest 20 decisions on the current branch, distinguishing selection from committed objective completion; the full visual history remains in Postgres.

The read-only monitor can follow the latest generation or pin one per session. It shows recorded route decisions, proposals, persisted scene records, outcome references and gaps in retained event history. Scene details are loaded through the scene endpoint, including a generation’s referenced scene when it is absent from the bounded snapshot summaries. Failed scene reasons come from persisted records; failed/rejected generation reasons come from linked retained events. Missing data is explicit. Prepared-world reuse is shown only when the selected candidate has `scene_spec: null`.

The live game's **Judge controls** require a connected backend with `demo_tools_enabled`. A judge can select a generation. Selected pending work allows direct intervention. Active, completed and historical encounters can open a separate replay backed by the pre-selection snapshot. On conflict, the runtime refreshes the world and reloads the inspected and latest generation records as the event cursor advances.

The game owns Start Demo Audio, mute and narration. The monitor shows silent caption history. Audio is optional; failures preserve captions. The server-side adapter in `backend/app/narration.py` needs Member 2's approved text, provider and registry callbacks before live use. No credentials belong in frontend environment variables.

Narration browser regression. `tests/browser/member4-narration.js` is a Playwright Page scenario that runs with the browser tool's filename option. It requires the monitor dev server on 5174 and a game server on 5173. The test reads the canonical test fixture directly through Vite and supplies it to intercepted API requests. It controls audio and event delivery to verify historical-audio suppression, caption alignment, serialization, cancellation, branch reset and mute.

Judge browser regression: `tests/browser/member4-judge.js` uses the monitor dev server on 5174 and a live-mode game dev server on 5173. It loads the same canonical fixture and stubs API/SSE responses. It verifies active-encounter replay, reuse of the command ID after a lost response, disabled planning/backend-gated controls, and recovery from activation racing with an intervention. It reports controlled UI evidence, not a live model/replay rehearsal.

Scene browser regression: `tests/browser/member4-scenes.js` needs only the monitor dev server on 5174. Its v3 fixture responses cover awaiting-client, active, failed and superseded records without a snapshot summary or retained scene events; retrieval failure; wrong-branch rejection; and prepared reuse. It verifies persisted failure details, no readiness/mutation requests, no audio, one event connection and layout at 500px. These are controlled presentation checks, not renderer or live-model activation evidence.

Live deterministic monitor regression: open the monitor origin, then run `tests/browser/member4-live-monitor.js` with the Playwright browser tool's filename option. The origin's `/api` proxy must target a real command/persistence backend with generation scheduling disabled so these checks isolate deterministic transport. The scenario creates fresh sessions and uses native SSE in a clean browser context. It submits the side-route and distraction commands without a goal, checks committed seal ownership, retries a command, refreshes the monitor, and verifies one stream per load, no monitor mutations and readability at 500px. It also disconnects the monitor while a real gate-close command commits, then verifies retained achievements and replay on reconnect. It closes its browser context but deliberately preserves the test sessions. API-driven actions do not establish graphical gameplay, generation, scene activation, FPS or a full rehearsal.

The shared runtime responds to the browser's offline event even when an existing SSE socket has not failed yet. It keeps the last snapshot and event cursor, marks the view stale, and resumes snapshot/event recovery when connectivity returns.

## Agent Island

The Evolution Monitor opens on **Agent Island** and remembers **Agent Island / Activity View** in session storage. Activity View retains the dashboard, its tabs and disclosures. Both presentations share the runtime and one scene-record loader; switching views issues no gameplay commands or additional reads.

The four keepers represent Director planning, Darwin validation/selection, Builder scene preparation, and backend activation at the Gateway. `src/evolution/islandState.ts` derives their labels and evidence from scoped generation records, scene records and retained events. Prepared-world reuse skips construction. Pinned generations remain static; disconnected working stages become unavailable. Connected and local views have subtle decorative idle breathing, swaying and head turns, separate from recorded work. New live handoffs may animate, but animation never delays recorded status. Local mode explicitly reports that no Game Master is connected.

The island reuses the game's `SceneArt` geometry and materials. Role buttons provide keyboard access to the same details as clicking a figure. The layout responds to its container width, including the narrow in-game sidebar. Reduced motion disables continuous rendering; hidden and offscreen islands release their canvas. WebGL failure leaves role details and Activity View accessible.

During live recorded stages, Director walks between an evidence plinth and the map, Darwin checks different shelves of the archive, and Builder collects materials before hammering at the bench. Once preparation is recorded, Gateway walks along the threshold and looks toward the portal while its status remains Waiting. Recorded handoffs send the originating keeper along the central paths to deliver the result and return. Name/action labels follow the moving figures. These repeating gestures illustrate the current stage without implying additional results; work stops as soon as the recorded stage changes. `islandMotion.ts` owns bounded paths and interruptible routines independently of the runtime.

Run `npm test` and `npm run build` from `frontend`. With the monitor dev server running and Playwright plus Chrome available, run `node tests/browser/agent-island.cjs` from the repository root. `MONITOR_ORIGIN` overrides port 5174; optional `LOCAL_ORIGIN` adds local-game/sidebar checks. Screenshots are saved under `runtime/agent-island/`. The browser regression uses controlled API/SSE fixtures with real React and WebGL, rather than a live backend generation run.

The interface uses shared Montserrat typography, readable status labels, and one session/generation context above both monitor views. At phone widths the evolution tree defaults to its list presentation; choosing a presentation explicitly preserves it across resizing and view switches. Mobile Demo stacks the game and inspector in the document instead of constraining them to separate scrolling panes. Static islands render again after shader compilation so reduced-motion and historical views can finish drawing without continuous animation.

UI polish follows [Unslop by Damir Sokolovsky](https://github.com/heydamir/unslop) (CC BY 4.0). The game artwork, palette, and contextual agent motion are retained. Run `node tests/browser/ui-polish.cjs` from the repository root with the monitor on 5174 and a local game on 5185 (`MONITOR_ORIGIN` and `LOCAL_ORIGIN` override these). It checks responsive tree preferences, selected controls, static WebGL output, mobile canvas space, and the absence of nested mobile inspector scrolling. Captures go to `runtime/ui-polish/`.
