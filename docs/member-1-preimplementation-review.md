# Member 1 — pre-implementation review

Reviewed 5 December 2026 against the current frontend, Python/TypeScript contracts, PRD 3.4 and all relevant member handoffs. This is a planning record, not a completed implementation or replacement API specification. The subsequent [scenario-first plan](authored-scenario-and-generation-guardrails.md) updates the product guides and delivery order. Executable contracts still describe the earlier movement model; revise them together before live integration.

## Decisions confirmed with the user

| Topic | Confirmed direction |
|---|---|
| Visuals | Real 3D, with the TUNIC-inspired original art direction already selected. |
| Traversal | Walkable stairs and slopes to higher areas. The selected option does not include overlapping walkable floors or walking underneath the same bridge/platform. |
| Controls | Both keyboard movement and click-to-move. |
| Object clicks | Walk to a valid nearby location, then interact if the target is still usable. |
| Dragon | Notices and blocks its guarded route; distraction or another path bypasses it. No combat. |
| Camera | Fixed angled view that gently follows the player and keeps nearby routes visible. |
| Initial target | This Mac, using its laptop screen for now. Browser was not specified; installed Chrome is a proposed first test browser. Exact hardware specifications and sustained performance are unverified. |
| Delivery priority | User explicitly chose an ambitious version without a time-limit constraint. Preserve the confirmed movement and visual goals; use correctness gates instead of the earlier timed checkpoints. Team experience remains unspecified. |

Existing scope remains a starting ruin and one playable generated continuation, optional goal text, internal candidate proposals, and a separate Evolution Monitor surface. Neither control style requires A/B selection. Generated mechanics remain bounded; visual resemblance does not imply Zelda's full physics or TUNIC's combat.

Engineering recommendations below are proposals, not additional user approvals. In particular, interruption priority, guard rules and the exact API representation still need to be made explicit in the team contract.

## Why the old plan cannot be implemented unchanged

At the time of this audit, the [Member 1 guide](../implementation/MEMBER_1_PLAYABLE_WORLD.md) specified a flat X/Z grid, click-to-move and blocking further spatial actions until a whole route finishes. The current scaffold contract in the [shared guide](../implementation/SHARED_CONTRACT_AND_INTEGRATION.md) still records those semantics. `contracts/types.ts:34–37` defines a player cell, sets of walkable/blocked cells and a timed path containing only cells. The command union at line 87 has no stop, direction input or route interruption.

The new direction needs both elevation-aware navigation and interruptible movement. Giving models a Y coordinate is insufficient: the player must follow the surface, collision must reject cliff edges, click routes must use actual stair/ramp connections, and refresh must recover the same in-flight position. A new key handler issuing the old destination command every frame would create conflicts and poor movement.

Suggested minimum architecture:

```mermaid
flowchart LR
  K[Keyboard direction] --> I[One movement controller]
  C[Ground click] --> I
  O[Object click] --> I
  I --> B[Backend validates movement and interactions]
  B --> S[Authoritative state and events]
  S --> G[3D game and movement reconciliation]
  S --> M[Evolution Monitor]
  S --> D[Darwin reacts to committed milestones]
```

The frontend can predict presentation for responsiveness. It cannot predict successful pickups, opened gates, new navigation or completed objectives as truth. Both input methods use the same surface and obstacle rules. Use a bounded character controller for walking; no jumping, rigid-body simulation or general physics sandbox is required by these choices.

## Source findings in the current scaffold

These are verified code paths or static failure scenarios, not browser-reproduced live gameplay bugs. The current backend intentionally does not implement gameplay.

| Finding | Evidence | Consequence and intended correction |
|---|---|---|
| Scene shifts when walkable cells change | `frontend/src/game/WorldPreview.tsx:6–16` derives world offset from their mean | Opening a gate or activating a bridge changes every object's displayed position. Keep world coordinates stable; follow the player with the camera. |
| Startup failure has no recovery action | `frontend/src/shared/runtime.tsx:123–138` | A backend unavailable at startup leaves the client offline until reload. Retry startup with the same creation command ID; expose a useful connection state. |
| A failed snapshot refresh has no retry | `runtime.tsx:73–90` | The SSE cursor advances, but a failed final HTTP refresh can leave the world stale indefinitely. Retry reconciliation without issuing gameplay commands again. |
| Old-generation events can replace the displayed generation | `runtime.tsx:66–70,85–90` | Request-order protection is not generation relevance. Separate current/selected generation identity from fetching historical job records with Member 4. |
| HTTP data is mostly trusted via type assertions | `frontend/src/shared/api.ts:20–33` | Invalid successful data can reach rendering. Validate consumed boundary data, especially IDs, cells, finite coordinates and manifests. Return usable errors for non-JSON failures. |
| Malformed SSE events can be skipped permanently | `api.ts:55–76`, `runtime.tsx:85–88` | A later valid event advances the cursor past a rejected event. Resynchronize from a snapshot instead of claiming the world is current. |
| An ambiguous goal retry gets a new command ID | `frontend/src/evolution/GoalInput.tsx:15–19` | A lost response after acceptance can duplicate intent. Shared command handling must retain the same ID/body for an uncertain-delivery retry. |
| Rendering does not yet account for carried seal ownership | `WorldPreview.tsx:20–24` | Once live pickup is added, the seal could remain visible on the plinth. World visibility and inventory must derive from authoritative ownership. |

`backend/app/main.py:93–113` returns NOT_IMPLEMENTED for gameplay and readiness callbacks. `WorldPreview` is a stationary primitive preview, with no movement handlers or GLB lifecycle. The demo fixture contains neither the new discovery sequence nor an actual exported GLB. These are missing implementation, not evidence that completed gameplay failed.

## Movement and input contracts to settle with Member 2

| Failure scenario | Recommended rule and acceptance check |
|---|---|
| Keyboard fights an existing click route | Keyboard direction takes over immediately and cancels both the route and any pending automatic interaction. Delayed route responses cannot revive cancelled intent. Test click, press key, release, then deliver the old response. |
| Character moves forever after losing focus | Clear local held input on blur, hidden tab, Inspect mode and editing focus; backend movement input expires without refresh. Distinguish stopping keyboard intent from an already accepted click route continuing in Inspect, as the current mode contract requires. |
| OS key repeat changes movement speed | Track pressed keys, rather than treating every keydown as a new movement step. Normalize diagonal direction so it is not faster. Make keyboard directions relative to the fixed camera orientation. |
| Hundreds of move requests or 409 conflicts | Do not send a request per rendered frame. Agree bounded input cadence, monotonically ordered input IDs and latest-input semantics. Avoid using each continuous position update as a conflicting global world edit; define movement sequence versus gameplay/topology revision. |
| Stairs look right but feet float or clip | Define surface height/slope, allowed connections and player clearance, not just endpoint heights. Use the same interpolation and traversal limits for click paths, keyboard movement and server validation. Test ramp bottom/top and stair transitions. |
| Character climbs a cliff or cuts across a stair edge | One surface per ground position does not make every neighboring surface connected. Explicitly validate height transition, slope, edge connectivity and the player's footprint. Keep obstacle clearance consistent with the visible character. |
| Animation cuts diagonally through walls | Render the actual approved path segments; do not smooth corners outside safe clearance. Click pathfinding and direct movement collision must agree. |
| Collision passes through thin obstacles at low FPS | Use bounded simulation steps or swept movement checks; never rely only on the rendered end position. Test frame stalls and fast diagonal approach. |
| Movement becomes jittery during network delays | Define local visual prediction, server correction and stale/out-of-order input handling. Reconcile gently where safe, but correct invalid positions; never let visual prediction trigger story milestones. |
| Refresh restarts movement or grants early arrival | Choose one authoritative current position and define its relationship to cell/entity position and path progress. Include enough timing information to resume. Objectives and interactions use authoritative arrival, never the animation callback. |
| Clock skew or tab suspension distorts travel | Agree server-time calibration, elapsed-time interpolation and recovery on resume. Do not advance a fixed distance per rendered frame. |
| Door closes or new asset blocks someone in transit | Server rejects/defers a conflicting topology update or applies an explicit safe-stop rule. Check occupied/reserved paths, not only the last settled cell. Do not remove support beneath the player. |
| A clicked location is unreachable | Show an immediate destination cue, then a clear unreachable/blocked result. Do not silently teleport, choose a different destination or hang forever. |
| UI click also moves the character | Separate HUD and gameplay input; entity picking consumes the click before ground picking. Ignore decorative meshes for navigation picking. Suppress gameplay shortcuts in inputs, dashboard and mode selector. |

React Three Fiber delivers pointer events to multiple intersected objects unless propagation is stopped; picking priority must be intentional. See [R3F events](https://r3f.docs.pmnd.rs/api/events). Animated presentation should use frame updates without routing each frame through React state; see [R3F performance guidance](https://r3f.docs.pmnd.rs/advanced/pitfalls).

## Automatic interaction, guard and story rules

| Failure scenario | Recommended rule and acceptance check |
|---|---|
| Clicking a lever routes into its solid mesh | Choose a reachable approach position from which the interaction is permitted. Do not pathfind to the object's visual centre. If none exists, show why it cannot be reached. |
| Player activates a lever through a wall | Define distance, height and obstruction rules. Euclidean closeness alone is insufficient. Current interaction records have no shared reach/enabled/reason information; agree how the client obtains prompt eligibility. Server always rechecks. |
| Auto-use fires after the player changes their mind | Tie the pending interaction to one target ID and movement intent. Cancel on manual movement/new selection/session change. At arrival revalidate target, ownership and current state; do not use whatever happens to occupy that position. |
| Hidden game submits a new interaction in Inspect | An accepted click route can continue, but entering Inspect cancels an auto-use that has not yet been submitted. An already submitted action resolves normally. Returning to Play requires a fresh valid interaction intent. |
| Target disappears or gate changes during approach | Resolve against the newest state. Explain failure without repeatedly sending the old command or silently selecting a replacement object. |
| Accepted HTTP request appears as completed gameplay | Distinguish sending, accepted, committed, rejected and uncertain delivery. A 202 receipt does not grant the item or open the gate. Handle lost responses using the same idempotency ID/body. |
| Stale revision leads to unintended automatic action | Refresh, reassess and preserve only valid current intent. Do not blindly replay an interaction against a changed world. Match delayed rejections to their command ID. |
| Dragon is decorative and direct pickup makes all routes meaningless | Define the actual guarded approach and its feedback. The undistracted dragon prevents that approach; distraction changes a concrete traversal condition. Avoid combat/chase scope. |
| Dragon blocks every solution, including the alternate path | Guard a specific approach, not all seal ownership checks. Traversing the alternate passage must permit pickup with `dragon.alive=true` and `dragon.distracted=false`. |
| Distraction expires while player is crossing | First-slice recommendation: distraction lasts through this encounter. Timed distraction would require explicit deadlines and safe behavior at expiry; do not add an invisible timer casually. This recommendation is not yet a user-confirmed rule. |
| Multiple independent gates share one state | Current Facts has one `door.open`. Keep one consequential gate initially, or add per-entity state before additional gates. No local-only door state. |
| Player expects free object placement | Current `place` action specifies an authored destination. Display valid placement targets; arbitrary dragging/building is outside the agreed mechanics. |
| Every step restarts Darwin | Trigger only on persisted meaningful outcomes, with deduplication/coalescing. New movement telemetry must not become model calls or flood the monitor's meaningful event history. |
| New storyline repeats the completed seal objective | Generate from actual inventory, route and surviving dragon. A continuation needs a new playable objective and world consequence, not just new text. Preserve existing achievements. |

Illustrative continuation, not a scripted required outcome: after the player obtains the seal through the gate, Darwin proposes a reachable new destination in the adjoining ruin and selects a bridge-based crossing to it. The generated objective, placement and dialogue must derive from the actual resulting state; the example is not a hardcoded “drain ending.” A bell-only continuation likewise needs an observable supported effect, not decorative sound.

## Asset activation and recovery

1. Reconcile manifests from initial/recovered snapshots AND new events. Startup already starts SSE after the snapshot cursor; an earlier `asset.ready` will not be replayed just because the browser refreshed.
2. Keep loading and acknowledgment outside canvas visibility. Inspect must not pause the job or prevent the hidden client from preparing an asset.
3. Key work by session, job, generation and asset identity. Recheck relevance after every asynchronous stage; obsolete loaded assets never become active merely because loading finished late.
4. Report readiness only after actual parse and required dependency validation. Agree a self-contained GLB policy and supported materials/extensions with Member 3; avoid surprise external texture/decoder dependencies. Validate actual bytes/hash and finite bounds against the manifest.
5. Apply local-to-world transform once. Existing bounds/anchors are local, while navigation and collision data are world-space as described in `contracts/README.md`. A bridge's supporting deck must not also block its own route. New elevations require a shared walkable-surface representation for generated bridges too.
6. Only backend activation changes authoritative navigation and objective state. A loaded mesh is not permission to cross.
7. On a cold reload, active navigation may arrive before its mesh. Show honest loading and suppress new movement into unready content; preserve committed state and reconcile any existing movement. Never invent a rollback or draw an apparently empty walkable chasm.
8. Readiness callbacks must be idempotent. Distinguish a lost acknowledgment response from an asset parse failure; refreshing must not create another build or activate twice.
9. A broken asset must fail inside its own loader/error boundary, preserving the rest of the game. It must not blank the whole Canvas.
10. Give one owner responsibility for cached scenes and GPU resources. Disposing a stale scene must not destroy geometry/materials still used by an active one. Bound retired asset retention without deleting active support or historical state.
11. Handle WebGL context loss with visible recovery/loading state. Backend activation alone cannot prove this browser currently displays the asset correctly.

See [Three.js resource disposal](https://threejs.org/manual/en/how-to-dispose-of-objects.html) and [GLTFLoader](https://threejs.org/docs/pages/GLTFLoader.html). Parsing, GPU readiness and gameplay validity are distinct checks.

## Visual and camera concerns

- Camera follows presentation position while preserving the selected angle. Keep its target independent of changes to the walkability set. Use frame-rate-independent easing, bounded look-ahead and level bounds; avoid camera shake or excessive motion.
- Refit to the actual game-panel size in Play and Demo, and recover correctly after Inspect hides it. A fixed zoom that works on the full laptop screen can crop the player or staircase in the split view.
- Resolve wall/roof occlusion with deliberately cut-away scenery or a small controlled fade policy. Do not hide the player behind the scene in pursuit of matching concept art. Check interaction targeting after visual occluders change.
- Match generated and prepared assets in metre scale, up-axis, colour roles and material response. Test an asymmetric marker and one real bridge; a cube does not expose all axis errors.
- Start with shared simple materials and restrained lighting. Profile repeated geometry, shadows, pixel ratio and loading spikes before adding bloom/fog layers. The concept is not a frame-time benchmark.
- UI remains DOM-based, with keyboard focus, readable contrast, contextual labels and captions. Do not make route meaning depend only on colour. Account for reduced-motion preference in camera/arrival effects.
- Prepared character/dragon models and animation clips need an explicit owner and provenance. None are supplied by the existing preview. Establish primitives for functional validation, then original/licensed assets; do not make Member 3's live builder responsible for generating animated creatures.

## Cross-member scope that must change before implementation

| Owner | Required agreement/change |
|---|---|
| Member 1 | Both-control movement controller, input cancellation, automatic approach/use, height-aware rendering and picking, following camera, recovery/asset lifecycle. Update the guide's flat-grid, fixed-framing and traversal-lock instructions. |
| Member 2 | Authoritative height/connection/collision data, interruptible input semantics, movement timing/sequence/revision policy, interaction eligibility and guard behavior, durable outcomes and snapshot recovery. |
| Member 3 | Explicit elevated bridge surface/anchor conventions compatible with the revised navigation; prepared/generated visual consistency. Live vocabulary remains bridge/bell unless all consumers are extended. |
| Member 4 | Selected/current versus historical generation, meaningful event display, input focus and shared captions. High-rate motion must not drown out causal evidence. |
| Shared artifacts | Python models, exported schema/OpenAPI, TypeScript types, API/store callers, fixtures, contract tests, integration checks, PRD and affected member guides. Update together when fields change. |

Two existing documentation inconsistencies also need correction: PRD section 7 lists walls/signs/chests although `AssetSpec` only supports bridge/bell; the PRD preservation rule and current-plus-one-continuation resource limit need an explicit distinction between persistent world truth and rendered resources. For the first demonstration, retain the starting ruin and one adjoining continuation; do not silently delete an old route underneath the player.

## Proposed implementation gates after planning

1. Agree the revised movement/navigation contract and example snapshots, including on-slope position, interrupted click route and auto-use cancellation. Resolve ownership before four members build against different assumptions.
2. Build a plain 3D test area with one ramp/stair, wall, gate and pickup. Prove keyboard, click routes, transitions and authoritative corrections first with a labelled local simulator, then replay the same checks with deterministic backend endpoints before AI. Establish the art direction alongside the authored scenario.
3. Prove the prepared dragon encounter and alternate passage. Establish that the guarded approach blocks, distraction works, and bypass pickup succeeds without distraction or goal text.
4. Prove one real asset import and complete snapshot-driven readiness/activation recovery, including refresh and Inspect mode.
5. Prove consequence-driven next-story generation and suppression of late obsolete builds. Maintain one serial builder operation.
6. Verify the authored art/camera/HUD with live generated content, then measure the actual laptop scene during a real build. Retain PRD's unverified ≥30 FPS target; do not promise concept-level detail before measurement.

## Required failure exercises

- Hold two movement keys, release outside the window, focus the goal input, switch Inspect and return: no stuck or unintended movement.
- Click a route, interrupt with keyboard, then deliver the old route response: no snap-back or resumed old interaction.
- Click a distant object, then change target or remove its eligibility: no wrong-target or through-wall action.
- Ascend/descend stairs and ramps, approach their side edges, resize the canvas and refresh halfway: consistent height and valid collision.
- Delay/drop/duplicate movement and interaction messages; lose an accepted response: ordered intent and one committed effect.
- Deny an interaction, change world revision, or close a gate mid-approach: useful feedback and no unauthorized success.
- Collect the seal via the alternate route with an undistracted living dragon: preserve item ownership and supersede obsolete retrieval work.
- Return a superseded GLB late; refresh before/after readiness and activation: no stale activation or missing recovery.
- Cold-load an already active bridge; fail its GLB parse; hide the canvas during preload: no invisible traversal or whole-scene failure.
- Fail the first API connection and a later snapshot request while SSE stays open: recover without reload or duplicate session creation.
- Deliver a malformed event and an old-generation event after a newer generation: resynchronize and preserve correct monitor selection.
- Run repeated asset replacements while preserving shared resources; measure frame time and retained resources during a real Blender job.

## Verification performed for this review

Read the relevant implementation/source/contracts and official rendering documentation. Ran `npm test` in `frontend`: all four existing helper tests passed. Those tests cover view preference, snapshot ordering, event deduplication and basic event envelopes; they do not exercise movement, assets or live recovery.

No gameplay code or existing product guide was changed by this review. No live gameplay, Blender build, visual comparison or FPS benchmark was run. This review identifies known and foreseeable failure cases; implementation and failure-injection testing can reveal additional ones. No commit or push was performed.
