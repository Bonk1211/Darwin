# Darwin frontend scaffold

Member 1 owns the app shell, `src/game/`, `src/shared/`, dependencies and lockfile. Member 4 owns `monitor/` and the Evolution Monitor in `src/evolution/`. Both frontends use the shared runtime and API contract.

## Run

Use Node 22.18+ and run `npm ci` once in this directory. Start the two apps in separate terminals:

- `npm run dev` opens the game server at [port 5173](http://127.0.0.1:5173).
- `npm run dev:monitor` opens the dashboard server at [port 5174](http://127.0.0.1:5174).

Start FastAPI on port 8000 and set `VITE_DATA_MODE=live` for the game to use HTTP. Once the game has a session, **Open Evolution Monitor** opens the dashboard with that ID in the URL. The dashboard reads the session snapshot and event stream. The dashboard opens a mock preview if the URL has no session ID.

`npm test` runs the shared frontend tests. `npm run build` type-checks both frontends and builds the game into `dist/` and the monitor into `monitor/dist/`. For a separate deployment, set the game's `VITE_MONITOR_URL` to the dashboard address and route `/api` on each origin to FastAPI. Keep credentials server-side.

## Shared handoff

Import `useRuntime()` from `src/shared/runtime.tsx`:

| Field | Use |
| --- | --- |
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
