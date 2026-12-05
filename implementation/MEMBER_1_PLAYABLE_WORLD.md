# Member 1 — Playable world and frontend integration

Read the [latest PRD](../MVP_PRD_Offscript.md), then the [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md). Your outcome: a judge can move through the starting encounter, leave it, and use a newly activated structure without restarting the game.

## Authored scenario first — current build direction

Build the [repeatable authored scenario and generation guardrails](../docs/authored-scenario-and-generation-guardrails.md) before waiting for the Game Master agent. You own the playable art reference and scenario pack. A labelled local simulator lets controls, exploration and presentation proceed while Member 2 builds the endpoints. Later connect the same game through its shared runtime boundary; never pass simulated success off as live authority.

Confirmed scope: real 3D stairs/slopes, both keyboard and click-to-move, walk-near-then-use object clicks, a noncombat blocking dragon, and a gently following fixed-angle camera. Target this Mac's laptop screen. Use correctness gates without a time cap. The existing flat destination-only contract needs a coordinated revision, not a key handler bolted onto it.


Run the completed local slice from the repository root with `cd frontend && VITE_DATA_MODE=local npm run dev`. The [implementation plan](../docs/superpowers/plans/2026-12-05-member-1-local-playable-scenario.md) describes the slice and its acceptance gates. The [ruin scenario rulebook](../docs/scenarios/ruin-v1.md) records exact routes, local state examples, art and placement constraints, and browser evidence. Live movement and the asset handshake remain integration work.

## Deliverable and display-mode ownership

You own **Deliverable 1: Playable Game Frontend**, plus the shell that presents it alongside **Deliverable 2: Game Logic Evolution Dashboard**, owned by Member 4.

Implement `ViewMode = 'play' | 'inspect' | 'demo'`, `viewMode` and `setViewMode` exactly as the [shared view contract](SHARED_CONTRACT_AND_INTEGRATION.md) specifies. Default to Demo; persist a validated sessionStorage preference. Play gives the game full width, Inspect gives Member 4's dashboard full width, and Demo uses a 2:1 split or narrow-width stack. Keep player goal input available in Play through a shared control supplied with Member 4.

Own the accessible mode selector, focus/input routing, renderer resize and preserved game instance. Switching is not a restart or pause: Inspect blocks new game input while existing actions and backend work continue. Keep asset loading and readiness acknowledgment independent of canvas visibility. Never recreate the session/store/SSE connection or trigger new generation on a switch. Member 4 supplies the dashboard and shared narration/captions, with playback state above the layout.

## Player-discovered path responsibility

The player explores situations and uses supported mechanics; do not render candidate A/B selection buttons or require “choose neither.” Build at least one prepared, discoverable passage/gate that can bypass the current proposals. Give it actual walkable cells, stable entity/interaction IDs and readable environmental cues. Never invent movement permissions locally or turn a collision exploit into a story success.

Send ordinary `move`/`interact` commands. Member 2 derives traversal milestones and consequences from accepted state; no client “unexpected path succeeded” flag is authoritative. Goal text is optional. Keep valid existing routes usable while the engine plans/builds, and never funnel the player back because they ignored its plan.

With Member 2 prove: explore the alternate passage → open gate → collect seal → automatic next-storyline generation, without submitting a goal. Keep the seal owned and dragon alive after refresh. If an obsolete retrieval asset arrives later, discard its preload; a newly selected continuation activates only through the existing handshake.

## TUNIC-inspired game presentation and Zelda-like freedom

Use [game frontend concept v1](../docs/concepts/game-frontend-v1.md) as the shared art reference. Review its [full-resolution frame](../docs/concepts/game-frontend-v1.png) with Member 3 before building the scene.

![Game-only art reference: stylised ruin, dragon, seal and alternate gated passage](../docs/concepts/game-frontend-v1.png)

This is generated concept art, not a runtime screenshot or validated level map. Match its visual hierarchy, palette and mood; simplify its detail for the browser. Keep the PRD's fixed angled camera even though the illustration has a more perspective-like composition.

Build the PRD 3.4 fixed angled/isometric camera and compact stylised ruin: original small adventurer, prepared dragon, gold seal, mossy stone and a readable alternate drainage passage. Keep silhouettes, ground contact, scale and interaction targets clear; make foreground occlusion recoverable. Coordinate generated-asset materials/dimensions with Member 3. No free-camera, climbing, jumping or combat-system expansion is implied.

Keep the game HUD compact: objective, inventory, contextual interaction prompt, optional goal input and captions. Candidate cards and technical generation logs stay in Member 4's monitor. The game-only concept frame represents full-width Play; it is not a separate application implementation.

Implement freedom through existing authoritative move/inspect/pickup/place/switch/sound interactions. A valid object interaction must work regardless of Darwin's proposal, provided state/range/ownership rules permit it. Use environmental cues to support route discovery without a forced A/B menu. Test a supported alternate action sequence, camera readability at narrow and presentation widths, and consistent asset appearance before adding visual effects.

### Translate the frame into frontend work

| Reference detail | Implementation task |
|---|---|
| Angled view of a compact ruin | Start with the existing React Three Fiber orthographic camera. Gently follow the player, keeping nearby routes visible; resize without resetting the camera or session. |
| Mossy stone, warm sunlight and soft ground contact | Use shared muted stone/green materials, one warm directional light and restrained fill. Add selective shadows within the measured frame budget; avoid a new effects dependency for the initial look. |
| Small blue-cloaked adventurer, terracotta dragon, gold seal | Use original prepared assets with distinct silhouettes and these colour roles. Keep the player and interactable objects readable against the terrain. |
| Main stairs and a gated side passage | Block out real connected navigation first, then dress it with modular stone geometry. Implement walkable stairs/slopes with surface heights and valid connections agreed with Member 2. The current flat contract must be revised; do not flatten the confirmed elevated layout. No overlapping walkable floors at the same ground position. |
| Bell, lever and passage cues | Give supported objects stable entity IDs, hover/focus feedback and contextual prompts. Show an interaction prompt only when current state/range rules permit use; do not copy the illustration's distant prompt literally. |
| Mist, vegetation and water | Begin with lightweight background atmosphere and decorative surfaces. Keep vegetation out of important sightlines and mark non-walkable water consistently; no water simulation or swimming mechanic is implied. |
| Compact translucent HUD | Build objective, inventory and prompts as accessible React/CSS overlays, not text baked into the canvas. Preserve keyboard focus, contrast, responsive spacing, captions and optional goal input. Keep monitor diagnostics on the monitor surface. |

Review a real browser screenshot beside the concept after the prepared-world pass: check camera framing, colour roles, player visibility, route cues and HUD hierarchy. Repeat in full-width Play and the smaller Demo game panel. Test that the discovered route actually works, then measure FPS during a real build; visual similarity alone is not acceptance.

## Ownership

Own `frontend/src/game/`, the React app shell, frontend dependency/lock files, `frontend/src/shared/` API client and state store, Vite proxy and GLB lifecycle. Member 4 owns the Evolution Monitor components mounted beside your canvas. Agree component props before working separately.

Use React/Vite/TypeScript, React Three Fiber/Three.js. One app, one snapshot store, one SSE connection. No independent game truth in local React components. No first-person combat, jumping, physics sandbox or extra UI framework for the demo.

## Build tasks in order

1. **Scenario and interface examples.** Define the resettable layout, initial facts, stable IDs and repeatable action scripts with Member 2. Agree revised elevation/input semantics and publish example snapshots/events. Keep the persistent shell and one shared state boundary. Verify Member 3's asymmetric GLB early.
2. **Independent playable slice.** Use a labelled local simulator to build both controls, interruptible routes, stairs/slopes, automatic approach/use and the blocking dragon. Prove guarded, distracted and discovered-route runs. Keep gameplay rules out of visual animation callbacks.
3. **Art reference and guardrails.** Apply the concept's palette, original prepared characters, gentle camera follow and compact HUD. Deliver browser screenshots, material/scale rules, tested clearance and placement constraints to Members 2/3. Measure proposed asset budgets on the laptop; keep measurements distinct from targets.
4. **Deterministic live backend.** Connect the same input/scene through the shared API runtime. Prove the same action scripts with authoritative movement and interactions, uncertain-command retries, snapshot/SSE reconciliation and refresh. No model is required for this gate.
5. **Asset rehearsal.** Use a clearly scripted sample continuation to exercise manifest preload, loaded/failed acknowledgment and backend activation. Reconcile jobs/assets from snapshots on startup and reconnect, not only from `asset.ready`. Discard stale preloads and retain the current playable scene on failure.
6. **Live generation.** Replace scripted continuation with actual generation from committed outcomes. Prove discovery without text input, inherited seal ownership, real next-beat activation and stale output rejection. The monitor must distinguish scripted rehearsals from live output.
7. **Integrated verification.** Exercise interrupted controls, focus loss, changed interaction eligibility, rejected commands and failed assets. Measure frame time during a real build in Play/Demo on the laptop. Dispose unused resources without destroying shared assets still in use.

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

## Approved local presentation — 5 December 2026

Use the [runtime review and actual captures](../docs/scenarios/tunic-view-review.md) as the implementation reference. Actual TUNIC screenshots guide composition; the user-approved runtime contact sheet fixes camera framing. The generated concept is mood reference only, not a navigation map or camera specification.

- Fixed orthographic offset `[14,14,14]`, look-at lift 0.35 m, no X/Z bias; zoom `max(12,min(width/14,height/11,72))`, exponential follow rate 8. No free rotation.
- Pale, low-contrast stone slabs, cooler greenery, irregular connected ravine ledges, lowered background ruins and a sheltered seal sanctuary. Keep clues readable; use original procedural art.
- `SceneArtProvider` owns shared geometry/materials; instanced meshes dispose their own instance resources. `VisualOccluder` owns cloned materials, restores/disposes them on cleanup, and fades foreground art to 0.18 when either head/torso sightline intersects its bounds. Fading disables depth writes, never changes collision or interaction eligibility.
- Avatar facing/stride derive from authoritative displacement once per simulation tick. Reduced motion suppresses stride. Dragon head looks at the bell when distracted and main threshold when alert. No combat mechanics.
- Preserve keyboard, click-to-approach/use, nearby E action and compact status/inventory. Local mode has no goal form; mock/live retain theirs. Scripted bridge continuation remains explicitly labelled.
- DPR capped at 1.5, 2048-pixel shadow map, no new dependency or backend contract. Measure the scene on the demo Mac; do not infer performance from concept art.

Run `VITE_DATA_MODE=local npm --prefix frontend run dev` from the repository root; open the printed local URL. `npm --prefix frontend test` and `npm --prefix frontend run build` verify the slice. Backend integration remains separate; local save facts are not trusted server facts.
