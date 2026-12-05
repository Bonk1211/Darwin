# Routed Backend Agent Team Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Luna-routed Director, World Builder and Narrative agents with persistent contribution evidence while preserving playable Supabase-backed Three.js scenes.

**Architecture:** The existing Engine owns execution, persistence and activation. One Luna Decisions request assigns models to all three roles; Director produces two briefs, then Builder and Narrative execute concurrently through OpenRouter. Existing deterministic validation gates gameplay and narrative completion never blocks scene activation.

**Tech Stack:** Existing Python/FastAPI/Pydantic/Psycopg/OpenAI SDK and HTTP transport; Supabase; React/TypeScript/Three.js; pytest and Node tests.

**Spec:** [Routed agent team design](../specs/2026-12-05-routed-agent-team.md). Read this alongside the [two-developer handoff](2026-12-05-two-dev-backend-handoff.md); this plan supersedes its single-Director ownership only for the new opt-in team mode.

## Global Constraints

- Python >=3.11; existing FastAPI, Pydantic v2, Psycopg, React, TypeScript and Three.js; no new orchestration framework.
- Supabase remains server-side; Engine is the sole authority for committed gameplay state.
- No model/network waits while holding a database transaction or session lock.
- All LLM calls use OpenRouter; Luna Decisions chooses model tiers without deterministic complexity routing.
- Exactly two normal candidates; retain trusted bridge/bell templates and all current geometry/navigation limits.
- A 60-second shared proposal deadline includes routing, Director, Builder and any repair; Narrative shares that deadline but never blocks activation.
- At most one repair cycle per generation; one rerouting request for failed roles and one retry per failed role within that cycle; no SDK hidden retries.
- Cancel or ignore superseded work; never undo committed achievements or emit late dialogue for obsolete plans.
- Keep existing v3 gameplay contracts readable; agent evidence is a new read-only API, not a breaking generation/event change.
- Persist sanitized outputs and concise task briefs, never secrets, hidden chain-of-thought or full provider error bodies.

## Review Focus

- Luna returns partial/refused/nonfinite answers: no worker runs with an invented assignment (Task 1).
- Builder changes a candidate key or objective: reject the handoff before state mutation (Task 2).
- Supersession/restart occurs during repair: cancel children and retain historical evidence without duplicate calls (Tasks 3–4).
- Narrative finishes after activation or after supersession: release once only in the former case (Task 4).
- Pinned legacy generations and polling races: never show another generation's trace or initiate paid calls (Task 5).

## File map and ownership

Dev B: new `backend/app/agents.py` (typed briefs and pure assembly), `backend/app/model_router.py` (Decisions adapter), `backend/app/agent_team.py` (bounded worker job); refactor only provider transport in `backend/app/director.py` into new `backend/app/model_client.py` as needed. Preserve legacy Director/FakeDirector interfaces.

Dev A: `backend/app/contracts.py`, `backend/app/engine.py`, `backend/app/main.py`, `contracts/types.ts`, generated schema/OpenAPI; evidence persistence through existing `backend/app/store.py` KV methods, avoiding a database migration. Frontend adds `frontend/src/evolution/AgentTeam.tsx` and `agentEvidence.ts` with a small integration into `EvolutionMonitor.tsx`. Use existing shared API/error handling; do not introduce a second runtime.

Tests: `tests/test_model_router.py`, `test_agents.py`, `test_agent_team.py`, existing `test_director.py`, `test_engine.py`, `test_api.py`, `test_store_postgres.py`; frontend `frontend/tests/agent-evidence.test.ts`; browser `tests/browser/agent-team-live.mjs`. Developer A owns shared contract publication; B builds against those interfaces after Task 1.

Current working tree includes uncommitted generation/repair and input-heartbeat fixes. Preserve them and the unrelated `Darwin_Pitch/` folder. Record base SHA and diff before execution; never blanket-stage unrelated files. Do not rewrite old plan checkboxes as if this work has shipped.

## Task 1: Verified OpenRouter transport and Luna routing

**Files:** Create `backend/app/model_client.py`, `backend/app/model_router.py`, `tests/test_model_router.py`; modify `backend/app/director.py`, `backend/.env.example`, `backend/pyproject.toml`, `backend/uv.lock` only if declaring the already-installed HTTP transport as a direct dependency is necessary. Test existing `tests/test_director.py`.

**Interfaces:** `ModelPool(fast: str, reasoning: str)`; `Role = Literal['director','builder','narrative']`; `ModelTier = Literal['fast','reasoning']`; `RouteChoice(tier: ModelTier, probabilities: dict[ModelTier,float])`; `RoutingDecision(choices: dict[Role,RouteChoice])`. `ModelRouter.route(ctx: DirectorContext, *, roles: tuple[Role,...], feedback: list[str], deadline: float) -> RoutingDecision` is async. `ModelClient.generate(model: str, instructions: str, payload: dict, output_type: type[BaseModel], *, deadline: float) -> ModelResponse`; `ModelResponse` holds parsed output, actual model, request ID and nullable usage/cost. `ModelClient.decide(payload: dict, *, deadline: float) -> dict` uses the same owned transport/key; `close()` closes it once. Deadlines use loop monotonic time.

- [ ] **Write tests:** `test_routes_three_roles_in_one_request` asserts exactly one Decisions POST and choices match the returned answers; `test_invalid_route_starts_no_workers` parameterizes missing role, refusal, unknown tier, NaN and malformed probabilities; `test_all_model_urls_are_openrouter` checks Decisions alpha vs Responses paths and no hidden retries. Do not require both tiers to be chosen: that belongs to Luna.
- [ ] **Run failing tests:** `backend/.venv/bin/pytest tests/test_model_router.py -q`; expect missing adapter failures.
- [ ] **Implement transport and typed routing:** use the documented `choice` answer shape, three role questions and fast/reasoning option descriptions. Validate all requested answers without confidence thresholds. Read `DARWIN_ROUTER_MODEL` default `openai/gpt-6-luna-decisions`, `DARWIN_FAST_MODEL` default `openai/gpt-6-luna`, `DARWIN_REASONING_MODEL` default `openai/gpt-6-astra`; reuse the existing OpenRouter key. Keep API key out of repr/logs. Preserve old Director behaviour and model env setting. Team is opt-in via `DARWIN_AGENT_TEAM_ENABLED=false` default, strictly parse true/false.
- [ ] **Verify:** run `backend/.venv/bin/pytest tests/test_model_router.py tests/test_director.py -q`; all pass. Probe the three configured models through OpenRouter with minimal nonsecret requests; validate actual structured-response support, IDs and account access. Record sanitized outcome in `tests/INTEGRATION.md`. If access fails, mark team unavailable; do not substitute ordinary Luna chat for Luna Decisions.
- [ ] **Commit task-owned changes:** `feat: add OpenRouter Luna model routing`.

## Task 2: Separate specialist outputs without weakening candidate validation

**Files:** Create `backend/app/agents.py`, `tests/test_agents.py`; publish shared types in `backend/app/contracts.py`, `contracts/types.ts`, `contracts/schema.json`, `contracts/openapi.json`, and test `tests/test_contracts.py`; modify `backend/app/director.py` only to expose reusable conversion/validation helpers, retaining current tests.

**Interfaces:** `GeometryBrief(template: Literal['bridge','bell'], socket_id: str, entity_id: str)`; `NarrativeBrief(speaker_id: str, purpose: str)`; `CandidateBrief(key: Literal['a','b'], title: str, grounded_in_event_ids: list[int], objective: ObjectiveDraft, mechanic_tags: list[MechanicTag], preconditions: list[PreconditionDraft], interactions: list[InteractionDraft], intent_matches: list[IntentTag], geometry: GeometryBrief|None, narrative: NarrativeBrief|None)`; `BriefBatch(candidates: list[CandidateBrief])` exactly keys a,b. `BuildOutput(key: Literal['a','b'], entities: list[EntityDraft], navigation_patch: NavigationPatchDraft, scene_spec: SceneSpecDraft)` and `BuildBatch(items: list[BuildOutput])`. `NarrativeOutput(key: Literal['a','b'], lines: list[DialogueDraft])`, `NarrativeBatch(items: list[NarrativeOutput])`. Async provider methods `plan(ctx, model, *, deadline, repair=None) -> BriefBatch`, `build(ctx, briefs, model, *, deadline, repair=None) -> BuildBatch`, `narrate(ctx, briefs, model, *, deadline, repair=None) -> NarrativeBatch`; all use Task 1's client. Pure `assemble(briefs: BriefBatch, built: BuildBatch) -> DirectorDraft` sets dialogue=[] and copies objective fields exclusively from Director.

**Shared evidence types (publish with this task):** additive `AgentTaskRecord`: task_id, parent_task_id nullable, role (router/director/builder/narrative), attempt (1 or 2), status (pending/running/succeeded/failed/skipped/cancelled), requested_model, actual_model nullable, started_at/ended_at nullable UTC strings, duration_ms nullable finite nonnegative float, input_tokens/output_tokens nullable nonnegative ints, cost_usd nullable finite nonnegative float, input_artifact/output_artifact JSON objects, validation_errors list[str]. `AgentRunRecord`: schema_version=1, generation_id, branch_id, source_revision, mode='team', status (running/completed/failed/cancelled), tasks list[AgentTaskRecord]. Store maximum 16 tasks, 64KiB sanitized total trace; truncate artifact previews with explicit truncation marker, retaining IDs/model/timing/status.

- [ ] **Write tests:** `test_assembly_preserves_director_objectives` compares equality; `test_builder_key_mismatch_rejected` covers absent/extra/duplicate keys; `test_authored_reuse_needs_no_build` asserts empty entities, empty navigation additions and scene_spec=None; `test_two_mechanisms_still_required` runs assembled output through existing validator; `test_narrative_cannot_change_gameplay` rejects extra fields and >2 lines or >200-character text.
- [ ] **Run failing tests:** `backend/.venv/bin/pytest tests/test_agents.py -q`.
- [ ] **Implement types, prompts and assembly:** reuse existing draft types and schema conversion, forbid extras, require exactly two briefs and distinct mechanisms, copy authored IDs, prohibit executable geometry. Use existing validation reasons as repair input. Preserve the current prompt fixes regarding player objectives and automatic bridge activation.
- [ ] **Publish evidence contracts:** add the shared types above to `backend/app/contracts.py` and `contracts/types.ts`; regenerate `contracts/schema.json` and `contracts/openapi.json` with `make contracts`. Preserve old fixtures and GenerationRecord. Add `test_agent_evidence_roundtrip` in `tests/test_contracts.py`: assert valid task/run roundtrip equality, reject nonfinite duration and >16 task records.
- [ ] **Verify:** `backend/.venv/bin/pytest tests/test_contracts.py tests/test_agents.py tests/test_director.py tests/test_darwin.py tests/test_scenes.py -q`; all pass.
- [ ] **Commit task-owned changes:** `feat: separate gameplay scene and narrative proposals`.

## Task 3: Engine-owned parallel team execution and bounded repair

**Files:** Create `backend/app/agent_team.py`, `tests/test_agent_team.py`; modify `backend/app/engine.py`, `backend/app/main.py`; extend `tests/test_engine.py`.

**Interfaces:** `TeamJob` owns routing, tasks, deadline, repair state and per-job trace. `AgentTeam.start(ctx: DirectorContext, *, validate: Callable[[DirectorDraft],list[str]], report: Callable[[AgentTaskRecord],Awaitable[None]]) -> TeamJob`. `TeamJob.proposals() -> DirectorDraft`, `TeamJob.narrative() -> NarrativeBatch` are async; `cancel()` cancels and joins children. `AgentTaskRecord` is defined and published in Task 2. Keep existing injected `DirectorProvider.propose` path for baseline and fake tests; do not force team calls through a legacy loop that would rerun the whole team.

- [ ] **Write tests:** `test_builder_and_narrative_overlap` uses asyncio events, not sleeps; `test_proposals_do_not_wait_for_narrative` leaves Narrative blocked while proposals resolve; `test_one_repair_cycle_and_shared_deadline` verifies one reroute and one retry per affected role with no fresh deadline; `test_director_repair_invalidates_dependents` discards old geometry/lines; `test_supersession_cancels_children` verifies no later commit; `test_two_sessions_do_not_share_trace` checks identity isolation.
- [ ] **Run failing tests:** `backend/.venv/bin/pytest tests/test_agent_team.py -q`.
- [ ] **Implement the team job:** routing first, Director second, Builder/Narrative concurrently. Skip unused tasks. Assemble both candidates, reuse existing semantic checks and candidate-ID assignment, then existing selection and readiness lifecycle. Attribute repairs by output ownership from the spec; reroute failed/dependent roles with validation feedback. Preserve state-ineligible alternatives as evidence. After the repair cycle, accept available eligible candidates under the existing policy. No retries for provider refusal/unavailability; no paid rerun on persistence retry. Shutdown owns and joins every task.
- [ ] **Verify:** `backend/.venv/bin/pytest tests/test_agent_team.py tests/test_engine.py tests/test_director.py -q` with disposable Postgres configured. Explicitly assert no model await occurs inside the session lock by allowing a movement command to commit while workers are blocked.
- [ ] **Commit task-owned changes:** `feat: orchestrate bounded parallel game agents`.

## Task 4: Persist contributions and safely deliver late narrative

**Files:** Modify `backend/app/contracts.py`, `backend/app/engine.py`, `backend/app/main.py`, `contracts/types.ts`, `contracts/schema.json`, `contracts/openapi.json`; use existing `backend/app/store.py` KV API; extend `tests/test_engine.py`, `tests/test_api.py`, `tests/test_store_postgres.py`, `tests/test_contracts.py`.

**Interfaces:** consume Task 2 evidence types. `Engine._record_agent_task(sid: str, gen_id: str, task: AgentTaskRecord) -> None` and `_accept_agent_narrative(sid: str, gen_id: str, batch: NarrativeBatch) -> None` are async and serialized. New GET `/api/v1/sessions/{session_id}/generations/{generation_id}/agents -> AgentRunRecord | None`.

- [ ] **Write tests:** `test_trace_roundtrip_without_gameplay_revision_change`; `test_agents_endpoint_is_read_only` checks unknown 404 and legacy null; `test_late_narrative_released_once` covers arrival before/after activation and repeated persistence callbacks; `test_superseded_narrative_never_delivered`; `test_restart_marks_abandoned_tasks_cancelled_without_provider_calls`; `test_agent_trace_redacts_secrets_and_bounds_size` checks malformed provider messages and oversized artifacts.
- [ ] **Run failing tests:** `backend/.venv/bin/pytest tests/test_api.py tests/test_engine.py tests/test_store_postgres.py tests/test_contracts.py -q` against disposable Postgres.
- [ ] **Implement persistence and narrative release:** merge task updates under Engine lock into `agent_run:<generation_id>` using existing transactional KV writes without changing gameplay revision. Store validated narrative in `agent_narrative:<generation_id>` keyed to final candidate IDs. Reuse `_ready_lines`, condition checks and dialogue event/idempotency machinery for both existing candidate dialogue and supplemental lines; allocate supplemental IDs with distinct `agent_narrative` prefix. Never mutate selected candidates. Release only after activation, selecting current branch and candidate; reject unknown speakers/predicates. Narrative failure does not fail an active scene. Persist task errors even when proposals fail; retain cancelled traces on startup recovery and never restart paid work automatically.
- [ ] **Verify:** rerun Task 4 tests and `make check-contracts`; all pass, including old fixtures and historical generation reads. Implementation ruling: the KV interface maps explicit columns, so apply the additive agent evidence migration (schema version 2); verify fresh and hosted schema.
- [ ] **Commit task-owned changes:** `feat: persist agent evidence and conditional narrative`.

## Task 5: Display distinct contributions on the Darwin dashboard

**Files:** Create `frontend/src/evolution/AgentTeam.tsx`, `frontend/src/evolution/agentEvidence.ts`, `frontend/tests/agent-evidence.test.ts`; modify `frontend/src/evolution/EvolutionMonitor.tsx` and `frontend/src/shared/api.ts` only for the typed GET wrapper.

**Interfaces:** `getAgentRun(sessionId: string, generationId: string, signal?: AbortSignal): Promise<AgentRunRecord|null>`; pure `agentContributions(run: AgentRunRecord|null): AgentTaskRecord[]` returns chronological attempts; `AgentTeam({sessionId, generation}: {sessionId:string; generation:GenerationRecord})` renders evidence. Poll at 1000ms only while run.status=running, one outstanding request; abort/discard on generation change and stop on unmount. Use existing app styles and disclosure patterns.

- [ ] **Write tests:** `legacy_trace_is_not_a_fake_team` asserts explicit empty state; `failed_attempt_remains_visible_after_repair` retains both attempts; `unknown_usage_is_not_zero` preserves null; `pinned_generation_never_uses_latest_trace` checks IDs; `cancelled_run_stops_polling` tests fetch scheduling with injected timers/fetch.
- [ ] **Run failing tests:** `npm --prefix frontend test`.
- [ ] **Implement contribution cards:** main cards show objective, built scene reference/preview and conditional dialogue; supporting routing section shows selected models, probabilities, question criteria and timings. No fabricated reason text. Distinguish proposed/validated/activated/completed using existing generation/scene evidence. Show skipped roles honestly and label old single-Director generations without a team trace. Keep judge controls and game input unchanged; the monitor makes no mutation calls.
- [ ] **Verify:** `npm --prefix frontend test` and `npm --prefix frontend run build`; inspect live and pinned history at desktop and narrow widths; no cross-generation flash or overlapping polling.
- [ ] **Commit task-owned changes:** `feat: show agent contributions in Darwin monitor`.

## Task 6: Measure real provider behaviour and playable impact

**Files:** Create `tests/browser/agent-team-live.mjs`; update `tests/INTEGRATION.md`, `docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md`, `backend/.env.example` usage notes. Add sanitized JSON evidence at `docs/scenarios/evidence/agent-team-latency.json` only after real measurements exist.

**Interfaces:** browser runner accepts `DARWIN_GAME_URL`, `DARWIN_MONITOR_URL`, `DARWIN_API_URL`, `DARWIN_RUN_LABEL`, and `DARWIN_EVIDENCE_PATH`; it creates a fresh session via the existing API, plays through browser inputs and records generation/scene IDs, task timings, observed activation and final region/objective. No secrets, forced selection, direct gameplay DB edits or automatic repeated paid runs inside the script.

- [ ] **Write runner assertions:** expect real team traces with all called roles identified, readiness before activation, player on far_landing, objective completed and reload persistence. Assert monitor POST count=0 and uncaught page errors=0. Capture optional narrative separately; no assertion that every role must run when unnecessary. Accommodate a valid bell objective before bridge generation rather than assuming selection order.
- [ ] **Run negative control:** run against fake rehearsal mode and verify the real-provider acceptance check fails clearly; do not mislabel fake evidence.
- [ ] **Run local verification:** `make test` with disposable Postgres; all backend/frontend tests, both builds and contract checks pass. Inspect git diff for credentials and unrelated edits.
- [ ] **Run hosted comparison:** use existing ignored Supabase/OpenRouter configuration; explicitly run five single-Director and five team sessions with matching player inputs, alternating modes. Record every failed/timeout run too. Report individual stage durations, median, maximum, success counts and total reported usage/cost; never estimate missing cost as zero. Record DB commit spans using monotonic timing around actual commits and browser readiness spans separately, not one mislabeled 'AI latency'.
- [ ] **Verify impact:** retain a playable crossing screenshot and a dashboard screenshot linked to the same generation; demonstrate at least one narrative line with useful context and a real conditional release. Inspect stale-plan cancellation under a changed intent in a separate labelled robustness trial. Do not manufacture a repair for the live success claim; deterministic failure-injection tests already cover repairs.
- [ ] **Update handoff and commit:** add team spec/plan link, per-developer ownership and observed results to the current handoff; preserve historical evidence and limitations. Commit task-owned files as `test: verify routed agents with hosted playable scenes`.

## Self-review and execution gate

Coverage: role ownership and conditional delegation (2–3); Luna-only model selection and OpenRouter paths (1); repair/deadline/supersession (3–4); Supabase/recovery/narrative (4); visible contributions (5); hosted gameplay and latency evidence (6). All five Review Focus conditions have named tests. Task 2 publishes shared evidence types before Tasks 3–5 consume them. Existing APIs and fake provider fixtures remain supported.

Native implementation was selected by the user and completed on `codex/routed-agent-team`. Tasks 1–5 are implemented and tested; Task 6 evidence is recorded in [verification](../../scenarios/evidence/agent-team/verification.md). The whole-change review and regression fix pass are complete. This plan preserves its original task checklist as the design record; use the verification report for observed results and deviations.


Reliability revision (5 December 2026): reject Director-owned structural errors before specialist calls; retain bounded field-level schema feedback; cancel obsolete Narrative before regenerating its Director brief. Keep exactly one repair cycle. The shared model-work deadline increased from 30s to 60s because measured repair paths exhausted 30s; this is a safety cap, not a latency target or browser-activation SLA. Persistence and readiness can add time. Luna still selects every worker tier.
