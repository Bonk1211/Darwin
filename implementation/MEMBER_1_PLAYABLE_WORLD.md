# Member 1 — Playable world and frontend integration

Read the [latest PRD](../MVP_PRD_Offscript.md), then the [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md). Your outcome: a judge can move through the starting encounter, leave it, and use a newly activated structure without restarting the game.

## Deliverable and display-mode ownership

You own **Deliverable 1: Playable Game Frontend**, plus the shell that presents it alongside **Deliverable 2: Game Logic Evolution Dashboard**, owned by Member 4.

Implement `ViewMode = 'play' | 'inspect' | 'demo'`, `viewMode` and `setViewMode` exactly as the [shared view contract](SHARED_CONTRACT_AND_INTEGRATION.md) specifies. Default to Demo; persist a validated sessionStorage preference. Play gives the game full width, Inspect gives Member 4's dashboard full width, and Demo uses a 2:1 split or narrow-width stack. Keep player goal input available in Play through a shared control supplied with Member 4.

Own the accessible mode selector, focus/input routing, renderer resize and preserved game instance. Switching is not a restart or pause: Inspect blocks new game input while existing actions and backend work continue. Keep asset loading and readiness acknowledgment independent of canvas visibility. Never recreate the session/store/SSE connection or trigger new generation on a switch. Member 4 supplies the dashboard and shared narration/captions, with playback state above the layout.

## Player-discovered path responsibility

The player explores situations and uses supported mechanics; do not render candidate A/B selection buttons or require “choose neither.” Build at least one prepared, discoverable passage/gate that can bypass the current proposals. Give it actual walkable cells, stable entity/interaction IDs and readable environmental cues. Never invent movement permissions locally or turn a collision exploit into a story success.

Send ordinary `move`/`interact` commands. Member 2 derives traversal milestones and consequences from accepted state; no client “unexpected path succeeded” flag is authoritative. Goal text is optional. Keep valid existing routes usable while the engine plans/builds, and never funnel the player back because they ignored its plan.

With Member 2 prove: explore the alternate passage → open gate → collect seal → automatic next-storyline generation, without submitting a goal. Keep the seal owned and dragon alive after refresh. If an obsolete retrieval asset arrives later, discard its preload; a newly selected continuation activates only through the existing handshake.

## Ownership

Own `frontend/src/game/`, the React app shell, frontend dependency/lock files, `frontend/src/shared/` API client and state store, Vite proxy and GLB lifecycle. Member 4 owns the Evolution Monitor components mounted beside your canvas. Agree component props before working separately.

Use React/Vite/TypeScript, React Three Fiber/Three.js. One app, one snapshot store, one SSE connection. No independent game truth in local React components. No first-person combat, jumping, physics sandbox or extra UI framework for the demo.

## Build tasks in order

1. **Contract and shell, 10:00–10:30.** Agree metres, Y-up, X/Z grid and bridge anchors with Member 3. Create the persistent Play / Inspect / Demo shell; Demo uses game approximately two-thirds and Member 4 panel one-third. Add MOCK indicator for fixtures. Configure same-origin API/assets proxy. Load Member 3's asymmetric marker GLB to expose scale/axis errors immediately.
2. **Prepared world, by 11:45.** Show chamber, dragon, seal, tunnel and bounded transition area. Use prepared primitives/assets honestly. Implement camera, click-to-move, selection highlight, one objective and inventory. Use one-metre navigation grid, not general mesh pathfinding. The seal's ownership must come from snapshot state.
3. **Real commands.** Send `move` and `interact` commands with unique IDs/current revision. Animate committed path using movement start/end times. Block spatial interactions while traversing; server enforces range/timing too. On conflict refetch state; never silently claim success. Local camera/highlight feedback remains immediate without LLM calls.
4. **Shared state/events, by 13:00.** Fetch snapshot, open replay stream from `last_event_id`, deduplicate event IDs. Fetch new snapshots on world changes; do not let older HTTP responses overwrite newer state. Provide Member 4 the same snapshot, events and selected generation. Recover after refresh.
5. **Asset handshake.** On `asset.ready`, preload the exact manifest URL off-scene. Check finite bounds, expected scale and successful parsing. POST loaded/failed to `client-result`. Enable mesh, collision and navigation only after backend activation appears in state. Discard superseded preloads. Keep old playable scene until replacement is ready.
6. **Playable proof, by 14:00.** First prove the independently discovered route and automatic next beat without text input. A generated bridge spans its declared navigation cells; player can cross it toward the current objective. Never require collecting an already-owned seal again. A distraction object emits its supported game event. Neither action is inferred from how the mesh looks.
7. **Polish only after integration.** Basic lighting, arrival animation and clear interaction prompts. Measure FPS during a real Blender job at projector resolution. Dispose removed geometries/materials/textures without destroying shared resources still in use.

## Exact interfaces you consume

| Interface | Usage |
|---|---|
| `GET /api/v1/sessions/{s}` | Snapshot, navigation, movement and active entities. |
| `POST /api/v1/sessions/{s}/commands` | `move`, `interact`; delegate goal UI to Member 4 using the same client. |
| `GET /api/v1/sessions/{s}/events?after=...` | One shared connection. |
| `asset.ready` | Preload AssetManifest; do not activate. |
| `POST .../jobs/{j}/client-result` | Report exact asset ID loaded/failed, idempotently. |
| `scene.activated` / `world.changed` | Refetch authoritative state and enable its approved content. |

For Member 4 provide shared hooks/selectors for snapshot, events, generation, connection state and `sendCommand`. Member 4 must not create another session/store. Member 2 supplies schemas/examples; do not invent different field names.

## Handoffs and integration evidence

- Member 3 → you: known-size GLB and manifest by the first checkpoint; report actual observed orientation and bounds.
- Member 2 → you: a real move/interact state transition before AI integration.
- You → Member 2: client readiness/failure; never report objective completion as a trusted fact.
- You → Member 4: app slot and shared state interface early; reconcile camera/object selection with inspector entity IDs.

Deliver a short reproducible test sequence: create session → discover alternate passage → open gate → collect seal → automatic next-beat generation → load/activate continuation → play → refresh. Record current failures rather than masking them.

## Completion checks

- Escaping does not reset the player or remove the dragon.
- A valid server plan becomes playable without page reload.
- A bad GLB reports failure and leaves the current scene usable.
- A stale late asset never appears after the judge changes goals.
- Rapid duplicate clicks do not grant duplicate items.
- Refresh restores world and pending build state.
- Ten replacements keep retained asset count bounded; performance target is measured, not assumed.

Cut visual effects before navigation correctness, state consistency or failure recovery. Do not add speech input; Member 4 handles captions/audio and optional input after the core flow.
