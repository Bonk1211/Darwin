# Member 2 Backend Implementation Plan (Darwin Engine)

Date: 5 December 2026. Branch: `codex/member-2-engine`. Nothing is committed automatically; the user reviews the working tree.

Sources of truth, in priority order: [authored scenario guardrails](../../authored-scenario-and-generation-guardrails.md), [Member 2 guide](../../../implementation/MEMBER_2_DARWIN_BACKEND.md), [shared contract](../../../implementation/SHARED_CONTRACT_AND_INTEGRATION.md), [PRD](../../../MVP_PRD_Offscript.md). Scenario geometry and gameplay rules mirror [Member 1's local scenario plan](2026-12-05-member-1-local-playable-scenario.md) (`ruin_v1`), which is the authored rulebook the backend must enforce server-side.

## Decisions confirmed by the user

| Topic | Decision |
|---|---|
| Director provider | OpenAI via the official OpenAI Python SDK, behind a pluggable `DirectorProvider` interface. Tests use a fake provider. Model name comes from configuration; never hardcode a guessed model ID. Missing credentials → honest `503`/failed generation, never fabricated candidates. |
| Movement contract | Draft **contract v2** now: elevation-aware surfaces, click-to-move, keyboard direction input, cancel/interrupt, reach-checked interaction. It mirrors `ruin_v1`. It is a **proposal requiring Member 1 review**; label it so in `contracts/README.md`. |
| Git | Work on `codex/member-2-engine`; do not commit or push. |

## Phase map and file ownership

Agents must edit only the files they own. Read anything. Run only your own tests plus `make check-contracts` while other phases run in parallel; full `make test` happens at phase gates.

| Phase | Agent | Owns (create/edit) | Depends on |
|---|---|---|---|
| 1 | **Contract v2 + scenario + navigation** | `backend/app/contracts.py`, `backend/app/export_*.py`, `contracts/**`, `backend/app/scenario.py`, `backend/app/navigation.py`, `backend/app/state.py`, `tests/test_contracts.py`, `tests/test_navigation.py`; minimal type-only compile fixes in `frontend/src/shared/*`, `frontend/src/game/WorldPreview.tsx`, `frontend/tests/*` | — |
| 2A | **Rules engine** (pure) | `backend/app/rules.py`, `tests/test_rules.py` | 1 |
| 2B | **Director** (OpenAI) | `backend/app/director.py`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/.env.example`, `tests/test_director.py` | 1 |
| 2C | **Darwin validation + selection** (pure) | `backend/app/darwin.py`, `tests/test_darwin.py` | 1 |
| 3 | **Persistence, API, SSE** | `backend/app/store.py`, `backend/app/clock.py`, `backend/app/config.py`, `backend/app/main.py`, `tests/test_api.py`, `tests/conftest.py` | 1, 2A |
| 4 | **Orchestration** | `backend/app/engine.py`, `backend/app/assets.py`, `backend/app/builder_queue.py`, `tests/test_engine.py`, `tests/test_demo_flow.py`; may extend `main.py`/`store.py` after Phase 3 finishes | all |
| 5 | Integration verification (lead) | review only, then fixes | all |

`backend/builder/` belongs to Member 3; do not edit it. Use its `build_asset(request, emit_progress)` signature and `BuilderError`. Tests inject a fake builder.

## Global engineering rules

- Python ≥3.11, FastAPI, Pydantic v2, stdlib `sqlite3`. Run Python via `uv --directory backend run --locked ...`; tests from repo root with `uv --directory backend run --locked pytest ../tests/<file>`.
- Backend is the only authority. Agents propose; one commit function mutates world state and writes its events in the same transaction.
- Deterministic and testable: inject a clock (`now()` returning aware UTC datetimes) everywhere time matters; no `sleep`-based tests; no real network in tests.
- Pure modules (`scenario`, `navigation`, `rules`, `darwin`) do no I/O and never import FastAPI or SQLite.
- Never accept client-reported success; never invent facts, preferences, candidates or progress percentages; never silently relax a rule to produce a winner.
- Bound everything: request text ≤1000 chars, one pending continuation, one serial Blender operation, one bounded Director repair attempt.
- Labels stay honest: fixtures say MOCK; scripted/fallback content is labelled; health reports real builder/director availability.
- Use Context7 for library docs (OpenAI SDK, FastAPI, Pydantic) before writing library-specific code.

## Contract v2 design brief (Phase 1 finalises names)

Keep v1 field names where semantics are unchanged; bump `contract_version` to `2` everywhere (Python, TS, fixtures, frontend guard in `api.ts`). Document every change in `contracts/README.md` under "v2 proposal — pending Member 1 review".

1. **Positions.** `Player` gains `position:[x,y,z]` (metres, Y-up, authoritative), keeps derived `cell:[x,z]` = floor of x/z, plus `region_id`. Entities keep `position`.
2. **Navigation.** Replace flat-only navigation with authored surfaces: `regions:[{region_id, x:[min,max], z:[min,max], height_at_z0, grade_z, requires_bridge}]` (height = `height_at_z0 + grade_z*(z - z_min)`), `solid_footprints`, and `barriers:[{barrier_id, kind:"gate"|"guard", segment, open}]` for the gate boundary (z=6, x∈[0,3)) and the guard edge (z=10, x∈[5,8)). Keep `walkable_cells`/`blocked_cells` only if still needed for bridge patches; prefer a region patch for the bridge deck.
3. **Movement.** `movement` becomes `null | {movement_seq, mode:"route"|"direction", path:[[x,y,z]], direction:[dx,dz]|null, started_at, arrives_at|expires_at, speed_mps}`. `movement_seq` is separate from world `revision`; motion does not bump revision or emit per-step events.
4. **Commands.** `move_to {destination:[x,y,z]}` (server BFS path), `move_input {direction:[dx,dz], input_seq}` (latest-wins; expires 0.25 s after last input, i.e. 15 ticks at 60 Hz), `stop {input_seq}`, `interact {entity_id, interaction_id}` (server checks reach ≤1.25 m 3D, |Δy| ≤0.5 m, unobstructed), `set_goal`, `say`. Movement commands may skip `expected_revision` conflicts (they are not topology edits) but must reject stale `input_seq`.
5. **Receipts.** `CommandReceipt` gains `status:"accepted"|"duplicate"|"rejected"`, optional `movement` and `rejection {code,message}` so the client can reconcile motion without an event flood.
6. **Facts.** Allowlist covers `dragon.alive`, `dragon.can_hear`, `dragon.distracted`, `dragon.alert`, `gate.open` (replaces `door.open`), `seal.owner`, `route.side_entered`, `bridge.active`, `player.region`. Facts stay typed; no evaluable code.
7. **Events.** Add `milestone.recorded {milestone_id, kind, source_event_ids}` and `outcome.committed {kind, entity_id, detail}` with kinds `gate_opened|gate_closed|dragon_distracted|dragon_alerted|seal_collected|route_side_entered|region_entered|objective_completed|bridge_activated`. Keep all v1 event types.
8. **Generation lineage.** `GenerationRecord` gains `trigger {milestone_ids, source_event_ids}`, `superseded_reason|null`, and stores `pre_selection_revision` for replays. `CandidatePlan.navigation_patch` becomes a region/barrier patch. Asset placement uses the reserved bridge socket: entry `[13,2,12.5]`, exit `[16,2,12.5]`, span 3 m along X, landing region `[16,20)×[10,15)` at Y=2.
9. **Fixtures.** `contracts/fixtures/demo.json` (MOCK, v2) must contain the PRD sequence: initial proposals (bell distraction / bridge) → player opens gate, enters side route, collects seal with dragon alive and undistracted → retrieval proposals superseded with a concrete reason → fresh continuation generation (two candidates, selection, bridge job) for "reach the far landing". Keep phases labelled.

## Module interfaces (later phases consume these)

```python
# scenario.py — authored ruin_v1, immutable
SCENARIO: Scenario                      # regions, footprints, barriers, entities, spawn, rules, palette, sockets
def initial_state(session_id: str, branch_id: str, now: datetime) -> WorldState
def validate_scenario(s: Scenario = SCENARIO) -> list[str]   # empty list = valid

# navigation.py — pure geometry
def surface_height(x: float, z: float, nav: Navigation) -> float | None
def can_traverse(a: Vec3, b: Vec3, nav: Navigation) -> bool
def find_path(a: Vec3, b: Vec3, nav: Navigation) -> list[Vec3] | None   # 4-neighbour BFS, order +x,+z,-x,-z
def sweep_move(p: Vec3, dx: float, dz: float, nav: Navigation) -> Vec3  # ≤0.05 m substeps, radius 0.22
def reachable(a: Vec3, b: Vec3, nav: Navigation) -> bool

# state.py — internal authoritative state (JSON-serialisable Pydantic)
class WorldState: ...                    # snapshot fields + private fields (input_seq, completed objectives, activations)
def to_snapshot(state: WorldState, *, last_event_id: int, jobs, generation_summaries) -> WorldSnapshot

# rules.py — pure transitions
def advance(state: WorldState, now: datetime) -> RuleResult          # lazily integrate motion; detect region crossings
def apply_command(state: WorldState, cmd: Command, now: datetime) -> RuleResult
def next_settle_at(state: WorldState) -> datetime | None             # when motion arrives/expires
@dataclass class RuleResult: state; accepted: bool; rejection: ApiError|None; outcomes: list[Outcome]; milestones: list[Milestone]; world_changed: bool

# darwin.py — pure validation/selection
def validate_candidate(c: CandidatePlan, state: WorldState, ctx: SelectionContext) -> CandidateValidation
def select(cands, validations, ctx) -> SelectionResult | None
def check_still_valid(c: CandidatePlan, state: WorldState, ctx) -> list[ValidationCheck]   # activation-time revalidation
BUILD_UNITS = {"prepared": 0, "bell": 1, "bridge": 2}

# director.py
class DirectorProvider(Protocol): async def propose(self, ctx: DirectorContext) -> DirectorDraft
class OpenAIDirector(DirectorProvider): ...                           # structured outputs, timeout, no secrets in logs
class FakeDirector(DirectorProvider): ...                             # deterministic, for tests only
async def propose_candidates(provider, ctx, *, source_revision, branch_id, id_factory, validate) -> ProposalOutcome  # ≤1 repair attempt

# store.py — SQLite, one connection, short transactions
class Store: create_session, load_state, commit(session_id, new_state, events, *, command=None) -> list[EngineEvent], record_receipt, get_receipt, events_after, save_generation, save_job, ...

# engine.py — orchestration
class Engine: handle_command, on_milestones, run_generation, on_build_result, on_client_result, activate, intervene, replay, recover_on_startup
```

## Phase acceptance gates

1. **Phase 1:** `make check-contracts` clean; `npm --prefix frontend test` and `run build` pass; `validate_scenario()` empty; navigation tests prove slope heights (`surface_height(6.5,8)=1`, `(6.5,10)=2`), unreachable far landing until bridge, gate/guard edges block both directions, guard BFS fails while gate route succeeds.
2. **Phase 2A:** Member 1's three recipes pass server-side (guarded blocked + alert, bell then pickup, gate bypass with undistracted living dragon) plus input expiry, stale `input_seq`, duplicate pickup → one seal, gate cannot close on player, through-wall use rejected.
3. **Phase 2B:** fake-provider tests: two distinct candidates, malformed → one repair → explicit rejection; duplicate mechanisms rejected; no fabricated second candidate; secrets absent from logs/records; OpenAI adapter maps SDK errors to stable codes.
4. **Phase 2C:** hard checks (references, preconditions, reachability with patch, completed-objective reissue, socket/bounds, supported mechanics, intent verified independently); ranking reproducible with stable tie-break; deaf dragon rejects sound plan; irrelevant fact change keeps winner.
5. **Phase 3:** durable sessions, idempotent commands (same ID+body → original receipt; different body → 409), transactional commit+events, SSE replay-then-live with no gap and dedupe by event ID, settle scheduler commits arrivals, restart reloads state, demo-tools 403 gate preserved.
6. **Phase 4:** no-text discovery → milestone → dedupe/coalesce → supersede retrieval plans → fresh two-candidate generation → selection → one build (fake builder) → `asset.ready` → client `loaded` → revalidate → atomic activation → far landing objective completes. Stale/late build never activates; Blender `unknown` blocks the queue; refresh/restart marks interrupted jobs; intervention revalidates; replay creates a labelled session.
7. **Phase 5:** `make test` green; end-to-end demo flow test with fake Director/builder; honest list of what still needs live credentials, Blender and Member 1 review.
