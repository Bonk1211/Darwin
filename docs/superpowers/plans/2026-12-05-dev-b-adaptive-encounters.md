# Dev B — Adaptive Encounters and Three.js Scenes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn real player consequences into validated, renderable and playable procedural encounters.

**Architecture:** Reuse the Director and deterministic selector, persist selected scene recipes through A’s Store, and render them using trusted React Three Fiber templates. Final gameplay changes remain in A’s atomic activation path.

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

- Unsupported scene data/code/template versions cannot reach renderer execution (B1/B4).
- A slow repair cannot exceed the total proposal deadline (B2).
- Late model output cannot revive a completed objective (B3).
- Duplicate/stale readiness cannot activate twice or alter achievements (B5).
- Refresh, failed rendering and disposal cannot corrupt active geometry (B4/B6).

## Ownership and starting point

Own backend director/darwin/engine/scenes and their tests; frontend ScenarioScene/SceneArt/RuinEnvironment, GeneratedScene/sceneRecipes and monitor presentation/tests. A owns contracts/Store/main/migrations/lock/env and live runtime/input/HUD. Agree props and v3 schema before parallel edits. No separate geometry worker or asset service is needed.

### Task B1: Adapt existing validation and selection to scene templates

**Files:** Modify `backend/app/darwin.py`, `tests/test_darwin.py`; coordinate A1 SceneSpec and ranking changes.

**Interfaces:** Reuse make_context, validate_candidate, validate_all, select, check_still_valid, supersession_reason and semantic_reasons. Preserve unfinished/completed-objective and stated-intent context. Replace asset-specific constraints with SceneSpec constraints from A1.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - Existing precondition, reference, reachability, no-harm and completed-objective tests remain green.
  - `test_scene_spec_limits`: unknown template/version, invalid dimensions and unsafe socket reject; valid bridge/bell accepted.
  - `test_selection_order_stable`: equal scores retain persisted proposal order; preparation_units prepared=0/bell=1/bridge=2; no measured-time claim.
  - `test_recheck_after_movement`: unrelated movement remains compatible, invalidated objective/precondition fails.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_darwin.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Reuse checks/ranking rather than rewriting. Remove file/export assumptions from validation; continue checking every template’s gameplay mechanism and supported geometry. Adapt context field names and all callers in the A1 contract batch. A new supported interaction can be meaningful even if it does not open terrain; do not trust illustrative fixture eligibility.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: validate procedural scene candidates`. No automatic push/merge.

### Task B2: Update Director output and bound both attempts

**Files:** Modify `backend/app/director.py`, `tests/test_director.py`; request shared dependency/env changes through A only if needed.

**Interfaces:** Reuse build_context(state, *, trigger, recent_outcomes=(), stated_intents=None, superseded_summaries=(), scenario=SCENARIO), DirectorProvider.propose(ctx, *, repair=None), OpenAIDirector.from_env and propose_candidates(provider, ctx, *, source_revision, branch_id, id_factory, validate=None) -> ProposalOutcome.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_scene_draft_mapping`: structured scene_spec becomes canonical candidate with server IDs and branch/revision; unknown/code/URL fields reject.
  - `test_repair_once`: one invalid attempt repairs once; twice invalid returns accepted=False and zero candidates with reasons; provider failures remain DirectorError.
  - `test_total_deadline`: blocked repair after a slow first attempt is cancelled by one total 30-second budget; no third call or fabricated proposal.
  - Existing explicit-intent, effect-backed distinctness, secret-redaction and context bounds remain green.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_director.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Replace asset-generation language and schema fields with trusted SceneSpec templates in prompt/context/draft conversion. Keep existing environment names OPENAI_API_KEY, DARWIN_DIRECTOR_MODEL and DARWIN_DIRECTOR_TIMEOUT_SECONDS. Use one outer timeout around both attempts, mapped to DIRECTOR_TIMEOUT. Feed selector semantic_reasons through validate; distinguish director and selector StatedIntent types. No executable code output, new SDK or model guessing.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: propose bounded Three.js scene recipes`. No automatic push/merge.

### Task B3: Persist causal generation and selected scene preparation

**Files:** Create `backend/app/engine.py`, `tests/test_engine.py`; coordinate A-owned Store methods.

**Interfaces:** Engine constructor/start/stop/notify/run_pending in shared handoff; B4 prepare_scene; A4 claim_trigger/save_preselection/save_generation/save_scene/append_event.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_claim_once_after_reopen`: same milestone creates one durable generation; replay/lost notify never duplicates provider work.
  - `test_late_proposal_superseded`: completing seal while planning prevents old result from becoming prepared/active.
  - `test_scene_publication_atomic`: recipe, generation scene_id and scene.prepared event all commit or none do.
  - `test_restart_pending_scene`: persisted awaiting_client recipe is reused without another provider call.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_engine.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** One model consumer coalesces pending eligible milestones per session. Claim/create planning record before provider I/O; do not hold a transaction across it. On return recheck identity/current state, persist two candidates/checks/selection and preselection snapshot, then save selected recipe and preparation event atomically. Use prepared reuse path when scene_spec is null. Cap outstanding adaptation at proposed 8 sessions, preserve committed trigger overflow, and do not reject ordinary gameplay merely because generation is busy. Restart marks interrupted planning failed and retains new work. Trigger sources distinguish milestone event IDs from underlying outcome evidence.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: orchestrate durable procedural encounters`. No automatic push/merge.

### Task B4: Implement bounded Three.js templates and preparation

**Files:** Create `backend/app/scenes.py`, `tests/test_scenes.py`, `frontend/src/game/{GeneratedScene.tsx,sceneRecipes.ts}`, `frontend/tests/scene-recipes.test.ts`; modify existing ScenarioScene/SceneArt/RuinEnvironment as needed without changing A-owned input/runtime.

**Interfaces:** prepare_scene(candidate, *, generation_id, scene_id) -> SceneRecipe | None and GeneratedScene props in shared handoff. `validateSceneRecipe(value: unknown) -> SceneRecipe` throws on invalid input. `createSceneGeometry(recipe: SceneRecipe) -> THREE.Group` produces the trusted scene group used by GeneratedScene and budget tests. GeneratedScene mounts it with the existing React Three Fiber primitive support; track/dispose only geometry/materials created for that group.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_recipe_identity_and_bounds`: exact selected entity/spec/branch retained; ≤65536-byte JSON; invalid placement/version/fields reject.
  - `test_template_geometry_budget`: maximum allowed bridge and bell each stay ≤30 meshes/20,000 triangles, finite bounds and unit scale.
  - `test_pending_not_playable`: preparing scene hidden/non-interactive; navigation remains server snapshot until activation.
  - `test_prepare_once_and_dispose`: same scene ID does not allocate duplicates; superseded/failed scene releases owned resources without disposing shared art.
  - Browser: unknown version/WebGL failure reports failed; successful mount/compile reports ready; active recipe reconstructs after reload.

- [ ] **Step 2: Run focused checks:** `npm --prefix frontend test`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Reuse existing procedural art primitives/palette and bridge rendering; extract the smallest shared component if needed. Geometry has fixed bounded subdivision counts. Validate incoming unknown data before allocation; no eval, dynamic script/shader imports, URL downloads or model-authored vertex buffers. Backend prepare_scene independently validates selected candidate identity/dimensions/socket. Mount pending geometry hidden, compile/check with healthy context, then notify A callback. Callback failure does not activate content. Active record renders from server state; prepared-world-only candidates need no synthetic new geometry. Also run `uv --directory backend run --locked pytest ../tests/test_scenes.py -q` and both frontend builds.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: render validated procedural encounter templates`. No automatic push/merge.

### Task B5: Activate only current and prepared scene recipes

**Files:** Modify engine/tests; coordinate A store/main/API tests and frontend callback wiring.

**Interfaces:** Engine.client_result and Transaction.commit_activation from shared handoff. Store validates session/scene/generation and records readiness/receipt in the same transaction.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_duplicate_ready_once`: callback retries produce one activation/event and preserve inventory.
  - `test_superseded_or_failed_scene`: late ready/failed callbacks never open old routes; missing/wrong session-scene-generation returns a typed rejection.
  - `test_activation_rollback`: event write failure rolls back status/navigation/objective/receipt together.
  - `test_current_state_recheck`: unrelated movement can still activate; completed objective or incompatible prerequisites cannot.
  - `test_prepared_reuse`: null scene_spec uses identical legality checks with no invented browser acknowledgment.

- [ ] **Step 2: Run focused checks:** `uv --directory backend run --locked pytest ../tests/test_engine.py ../tests/test_store.py ../tests/test_api.py -q`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Lookup callback receipt before revision/current status checks. Under session lock validate identities/readiness and selector check_still_valid, then call rules.activate_continuation. Persist its RuleResult without extra revision increment, generation/scene status and scene.activated/world.changed atomically. Browser readiness is rendering evidence only. Superseded results retain truthful terminal records; existing achievements/position/terrain remain. Keep awaiting_client recoverable without a browser timeout that invents success.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: activate prepared scenes atomically`. No automatic push/merge.

### Task B6: Update the monitor and prove causal live gameplay

**Files:** Modify engine, frontend evolution monitor/evidence/tools, tests/test_engine.py, frontend evolution tests and tests/INTEGRATION.md; create tests/test_demo_flow.py. Coordinate A replay/API wiring.

**Interfaces:** Engine.intervene/replay; Store.create_replay deduplicates source session+command ID/hash and copies stored preselection state. Reuse current caption contracts; optional TTS stays outside core delivery.

- [ ] **Step 1: Add the missing regression tests.** Reuse existing passing tests; do not rewrite proven modules. Required assertions:
  - `test_replay_preserves_original`: new session/branch/generation/scene IDs, original unchanged, same replay request returns same new session.
  - `test_intervention_revalidates`: allow dragon.can_hear only; revalidate stored candidates before another model request; disabled tools 403, stale revision 409.
  - `test_no_text_live_continuation`: gate bypass yields one seal, two proposals, selected scene, ready/activation, then player reaches far landing.
  - Monitor tests distinguish selecting/awaiting_client/active/failed/superseded; no old export stages or fake elapsed progress; no monitor readiness/audio playback.

- [ ] **Step 2: Run focused checks:** `make test`. Existing coverage should pass; new unimplemented behavior should fail for the intended reason, not missing environment setup.
- [ ] **Step 3: Implement the smallest missing behavior.** Replay from exact preselection checkpoint without original in-flight callbacks/motion; immutable prepared content copies safely with fresh scoped identities. Explain grounded evidence and supersession in the existing monitor. Run local Postgres full-chain tests with labelled fake providers first, then five real model/browser trials including failures. Measure DB/AI/event/scene-preparation/activation/frame timing and record device. Demonstrate reload before/after activation and WebGL/context loss. Never present the local scripted bridge as live adaptation.
- [ ] **Step 4: Re-run the focused checks and affected callers.** Expected: all pass, no schema drift; record any browser/database checks separately from pure tests.
- [ ] **Step 5: Review and commit only this task's explicit files.** Run `git diff --cached --check`; commit message `feat: verify causal Three.js encounter evolution`. No automatic push/merge.

## Completion and handoff

- [ ] Existing AI validation is reused and all new scene contract tests pass.
- [ ] Trusted Three.js templates render bounded recipes independently of the backend.
- [ ] Full live chain passes with real Postgres; fake-service tests and real model/browser evidence are labelled separately.
- [ ] No geometry worker, file export, media upload or third developer is a dependency.

Review both plans and the shared boundary before choosing an execution approach. This plan revision starts no implementation automatically.
