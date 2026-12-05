# Darwin backend: Supabase persistence and Three.js scene design

Status: implementation design, revised 5 December 2026. Contract v3, Postgres persistence, OpenRouter and the live Three.js scene flow are now implemented on `codex/supabase-threejs-openrouter`. See [current verification evidence](../../../tests/INTEGRATION.md) and [runtime setup](../../../README.md). Historical baseline references below explain the migration; hosted credentials and five live model/device trials remain outstanding. Later-stage replay checkpoints containing generated entities are explicitly rejected until provenance-aware scene forking is implemented.

## Architecture and scope

```mermaid
flowchart TD
    G[Three.js game] -->|commands and scene readiness| A[FastAPI authoritative rules]
    A -->|atomic state, receipts, scenes and events| P[Supabase Postgres]
    P -->|snapshots and persisted SSE| G
    A --> D[Director proposes two encounters]
    D --> V[Deterministic validation and selection]
    V --> R[Validated scene recipe JSON]
    R -->|snapshot / scene endpoint| G
    G --> T[Trusted React Three Fiber templates]
    T -->|ready or failed| A
    A -->|recheck and atomic activation| P
    P -->|same HTTP and SSE evidence| M[Separate Evolution Monitor]
```

The entire game is rendered with Three.js and existing React Three Fiber components. Reuse `ScenarioScene.tsx`, `SceneArt.tsx`, `RuinEnvironment.tsx`, camera, HUD and input helpers. A language model supplies bounded encounter data; it never supplies JavaScript, Python, shader code, arbitrary mesh buffers or remote resource URLs. Python remains the authoritative gameplay service.

Supabase is required for **Postgres only** in this demo. There is no required Storage bucket, file export, upload/download service, asset URL proxy or geometry-worker process. Prepared art and procedural templates ship with the frontend. Optional future media hosting is outside this plan.

Maintain a labelled local simulator for offline frontend work, without treating its saves as server truth. The live backend depends on hosted Postgres/network and fails honestly when unavailable. Public deployment needs a separate authentication design; RLS does not authenticate FastAPI session-ID routes.

## Existing code and planned migration

Main `2613f37` contains pure gameplay, continuation activation, structured Director proposals, selection, a local playable ruin and separate monitor/narration. The live API remains fixture-based. Reuse those modules; change their asset-specific assumptions through A1/B1/B2, rather than replacing their gameplay behavior.

Adopt a coordinated **contract v3** in A1, retaining `/api/v1`. This is an intentional breaking wire change for the demo's jointly deployed clients. Unsupported v2 payloads are rejected clearly; do not silently interpret old assets as scene recipes. Preserve the explicit HTTP 422 OpenAPI description. Update Python, hand-maintained TypeScript, JSON Schema, OpenAPI, all fixtures, both apps and tests together.

### Exact new scene boundary

- `SceneSpec`: `{template: "bridge" | "bell", template_version: 1, dimensions_m: [x,y,z], detail: "none" | "railings"}`. Railings only for bridge. Dimensions finite and 0.1–12 m. One new entity maximum per candidate. Materials come from the existing authored palette, not model-provided URLs.
- `CandidatePlan.scene_spec: SceneSpec | null` replaces `asset_spec`. Position/yaw/entity ID come from the existing validated candidate entity; unit scale is fixed. No separate conflicting transform. Prepared-world-only candidates use null.
- `SceneRecipe`: `{scene_id, generation_id, candidate_id, branch_id, source_revision, entity_id, spec: SceneSpec}`. IDs retain the contract grammar. The server generates identities. The stored recipe is immutable and serialized JSON is ≤65536 bytes. Renderer dispatch accepts template_version=1 only.
- `SceneRecord`: `{recipe: SceneRecipe, status: "awaiting_client" | "active" | "failed" | "superseded", error_code: string | null}`. Recipe identity/content remain unchanged while record status changes.
- `SceneSummary`: `{scene_id, generation_id, status}` using the same status union. `WorldSnapshot.scene_summaries` replaces `jobs`; scene summaries include active content needed for refresh and pending preparations. `GenerationRecord.scene_id: Id | null` replaces asset/job references. Active recipes remain retrievable across restart.
- `SceneClientResult`: `{command_id, client_id, generation_id, status: "ready" | "failed", error_code: string | null}`; failed requires a bounded allowlisted error code, ready requires null. POST `/api/v1/sessions/{session_id}/scenes/{scene_id}/client-result` returns the existing CommandReceipt. GET the same scene path without `/client-result` returns SceneRecord.
- SSE `scene.prepared` payload `{scene_id,generation_id}`; `scene.failed` payload `{scene_id,generation_id,code}`; `scene.activated` payload `{scene_id: Id | null,generation_id}`. Retain envelope ordering, outcome, command, supersession and world-change events. Prepared reuse has scene_id=null and uses the same server recheck without a fake readiness callback.
- Normal generation lifecycle becomes `planning → selecting → awaiting_client → active → completed`, with rejected/failed/superseded terminals. Prepared reuse skips awaiting_client. No fictional modeling/exporting stages or fake progress percentages.
- Remove job/build/asset-specific fields, routes, event variants and required health dependencies from the active v3 demo. Health replaces builder_status with `renderer: "threejs"`; preserve status, contract_version and demo_tools_enabled. Selection ranking renames build_units to preparation_units, retaining prepared=0, bell=1, bridge=2 as deterministic complexity estimates, not measured time.

A owns canonical wire edits. B supplies renderer requirements before A1 lands. Search callers including Director schemas/prompts, selector context/limits, scenario metadata, exports, both apps, monitor, narration fixtures and tests. Internal legacy adapter files may remain unused until a separate cleanup; they are not dependencies or acceptance gates for this demo.

## Render, readiness and authority

B creates `prepare_scene(candidate, generation_id, scene_id) -> SceneRecipe | None` in `backend/app/scenes.py`. It validates supported template/version, dimensions, authored socket, matching entity and incremental budgets. It copies values from a validated candidate and never creates new gameplay effects. Geometry algorithms and palette are trusted, versioned frontend code. Fixed subdivision counts and dimension ranges bound mesh/triangle counts; backend validation checks inputs and frontend tests check actual output counts.

The game fetches the immutable recipe, validates it, prepares the selected template, and acknowledges only after mounting/compilation succeeds with a healthy WebGL context. Pending content is hidden/non-interactive; it cannot open a route. Unsupported version, budget violation or rendering failure reports failed and retains the last playable world. Repeated delivery reuses scene_id; stale preparations are disposed. Shared geometry/material resources must not be disposed while still in use.

After ready, the backend locks the session, resolves the original receipt first, verifies scene/generation/branch/candidate identity and readiness, rechecks current legality, then calls existing `rules.activate_continuation`. Persist its RuleResult, generation/scene status and activation events atomically. Do not add another revision increment. If superseded or failed, record a truthful terminal response without activation. A missing browser leaves awaiting_client visible and recoverable on refresh; it does not freeze existing gameplay or require a new model call.

Snapshot refresh reconstructs active scene geometry from stored recipes and current server state. A new browser need not re-authorize an already-active scene. It may retry pending readiness with the same command ID after an uncertain response. The separate monitor reads evidence only: no scene acknowledgment, gameplay mutation or audio playback.

## Supabase setup and credentials

Earlier setup in this chat authenticated MCP for project `frbcbwqhnpirfacgpkvk` (Darwin, Singapore, Postgres 17). Earlier inspection saw no public/darwin tables. This is not a new inventory: recheck before hosted changes. MCP OAuth is tool authorization, not a runtime DSN. Runtime credentials are still user-supplied; the checked-in migration is in `supabase/migrations` and hosted application has not been performed.

A adds locked `psycopg[binary,pool]` and pytest-asyncio. Use AsyncConnectionPool(min_size=1,max_size=4,timeout=5), opened/closed in lifespan, with no connection at import. Keep the installed OpenAI SDK; no Supabase Storage SDK is required. Runtime environment: `SUPABASE_DB_URL`, `DARWIN_DEMO_TOOLS_ENABLED=false`, existing `OPENAI_API_KEY`, `DARWIN_DIRECTOR_MODEL`, `DARWIN_DIRECTOR_TIMEOUT_SECONDS`. No Storage secret, bucket or export-root configuration is required.

Use the actual restricted-role connection string from Connect/setup. Direct or Supavisor session mode for this long-lived service; hosted TLS certificate verification, connect_timeout=5, transaction-local lock_timeout=2s and statement_timeout=5s. Do not infer pooler addresses. Secrets never enter frontend bundles, health, logs or errors.

Create migrations with the installed supported Supabase CLI, pin its version and inspect help; let the CLI choose timestamps/config format. A alone owns migrations and dependencies. Local tests use a disposable local Supabase stack and loopback-only `DARWIN_TEST_DB_URL`; reject hosted test targets. Hosted migrations are a separate reviewed application step, never automatic startup DDL. No hosted reset/truncate.

## Tables and permissions

Use private schema `darwin`, outside Data API exposure, text contract IDs, timestamptz, JSONB validated on load/save and bigint counters constrained to JavaScript-safe range. Qualified identifiers and parameterized SQL only.

| Table | Keys and purpose |
|---|---|
| schema_meta | singleton true PK; schema version 1 for the first actual implementation |
| sessions | session_id PK; branch, state JSONB, revision, movement_seq, last_event_id; row-lock before mutation |
| creation_receipts | command_id PK; canonical body hash and resulting session |
| receipts | (session_id,command_id) PK; canonical hash and receipt |
| events | (session_id,event_id) PK; append-only validated envelope |
| generations | (session_id,generation_id) PK; record, status, parent and scene ID |
| milestone_claims | (session_id,milestone_id) PK; source milestone event and nullable claimed generation |
| pending_triggers | session_id PK; nullable pending non-milestone trigger |
| preselection_snapshots | (session_id,generation_id) PK; immutable state/revision/cursor |
| replay_receipts | (source_session_id,command_id) PK; body hash and new session |
| scenes | (session_id,scene_id) PK; immutable recipe JSONB, generation/candidate identity, mutable status/error |
| client_readiness | (session_id,scene_id,client_id) PK; ready/failed result and timestamp |

Composite FKs prevent cross-session references. Index recovery status and unclaimed milestones; do not index every JSON field. No asset registry, storage-object metadata, build jobs or worker_state table.

Create darwin_runtime NOLOGIN in migration; provision its login/secret privately. No superuser, BYPASSRLS, role/schema/database creation. Grant schema usage and needed SELECT/INSERT/UPDATE only. Events/checkpoints remain insert-only. Scenes recipe immutability must be enforced through restricted column UPDATE grants for status/error, in addition to Store validation. Enable role-targeted RLS; revoke PUBLIC/anon/authenticated privileges and migration-owner default privileges. Browser direct reads/writes are denied. Test with the actual restricted role, not only an administrator.

## Transactions, scheduling and recovery

Store.transact locks a session row and awaits one callback on that connection; callback may await SQL only. State, receipt, scene/generation status, events and triggers commit or roll back together. Session-local event counters are allocated under that lock, never from MAX or a global sequence. Snapshot reads use REPEATABLE READ READ ONLY for coherent state, summaries and cursor.

Persist existing RuleResult counters without incrementing again. Map MilestoneDraft.outcome_index to committed outcome event IDs. Persist all milestone evidence; only gate opening, distraction, side-route entry, seal collection and objective completion enqueue adaptation. Claim at most 32 eligible milestones per generation; leave overflow durable. Normal movement, alert/bridge-only evidence and SSE replay do not start a model call.

Lookup duplicate receipts before revision/input checks. Same ID/different canonical body hash returns 409. Lost COMMIT response resolves by original receipt/scene/generation ID; unresolved status returns retryable 503, never blind side-effect replay. Creation and replay receipts also deduplicate concurrent requests.

Preserve highest-accepted input_seq semantics. apply_command already advances accepted input; do not integrate it twice. Rejecting a stale input/world revision must still preserve a separately computed legitimate elapsed-time advance exactly once. set_goal/say are stated evidence handled outside the input-only rules union.

One lifespan scheduler settles next_settle_at without per-frame writes. Restart cancels persisted movement without replaying downtime, retaining achievements and input sequence. One model consumer claims durable triggers; notify is only a wakeup. Interrupted planning fails explicitly; committed pending/active recipes survive restart. A dedicated session/direct DB connection holds pg_try_advisory_lock(68421,1) before recovery/work; second startup fails. On owner-connection loss stop new scheduling/commits and require ownership/recovery again.

SSE polls committed events every proposed 250 ms, releasing pooled connections between polls; heartbeat 15 seconds. Unavailable DB means honest failure, never fixture fallback.

## Acceptance and evidence

Pure rules/selector/scene-recipe tests require no network. Database integration tests use real local Postgres: rollback, concurrent duplicates, lost-commit response, coherent snapshot/cursor, RLS, cross-session denial, immutable recipe columns, >32 claims, restart and second-runtime rejection. Frontend tests prove template budget, version rejection, no executable content, hidden pending geometry, resource cleanup and current-state reconstruction.

Real browser chain: take gate bypass without goal text → committed seal outcome → two real proposals → selection → validated recipe → trusted Three.js preparation → ready → server recheck/activation → cross the new route. Also test late readiness after supersession, DB outage, reload before/after activation, WebGL loss and duplicate callbacks. Monitor displays actual preparation/activation, not a simulated build.

Record five trials including failures, model/DB/event/preparation/activation times and frame timing. Initial targets: playable continuation within 30 seconds in four of five trials and ≥30 FPS during preparation on the demo device; these are measurement targets, not guarantees. Hosted smoke creates only a uniquely labelled test session after local gates; no destructive cleanup of unrelated data.

Connection implementation reference: [Supabase Postgres connections](https://supabase.com/docs/guides/database/connecting-to-postgres). Inspect current installed tooling at implementation time.
