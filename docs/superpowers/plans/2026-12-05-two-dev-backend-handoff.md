# Two-developer Darwin / Three.js Handoff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship persistent gameplay and adaptive Three.js encounters with two feature owners.

**Architecture:** Dev A owns live gameplay, Postgres and transport. Dev B owns proposals, scene recipes and procedural rendering. Both use the same authoritative FastAPI service; the game and separate monitor consume its HTTP/SSE state.

**Tech Stack:** FastAPI, Pydantic v2, Supabase Postgres, Psycopg 3, pytest, React, TypeScript, Three.js, React Three Fiber and the installed OpenAI SDK.

**Spec:** [Supabase and Three.js design](../specs/2026-12-05-supabase-backend-design.md). Read the [shared handoff](2026-12-05-two-dev-backend-handoff.md) with either developer plan. Revised 5 December 2026 for the user's Three.js-only direction.

## Proposed next increment — routed agent team

The [routed agent team plan](2026-12-05-routed-agent-team.md) and [design](../specs/2026-12-05-routed-agent-team.md) refine this handoff with Luna Decisions routing through OpenRouter, separate Director/Builder/Narrative contributions, and dashboard evidence. These are proposed changes awaiting plan review, not implemented features. Dev B owns model routing and specialist outputs; Dev A owns Engine integration, Supabase evidence and the dashboard. Existing playable scene checks and the single-Director baseline remain in scope.

## Implementation status — 5 December 2026

The current implementation branch provides contract v3, Supabase-compatible Postgres persistence, explicit OpenRouter routing to `openai/` models, live Three.js input and procedural scene readiness/activation. See [verification evidence](../../../tests/INTEGRATION.md). The task checklists below preserve the original planned work; they are not a claim that hosted rollout and performance acceptance have passed. Fill `backend/.env` and apply the reviewed migration before hosted testing. Replay of checkpoints already containing generated entities is explicitly unavailable; initial authored checkpoints remain supported.

## Global Constraints

- Python ≥3.11, FastAPI, Pydantic v2, Psycopg 3 and Supabase Postgres; React, TypeScript, Three.js and existing React Three Fiber frontend.
- Server-authoritative gameplay; all durable state/events/receipts commit in one short Postgres transaction. No model or browser waits inside it.
- Reuse existing authored scene, art, controls, pure rules, Director and selector. The local simulator remains an explicitly labelled independent mode.
- Exactly two normal proposals; one repair maximum; 60-second shared team proposal deadline. Player text ≤1000 characters; no executable model-generated code, shaders or arbitrary URLs.
- New scene content uses trusted bridge/bell templates only. Metres, Y-up, bridge span along X, unit scale; finite dimensions 0.1–12 m and validated authored placement.
- Initial incremental recipe budget: one new entity, at most 30 meshes and 20,000 triangles from a fixed template; recipe JSON ≤64 KiB. These apply to new content, not the whole authored world, and are proposed limits to measure.
- Late proposals or scene readiness cannot undo achievements or activate superseded work. Rendering success never proves gameplay success.
- Supabase credentials stay server-side. Use a restricted database role; no browser database writes, new login UI or Realtime stream. FastAPI remains trusted-local-demo scope.
- One backend instance owns generation scheduling. Inject UTC time; no sleep-based gameplay tests. Keep optional audio independent of gameplay.
- Contract v3 below is a planned coordinated migration from current v2, not already implemented. Preserve HTTP `/api/v1` prefix; schema version and route prefix are separate.

## Review Focus

- Contract migration must reach both apps, exports, fixtures and provider schemas (A1/B1).
- Local saves must not become live authoritative state (A5).
- Readiness received after supersession must not activate old content (B5).
- An uncertain commit/retry must not duplicate effects (A4/B5).
- Refresh must restore active procedural content without new model calls (A6/B4).

## Baseline and what changed

Main `2613f37` includes merged PR #1, tested pure rules/Director/selector, local playable Three.js art and a separate v2 monitor. PR checks passed with 198 backend tests, 100 frontend tests and both builds; those are historical baseline checks, not proof of this new plan. Supabase/live gameplay remain unfinished.

The user's Three.js-only decision removes Blender, GLB exports, serial geometry workers, file delivery and required Supabase Storage from the implementation plan. Existing legacy code is not deleted by this documentation change. The previous two-backend-only allocation becomes two feature owners covering the necessary frontend integration too.

## Ownership and files

| Owner | Existing files | New files | Outcome |
|---|---|---|---|
| A — persistent playable world | backend contracts/state/rules/main and exports; contracts/**; backend dependencies/env; frontend App, shared runtime/api/state, PlayableWorld/input/GameHud | backend/app/store.py, config.py, clock.py; Supabase config/migrations; Store/API/security tests | Live actions and reloadable server state, independent of AI |
| B — adaptive Three.js encounters | backend director.py/darwin.py; frontend ScenarioScene/SceneArt/RuinEnvironment; evolution monitor and its tests | backend/app/engine.py, scenes.py; frontend/src/game/GeneratedScene.tsx, sceneRecipes.ts; recipe/engine/renderer/demo tests | Outcome → proposal → validated procedural scene → playable continuation |

A alone owns canonical models, SQL, dependencies, lock/env, shared fixtures and main.py. B publishes concrete schema/Store requirements; A implements them. A owns live runtime state and inputs; B owns scene rendering. B's GeneratedScene is mounted by A through the agreed interface, avoiding simultaneous edits to App/runtime. Existing other teammates may help, but no third developer is required by this plan.

## Gate 0 and parallel order

- [x] Merge PR #1 and pull main at 2613f37, preserving plan edits.
- [ ] Record current base SHA at implementation, preserve local changes, run make test. Branch both developers from that base.
- [ ] A1 lands v3 scene contracts and fixtures with B's template agreement before downstream integration. No historical foundation cherry-pick.
- [ ] A verifies existing gameplay then implements A4 Store; B adapts existing selector/Director and builds B4 trusted template tests with saved recipes in parallel.
- [ ] Once A4 is ready, integrate B3 orchestration and A5 live transport; then B5 activation, A6 recovery and B6 demo.

```mermaid
flowchart LR
    C[A1: shared scene contract] --> A[A2-A4: rules and Postgres]
    C --> B[B1-B2: proposal integration]
    C --> R[B4: Three.js templates]
    A --> API[A5: live gameplay]
    A --> E[B3: durable orchestration]
    B --> E
    E --> X[B5: validated activation]
    R --> X
    API --> D[A6 / B6: recovery and real demo]
    X --> D
```

## Existing rules boundary

Keep rules.advance(state, now), rules.apply_command(state, cmd: InputCommand, now), rules.next_settle_at(state), rules.activate_continuation(state, plan, now). All are pure. Existing RuleResult carries state, accepted/rejection, outcomes, milestones, world_changed, movement_changed, completed_objective_ids, arrival_rejections and notes. Store consumes the result, maps milestone outcome indexes to event IDs, and does not increment its counters a second time. set_goal/say belong in A's command service, not input-only apply_command.

## Shared new interfaces

All names below are implementation decisions; they do not exist yet. Exact wire types are in the design's scene boundary.

```python
class Store:
    async def create_session(self, request: CreateSessionRequest, now: datetime) -> WorldSnapshot: ...
    async def snapshot(self, session_id: str) -> WorldSnapshot: ...
    async def load_state(self, session_id: str) -> WorldState: ...
    async def events_after(self, session_id: str, after: int, limit: int = 100) -> list[EngineEvent]: ...
    async def transact(self, session_id: str, fn: Callable[[Transaction], Awaitable[T]]) -> T: ...
    async def get_generation(self, session_id: str, generation_id: str) -> GenerationRecord: ...
    async def get_scene(self, session_id: str, scene_id: str) -> SceneRecord: ...
    async def pending_sessions(self) -> list[str]: ...
    async def session_ids(self) -> list[str]: ...
    async def generations(self, session_id: str) -> list[GenerationRecord]: ...
    async def create_replay(self, source_session_id: str, request: ReplayRequest, now: datetime) -> WorldSnapshot: ...

class Transaction:
    state: WorldState
    async def get_receipt(self, command_id: str, body_hash: str) -> CommandReceipt | None: ...
    async def save_receipt(self, command_id: str, body_hash: str, receipt: CommandReceipt) -> None: ...
    async def apply_rules(self, result: RuleResult, command_id: str | None, now: datetime) -> list[EngineEvent]: ...
    async def append_event(self, event: EngineEvent) -> EngineEvent: ...
    async def get_generation(self, generation_id: str) -> GenerationRecord: ...
    async def save_generation(self, record: GenerationRecord) -> None: ...
    async def claim_trigger(self, generation_id: str) -> GenerationTrigger | None: ...
    async def save_pending_trigger(self, trigger: GenerationTrigger | None) -> None: ...
    async def save_preselection(self, generation_id: str) -> None: ...
    async def get_scene(self, scene_id: str) -> SceneRecord: ...
    async def save_scene(self, record: SceneRecord) -> None: ...
    async def mark_scene_result(self, scene_id: str, body: SceneClientResult) -> None: ...
    async def scene_ready(self, scene_id: str) -> bool: ...
    async def commit_activation(self, candidate: CandidatePlan, scene_id: str | None,
                                generation_id: str, now: datetime) -> CommandReceipt: ...

class Engine:
    def __init__(self, store: Store, provider: DirectorProvider, clock: Callable[[], datetime]): ...
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    def notify(self, session_id: str) -> None: ...
    async def run_pending(self, session_id: str) -> None: ...
    async def client_result(self, session_id: str, scene_id: str, body: SceneClientResult) -> CommandReceipt: ...
    async def intervene(self, session_id: str, body: InterventionRequest) -> CommandReceipt: ...
    async def replay(self, session_id: str, body: ReplayRequest) -> ReplayResponse: ...
```

Store gets an AsyncConnectionPool at construction; lifespan owns/closes the pool. T is a TypeVar. Transaction methods share the locked connection; append_event assigns session/branch/revision/cursor. Missing or cross-session IDs map to 404. save_scene rejects changes to an existing recipe and only updates allowed status fields. Prepared reuse passes scene_id=None to activation. New content requires a ready matching scene and current candidate revalidation.

B exports `prepare_scene(candidate: CandidatePlan, *, generation_id: str, scene_id: str) -> SceneRecipe | None`. On the frontend, `GeneratedScene({record: SceneRecord, onResult: (sceneId: string, result: {status: 'ready'|'failed', error_code: string|null}) => void})` prepares pending content hidden and renders active content. A owns adding command_id/client_id/generation_id and retrying the same callback body through the API. Render callbacks cannot directly change navigation or inventory.

## Supabase and delivery gates

- [ ] A documents actual local CLI/migration/runtime-role setup; local tests reject hosted DB URLs. Each developer uses their own disposable stack.
- [ ] No bucket, upload service or extra Storage credentials. Hosted runtime connection is separate from earlier MCP OAuth setup.
- [ ] A proves three authored route recipes over HTTP with AI disabled. B proves deterministic scene construction before live orchestration.
- [ ] Full demo: no-text gate bypass → durable seal outcome → two real proposals → selected recipe → Three.js ready → atomic activation → cross the continuation.
- [ ] Supersede pending retrieval; late proposal/readiness cannot activate, remove the seal or duplicate events. Reconnect and restart reconstruct active scenes without fresh generation.
- [ ] Validate DB grants/RLS, uncertain commits, concurrent duplicates, second backend rejection, renderer version mismatch, WebGL loss and resource disposal.
- [ ] Run make test plus new local-Postgres tests and five real browser/model trials. Report timings and failures; no old geometry-work progress in the monitor.

## Self-review and execution handoff

A1 covers all v3 consumers; A2/A3 preserve tested gameplay; A4–A6 cover atomicity/live transport/recovery; B1/B2 adapt existing AI modules; B3–B5 cover durable recipes and safe rendering/activation; B6 proves the full chain. Frontend integration has explicit owners. The plan requires no extra autonomous agent: Director proposes, deterministic Darwin validates/selects, trusted Three.js templates render.

These documents authorize no implementation automatically. Review them before selecting native or subagent-driven execution; the two human developers can follow their assigned tracks from the agreed base.


## Implemented routed team — 5 December 2026

Native implementation lives on `codex/routed-agent-team`. Follow the [team plan](2026-12-05-routed-agent-team.md) and [spec](../specs/2026-12-05-routed-agent-team.md).

- Developer A owns `model_client.py`, `model_router.py`, `agent_team.py`, Engine lifecycle and Supabase evidence persistence. Luna Decisions chooses each worker model through OpenRouter. Director runs first; Builder and Narrative then overlap under a shared 60-second deadline and one repair cycle.
- Developer B owns role output contracts/prompts in `agents.py`, trusted Three.js recipes and dashboard evidence. Builder generates bounded scene data; Three.js renders it and FastAPI activates it only after browser readiness. Narrative cannot mutate gameplay.
- Shared boundary: v3 gameplay APIs remain compatible; the new read-only `/generations/{id}/agents` endpoint exposes actual task outputs, selected models, attempts, usage and timing. No Blender service or generated executable JavaScript.
- Apply `20261205090000_agent_evidence.sql` before starting this backend. The runtime now requires schema version 2. Existing schema-1 binaries need updating; the migration preserves gameplay records.
- Set `DARWIN_AGENT_TEAM_ENABLED=true` for the demo. Keep credentials in ignored `backend/.env`; use Supabase direct or **session-mode** pooler with verified TLS, never the transaction pooler.

Live acceptance crossed the generated bridge, completed its objective, retained state after reload, delivered the selected character line after activation and displayed all four real contributions. See [verification evidence](../../scenarios/evidence/agent-team/verification.md) for repeat trials and limitations.
