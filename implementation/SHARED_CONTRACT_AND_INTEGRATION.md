# Darwin Engine — Shared contract and integration guide

> **Current Three.js-only direction — 5 December 2026:** The [two-dev handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) and [Supabase/Three.js design](../docs/superpowers/specs/2026-12-05-supabase-backend-design.md) supersede the build/export/asset-Storage pipeline and old ownership assignments below. Use trusted Three.js templates and persisted scene recipes, with server-authoritative activation. These older implementation details describe the former design; current code still needs the coordinated v3 migration. Gameplay/story requirements remain unless explicitly replaced.


Contract version: `1`. Status: typed contracts and a runnable MOCK scaffold now exist; live engine behaviour below remains the implementation target. Product scope lives in the [latest PRD](../MVP_PRD_Offscript.md). Member 2 owns this contract; all members must agree before changing a field or enum. See the [project startup guide](../README.md) and [concrete schema details](../contracts/README.md).

## Planned scenario-first contract revision

The [authored scenario plan](../docs/authored-scenario-and-generation-guardrails.md) supersedes the earlier flat, locked-travel product direction. Member 1 can prototype against a labelled local simulator while Member 2 builds deterministic endpoints. Agree elevation, interruption, input ordering/expiry and approach-before-use semantics and fixtures early. Update Python/TypeScript models, schemas, callers and tests together before claiming live compatibility. The destination-only command and movement shapes documented below describe the current scaffold, not sufficient interfaces for the newly confirmed controls. No revised wire format is implied by this planning update.


## Supabase persistence revision (5 December 2026)

The [Supabase backend design](../docs/superpowers/specs/2026-12-05-supabase-backend-design.md) and [two-developer plans](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) define the new internal persistence boundary. HTTP/SSE contracts remain the client API. FastAPI uses async Postgres transactions; the browser does not write Supabase tables or subscribe to a second event source. Asset manifests retain `/assets/{asset_id}.glb`, resolved by the backend to a verified private Storage object. Local Blender paths remain internal staging only. Upload verification precedes the database manifest/event commit because Storage and Postgres are not one transaction. This revision is planned; the current scaffold still serves MOCK data.

## 1. Shared rules

- One FastAPI backend owns truth. Frontend sends commands, never successful quest outcomes.
- One React application contains game and Evolution Monitor. Member 1 owns its shell, shared API client and snapshot store; Member 4 consumes that store. Do not create two event connections or competing stores.
- One local demo session, one active game client, one backend worker and one serial Blender consumer. No multiplayer assumptions.
- All IDs are opaque strings. All timestamps are UTC ISO 8601. `revision` increments on committed world changes; `event_id` increases on every persisted session event, including job progress. They are different counters.
- Positions use metres, right-handed Three.js/glTF convention: +Y up; ground plane X/Z. Grid cells are `[x,z]` integers at one-metre spacing, origin `[0,0,0]`; cell centres are `[x+0.5,0,z+0.5]`. Rotation is yaw in radians. Member 3 handles Blender Z-up conversion through the exporter exactly once.
- Root GLB origin is the item's local origin, applied scale is 1, and its manifest transform places it in world space. A bridge's local long axis is X. Test using an asymmetric marker asset, not a cube that hides axis mistakes.
- Browser loads same-origin `/api/...` and `/assets/...`; Vite proxies both to FastAPI in development. No credentials or absolute filesystem paths go to the browser.
- All development mocks display a visible MOCK label. Remove fixture mode from the presentation path; retain explicit recorded/fallback labels.

### Two deliverables and frontend view contract

Deliverable 1 is the **Playable Game Frontend** (Member 1). Deliverable 2 is the **Game Logic Evolution Dashboard / Evolution Monitor** (Member 4). One app shell and one authoritative session supply both.

Frontend-only shell contract, owned by Member 1:

```typescript
type ViewMode = 'play' | 'inspect' | 'demo';
// Shared shell state, not fields in WorldSnapshot or HTTP payloads:
// viewMode: ViewMode
// setViewMode(mode: ViewMode): void
```

- **Play:** full-width game, dashboard hidden; player goal input and captions remain accessible.
- **Inspect:** full-width dashboard, game hidden; disable new game input, but accepted actions, simulation and builds continue. Display “World continues live”.
- **Demo:** side-by-side game/dashboard (~2:1); stack at narrow widths. Default on first launch.
- Persist mode under sessionStorage key `darwin.viewMode`; validate enum and fall back to Demo. Mode switching performs no backend mutation, session creation, SSE reconnection, model request or build request. No API version bump is needed.
- Keep the game instance, shared store, event connection and asset-loading/acknowledgment controller alive across switches. Hide/reflow views rather than destroying runtime state. A hidden canvas must not control whether assets finish loading or acknowledge readiness. Restore valid canvas dimensions on show.
- Member 4 consumes the shell state. Preserve dashboard selected generation/entity across switches. Shared narration/caption state lives above the view layout; no duplicate playback or mode-triggered cancellation.
- Mode controls are keyboard accessible, visibly selected and reachable in every mode. Game keyboard shortcuts run only in Play/Demo with gameplay focus, never while typing or using dashboard controls.
- Distinguish `viewMode` from backend demo-tools enablement. Member 2 enforces an explicit `DARWIN_DEMO_TOOLS_ENABLED` setting (default false); `/interventions` and `/replays` return 403 `DEMO_TOOLS_DISABLED` when off. Health exposes `demo_tools_enabled` so the UI can hide/disable controls. This is a local-demo feature gate, not authentication for a public deployment. Switching to Inspect/Demo never changes it.

## Player-discovered path semantics (PRD 3.3)

Two candidates are internal next-storyline proposals visible in the monitor, not player choice options. A valid `move`/`interact` remains legal even when it matches neither proposal. A prepared alternate route must support the no-text discovery demonstration.

After an authoritative action commits, Member 2 detects meaningful milestones (region traversal, consequential route opening, objective item acquisition/completion), records source events and schedules bounded continuation generation. Deduplicate persisted triggers; coalesce related actions; ordinary steps and replayed events are not new triggers. `set_goal` is optional and not the only trigger. The next generation references the resulting revision, action evidence and inherited facts.

If the player has already obtained the seal, supersede incompatible pending retrieval plans/jobs, retain their history/reasons, cancel stale dialogue and generate a fresh next beat. Keep existing committed content/achievements. Revalidate dependencies at activation; late obsolete results cannot activate. Unrelated movement does not itself supersede compatible work. Maintain one pending continuation and one serial Blender operation, including when worker state is unknown.

Existing fields/events support the first handoff: validated commands, `command.committed`, `objective.completed`, `world.changed`, Evidence/source event IDs, GenerationRecord source/inherited fields and `generation.superseded.reason`. There is no client-reported success or “choose neither” endpoint. Persist sufficient command/outcome detail for the monitor to reconstruct causality. Additional route facts or structured trigger fields require a coordinated schema change; do not send undocumented payload keys. Current runtime/fixtures remain the original MOCK scaffold and do not yet implement or prove this loop.

## 2. HTTP interface

Base prefix: `/api/v1`. Session ID is abbreviated as `{s}`. Error body: `{"error":{"code":"STALE_REVISION","message":"Refresh the world snapshot.","retryable":true,"current_revision":8}}`.

| Method / path | Request | Response / owner |
|---|---|---|
| `GET /health` | None | `200 {status, contract_version, builder_status, demo_tools_enabled}`. No secrets. Member 2. |
| `POST /sessions` | `{command_id, seed:"dragon_demo"}` | `201 WorldSnapshot`. Replay same command returns existing session. |
| `GET /sessions/{s}` | None | `200 WorldSnapshot`, including replay cursor and pending jobs. |
| `POST /sessions/{s}/commands` | Command envelope below | `202 CommandReceipt`; accepted is not committed success. |
| `GET /sessions/{s}/events?after={event_id}` | SSE connection | Persisted events strictly after cursor, then live events. |
| `GET /sessions/{s}/generations/{g}` | None | GenerationRecord including both candidates and validation/selection results. |
| `GET /sessions/{s}/jobs/{j}` | None | JobRecord with latest status and manifest when available. |
| `POST /sessions/{s}/jobs/{j}/client-result` | `{command_id, client_id, asset_id, status:"loaded"|"failed", error_code:null|string}` | `202 CommandReceipt`; loaded may trigger revalidation and activation. |
| `POST /sessions/{s}/interventions` | `{command_id, expected_revision, fact_key, value}` | `202 CommandReceipt`; only allowlisted existing facts, e.g. `dragon.can_hear`. Backend demo-tools setting required; independent of display mode. |
| `POST /sessions/{s}/replays` | `{command_id, generation_id, fact_key, value}` | `201 {session_id}` for a new labelled replay session from stored pre-selection snapshot. Never overwrite original history; backend demo-tools setting required. |
| `GET /assets/{asset_id}.glb` | None | Validated immutable file; a server registry resolves the ID. |
| `GET /assets/{audio_id}.mp3` | None | Optional published TTS audio, same asset registry. |

Validation errors: 403 demo tools disabled; 422 bad schema/unsupported enum; 404 missing ID; 409 stale revision or same command ID with different body; 429 bounded work queue full; 503 model/builder unavailable. Runtime failures after acceptance arrive through events and job status, not a retroactive HTTP error. Bound request text to 1,000 characters initially. Match returned errors to user-visible messages.

Example command:

```json
{
  "command_id": "cmd_17",
  "expected_revision": 4,
  "type": "set_goal",
  "payload": {"text": "Get the seal without hurting the dragon."}
}
```

Command variants:

| Type | Payload | Execution |
|---|---|---|
| `move` | `{destination_cell:[x,z]}` | Backend validates path and records destination. Client animates between committed endpoints. No LLM. Block further spatial actions during traversal; backend validates travel timing/range. |
| `interact` | `{entity_id, interaction_id}` | Backend checks range, item ownership, preconditions and applies supported effect. |
| `set_goal` | `{text}` | Optionally store explicit intent and start bounded generation; committed gameplay milestones also trigger it. A new goal supersedes incompatible work. |
| `say` | `{entity_id, text}` | Contextual NPC response; no arbitrary action execution. Optional after core goal flow. |

CommandReceipt: `{command_id,status:"accepted"|"duplicate",job_id:null|string}`. For retries, deduplicate before applying revision checks; same ID/body returns the original receipt and creates no new effects. A duplicate never consumes resources twice. UI disables duplicate clicks while pending but server still enforces this.

## 3. Shared data shapes

Implement these as Pydantic models in `backend/app/contracts.py`. Export their JSON Schema plus examples to `contracts/`; frontend types must match. Pin `contract_version:1` in snapshots, generations, manifests and events. Avoid inventing a schema-codegen framework for this prototype.

### WorldSnapshot

Required fields: `contract_version, session_id, branch_id, revision, last_event_id, active_generation_id, player, entities, facts, evidence, active_objective, jobs, generation_summaries, navigation, movement`.

- `player`: `{entity_id, cell:[x,z], inventory:[entity_id]}`.
- `entities`: records with `entity_id, template, position:[x,y,z], yaw, status, asset_id:null|string, interactions:[]`.
- `facts`: typed map, e.g. `dragon.alive:true`, `dragon.can_hear:true`, `seal.owner:"chamber"`. Never arbitrary evaluable code.
- `evidence`: `{evidence_id,source_event_id,kind:"observed"|"stated",text,predicates:[],superseded:bool}`. Record player statements separately from verified facts.
- `navigation`: `{walkable_cells:[[x,z]],blocked_cells:[[x,z]]}`; bridge changes are committed with its activation.
- `movement`: null or `{command_id,path:[[x,z]],started_at,arrives_at}` so refresh can recover presentation and backend can reject premature interaction.
- `last_event_id`: snapshot and cursor read consistently in one transaction. Connect SSE from this cursor; no lost-event window.

### CandidatePlan

`candidate_id, title, source_revision, branch_id, objective, mechanic_tags, preconditions, entities, interactions, navigation_patch, asset_spec, dialogue, intent_matches`.

- Exactly two candidate plans per normal generation. Supported mechanic tags: `sound_distraction`, `bridge_crossing`, `switch_door`, `item_retrieval`.
- Preconditions are `{fact_key,op:"eq"|"gte",value}` with typed, allowlisted facts. Numeric comparison only for numbers.
- Objective: `{objective_id,description,all_of:[predicate]}`. Predicates: `at_cell`, `owns_item`, `interaction_activated`, each with typed parameters. No LLM-written Python/SQL expressions.
- Interaction: `{interaction_id,entity_id,type:"pickup"|"place"|"ring"|"toggle"|"inspect",parameters:{...}}`; parameters have per-type schema and game checks.
- `intent_matches`: proposed supported tags, e.g. `retrieve_seal`, `no_harm`; validator independently checks action effects and completion rules, rather than trusting the model's yes/no claim.
- `asset_spec`: one bounded new asset or null; prepared entities can be reused. Generating two duplicate plans is not variation; one retry, then report limitation.
- `dialogue`: `{speaker_id,text,requires:[predicate]}`; short line, captions required. Promise-dependent lines wait for committed state.

### GenerationRecord and selection

`generation_id,parent_generation_id,branch_id,source_revision,source_event_ids,inherited_facts,evidence_ids,candidates,validation,selection,status,outcome_event_ids`.

`validation`: one record per candidate, `{candidate_id,eligible,checks:[{code,passed,detail}]}`.

`selection`: null or `{selected_candidate_id,ranking:[{candidate_id,goal_match,preference_match,build_units}],reason}`. Reject hard failures first. Rank eligible candidates by current unfinished goal match, then explicit preference match, then lower build units; final tie uses original candidate order. Member 2 defines a small reproducible workload table for supported components; this is estimated complexity, not milliseconds. No random fitness percentage. With no applicable goal/preference, use neutral scores for that factor; never invent intent. Reject already-completed objectives and require the continuation to be grounded in committed consequences before ranking.

Generation status: `planning → selecting → building → awaiting_client → active → completed`; alternate terminal statuses `rejected`, `failed`, `superseded`. Simple existing-asset plans may skip building; log that explicitly.

### Builder boundary: Member 2 ↔ Member 3

Internal Python adapter, not an exposed network endpoint:

`async build_asset(request: BuildRequest, emit_progress) -> BuildResult`

Member 2 owns queue scheduling, job persistence and event publication. Member 3 owns MCP connection, executing one build, export and diagnostics. Do not implement two independent queues.

BuildRequest:

```json
{
  "contract_version": 1,
  "job_id": "job_9",
  "branch_id": "branch_1",
  "generation_id": "gen_1",
  "candidate_id": "candidate_b",
  "source_revision": 4,
  "asset_id": "asset_bridge_9",
  "spec": {
    "kind": "bridge",
    "dimensions_m": [6, 0.4, 2],
    "color_hex": "#8B643E",
    "style": "low_poly",
    "detail": "railings"
  },
  "limits": {"max_objects": 30, "max_triangles": 20000, "max_bytes": 10485760},
  "deadline_seconds": 30
}
```

Initial limits are proposed starting caps; benchmark once and agree changes. Dimension bounds: 0.1–12 m per axis for this demo; check world-space fit separately. `kind` initially `bridge` or `bell`; additional kinds require all consumers to support them. `detail` is an enum, not executable instructions. Output directory is injected by trusted server configuration, not supplied by the player.

BuildResult: `{job_id,asset_id,local_path,byte_size,triangle_count,bounds_m:{min:[x,y,z],max:[x,y,z]},anchors:{entry:[x,y,z],exit:[x,y,z]},warnings:[]}`. `local_path` stays internal. Member 2 registers the file and builds the public manifest. Errors include a stable code, message and `worker_state:"idle"|"unknown"`; unknown blocks further jobs until inspected/reset.

### AssetManifest / JobRecord

Manifest: `{contract_version,asset_id,job_id,generation_id,candidate_id,url,sha256,byte_size,triangle_count,bounds_m,transform:{position,yaw,scale:1},anchors,collision,walkable_cells}`.

`url` is same-origin and immutable. Collision uses simple boxes `{center:[x,y,z],size:[x,y,z]}`; navigation cells use world grid coordinates. Backend derives/validates these from the approved spec and returned bounds. Do not trust arbitrary mesh appearance as collision. Browser validates dimensions and parsing before reporting loaded.

JobRecord: `{job_id,generation_id,candidate_id,status,stage,started_at,updated_at,manifest:null|AssetManifest,error:null|{code,message},worker_state}`. Status: `queued`, `running`, `awaiting_client`, `active`, `failed`, `superseded`. Progress has real stages (`modeling`, `exporting`, `checking`, `loading`) without invented percentages.

## 4. Events, reconnect and activation

SSE wire format:

```text
id: 42
event: engine_event
data: {"contract_version":1,"event_id":42,"session_id":"s1","branch_id":"b1","revision":7,"type":"selection.completed","timestamp":"2026-12-05T03:00:00Z","command_id":"cmd17","generation_id":"g1","job_id":null,"payload":{"selected_candidate_id":"c2"}}

```

Event types/payloads: `command.committed` `{command_id}`, `command.rejected` `{command_id,code,message}`, `generation.started` `{generation_id}`, `candidates.proposed` `{generation_id}`, `selection.completed` `{selected_candidate_id}`, `generation.rejected` `{generation_id,reason}`, `job.updated` `{job_id,status,stage}`, `asset.ready` `{job_id,manifest}`, `scene.activated` `{generation_id,asset_id}`, `objective.completed` `{objective_id}`, `generation.superseded` `{generation_id,reason}`, `dialogue.ready` `{dialogue_id,speaker_id,text,audio_url:null|string,requires_revision,branch_id}`, `dialogue.cancelled` `{dialogue_id}`, `world.changed` `{revision}`, and `system.error` `{code,message}`. Envelope IDs may be null when irrelevant.

Keep event payloads small. On `candidates.proposed`/selection events, fetch GenerationRecord; on world changes, fetch and replace the authoritative snapshot. Coalesce snapshot fetches and reject out-of-order responses with older revisions. Progress updates do not need a new world revision. Persist events before broadcasting. Heartbeats are SSE comments, not world events.

Connection recovery: snapshot + cursor → replay `after=cursor` → live. Use event IDs to discard duplicates. Member 1 maintains one connection and feeds Member 4. Reload snapshot and fetch current generation/job details when needed. If cursor is unavailable, server requests a snapshot reset rather than silently skipping history.

Activation handshake:

1. Backend validates selected plan; schedules one asset job.
2. Builder finishes; backend checks output, registers immutable file, emits `asset.ready`.
3. Client preloads off-scene, validates parsing and reports loaded/failed. It does not enable navigation yet.
4. Backend rechecks branch, goal and relevant facts; unrelated revision increments alone do not invalidate a plan.
5. Backend commits entities, navigation, objective and events together. Client renders/activates on new state.
6. If stale or failed, dispose preload; never apply. A browser acknowledgment alone does not establish gameplay correctness.

## 5. Local startup and integration order

Target layout: `frontend/`, `backend/app/`, `backend/builder/`, `contracts/`, `tests/`, `runtime/` (ignored generated DB/assets). Member 2 owns Python dependencies; Member 1 owns frontend package/lockfile; Member 3 requests dependencies through Member 2. Never commit API keys or generated runtime output.

Target commands once implemented: `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000` from backend; `npm run dev -- --host 127.0.0.1 --port 5173` from frontend. One worker; disable hot reload for demo. Pin working Blender/add-on/MCP versions. Blender GUI/add-on must be running if required by the pinned integration; do not assume headless compatibility.

1. Fixture integration: shared models, two candidates, selection and sample manifest; visibly mocked.
2. State integration: real commands, Supabase Postgres, SSE and game movement without AI.
3. Director integration: player-discovered route → committed milestone/outcome → two fresh internal next-beat proposals → reproducible selection; no text required.
4. Builder integration: selected spec → real GLB → client readiness → committed scene.
5. Proof integration: real lifecycle replaces all fake progress; inspect inherited facts.
6. Optional TTS; benchmark and rehearse; never delay core loop for audio.

Member 4 coordinates checkpoints at 11:45, 13:00, 14:00 and 15:00. Each owner fixes their failures. Merge small runnable slices after interface checks, not four isolated projects at the end.

## 6. Integrated release checks

- Deliverable 1 is usable in Play and Demo; Deliverable 2 is usable in Inspect and Demo. Both show the same authoritative session.
- During a real build, switch all three modes: no extra request, connection, job or world reset; pending assets still load/acknowledge while Inspect is visible.
- Inspect accepts no new movement input; already committed actions continue. Text entry never triggers game shortcuts. Audio plays once with captions in all views.
- Refresh restores valid mode preference and world state; malformed preference falls back to Demo. Narrow Demo layout stacks without overflow.
- Disable backend demo tools, select Inspect/Demo and directly call intervention/replay: both remain forbidden.

- Player ignores current proposals and discovers another valid route; its committed outcome triggers a fresh playable continuation without text or judge intervention.
- Two mechanically distinct internal candidates; selected next beat follows policy and does not reissue a completed objective.
- Actual playable generated geometry; entity IDs match inspector and game.
- Change relevant fact mid-build; no stale activation. Change irrelevant fact; do not force a different winner.
- Duplicate command/callback; one effect. Refresh mid-build; consistent state.
- Kill/disconnect Blender; explicit failure, old scene usable, no overlapping unknown build.
- API outage; keep the current scene/camera responsive, but do not invent committed movement without the authoritative backend. TTS failure; captions remain.
- Five full trials, record each stage latency and fallback use. Target first meaningful speech 2–3 s, asset loaded ≤30 s in four of five trials, ≥30 FPS at presentation resolution. Targets are unverified.

Do not claim tests passed until recorded. Short demo proves one adaptation cycle, not unlimited evolution or production reliability.
