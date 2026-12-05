# Darwin frontend scaffold

Member 1 owns the app shell, `src/game/`, `src/shared/`, dependencies and lockfile. Member 4 owns `src/evolution/`. Both consume the same runtime; neither screen creates its own session or event connection.

## Run

Use Node 22.18+ (or a newer supported Node LTS). Run the authored playable scenario with the backend stopped.

```sh
cd frontend
npm ci
VITE_DATA_MODE=local npm run dev
```

Open http://127.0.0.1:5173. Focus the game and use WASD or arrow keys, click ground to move, or click an object to approach and use it. E uses the nearby action, Escape cancels motion, and Reset scenario starts a fresh run. The local monitor shows facts from the same simulation. Use the [ruin rulebook](../docs/scenarios/ruin-v1.md) for repeatable routes and the scripted bridge.

Running `npm run dev` with the mode unset starts the shared **MOCK** fixture. Its prepared grid and candidate cards are read-only previews. The fixture manifest is metadata only.

To exercise the actual HTTP contract, start FastAPI on port 8000 and run:

```sh
VITE_DATA_MODE=live npm run dev
```

The Vite proxy sends `/api` and `/assets` to FastAPI. A mock backend remains visibly labelled **MOCK**, even with live HTTP transport. The literal `live` enables HTTP mode. A connection failure stays visible in that mode. Never put credentials in `VITE_*` variables: Vite exposes them to the browser.

```sh
npm test
npm run build
```

The tests use Node's built-in runner and cover saved mode validation, stale snapshots, same-revision job progress, duplicate events, invalid event envelopes, and the local scenario’s routes, reset and persistence. Build type-checks both screens against `../contracts/types.ts`. Pydantic contract tests validate the shared JSON fixture. Three.js currently produces a large bundle warning; optimize after the playable loop works.

## Shared handoff

Import `useRuntime()` from `src/shared/runtime.tsx`:

| Field | Use |
| --- | --- |
| `snapshot`, `generation`, `events` | Same authoritative/fixture data for both screens. |
| `connection`, `error`, `isMock`, `health` | Honest connection state and backend feature flags. |
| `viewMode`, `setViewMode` | Frontend-only layout; no API requests on mode changes. |
| `sendCommand(command)` | Submit an exact shared command; an accepted receipt is not a successful action. |

`src/shared/api.ts` supplies all HTTP wrappers, including client load reports, interventions and replays. Import shared API types from `../contracts/types.ts`; don't create competing copies. `api.clientResult` must be called only after a real off-scene asset parse succeeds, never from the current preview.

`RuntimeProvider` owns one connection above both screens. Session creation uses a persisted command ID so refresh can deduplicate it. Initial snapshot cursor and EventSource replay agree; reconnection refreshes the snapshot, then replays from the last accepted event cursor. Ahead-of-server cursors reset explicitly. Snapshot updates reject older revisions and older progress cursors. Event lists are limited to the newest 100 entries. The SSE parser checks envelopes; backend Pydantic models own payload validation.

Both view components stay mounted when hidden. React Three Fiber observes container resizing. The provider and future off-scene asset loader must remain above these visibility boundaries. Local movement shortcuts require Play/Demo and gameplay focus. Inspect suspends key movement and auto-use while the local clock and ordinary ground-click paths continue.

## Next slices

- **Member 1:** connect authoritative movement and interaction, then verify GLB preload, acknowledgment, activation and disposal against committed world assets.
- **Member 4:** dashboard selection and job detail, judge controls gated by `health.demo_tools_enabled`, one shared captions/audio queue. Goal input already lives outside the two view containers.
- **Members 1 + 2:** replace fixture transport with real state and prove retry/reconnect semantics. The current backend deliberately rejects unimplemented mutations.
- **Members 1 + 3:** test an asymmetric GLB in the browser; no real Blender round trip is claimed by this scaffold.
