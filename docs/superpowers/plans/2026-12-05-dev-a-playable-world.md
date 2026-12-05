# Dev A — Persistent Playable Three.js World Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Three.js player actions produce durable server-authoritative consequences, independently of AI.

**Architecture:** Reuse existing rules and authored scene. Supabase Postgres persists state/events; A owns live input and shared frontend runtime. Dev B supplies scene rendering and adaptation through the shared interfaces.

**Tech Stack:** FastAPI, Pydantic v2, Supabase Postgres, Psycopg 3, pytest, React, TypeScript, Three.js, React Three Fiber and the installed OpenAI SDK.

**Spec:** [Supabase and Three.js design](../specs/2026-12-05-supabase-backend-design.md). Read the [shared handoff](2026-12-05-two-dev-backend-handoff.md) with either developer plan. Revised 5 December 2026 for the user's Three.js-only direction.

## Global Constraints

- Python ≥3.11, FastAPI, Pydantic v2, Psycopg 3 and Supabase Postgres; React, TypeScript, Three.js and existing React Three Fiber frontend.
- Server-authoritative gameplay; all durable state/events/receipts commit in one short Postgres transaction. No model or browser waits inside it.
- Reuse existing authored scene, art, controls, pure rules, Director and selector. The local simulator remains an explicitly labelled independent mode.
- Exactly two normal proposals; one repair maximum; 30-second total proposal deadline. Player text ≤1000 characters; no executable model-generated code, shaders or arbitrary URLs.
- New scene content uses trusted bridge/bell templates only. Metres, Y-up, bridge span along X, unit scale; finite dimensions 0.1–12 m and validated authored placement.
- Initial incremental recipe budget: one new entity, at most 30 meshes and 20,000 triangles from a fixed template; recipe JSON ≤64 KiB. These apply to new content, not the whole authored world, and are proposed limits to measure.
- Late proposals or scene readiness cannot undo achievements or activate superseded work. Rendering success never proves gameplay success.
- Supabase credentials stay server-side. Use a restricted database role; no browser database writes, new login UI or Realtime stream. FastAPI remains trusted-local-demo scope.
- One backend instance owns generation scheduling. Inject UTC time; no sleep-based gameplay tests. Keep optional audio independent of gameplay.
- Contract v3 below is a planned coordinated migration from current v2, not already implemented. Preserve HTTP `/api/v1` prefix; schema version and route prefix are separate.

## Review Focus

- Duplicate/concurrent commands and uncertain commit responses have one effect (A4/A5).
- Input reordering and refresh cannot restore old movement or trust local saves (A2/A5).
- Schema migration must not leave monitor/provider fixtures on v2 (A1).
- Supabase failures and permissions must fail honestly without leaking secrets (A4/A5).
- Restart/second-instance races cannot replay motion or duplicate generation (A6).

## Ownership and starting point

Follow the A row in the shared handoff. A owns shared wire models, SQL/migrations, dependency/lock/env files, HTTP and frontend App/shared runtime/input integration. B owns scene components and engine.py. Reuse existing rules, navigation and state. Existing movement defaults remain speed 2.5 m/s, radius 0.22 m, maximum grade 0.5, sweep ≤0.05 m, input expiry 0.25 s, reach ≤1.25 m and height difference ≤0.5 m; verify frontend parity rather than silently changing them.

### Task A1: Migrate the shared contract to procedural scenes

**Files:** Modify `backend/app/{contracts,state,scenario,rules,main,export_contracts,export_openapi}.py`, `contracts/**`, `tests/test_{contracts,api,member4_fixtures,narration}.py`, shared frontend API/runtime/parsers and fixtures; coordinate B-owned Director/selector/monitor consumers.

**Interfaces:** Implement all v3 shapes/routes/events in the design. `to_snapshot` takes scene summaries instead of jobs. Keep gameplay/input models and `/api/v1` route prefix. A owns canonical fields; B reviews SceneSpec before implementation.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_scene_recipe_contract`: valid bridge/bell recipes round-trip; code/URL/unknown fields, nonfinite/out-of-range dimensions, bell railings and unknown template versions reject.
  - `test_v3_fixture_parity`: Python/TypeScript/exports/fixture agree on v3; scene IDs match generation and branch; v2 payloads reject clearly.
  - `test_openapi_scene_handoffs`: scene GET/result routes exist; old required build/job routes and health fields are absent from v3; HTTP 422 description stays stable.

- [ ] **Step 2: Run focused checks:** `make test`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Replace asset_spec with scene_spec and migrate generation/snapshot/event fields together. Update all test fixtures including monitor cycle frames and optional narration fixtures. Replace build_units with preparation_units without changing ordering. Remove legacy build/export requirements from active CI/config/docs; retain unrelated gameplay tests. Do not claim runtime implementation while mutation routes remain stubs. Complete the thin B1/B2 compatibility edits in this coordinated contract commit, or land dependent edits together before resuming either branch.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: migrate shared contracts to Three.js scenes`. No automatic push/merge.

### Task A2: Verify authoritative movement and input ordering

**Files:** Maintain `backend/app/{rules,navigation,state}.py`, `tests/test_{rules,navigation}.py`; compare `frontend/src/game/input.ts` and local scenario constants.

**Interfaces:** Existing advance/apply_command/next_settle_at and RuleResult remain. last_input_seq means highest accepted input.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - Existing expiry, diagonal, route interruption and stale-sequence tests stay green.
  - `test_rejected_input_preserves_sequence_contract`: rejected fresh input does not advance highest accepted sequence; duplicate receipt behavior belongs to A4.
  - `test_motion_result_persistence_contract`: movement-only result leaves world revision unchanged; result owns movement_seq; elapsed-time advance is not applied twice.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_rules.py ../tests/test_navigation.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Inspect existing coverage first. Add only missing regressions and minimal fixes. Keep server geometry authoritative; presentation interpolation cannot decide reachability, rewards or objective completion.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `test: verify live movement handoff`. No automatic push/merge.

### Task A3: Preserve consequences and continuation activation

**Files:** Maintain `backend/app/rules.py`, `tests/test_rules.py`.

**Interfaces:** Existing activate_continuation and RuleResult.milestones/outcomes/arrival_rejections/completed_objective_ids. SceneSpec migration must not change gameplay mechanics.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - Existing guarded, bell and side-route recipes still pass; pickup grants exactly one seal and keeps the dragon alive.
  - `test_activation_result_is_atomic`: incompatible preconditions/completed objective/player-support loss refuse activation; valid continuation preserves inventory and reports one world revision advance.
  - `test_milestone_event_mapping`: each draft outcome_index points into its own result.outcomes; dedupe_key remains stable.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_rules.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Reuse existing interaction/continuation implementations. Preserve authored gate/guard logic, server-side approach and line-of-sight checks. A5 handles set_goal/say as stated evidence; never pass them to the input-only rules function.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `test: preserve consequences through scene migration`. No automatic push/merge.

### Task A4: Build Supabase transactions and durable scene records

**Files:** Create `backend/app/store.py`, `tests/test_store.py`, `tests/test_supabase_security.py`, `tests/conftest.py`, `docs/supabase-setup.md`, CLI-generated `supabase/` config/migrations. Modify backend dependencies/lock/env and Makefile.

**Interfaces:** All Store/Transaction signatures in the handoff. Local async store fixture uses loopback-only DARWIN_TEST_DB_URL and restricted runtime role. SceneRecord recipe is immutable, status mutable.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_atomic_rollback`: forced failure leaves state, receipts, events, scene/generation records and claims unchanged.
  - `test_concurrent_duplicate_command`: two identical requests commit one effect; different body with same ID returns 409.
  - `test_lost_commit_response`: original receipt lookup recovers one committed effect without rerunning it.
  - `test_snapshot_cursor_consistency`: concurrent write cannot split snapshot state from scene summaries/event cursor.
  - `test_recipe_immutable_and_scoped`: changed recipe rejected, status update allowed; cross-session lookup returns 404.
  - `test_runtime_privileges`: runtime normal operations succeed; anon/authenticated access and runtime DDL fail; recipe-column UPDATE fails at the DB boundary.
  - `test_claim_overflow`: 33 eligible milestones claim 32 and retain one; alert/bridge-only evidence causes no model claim.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_store.py ../tests/test_supabase_security.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** First provision a disposable local Supabase stack and verify SELECT 1; only then run database red tests. Implement the design tables/constraints/grants/RLS, async row-locked transactions, parameterized JSONB, session-local event IDs and coherent snapshots. Treat scene preparation record/event as one DB commit. No media uploads or cross-service publication transaction. Record actual CLI commands/version and restricted-role secret setup without exposing secrets. Deduplicate creation/replay as well as commands. Only A authors migrations.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: persist gameplay and procedural scenes in Supabase`. No automatic push/merge.

### Task A5: Connect live HTTP/SSE and Three.js inputs

**Files:** Modify backend main/API tests; create `backend/app/{config,clock}.py`; modify `frontend/src/{App.tsx,shared/runtime.tsx,shared/api.ts,shared/state.ts,game/PlayableWorld.tsx,game/input.ts,game/GameHud.tsx}` and focused frontend tests.

**Interfaces:** `clock.utc_now() -> datetime`; `Settings(db_url: SecretStr, demo_tools_enabled: bool)`; `create_app(*, settings=None, clock=utc_now, engine=None) -> FastAPI`. Runtime supplies server snapshot plus SceneRecords to B components; A wraps onResult into SceneClientResult and sends/retries it.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_live_commands_persist`: HTTP route produces authoritative movement and consequences with engine=None.
  - `test_reconnect_has_no_gap`: delivered event IDs are ordered/unique and all committed events after cursor appear; pooled connection released between polls.
  - `test_live_input_recovery`: input_seq resumes above snapshot value; uncertain response retries same command ID; reload attaches same backend session.
  - `test_mode_authority`: local mode makes zero API requests; live mode never uploads local saves or silently falls back to simulation.
  - `test_scene_callback_retry`: same preparation callback reuses command ID/body; monitor issues no callback.
  - `test_outage_redaction_and_demo_gate`: DB loss returns retryable 503 without secrets; disabled judge endpoints return 403.

- [ ] **Step 2: Run focused checks:** `make test`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Replace fixture reads/mutation stubs with Store operations. Keep explicit fixture preview separate and labelled. Follow receipt/advance/revision ordering from the design; set_goal/say record stated evidence only. Stream persisted events with bounded polling/heartbeats; settle before public snapshot reads. Adapt live game input/render state while reusing existing camera/art/HUD; local mode remains independent. Mount B GeneratedScene components using active/pending records and never mutate gameplay based on a renderer callback. Remove required asset loader/export configuration from the live path.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: connect authoritative gameplay to Three.js runtime`. No automatic push/merge.

### Task A6: Recover sessions and verify independent gameplay delivery

**Files:** Modify `backend/app/{main,store,clock}.py`, API/Store tests, frontend runtime tests and `tests/INTEGRATION.md`.

**Interfaces:** `async settle_due(now: datetime) -> None`; Store.session_ids; Engine.start/stop/notify. Dedicated owner DB connection guards scheduler and model consumer.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_route_settles_without_http`: clock-driven settling completes route/objective once without another player request.
  - `test_restart_preserves_scenes`: movement cancels without downtime replay; inventory and active/pending recipes survive; no fresh model call needed for rendering.
  - `test_second_runtime_rejected`: second instance cannot recover or schedule work.
  - `test_owner_connection_lost`: new scheduling/commits stop and health degrades.
  - Browser: three authored routes over live API with AI disabled; reload retains session and scene; server authoritative state matches visible route.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_api.py ../tests/test_store.py ../tests/test_rules.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Acquire advisory ownership before recovery. Cancel persisted movement, retain input counters/achievements and expose honest recovery. Resume committed awaiting-client recipes; fail interrupted planning explicitly and preserve unclaimed triggers. Integrate B endpoints after B5. Record real HTTP/browser evidence separately from fake-service tests.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: recover persistent Three.js gameplay`. No automatic push/merge.

## Completion and handoff

- [ ] All original gameplay regressions, v3 parity checks and local Postgres integration tests pass.
- [ ] Three authored routes work through the live Three.js game without AI; refresh preserves authoritative state.
- [ ] B receives working Store examples for an atomic milestone and a prepared scene/event, with matching snapshot cursor.
- [ ] No required Storage keys or external geometry service in setup, health or release gates.

Review the shared plan before execution. Native or subagent-driven implementation is a separate choice; this revision implements no runtime code.
