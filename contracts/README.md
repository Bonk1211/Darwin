# Shared contracts v1

Member 2 owns `backend/app/contracts.py`, the canonical Pydantic models. This folder contains their exported [JSON Schema](schema.json), matching [TypeScript types](types.ts), and [MOCK fixture](fixtures/demo.json). HTTP routes are described in [OpenAPI](openapi.json) and the [integration guide](../implementation/SHARED_CONTRACT_AND_INTEGRATION.md).

From `backend/`, run `uv run python -m app.export_contracts` after changing models. Update TypeScript types and all affected consumers in the same change. Run `uv run pytest ../tests`. JSON Schema is regenerated and compared in the tests; TypeScript is maintained manually for this small prototype.

## Frozen details

- JSON arrays represent cells `[x,z]` and vectors `[x,y,z]`. Coordinates are metres, glTF Y-up, bridge length along X. Rotation is yaw in radians, manifest scale is exactly `1`.
- `entities`, `jobs`, `generation_summaries`, `interactions`, `evidence`, `dialogue`, and `validation` are arrays. IDs use ASCII letters, digits, `_`, or `-`; no paths. Timestamps include UTC (`Z` or `+00:00`). Nullable fields are explicitly present unless marked optional in TypeScript.
- Predicates discriminate on `type` and carry `parameters`: `at_cell {entity_id,cell}`, `owns_item {owner_id,item_id}`, `interaction_activated {interaction_id}`.
- Interaction parameters are `pickup {item_id}`, `place {item_id,destination_cell}`, `ring {target_entity_id}`, `toggle {target_entity_id}`, `inspect {}`. These name supported mechanics; the backend still validates reachability, ownership, target capability and effects.
- Facts are allowlisted: `dragon.alive`, `dragon.can_hear`, `dragon.distracted`, `player.escaped`, `door.open` are booleans; `seal.owner` is a string entity/location ID; `player.health` is numeric. `gte` accepts numeric facts only. Adding a fact requires updating both language contracts and authoritative rule handling; the schema does not implement a health/combat system.
- `navigation_patch.walkable_cells` changes listed cells to walkable; `blocked_cells` changes listed cells to blocked. A patch cannot contain the same cell in both lists. Apply both changes atomically with scene activation.
- `GenerationSummary` is `{generation_id,parent_generation_id,status,selected_candidate_id}`. A normal generation has exactly two candidates; planning and terminal failure records may contain fewer. Candidate IDs and source branch/revision must agree.
- Asset kinds are `bridge` and `bell`; details are `none` and bridge-only `railings`. Bounds, anchors and collision boxes use glTF coordinates. Manifest `bounds_m`/`anchors` describe the asset's local coordinates; `transform` positions it; `collision` and `walkable_cells` describe world space.
- Build progress is `{stage:"modeling"|"exporting"|"checking",message}`. Member 2 adds IDs and timestamps. The internal `BuildResult.local_path` never belongs in public responses. Its separate [internal fixture](fixtures/build-result.internal.json) must not be imported into the frontend.
- `HealthResponse.status="mock"` and `builder_status="not_configured"` explicitly identify the development scaffold. Display mode is frontend-only and is absent from wire contracts.

## Action-driven continuation handoff

PRD 3.3 uses these candidates as internal planning evidence, not player choice buttons. Member 2 must trigger new generations from committed gameplay milestones and preserve causal source events/inherited facts. Existing supersession events retire incompatible pending plans after a player-discovered outcome. Optional goals are supplementary. No new fields or endpoints are introduced by this documentation update; any schema extensions need coordinated changes across both languages, exports and fixtures. The fixture below predates this behaviour and remains a transport/UI example, not proof of player discovery or a generated next storyline.

## Fixture meaning

The fixture freezes a MOCK session at revision `4`, event cursor `8`, while the selected bridge is awaiting client readiness. The dragon cannot hear, so the bell candidate fails its hard precondition. The bridge candidate wins; its cells remain blocked in the snapshot until backend activation. The seal still belongs to the chamber and the dragon remains alive.

The fixture's manifest checksum, size, triangles, timestamps and validation results are illustrative data, **not measured builds**. No GLB is provided at its URL. Do not auto-load/acknowledge this fixture asset or portray its progress as live. The event list is historical fixture replay; IDs increase independently of world revisions. Browser/public fixture data includes no filesystem paths.

Schema validation checks structure and bounded values. It does not establish game legality, correct selection scoring, actual geometry, idempotency or transactional activation; each owner implements and tests those behaviors at their boundary.
