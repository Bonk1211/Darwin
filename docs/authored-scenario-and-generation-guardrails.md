# Authored scenario first; generated continuation second

> **Current rendering decision:** Geometry is fully Three.js. Follow the [two-dev plan](superpowers/plans/2026-12-05-two-dev-backend-handoff.md) and [scene design](superpowers/specs/2026-12-05-supabase-backend-design.md) for procedural templates, Supabase Postgres and activation. Older file-build/asset-delivery directions below are superseded; preserve the authored gameplay and art requirements.


Agreed direction, 5 December 2026. This is an implementation plan, not a claim that the playable scenario or revised API already exists. Member 1 can build independently of the Game Master/Director, Darwin selection and Blender services. The authored starting world establishes the rules that generated continuations must respect.

## Ownership and delivery sequence

1. **Member 1: authored playable slice.** Build a resettable ruin with real 3D stairs/slopes, keyboard and click-to-move, automatic approach-before-interaction, a gently following fixed-angle camera, and a noncombat dragon. Establish the visual direction while building this slice; do not defer art decisions until AI integration. Use the existing R3F/Three stack and shared state boundary.
2. **Members 1 + 2: agree the interface early.** Publish example initial, moving, gate-open and seal-owned states plus command/error/event examples. Define elevation, interruption, ordering, interaction range and movement expiry before freezing the wire schema. Member 1 may prototype the controller meanwhile; provisional local fields are not a published API. Member 2 owns canonical contracts, backend rules and schema exports.
3. **Parallel work.** Member 2 implements deterministic gameplay endpoints before generation. Member 3 builds matching bridge/bell templates against Member 1's art and placement specification. Member 4 builds the separate monitor surface against labelled scenario traces.
4. **Connect deterministic backend.** Replace the local simulation at the shared API/state boundary, keeping the scene, HUD and input controller. Replay the same action sequences against live commands, snapshots and events. Verify authority, rejection, reconnect and refresh before enabling AI.
5. **Connect generation.** Replace the explicitly scripted sample continuation with a real consequence-driven proposal, selection, export and activation. Reuse the same loader and gameplay rules. Passing the authored scenario proves gameplay; it does not prove generated storytelling.

There is no fixed time cap. These are correctness gates, not permission to reduce the confirmed controls or visual goals.

## Repeatable starting scenario

Use one versioned authored layout with fixed spawn, entities, interactions, terrain, blockers and initial facts. One walkable surface per ground position may vary in height; stairs and ramps must have valid connections. No overlapping floors, jumping, climbing or combat in this slice.

| Run | Player actions | Expected result |
|---|---|---|
| Guarded route | Approach the seal through the dragon's guarded approach | Dragon notices and blocks; player can retreat and choose another route. No damage or forced reset. |
| Distraction | Use the prepared bell, then take the guarded approach | The defined distraction rule opens a valid opportunity; seal pickup succeeds only within range. Specify the rule explicitly in scenario data, not an animation callback. |
| Discovered route | Explore side passage, open gate, ascend/descend its authored connections and collect seal | Works without bell, goal text or choosing a candidate. Seal is owned and dragon remains alive. |
| Continuation rehearsal | After pickup, deliver a labelled scripted sample bridge/bell continuation | Exercise manifest loading, readiness and activation. An identical live run later must use actual generated output. |
| Input/failure run | Interrupt a click route with keys; change target; blur; close a gate; deliver delayed/duplicate responses | No stuck movement, stale auto-use, wall crossing or duplicate pickup. |

Reset restores spawn, gate, dragon, inventory, objective, timers, pending routes/interactions and local event history. Give each run a fresh session/run identity so late responses from the previous run cannot apply. In live mode use a fresh session instead of rewriting an existing session's history. Record actions and expected facts per checkpoint; do not depend on identical frame timings. Dragon alert/distraction timings are explicit scenario parameters to settle with Member 2.

## Local simulation and live authority

The local simulator is a development substitute for the backend, visibly labelled **LOCAL SCENARIO / SCRIPTED CONTINUATION**. It consumes agreed command shapes and produces the same snapshot/event shapes through the existing shared runtime boundary. Keep one active source of truth and one game store; do not maintain independent world state inside mesh components or build a second frontend.

Use a small deterministic simulator rather than a second Director, model client or general-purpose game engine. Share scenario data and expected outcomes across frontend/backend tests; Member 2 still enforces all rules server-side. Local success cannot authorize live facts. Switching to live starts or loads an authoritative session; never upload local completion as trusted state. Live API failure shows disconnected state, never silently falls back to simulated success.

The current immutable MOCK fixture and destination-only movement contract are insufficient for this plan. New navigation/input fields must reach Python models, TypeScript types, generated schemas/OpenAPI, fixtures, API callers and tests together. Agree bounded keyboard input cadence, cancellation/ordering, surface height and arrival/range semantics; do not issue one HTTP command per rendered frame.

## Member 1's art and gameplay rulebook

Member 1 owns the visual direction, working with Member 3 on exportable assets and Member 2 on enforceable constraints. Deliver a versioned scenario pack: layout/navigation, stable IDs, initial state, action scripts with expected outcomes, real browser screenshots, a material palette and asset placement examples. Keep this pack in repository data/docs, not only in a slide or prompt.

| Guardrail | Required specification and enforcement |
|---|---|
| Visual identity | Original TUNIC-inspired forms: blue adventurer, terracotta dragon, mossy stone, muted greenery, warm light and gold objective accents. Record material colours and roughness from the playable reference scene. No copying commercial game assets. |
| Camera/readability | Fixed angled camera gently follows the player. Check Play and smaller Demo panels on this Mac's laptop screen. Foreground props cannot hide the player or essential route cues; interactable silhouettes and HUD remain readable. |
| Coordinates and traversal | Metres, Y-up, fixed world origin; publish surface heights/connections, maximum supported slope/step, character clearance and interaction reach from tested controller behaviour. No unmeasured numbers presented as validated limits. |
| Asset placement | Define allowed sockets/regions, dimensions, anchors, clearance, bounds and blockers. Generated geometry cannot intersect player support, obstruct every exit or overwrite existing state. Collision metadata and visible walking surfaces must agree. |
| Supported mechanics | Walk, inspect, supported pickup/place/switch and sound distraction. Generated templates are bridge/bell; new mechanics require coordinated implementation and tests before the agent can select them. Decoration never grants new mechanics. |
| Continuity | Keep owned items, opened routes and surviving characters. Reject already-completed objectives and obsolete jobs. Prepare an adjoining continuation space; never remove terrain under the player. |
| Performance | Measure draw calls, geometry, textures, file sizes and frame times on the laptop, then publish numeric budgets with Member 3. Initial target remains at least 30 FPS during a real build, unverified until measured. |

These guardrails must become validated schema/template constraints and backend activation checks, not just prose in the agent prompt. Member 3 validates exported assets; Member 1 validates browser loading/readability; Member 2 validates legal effects, placement and current world dependencies. Invalid output leaves the current scene usable and records the reason in Member 4's monitor.

## Acceptance evidence

First show three repeatable playable routes with reset and no AI dependency. Then run the same scripts with the deterministic backend and compare resulting facts/events. Finally prove a real new continuation from committed consequences, including stale output rejection and reload recovery. Label local, scripted and live evidence separately. The authored route may be anticipated by the designer; only actual proposals determine whether it was outside Darwin's current plans.
