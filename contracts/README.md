# Shared contracts v2 (draft)

Member 2 owns `backend/app/contracts.py`, the canonical Pydantic models. This folder contains their exported [JSON Schema](schema.json), matching [TypeScript types](types.ts), and [MOCK fixture](fixtures/demo.json). HTTP routes are described in [OpenAPI](openapi.json) and the [integration guide](../implementation/SHARED_CONTRACT_AND_INTEGRATION.md). The authored scenario these contracts serve is `ruin_v1` from [Member 1's local scenario plan](../docs/superpowers/plans/2026-12-05-member-1-local-playable-scenario.md); the backend mirror lives in `backend/app/scenario.py` and `backend/app/navigation.py`.

From the repository root, run `make contracts` after changing models (it validates the fixture and rewrites `schema.json` and `openapi.json`), then update `types.ts` and every affected consumer in the same change. `make check-contracts` and `uv --directory backend run --locked pytest ../tests` detect drift. TypeScript is maintained by hand; a test checks its public names and enum members against Python.

## v2 proposal — pending Member 1 review

**Status: DRAFT owned by Member 2.** Contract v2 replaces the flat cell grid and destination-only movement with elevation-aware surfaces, interruptible movement and reach-checked interaction that mirror `ruin_v1`. Nothing here is agreed until Member 1 reviews it; numbers marked *proposed* come from Member 1's plan and remain unmeasured. `contract_version` is `2` in snapshots, generations, build requests, manifests, events, health and the frontend guard (`api.ts`). The HTTP prefix stays `/api/v1`.

### Positions and the player

- `Player` = `{entity_id, position:[x,y,z], cell:[x,z], region_id, inventory}`. `position` is authoritative at `WorldSnapshot.simulated_at`; `cell` is derived as `[floor(x), floor(z)]` (validated); `region_id` is the region containing the position.
- The player is **not** listed in `entities` any more (it was duplicated in v1). Entity templates replace `door` with `gate`; entity status gains `carried` (held in an inventory, keeps its last world position, not rendered).
- `WorldSnapshot` gains `scenario_id`, `movement_seq`, `last_input_seq` and `simulated_at`. `last_input_seq` lets a reloaded client continue above the last accepted input.

### Navigation (regions, footprints, barriers)

`Navigation` = `{regions, solid_footprints, barriers}` replaces `{walkable_cells, blocked_cells}`.

- `Region {region_id, x:[min,max], z:[min,max], height_at_z0, grade_z, requires_bridge, active}`. Bounds are half-open and on the one-metre grid; height at `(x,z)` is `height_at_z0 + grade_z*(z - z_min)`. Regions may not overlap (one surface per ground position). Only `requires_bridge` regions may be inactive; inactive regions support no movement and `surface_height` is null there.
- `SolidFootprint {footprint_id, entity_id|null, x, z}`: bell base, seal plinth, dragon body.
- `Barrier {barrier_id, kind:"gate"|"guard", entity_id, segment:[[x,z],[x,z]], open}`: axis-aligned edges. While closed they block crossing in **both** directions and the player disc may not overlap them. `ruin_v1`: `gate_edge` z=6, x∈[0,3) (gate_1); `guard_edge` z=10, x∈[5,8) (dragon_1, open exactly while `dragon.distracted`).
- Clearance: the player is a disc of radius 0.22 m (*proposed*). A position is standable when its centre is on an active region and the disc overlaps no non-walkable grid cell, footprint or closed barrier. Motion is swept in ≤0.05 m substeps with max grade 0.5. Click paths use 4-neighbour BFS over cell centres in neighbour order +x, +z, −x, −z; interior waypoints are always cell centres (no diagonal corner shortcuts); the exact start and destination are kept. Keyboard sweeps slide along blockers (full step, else X only, else Z only) and stop at the last valid substep.
- Y in client-supplied positions is advisory; the server derives heights from the surface.

`ruin_v1` regions: courtyard [0,9)×[0,6) Y=0 · main_stairs [5,8)×[6,10) Y=0.5(z−6) · side_ramp [0,3)×[6,10) same rule · side_landing [0,4)×[10,13) Y=2 · seal_terrace [4,13)×[10,15) Y=2 · bridge_deck [13,16)×[11,14) Y=2 (reserved) · far_landing [16,20)×[10,15) Y=2 (reserved). Spawn [4.5,0,2.5]; bell_1 [7.5,0,4.5]; gate_1 mechanism [1.5,0,5.5]; seal_1 [10.5,2,12.5]; dragon_1 [9,2,11].

**Decision for review:** the far landing is a *reserved* region (inactive until the bridge activates), so it has no surface before activation. Member 1's plan describes it as present but unreachable; the observable gameplay is the same, but the renderer should still draw its art.

### Movement

`movement` is `null | RouteMovement | DirectionMovement`, discriminated by `mode`:

- `route`: `{movement_seq, command_id, path:[[x,y,z]] (2–256), speed_mps, started_at, arrives_at, pending_interaction:{entity_id, interaction_id}|null}`.
- `direction`: `{movement_seq, command_id, origin:[x,y,z], direction:[dx,dz] (unit), speed_mps, started_at, expires_at}`. Input expires 0.25 s (*proposed*, 15 ticks at 60 Hz) after the latest `move_input`.
- `movement_seq` counts movement-plan changes and is separate from `revision`. Motion does not bump `revision` and emits no per-step events; region crossings that change facts are committed (and bump `revision`) when the server integrates motion.

### Commands

Input commands share `{command_id, input_seq}`; `input_seq` is a strictly increasing per-session integer ≥1 and an older/equal value is rejected with `STALE_INPUT`. They do **not** carry `expected_revision`.

| Type | Payload | Meaning |
|---|---|---|
| `move_to` | `{destination:[x,y,z]}` | Server plans a BFS route (replaces v1 `move {destination_cell}`, which is now rejected). |
| `move_input` | `{direction:[dx,dz]}` | World-space direction, components in [−1,1], nonzero; server normalises. Latest wins. Client cadence *proposed* 10 Hz while held. |
| `stop` | `{}` | Cancels route, direction and pending interaction. |
| `interact` | `{entity_id, interaction_id, approach}` | Reach ≤1.25 m in 3D, \|Δy\| ≤0.5 m, clear segment (*proposed*). `approach:true` routes to a valid use position and rechecks on arrival; `false` rejects when out of reach. |

World commands keep v1's `{command_id, expected_revision}`: `set_goal {text}`, `say {entity_id, text}`. Interventions keep `expected_revision`.

`CommandReceipt` = `{command_id, status:"accepted"|"duplicate"|"rejected", job_id, revision, movement_seq, movement, rejection:{code, message}|null}`. Rejection codes: `STALE_INPUT`, `INVALID_TARGET`, `UNREACHABLE`, `OUT_OF_REACH`, `OBSTRUCTED`, `UNAVAILABLE`, `GATE_OCCUPIED`. `rejected` requires a rejection, `accepted` forbids one, and a `duplicate` replays the original receipt's data. Schema-invalid requests remain HTTP 422 errors; same command ID with a different body remains 409.

### Facts

Allowlist (each key has one type; string facts hold IDs only): `dragon.alive`, `dragon.can_hear`, `dragon.distracted`, `dragon.alert`, `gate.open`, `route.side_entered`, `bridge.active` (booleans); `seal.owner`, `player.region` (ID strings). Removed: `door.open` (now `gate.open`), `player.escaped`, `player.health`. With no numeric facts left, preconditions support `op:"eq"` only (`gte` removed). Initial `ruin_v1` facts: dragon alive, can hear, not distracted, not alert; gate closed; `seal.owner = "seal_plinth"`; route not entered; bridge inactive; `player.region = "courtyard"`.

### Events

All v1 event types remain. New:

- `outcome.committed` `{kind, entity_id, region_id|null, detail}`, kinds `gate_opened | gate_closed | dragon_distracted | dragon_alerted | dragon_calmed | seal_collected | route_side_entered | region_entered | objective_completed | bridge_activated | entity_inspected`.
- `milestone.recorded` `{milestone_id, kind, source_event_ids}` (≥1 earlier event), kinds `gate_opened | dragon_distracted | dragon_alerted | seal_collected | route_side_entered | region_entered | objective_completed | bridge_activated`. Milestone IDs are stable one-shot keys per session (e.g. `ms_route_side_entered`), so re-detection is a no-op. Which outcomes become milestones is rules-engine policy.

Input commands that only change motion produce receipts, not events; the fixture therefore shows region outcomes carrying the `move_to` command ID without a `command.committed` event for it.

### Generation lineage

`GenerationRecord` gains `trigger {kind:"session_start"|"milestone"|"goal"|"intervention"|"replay", milestone_ids, source_event_ids}` (milestone triggers reference the `milestone.recorded` events), `pre_selection_revision` (the revision selection evaluated; required once a selection exists; replays start from it) and `superseded_reason` (present exactly when `status = "superseded"`). `parent_generation_id` is the previous generation on the branch. `source_event_ids` remain the outcome events the Director saw.

`CandidatePlan.navigation_patch` is now `NavigationPatch {activate_region_ids, barrier_updates:[{barrier_id, open}]}`; only reserved regions can be activated. `AssetManifest.walkable_cells` becomes `walkable_region_ids`.

Reserved bridge socket `bridge_1`: entry [13,2,12.5], exit [16,2,12.5], 3 m span along +X, deck `bridge_deck`, landing `far_landing`, arrival cell [18,12]. A bridge entity uses ID `bridge_1` at position [14.5,2,12.5]; manifest anchors are local and `transform.position + anchor` must equal the socket anchors.

### Builder boundary

`BuildRequest.contract_version` is `2`; its fields and `BuildResult`, `BuildProgress`, `BuildFailure` are otherwise unchanged, so `backend/builder/adapter.py` needs no change.

### Points Member 1 must review

1. Far landing modelled as a reserved (inactive) region; see above.
2. Square-grid clearance details: disc radius against non-walkable cells, footprints and closed barriers; keyboard sliding; sweeps stop at the last whole substep (so a wall stop may be up to 0.05 m short of the exact radius limit).
3. `interact.approach` puts approach-before-use on the server; `pending_interaction` rides on the route.
4. `last_input_seq` is exposed in the snapshot so reloads can resume ordering.
5. Interaction IDs follow `{type}_{entity_id}` (`ring_bell_1`, `toggle_gate_1`, `pickup_seal_1`, `inspect_*`).
6. Guard notice/reset distances (2 m / 3 m) are measured from the guard edge segment for a player in `main_stairs`.
7. `frontend/src/App.tsx` still prints "contract v1" (outside Member 2's files).

## Frozen details (carried over from v1)

- JSON arrays represent cells `[x,z]`, points `[x,z]` and vectors `[x,y,z]`. Coordinates are metres, glTF Y-up, bridge length along X. Rotation is yaw in radians (presentation only), manifest scale is exactly `1`.
- IDs use ASCII letters, digits, `_`, or `-`; no paths. Timestamps include UTC (`Z` or `+00:00`). Nullable fields are explicitly present. All numbers must be finite.
- Predicates discriminate on `type` and carry `parameters`: `at_cell {entity_id,cell}`, `owns_item {owner_id,item_id}`, `interaction_activated {interaction_id}`.
- Interaction parameters are `pickup {item_id}`, `place {item_id,destination_cell}`, `ring {target_entity_id}`, `toggle {target_entity_id}`, `inspect {}`. These name supported mechanics; the backend still validates reachability, ownership, target capability and effects.
- `GenerationSummary` is `{generation_id,parent_generation_id,status,selected_candidate_id}`. A normal generation has exactly two candidates; planning and terminal records may contain fewer. Candidate IDs and source branch/revision must agree.
- Asset kinds are `bridge` and `bell`; details are `none` and bridge-only `railings`. Manifest `bounds_m`/`anchors` are local; `transform` positions the asset; `collision` is world space.
- Build progress is `{stage:"modeling"|"exporting"|"checking",message}`. The internal `BuildResult.local_path` never belongs in public responses. Its [internal fixture](fixtures/build-result.internal.json) must not be imported into the frontend.
- `HealthResponse` = `{status, contract_version, builder_status, demo_tools_enabled, director_status}`. The live backend reports `status="ok"`; `"mock"` is reserved for fixture transport. `builder_status="not_configured"` until a builder is wired. `director_status` (`configured|not_configured`, added in v2 Phase 3) is static configuration only, not proof the model is reachable. Display mode is frontend-only and absent from wire contracts.

## Fixture meaning

`fixtures/demo.json` is labelled **MOCK** and tells the PRD discovery story in four labelled `phases` (events 1–30):

1. **initial_proposals** — at session start, `gen_initial` proposes `cand_bell` (ring the prepared bell) and `cand_bridge_seal` (bridge socket). The bridge fails a hard check (it adds no approach to the seal); the bell is selected and activated without a build.
2. **player_discovery** — with no goal text, the player opens `gate_1`, enters the side ramp (`route_side_entered`), crosses the side landing and terrace, and collects `seal_1` with the dragon alive, able to hear and undistracted. Outcomes, `objective.completed` and milestones are recorded (revision 5).
3. **supersession** — `gen_initial` is superseded with a concrete reason: the retrieval objective was completed by another route.
4. **fresh_continuation** — `gen_continuation` (parent `gen_initial`, triggered by four milestones) proposes `cand_far_bridge` (reach the far landing over the reserved socket) and `cand_bell_descent`. The bell descent fails a hard check (its objective is already reachable); the bridge is selected and job `job_bridge_1` is built and awaits the client. Its regions stay inactive in the snapshot until activation.

Checksums, sizes, triangle counts, timestamps and validation results are illustrative, **not measured builds**; check codes such as `PLAN_ADDS_ROUTE` and `OBJECTIVE_ALREADY_REACHABLE` illustrate Darwin's hard checks before Phase 2C defines them. No GLB exists at the manifest URL. Do not auto-load or acknowledge this fixture asset or portray its progress as live. Browser/public fixture data includes no filesystem paths.

Schema validation checks structure and bounded values. It does not establish game legality, selection scoring, actual geometry, idempotency or transactional activation; each owner implements and tests those at their boundary.
