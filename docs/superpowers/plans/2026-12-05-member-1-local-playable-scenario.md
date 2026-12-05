# Member 1 Local Playable Scenario Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a resettable, attractive, locally simulated 3D ruin in which the player can test the guarded approach, bell distraction and discovered passage before connecting any backend.

**Architecture:** A pure, fixed-step TypeScript simulation owns local gameplay; the existing RuntimeProvider hosts it above the game and monitor. R3F renders simulation state, while one input controller submits keyboard, ground-click and object-use intents. Local types are explicitly provisional and isolated from contract v1; backend integration is a subsequent coordinated contract task, not a cast from local state to WorldSnapshot.

**Tech Stack:** Existing React 19.3.1, React Three Fiber 9.8.2, Three.js 0.187.0, TypeScript 7.0.2, Vite 8.4.1; Node >=22.18.0 built-in test runner. No new runtime or test dependency for this slice.

**Spec:** [Authored scenario and generation guardrails](../../authored-scenario-and-generation-guardrails.md), [Member 1 guide](../../../implementation/MEMBER_1_PLAYABLE_WORLD.md), [pre-implementation risk review](../../member-1-preimplementation-review.md), and [approved concept](../../concepts/game-frontend-v1.md). Read the spec and this plan together. Numeric layout/control/art choices below are proposed implementation defaults for review, not previously measured or user-approved constants.

## Global Constraints

- “There is no fixed time cap.”
- “One walkable surface per ground position may vary in height; stairs and ramps must have valid connections.”
- “No overlapping floors, jumping, climbing or combat in this slice.”
- “Keep one active source of truth and one game store; do not maintain independent world state inside mesh components or build a second frontend.”
- “Live API failure shows disconnected state, never silently falls back to simulated success.”
- “Local success cannot authorize live facts.”
- “No copying commercial game assets.”
- “Initial target remains at least 30 FPS during a real build, unverified until measured.”
- Preserve Play/Inspect/Demo, optional goal UI in live mode, and the separate Member 4 monitor surface. No A/B choice menu.
- Do not change Python/shared contract v1, generated schemas, immutable demo fixture or backend behavior in this slice. Document the required successor contract for Member 2.

## Review Focus

- Reset/reload while old callbacks arrive: reject another run's work and preserve only validated state (Tasks 3, 5, 8).
- Typing, focus loss and Inspect during auto-approach: no stuck keys or hidden interaction (Tasks 4, 5).
- Stalls, diagonal motion and cliff corners: no faster diagonal speed or tunneling (Task 2).
- Closed gates/guard edges with nearby targets: neither pathfinding nor short interaction distance bypasses topology (Tasks 2, 3).
- Hidden/resized canvas, reduced motion and unavailable WebGL: keep game state, clear feedback and usable DOM controls (Tasks 6, 7, 9).

---

## Scope and current-code evidence

`WorldPreview.tsx` is a static primitive grid that recentres all geometry from navigation cells. `shared/runtime.tsx` serves immutable mock data or the live API; it has no local game loop. `App.tsx` already keeps both surfaces mounted, and `GoalInput`/`EvolutionMonitor` consume the same runtime. Reuse those boundaries. Existing tests are `frontend/tests/shared.test.ts`; `npm test` runs `node --test tests/*.test.ts`.

This plan delivers an independently runnable frontend. Separate follow-up plans cover (1) canonical elevated movement contracts plus deterministic backend parity, and (2) real GLB/readiness/activation plus Darwin/Blender. This slice includes a visibly scripted **prepared-geometry** bridge rehearsal; it must never claim a real GLB load, export, HTTP acknowledgment or generated storyline. It leaves the full asset-handshake gate in the spec outstanding.

## Playable design and level map

Working scenario ID: `ruin_v1`; player `player_1`, dragon `dragon_1`, bell `bell_1`, gate `gate_1`, seal `seal_1`, bridge `bridge_1`. These are stable authored IDs; each reset gets a new run ID. One metre per X/Z grid cell; fixed world origin, Y up. Rectangle bounds below are half-open physical coordinates, so cells use integer origins and centers add 0.5.

| Region | X range | Z range | Walking height / function |
|---|---|---|---|
| Courtyard | [0,9) | [0,6) | Y=0; spawn [4.5,0,2.5]; bell [7.5,0,4.5] |
| Main stairs | [5,8) | [6,10) | Y=0.5*(z-6); continuous walking ramp under eight visible 0.25m stair risers |
| Side ramp | [0,3) | [6,10) | Same height rule; gate on the full width of the z=6 boundary |
| Side landing | [0,4) | [10,13) | Y=2; joins seal terrace at x=4 |
| Seal terrace | [4,13) | [10,15) | Y=2; seal [10.5,2,12.5] |
| Reserved bridge | [13,16) | [11,14) | Y=2, absent navigation until scripted activation |
| Far landing | [16,20) | [10,15) | Y=2; unreachable until bridge activates; arrival cell [18,12] |

Outside these surfaces is non-walkable. Authored solid footprints are the bell base x=[7,8),z=[4,5), the seal plinth x=[10,11),z=[12,13), and dragon body x=[8,10),z=[10,12). Navigation and interaction approach positions avoid these inflated by the player radius; endpoint interaction targets may lie inside their own footprint, but the reach segment cannot cross another obstacle. Decorative arches/rails stay outside walkable clearance and cannot create undocumented invisible blockers. The main guard blocks the full stair/terrace connection at z=10, x=[5,8), until distracted. The dragon is visually beside that threshold with its head facing down the stairs; its blocking rule is the declared edge, not a moving mesh collider. It notices a player within 2m on the stair side, shows an alert pose/caption once per approach, and returns to idle after retreat beyond 3m. No chase or damage. The initial bell is audible (`canHear=true`); ringing it distracts the dragon until reset. This persistent distraction is a proposed first-slice rule, not a hidden countdown. The gate mechanism is at [1.5,0,5.5], beside the z=6 gate boundary. The dragon body is centered at [9,2,11]. The gate toggles; refuse closure if the player's radius overlaps its boundary. Bell, seal and gate interaction positions are ground-level use anchors; visible meshes may sit higher.

```mermaid
flowchart LR
  Spawn[Courtyard spawn] --> Stairs[Main stairs]
  Stairs --> Guard{Dragon guard}
  Spawn --> Bell[Bell: persistent distraction]
  Bell -. clears guard .-> Guard
  Spawn --> Gate[Discover gate and open it]
  Gate --> Ramp[Side ramp and landing]
  Guard --> Seal[Seal terrace]
  Ramp --> Seal
  Seal --> Preview[Scripted bridge rehearsal]
  Preview --> Landing[Far landing]
```

Use cut-away ruins and drainage cues beside the side route. Do not reproduce the concept's tunnel under an occupied upper floor; the agreed navigation supports one surface per X/Z position. The passage is discovered through foliage gaps, water marks and a visible gate mechanism, not an arrow naming it the correct route. Both routes remain usable after seal pickup. Initial objective: **Retrieve the royal seal**. After pickup: **Seal recovered — explore the ruins**; once the scripted bridge is active: **Reach the far landing**. No AI claims in either objective.

**Movement defaults:** 2.5m/s, player radius 0.22m, fixed 1/60s steps, normalized diagonal input, maximum walkable grade 0.5, no height discontinuities at surface boundaries. Rendered stairs use their explicit ramp collision proxy; feet follow that surface, with riser-level animation polish optional after correctness. Use four-neighbor breadth-first search across traversable grid edges for click paths; keep the exact clicked endpoint within the destination cell. No diagonal corner shortcuts. Manual motion uses the same surface/edge constraints and short swept segments <=0.05m with radius clearance. On a frame stall, process at most six simulation ticks and drop remaining accumulated time; no giant catch-up leap.

**Interaction defaults:** explicit `inspect`, `ring`, `toggle`, `pickup` actions; select an action first, never infer it from colour. Distance <=1.25m in 3D, height difference <=0.5m, and clear segment through walkable/open connections. Distant use walks to the shortest reachable valid interaction cell, with stable x/z tie-breaking, then rechecks the same target/action. Keyboard motion, Escape, a new destination/use, or Inspect cancels pending auto-use. A plain accepted click route may continue in Inspect. Gate and bell remain selectable after use; seal pickup grants ownership once and removes its world model. No free placement mechanic is introduced here.

## File map (repository-relative)

| File | Responsibility |
|---|---|
| `frontend/src/game/local/types.ts` | Provisional serializable local domain types; no claim to be API v1 |
| `frontend/src/game/local/scenario.ts` | Versioned layout, IDs, entity definitions, traversal constants and authored material palette |
| `frontend/src/game/local/navigation.ts` | Surface sampling, radius clearance, edge blockers, BFS and movement sweep |
| `frontend/src/game/local/simulation.ts` | Pure initial state, command validation/dedup, fixed ticks, interactions, milestones and reset identity |
| `frontend/src/game/local/persistence.ts` | Validated sessionStorage serialization/recovery, no arbitrary assignment of saved JSON |
| `frontend/src/game/input.ts` | Pure key/focus normalization; one input hook/controller uses it |
| `frontend/src/shared/localRuntime.ts` | Local external-store lifecycle, scheduler, command sequencing and persistence; never owns a second UI world |
| `frontend/src/shared/runtime.tsx` | Select mock/local/live; expose local store through existing context; preserve live path |
| `frontend/src/game/PlayableWorld.tsx` | Local Canvas, input lifecycle, game DOM controls and status |
| `frontend/src/game/ScenarioScene.tsx` | Terrain/props/characters, state-driven poses and transforms; presentation only |
| `frontend/src/game/camera.ts` | Pure follow/zoom math, used by the scene's frame callback |
| `frontend/src/game/GameHud.tsx` | Objective/inventory, contextual action controls, help, reset and scripted rehearsal controls |
| `frontend/src/App.tsx`, `frontend/src/styles.css` | Route local surface within existing shell; focus, labels, layout and responsive HUD |
| `frontend/src/evolution/EvolutionMonitor.tsx`, `GoalInput.tsx` | Minimal local-mode branches; no fake generation and honest disabled goal messaging |
| `frontend/.env.example`, `frontend/README.md` | Explicit local start command, runtime handoff and limits |
| `frontend/tests/local-*.test.ts` | Specific pure-domain tests listed in tasks; use existing Node runner |
| `docs/scenarios/ruin-v1.md` | Tested rulebook, scenario scripts, art reference captures and Member 2/3 handoff |
| `docs/scenarios/evidence/` | Only actual captured browser screenshots/measurements; created during verification |

`WorldPreview.tsx`, `shared/api.ts`, `shared/state.ts`, package manifests and shared contracts remain unchanged unless a task below explicitly names them. Retain the read-only preview for mock/live scaffold modes.

## Shared local interfaces

Define these in Task 1; later tasks must not rename them silently. Import `Cell` and `Vec3` as structural tuple types from existing contracts; do not extend `WorldSnapshot`.

```ts
type EntityId = 'dragon_1' | 'bell_1' | 'gate_1' | 'seal_1';
type Action = 'inspect' | 'ring' | 'toggle' | 'pickup';
type Intent =
  | { type: 'direction'; x: number; z: number }
  | { type: 'destination'; point: Vec3 }
  | { type: 'use'; entityId: EntityId; action: Action }
  | { type: 'cancel' }
  | { type: 'suspend-input' }
  | { type: 'rehearse-bridge' };
interface LocalCommand { runId: string; id: string; sequence: number; intent: Intent }
type RejectCode = 'INVALID' | 'WRONG_RUN' | 'STALE_INPUT' | 'ID_REUSED'
  | 'UNREACHABLE' | 'OUT_OF_REACH' | 'UNAVAILABLE' | 'GATE_OCCUPIED';
interface Receipt { id: string; status: 'accepted' | 'duplicate' | 'rejected'; code?: RejectCode }
interface LocalEvent { id: number; tick: number; type: string; text: string }
interface LocalState {
  version: 1; scenarioId: 'ruin_v1'; runId: string; tick: number;
  lastSequence: number; revision: number;
  player: { position: Vec3; inventory: string[] };
  gateOpen: boolean; dragon: 'idle' | 'alert' | 'distracted';
  sealOwned: boolean; sideEntered: boolean; objective: 'retrieve' | 'explore' | 'cross' | 'complete';
  motion: { direction: [number, number]; expiresAtTick: number; path: Vec3[];
    pendingUse: { entityId: EntityId; action: Action } | null };
  bridge: 'absent' | 'preparing' | 'active'; bridgeReadyTick: number | null;
  events: LocalEvent[]; nextEventId: number;
  receipts: { command: LocalCommand; receipt: Receipt }[];
  notice: string | null;
}
```

`revision` advances on meaningful gameplay effects; `tick` tracks motion. LocalEvent types produced by this slice: `gate.opened`, `gate.closed`, `dragon.alerted`, `dragon.distracted`, `seal.collected`, `route.side_entered`, `bridge.requested`, `bridge.activated`, `objective.completed`, `interaction.inspected`, `command.rejected`. Keep latest 200 events and 256 command receipts; sequence rejection protects evicted old commands. Route discovery is emitted once per run when the player crosses the opened side gate toward the ramp; persist `sideEntered` independently of the capped event list. Do not emit per-frame movement events or fake candidate/build stages.

## Task 1: Author the level and its local data model

**Files:** Create `frontend/src/game/local/types.ts`, `scenario.ts`; test `frontend/tests/local-scenario.test.ts`.

**Interfaces:** Produces `SCENARIO` (readonly authored region/entity definitions and constants), `validateScenario(): string[]`, the types above, and `initialState(runId: string): LocalState` in `scenario.ts`. Export all local types used across modules, including `LocalRuntime` from `shared/localRuntime.ts` in Task 5. `initialState` throws for an empty run ID. All cells/regions and entity action lists come from SCENARIO, not duplicated in render components.

- [ ] **Step 1: Write failing scenario tests.** Import the named exports and assert:
  ```ts
  assert.deepEqual(validateScenario(), []);
  const s = initialState('run-a');
  assert.deepEqual(s.player.position, [4.5, 0, 2.5]);
  assert.equal(s.gateOpen, false);
  assert.equal(s.dragon, 'idle');
  assert.equal(s.sealOwned, false);
  assert.equal(s.bridge, 'absent');
  assert.deepEqual(s.player.inventory, []);
  assert.notEqual(initialState('run-a').player, initialState('run-b').player);
  assert.throws(() => initialState(''));
  ```
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-scenario.test.ts`; expect missing-module/export failure.
- [ ] **Step 3: Implement** the interfaces and exact map above; validator checks non-overlapping region interiors, finite bounds/heights, stable unique IDs, valid initial player/entity surface support, obstacle-free spawn and valid action/target pairings. Objects may occupy their own solid footprint; the player may not. SCENARIO properties are `id`, `regions`, `solidFootprints`, `entities`, `spawn`, `rules`, `palette`; each region has `id`, `x:[min,max]`, `z:[min,max]`, `heightAtZ0`, `gradeZ`, and `requiresBridge`; each entity has `id`, `position`, and `actions:Action[]`. Use region height `heightAtZ0 + gradeZ*(z-region.z[0])`. Define empty motion/history and sequence/tick/revision counters at zero.
- [ ] **Step 4: Run** the same test and `npm run build`; expect pass. This task does not wire the scene yet.
- [ ] **Step 5: Commit** only the three task files: `git commit -m "feat: define authored ruin scenario and local model"` after explicit `git add` of those paths.

## Task 2: Implement shared elevated navigation and collision

**Files:** Create `frontend/src/game/local/navigation.ts`; test `frontend/tests/local-navigation.test.ts`.

**Interfaces:** Consumes SCENARIO and LocalState. Produces `surfaceHeight(x: number, z: number, bridgeActive: boolean): number | null`, `canTraverse(from: Vec3, to: Vec3, state: LocalState): boolean`, `findPath(from: Vec3, to: Vec3, state: LocalState): Vec3[] | null`, `sweepMove(from: Vec3, dx: number, dz: number, state: LocalState): Vec3`.

- [ ] **Step 1: Write failing navigation tests.** Test ramp endpoints/interior, forbidden cliffs, blocked edges and radius clearance:
  ```ts
  const s = initialState('nav');
  assert.equal(surfaceHeight(6.5, 8, false), 1);
  assert.equal(surfaceHeight(6.5, 10, false), 2);
  assert.equal(surfaceHeight(14.5, 12.5, false), null);
  assert.equal(surfaceHeight(14.5, 12.5, true), 2);
  assert.equal(findPath(s.player.position, [11.5, 2, 12.5], s), null);
  assert.ok(findPath(s.player.position, [11.5, 2, 12.5], {...s, gateOpen: true}));
  assert.ok(findPath(s.player.position, [11.5, 2, 12.5], {...s, dragon: 'distracted'}));
  assert.equal(canTraverse([2.8,1,8], [3.2,1,8], s), false);
  assert.ok(sweepMove([1.5,0,5.5], 0, 2, s)[2] < 6);
  ```
  Add `radius_cannot_cut_an_outside_corner`: sweep from [2.7,1.95,9.9] toward [3.1,1.95,9.9] must stay on valid support; and `invalid_destination`: NaN/outside-region destinations return null.
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-navigation.test.ts`; expect missing implementation failure.
- [ ] **Step 3: Implement** the four signatures using authored height planes, closed-boundary radius clearance, four-neighbor BFS and <=0.05m sweep subdivisions. Inspect every crossed cell edge, including side-entry into elevated regions. Collision rejects movement across closed guard/gate edges in either direction. A bridge deck supports movement and must not also become its own blocker. Stable BFS neighbor order: +x, +z, -x, -z.
- [ ] **Step 4: Run** the navigation tests and `npm test`; expect pass without weakening boundary tests. Record the actual maximum accepted grade in SCENARIO only if tests justify a change.
- [ ] **Step 5: Commit** the two task files with `feat: add elevated navigation and collision rules`.

## Task 3: Implement deterministic motion, interactions and consequences

**Files:** Create `frontend/src/game/local/simulation.ts`; tests `frontend/tests/local-simulation.test.ts`.

**Interfaces:** Consumes Tasks 1–2. Produces `applyCommand(state: LocalState, command: LocalCommand): { state: LocalState; receipt: Receipt }`, `advance(state: LocalState, ticks: number): LocalState`, `interactionStatus(state: LocalState, entityId: EntityId, action: Action): { enabled: boolean; reason: string | null; approach: Vec3[] | null }`. All functions are pure; no timers, DOM, random IDs or network. `ticks` must be a nonnegative integer <=600; reject otherwise.

- [ ] **Step 1: Write failing motion and interaction tests.** Use explicit commands, e.g.:
  ```ts
  const s = initialState('sim');
  const c: LocalCommand = {runId:'sim',id:'c1',sequence:1,
    intent:{type:'direction',x:1,z:0}};
  const r = applyCommand(s,c);
  assert.equal(r.receipt.status,'accepted');
  assert.equal(applyCommand(r.state,c).receipt.status,'duplicate');
  assert.equal(applyCommand(r.state,{...c,id:'c2',sequence:0}).receipt.code,'STALE_INPUT');
  assert.equal(applyCommand(s,{...c,runId:'old'}).receipt.code,'WRONG_RUN');
  assert.equal(applyCommand(r.state,{...c,intent:{type:'cancel'}}).receipt.code,'ID_REUSED');
  assert.equal(advance(r.state,60).player.position[0], advance(r.state,120).player.position[0]);
  ```
  The last assertion proves direction expires after 15 ticks without refresh. Add named tests: `diagonal_has_equal_speed` (six-tick distances equal within 1e-6), `auto_use_rechecks_target` (seal already owned before arrival cannot grant a second item), `keyboard_cancels_pending_use`, `gate_cannot_close_on_player`, `through_wall_use_rejected`, `bypass_preserves_undistracted_dragon`, `bell_unlocks_main_approach`, `inspect_preserves_plain_route_but_cancels_auto_use`. Assert inventory contains exactly one `seal_1`, and one `seal.collected` event after duplicate pickup.
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-simulation.test.ts`; expect missing implementation failure.
- [ ] **Step 3: Implement** command validation (finite values, exact action/target pairs, current run, IDs and ordering), fixed ticks, expiring direction input, approach path/arrival checks, guard/gate rules and semantic events. Normalize input; clamp direction components to [-1,1] only after rejecting nonfinite values. Wrong-run/invalid commands cannot advance sequence. Exact duplicates return the cached receipt with duplicate status before stale-sequence checks. Invalid use gives a reason; never silently swaps target. Movement has no world outcome until validated by the simulator.
- [ ] **Step 4: Run** all tests and `npm run build`; expect pass. Compare a 60-tick route advanced as 60 one-tick calls versus ten six-tick calls; resulting position and facts must match.
- [ ] **Step 5: Commit** task files with `feat: simulate repeatable movement and encounter consequences`.

## Task 4: Normalize and arbitrate player input

**Files:** Create `frontend/src/game/input.ts`; test `frontend/tests/local-input.test.ts`.

**Interfaces:** Produces `keyDirection(keys: ReadonlySet<string>): [number, number]`, `canHandleGameInput(mode: ViewMode, gameFocused: boolean, editing: boolean): boolean`. Keyboard codes: WASD and arrows; camera basis is right=(1,0,-1)/sqrt(2), forward=(-1,0,-1)/sqrt(2). `KeyE` uses the nearest currently in-range enabled interaction, ties by entity ID; Escape cancels. Pointer click intent wiring belongs to Task 6.

- [ ] **Step 1: Write failing tests:**
  ```ts
  assert.deepEqual(keyDirection(new Set(['KeyW','KeyS'])), [0,0]);
  const d = keyDirection(new Set(['KeyW','KeyD']));
  assert.ok(Math.abs(Math.hypot(...d)-1) < 1e-6);
  assert.equal(canHandleGameInput('inspect',true,false),false);
  assert.equal(canHandleGameInput('play',true,true),false);
  assert.equal(canHandleGameInput('demo',false,false),false);
  assert.equal(canHandleGameInput('play',true,false),true);
  ```
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-input.test.ts`; expect missing export failure.
- [ ] **Step 3: Implement** the two pure functions. Editing includes input, textarea, select and contenteditable; UI controls outside the game surface cannot steer the player. Record physical codes in a Set; key-repeat never changes velocity. Do not prevent browser defaults for unhandled/unfocused input.
- [ ] **Step 4: Run** the tests and build; expect pass. Real focus/keyup/blur listeners are verified when attached in Task 6.
- [ ] **Step 5: Commit** task files with `feat: define keyboard control and focus rules`.

## Task 5: Host one local runtime with reset and safe recovery

**Files:** Create `frontend/src/shared/localRuntime.ts`, `frontend/src/game/local/persistence.ts`; modify `frontend/src/shared/runtime.tsx` (mode selection/provider), `frontend/.env.example`; tests `frontend/tests/local-runtime.test.ts`.

**Interfaces:** `createLocalRuntime(runId: string, restored?: LocalState): LocalRuntime` returns `getState(): LocalState`, `subscribe(listener: () => void): () => void`, `send(intent: Intent): Receipt`, `elapse(milliseconds: number): void`, `reset(runId: string): void`, `dispose(): void`. Runtime owns command IDs/sequence and simulation accumulator. Persistence exports `encodeLocalState(state: LocalState): string`, `decodeLocalState(raw: string): LocalState | null`. React context adds `dataMode: 'mock'|'local'|'live'`, `local: LocalRuntime|null`; consumers subscribe with React's existing `useSyncExternalStore`, never copy the world into component state.

- [ ] **Step 1: Write failing lifecycle tests.** `reset_rejects_prior_run` asserts fresh ID, initial facts, empty route/events and rejection of a captured old command; `dispose_stops_notifications` asserts no callbacks after disposal; `stalled_frame_is_bounded` asserts `elapse(10000)` advances <=6 ticks; `recovery_clears_motion` asserts a decoded valid moving snapshot retains inventory but has empty path/pendingUse and zero direction. Also:
  ```ts
  assert.equal(decodeLocalState('{broken'),null);
  assert.equal(decodeLocalState(JSON.stringify({version:99})),null);
  assert.deepEqual(decodeLocalState(encodeLocalState(initialState('saved')))!.player.position,[4.5,0,2.5]);
  ```
  Test nonfinite coordinates, unsupported entity IDs, impossible inventory/ownership, invalid event/receipt arrays and an off-surface saved player: all reject. Storage-failure behavior is a browser assertion in Task 9: the in-memory runtime remains playable with a persistence warning.
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-runtime.test.ts`; expect missing export failure.
- [ ] **Step 3: Implement** the runtime and explicit recursive persistence validation. Save under `darwin.local.ruin_v1`, at most four writes/second and on pagehide; catch quota/security errors. Load on local startup only. On invalid saved data start a fresh run and report the reset. Restore validated position/facts, cancel motion/auto-use, and resume sequence above saved `lastSequence`.
- [ ] **Step 4: Integrate** exact `VITE_DATA_MODE=local` branch in RuntimeProvider; default remains mock, exact live remains HTTP, reject unknown configured values visibly instead of silently enabling another mode. In local mode existing `snapshot/generation/health` are null and `events` is empty; do not show unrelated fixture data. Expose local source through context and set `isMock=true` for backward-safe command disabling. Existing `sendCommand` rejects local use; never sends provisional intents to HTTP. One provider-owned animation-frame scheduler advances simulation in visible tabs, including Inspect; hidden tabs suspend local simulation and clear held direction/pending use, with no wall-clock catch-up on return. Document this local-only suspension distinction.
- [ ] **Step 5: Run** `npm test` and `npm run build`; expect pass, including original shared tests. Update `.env.example` with all three explicit modes and local startup instructions.
- [ ] **Step 6: Commit** named task files with `feat: host resettable local simulation in shared runtime`.

## Task 6: Render the playable world and connect both control methods

**Files:** Create `frontend/src/game/PlayableWorld.tsx`, `ScenarioScene.tsx`, `camera.ts`; modify `frontend/src/App.tsx` and `frontend/src/styles.css`; test `frontend/tests/local-camera.test.ts`.

**Interfaces:** `PlayableWorld({runtime}: {runtime: LocalRuntime})` subscribes to the local state, owns DOM/input lifecycle and renders the Canvas. `ScenarioScene({state,onGroundClick,onUse}: {state:LocalState;onGroundClick:(point:Vec3)=>void;onUse:(entityId:EntityId,action:Action)=>void})` renders that state only. `followTarget(current: Vec3, player: Vec3, dtSeconds: number, reducedMotion: boolean): Vec3` and `cameraZoom(width: number, height: number): number` live in `camera.ts`.

- [ ] **Step 1: Write failing camera tests.** Use fixed angle offset [14,16,14], follow smoothing rate 8/s, target clamped to authored level bounds, and no easing in reduced-motion mode:
  ```ts
  assert.deepEqual(followTarget([0,0,0],[4.5,0,2.5],0,false),[0,0,0]);
  assert.deepEqual(followTarget([0,0,0],[4.5,0,2.5],0.1,true),[4.5,0,2.5]);
  assert.ok(cameraZoom(400,330) < cameraZoom(1200,600));
  assert.ok(Number.isFinite(cameraZoom(0,0)));
  ```
  `follow_is_frame_rate_independent`: one 0.1s update and two 0.05s updates toward the same unclamped target match within 1e-6. `scene_origin_does_not_move`: bridge activation cannot change the world origin/camera target for a stationary player.
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-camera.test.ts`; expect missing-module failure.
- [ ] **Step 3: Implement** camera math: interpolation factor `1-exp(-8*dt)`, zoom `max(12,min(width/20,height/14,55))`, clamp target X to [0,20], Z to [0,15]. Ignore zero-size resize events when assigning projection; retain last valid projection. Reduced motion removes follow easing and idle bob. Build scenario surfaces directly from SCENARIO; never recenter by navigation mean. Camera only follows; it cannot alter the simulation position.
- [ ] **Step 4: Implement** Canvas and controls. Ground raycast uses authored surfaces and sends a destination; non-walkable clicks give “That place is not reachable.” Object handlers stop propagation so a use cannot become a ground click. Keep decorative geometry out of the pick layer; raycast interactions still respect simulation reach/topology. Click/focus the game surface to own keys; send current keyboard direction at 10Hz while held plus immediate keydown/keyup changes. Blur, text focus, visibility loss, Inspect and unmount clear keys and send `suspend-input`. Escape sends cancel. Pointer/keyboard use share one runtime sender. Native DOM action buttons supply a keyboard equivalent to mesh picking. Clean up every listener/timer on unmount; changing viewMode does not recreate the runtime or Canvas.
- [ ] **Step 5: Verify** tests/build, then run `VITE_DATA_MODE=local npm run dev` from frontend with backend stopped. Manually traverse both slopes, click a distant bell/gate/seal, interrupt with WASD and switch Inspect. Expected: no network requests to `/api`, no walls crossed, no hidden auto-use, no duplicate click commands. Save these results in the Task 9 evidence record; do not mark automated camera tests as proof of DOM behavior.
- [ ] **Step 6: Commit** the task files with `feat: render locally playable ruin with dual controls`.

## Task 7: Establish the art reference, HUD and honest monitor handoff

**Files:** Modify `frontend/src/game/ScenarioScene.tsx`, `PlayableWorld.tsx`, `local/scenario.ts`, `frontend/src/styles.css`, `frontend/src/App.tsx`, `frontend/src/evolution/EvolutionMonitor.tsx`, `GoalInput.tsx`; create `frontend/src/game/GameHud.tsx`, `docs/scenarios/ruin-v1.md`.

**Interfaces:** `GameHud({state,onUse,onCancel,onReset}: {state:LocalState;onUse:(id:EntityId,action:Action)=>void;onCancel:()=>void;onReset:()=>void})`. Scene uses SCENARIO's palette and height data. The existing monitor receives local state through runtime context/subscription, not another store; its local branch shows actual local milestones and “No Game Master connected.” React hook order must remain unconditional; extract a small local child component within the existing file if needed.

- [ ] **Step 1: Record the visual acceptance checklist** in `docs/scenarios/ruin-v1.md` before styling: player/route visible in Play and Demo, original readable silhouettes, warm stone/greenery/gold hierarchy, legible contextual controls, no mandatory route arrows, no technical logs covering the game. Initial primitive view fails this art gate; do not invent screenshot-comparison unit tests.
- [ ] **Step 2: Implement the prepared art pass** with original reusable Three geometry groups. Member 1 authors a blue hood/cloak/satchel adventurer, a terracotta dragon with wings/horns/tail, a gold seal/plinth, wooden bell frame, iron gate, modular stone arches and sparse moss. Give the dragon idle/head-turn/distracted poses driven solely by state. No copied assets, external downloads, generated animated creatures or new material/effects dependency. Palette defaults: stone `#9A9C83`, moss `#526B48`, foliage `#355B50`, cloak `#648EB5`, dragon `#B86549`, gold `#D9AF53`, warm light `#FFE1AA`. Roughness 0.85 stone, 0.9 cloth, 0.45 metal; gold metalness 0.65. These are initial art choices to calibrate against the reference, not measured colour matches.
- [ ] **Step 3: Implement lighting and readability.** Use one warm shadow-casting directional light, hemisphere fill, shared materials/geometries, 1024 shadow map and DPR capped at 1.5. No bloom/SSAO/depth-of-field dependency. Build cut-away walls instead of roofs over the player; keep foreground vegetation below important silhouettes. Animate poses in frame callbacks, never React state per decorative frame. Reuse/dispose resources with one scene owner; resetting facts must not allocate another whole set of materials. Expose a DOM error/loading fallback if WebGL fails, preserving reset/help and state; record context-loss recovery behavior in Task 9.
- [ ] **Step 4: Implement HUD and local labels.** Show objective, seal inventory, controls (“WASD / arrows · Click to walk · E to use · Esc to cancel”), reachable action buttons and a focusable Reset scenario button. Reset uses a new `crypto.randomUUID()` run ID. DOM status uses polite live announcements for semantic outcomes, never every tick. Badge: **LOCAL SCENARIO**; GoalInput local copy: **“Goal generation is unavailable in local simulation. Explore using movement and interactions.”** Disable submission without implying movement is disabled. Monitor local branch lists observed milestones and current facts; hide the unrelated mock candidates. Inspect copy explains that the local world continues while the tab is visible. Update App's session/revision line to show local run identity and **local schema 1**, not API contract v1.
- [ ] **Step 5: Verify** `npm test` and `npm run build`; then compare actual screenshots at Play 1440x900, Demo 1440x900 and narrow 500x800 against the checklist. Verify text at browser 200% zoom, keyboard action controls and reduced-motion behavior. Use these viewport sizes as repeatable browser tests, not claims about the Mac's hardware resolution. Save real captures with viewport and date; report gaps honestly.
- [ ] **Step 6: Commit** named task files and actual evidence captures with `feat: establish ruin art direction and accessible local HUD`.

## Task 8: Rehearse a scripted continuation without pretending it is generation

**Files:** Modify `frontend/src/game/local/simulation.ts`, `ScenarioScene.tsx`, `GameHud.tsx`, `PlayableWorld.tsx`; test `frontend/tests/local-continuation.test.ts`.

**Interfaces:** Existing `Intent` variant `rehearse-bridge`; GameHud adds `onRehearse:()=>void`. Task 3 initially rejects this variant as UNAVAILABLE. Here it sets bridge preparing, then activates after 60 simulation ticks. No browser timeout closes over mutable old state. Render the prepared bridge from its reserved footprint, with supports/rails outside walkable clearance. This is a local readiness stand-in, not the real asset API.

- [ ] **Step 1: Write failing continuation tests.** For a state with sealOwned=true and inventory=['seal_1'], dispatch the explicit rehearsal intent:
  ```ts
  const owned = {...initialState('bridge'),sealOwned:true,
    player:{position:[11.5,2,12.5] as Vec3,inventory:['seal_1']},objective:'explore' as const};
  const r = applyCommand(owned,{runId:'bridge',id:'b1',sequence:1,intent:{type:'rehearse-bridge'}});
  assert.equal(r.state.bridge,'preparing');
  assert.equal(advance(r.state,59).bridge,'preparing');
  const active = advance(r.state,60);
  assert.equal(active.bridge,'active');
  assert.equal(active.objective,'cross');
  assert.deepEqual(active.player.inventory,['seal_1']);
  assert.equal(active.dragon,'idle');
  ```
  Add `not_before_pickup`, `duplicate_request_activates_once`, `reset_cannot_activate_previous_bridge`, `reload_preparing_restores_remaining_ticks`, and `far_landing_completes_only_after_arrival` (cell [18,12], one objective.completed event). Walkability stays absent during preparation; activation adds the exact bridge footprint once. Rehearsal retry after active is harmless, without another objective or event.
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-continuation.test.ts`; expect UNAVAILABLE/absent instead of preparing.
- [ ] **Step 3: Implement** rehearsal in simulation and scene/HUD. The control is labelled **“Preview scripted bridge”** and appears after pickup; this development control is not a player A/B choice. Show **SCRIPTED CONTINUATION** throughout. Preserve gate, dragon, player and seal; reject unknown/stale run commands. Use the existing reserved region and no artificial model/build progress cards.
- [ ] **Step 4: Run** continuation/all tests and build; then verify reset/Inspect/reload during preparation in-browser. Expected: no duplicate activation, no invisible walkable gap, same owned seal and readable distinction from AI generation.
- [ ] **Step 5: Commit** named task files with `feat: add labelled scripted continuation rehearsal`.

## Task 9: Prove repeatability and publish the backend/art handoff

**Files:** Create `frontend/tests/local-replay.test.ts`; modify `docs/scenarios/ruin-v1.md`, `frontend/README.md`, `implementation/MEMBER_1_PLAYABLE_WORLD.md`, `tests/INTEGRATION.md`. Capture actual screenshots under `docs/scenarios/evidence/`.

**Interfaces:** Tests consume only `initialState`, `applyCommand`, `advance` and the runtime API already defined. Test helpers remain inside the test file: `runActions(runId: string, intents: Intent[]): LocalState` submits increasing IDs/sequences and advances each accepted route up to 600 ticks, asserting arrival or a named rejection. Do not expose a debug teleport API to production.

- [ ] **Step 1: Write repeatability assertions.** Run each recipe twice with fresh IDs; compare position, inventory, gate, dragon, objective and event types (exclude run IDs/tick timing). Guarded recipe: click [6.5,1.75,9.5], then seal pickup; assert no seal, guard alert and unreachable feedback. Distraction recipe: use bell/ring then seal/pickup; assert one seal, distracted dragon, gate closed. Bypass recipe: use gate/toggle then seal/pickup; assert one seal, gate open, dragon not distracted and route.side_entered. After each, reset and assert exact initial gameplay state. All recipes work without a goal or candidate selection. Replay with both contiguous ticks and six-tick batches; semantic results match.
- [ ] **Step 2: Run** `cd frontend && node --test tests/local-replay.test.ts`. If earlier tasks already satisfy these cases, they may pass immediately; do not break implementation to force a red test. Fix any genuine regression in the owning module and rerun its focused tests.
- [ ] **Step 3: Run browser failure exercises** with local mode/backend stopped: keyboard versus click on both slopes; repeated E/rapid clicks; goal-field typing; focus loss; Inspect during auto-use; reset mid-route/preparation; refresh mid-slope; corrupt/deny sessionStorage; resize hidden Canvas; lose/restore WebGL context. Expected: no invalid movement/duplicate rewards, local recovery messaging, no unexpected goal/API calls, state survives renderer failure, reset remains available. If restoring a context requires reload, display that recovery option and disclose the limitation. Test mock and live startup modes still render their existing scaffold without local simulation or automatic fallback.
- [ ] **Step 4: Record performance and art evidence** on this Mac's laptop screen: actual browser/version, viewport, DPR and power state; warm up 10s, traverse each route for 60s, record frame-time median/p95, draw calls/triangles, and resource counts before/after ten resets. Target local p95 <=33.3ms; report observations, do not invent a pass. The separate >=30FPS during real Blender work remains untested in this slice. Capture spawn/main stairs, gate/side ramp, owned seal and scripted bridge in Play plus one Demo image. Record deviations from the concept and concrete guardrail values supported by tests.
- [ ] **Step 5: Publish Member 2/3 handoff** in `docs/scenarios/ruin-v1.md`: exact scenario coordinates and action scripts; examples of initial/mid-ramp/interrupted/gate-open/seal-owned local states; local event vocabulary; movement rate/expiry/sequence rules; interaction reach and obstruction; persistent distraction; art palette/materials; bridge footprint/height/anchors and tested clearance. Entry anchor [13,2,12.5], exit [16,2,12.5], X-axis span 3m. State that canonical wire names/units/versioning require Member 2 review, fixtures and cross-language parity tests. In the later live adapter, incoming authority replaces local simulation; no uploading local completion, no two active clocks, no old intent survives session switch. List live contract, network recovery, GLB parsing/validation and Darwin/Blender as unfulfilled follow-up gates.
- [ ] **Step 6: Verify** `cd frontend && npm test && npm run build`, then repository `git diff --check`. Update integration statuses only with observed evidence; no full-engine success implied. README startup: `cd frontend && VITE_DATA_MODE=local npm run dev`. Link this plan and scenario rulebook from Member 1's guide.
- [ ] **Step 7: Commit** explicit task files/evidence with `docs: verify local scenario and publish backend handoff`. Keep unrelated slide files out of every commit. Push only when requested.

## Self-review and execution boundaries

- Coverage: layout/three routes/reset (1–3, 5, 9), dual inputs/auto-use (3–6), art/camera/HUD (6–7), local source isolation/refresh (5, 7), honest scripted continuation (8), guardrails and backend handoff (9). Five review-focus cases have owning checks above.
- Interfaces: one local domain, one active runtime; no invented v1 height fields or fake EngineEvents. Follow-up backend implementation must negotiate the provisional types before removing the local-only seam.
- Acceptance distinguishes pure tests, browser checks and actual measurements. Scenario values/art defaults are design proposals until executed and calibrated.
- Explicitly deferred independent subsystems: live elevated backend protocol and parity suite; real asset load/readiness/failure handling; Game Master/Darwin/Blender; full monitor redesign and TTS. No claim that the prepared bridge proves these.
- No implementation, dependency installation, runtime tests, browser gameplay or performance measurement is performed by writing this plan. Review the plan and select execution approach before implementation, as required by the invoked writing-plans skill.
