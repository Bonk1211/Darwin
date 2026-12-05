# Member 2 — Darwin Engine and authoritative backend

> **Current Three.js-only direction — 5 December 2026:** The [two-dev handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) and [Supabase/Three.js design](../docs/superpowers/specs/2026-12-05-supabase-backend-design.md) supersede the build/export/asset-Storage pipeline and old ownership assignments below. Use trusted Three.js templates and persisted scene recipes, with server-authoritative activation. These older implementation details describe the former design; current code still needs the coordinated v3 migration. Gameplay/story requirements remain unless explicitly replaced.


Read the [latest PRD](../MVP_PRD_Offscript.md) and [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md). Your outcome: the player takes a valid route outside current proposals; committed consequences automatically produce a fresh next storyline, with internal alternatives, reproducible selection and preserved achievements.

## Authored-scenario handoff

Member 1 builds a repeatable authored scenario with a labelled local simulator while you implement deterministic gameplay endpoints. Agree navigation/input and command/state/event examples early; do not require the Director or Blender to test movement and interactions. Own the revised canonical schemas and enforce the same scenario rules server-side. Run identical action scripts against the live API before adding generation. Translate Member 1's art/placement/mechanics rulebook into validated constraints; never accept client-reported completion as truth.

Follow the [shared scenario and guardrails plan](../docs/authored-scenario-and-generation-guardrails.md). Correctness gates supersede the historical timed checkpoints below; the user has removed the implementation time cap.


## Supporting both deliverables and all display modes

Your backend supplies **Deliverable 1: Playable Game Frontend** and **Deliverable 2: Game Logic Evolution Dashboard** from the same state/events. The frontend's Play / Inspect / Demo selector changes layout only; it must not become a backend world field, pause command or generation trigger.

Continue processing existing actions/jobs while Inspect hides the game. Client readiness remains valid in any display mode. Verify a mid-build view switch preserves IDs and causes only one activation. Implement the separate `DARWIN_DEMO_TOOLS_ENABLED` setting and 403 behaviour in the [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md); selecting Demo or Inspect must never grant intervention/replay access. Expose its availability via health without secrets.

## Action-driven storyline responsibility

Internal candidates are engine proposals, not the player's allowed action set. Validate all supported moves/interactions independently of candidate membership. Derive passage traversal, consequential gate changes, item acquisition and objective completion from authoritative commits. Stated claims remain stated evidence.

Persist and deduplicate generation triggers by their committed milestone/source event IDs. Coalesce related outcomes into the latest meaningful snapshot; ordinary steps, failed commands, duplicate retries and event replay must not create fresh model work. `set_goal` can refine intent but is not required. Carry current unfinished objectives and applicable explicit preferences into the Director; never infer a permanent player type from one route.

If the player completes the seal objective by another route, preserve that achievement and supersede incompatible pending retrieval generations/jobs with a reason. Generate fresh next-beat proposals from resulting facts/location/inventory instead of merely re-ranking the obsolete plans. Keep committed history/world content intact. A late model/build/client callback cannot activate superseded work; uncertain Blender operations still block the single consumer.

Use `source_event_ids`, `evidence_ids`, `inherited_facts`, revision and existing supersession events to expose causality. Parent lineage follows the committed encounter. Extend fixtures and focused rule tests to cover no-text discovery, completion during a build, deduplicated milestones, relevant versus irrelevant changes, and refresh/restart recovery. If a structured field or fact must be added, coordinate Python/TypeScript/schema/fixture updates before consumers use it; this documentation does not claim new wire fields already exist.

## Zelda-like freedom within the supported rules

PRD 3.4 adopts TUNIC-inspired visuals; backend logic stays independent of camera and art style. Deliver Zelda-like freedom as consistent rules for the existing move/inspect/pickup/place/switch/sound vocabulary. Validate legal combinations and order from world state, ownership, range and preconditions; never require a selected candidate ID for ordinary gameplay.

Tell the Director the exact available mechanics, entities and capabilities. Unsupported freeform physics, climbing, vehicles, burning and arbitrary construction must not appear as executable promises. Generate bounded objectives/routes/interactions and approved bridge/bell specs that Member 3 can express in the shared visual palette. Keep aesthetics out of authoritative success checks.

Test two legal approaches to the same objective, including one outside current proposals; an unsupported action must fail honestly. The resulting facts trigger the next beat, preserve achievements and supersede incompatible work. The visual concept is not a new contract or a completed implementation.

## Current implementation baseline

After PR #1 merge, main `2613f37` already contains pure rules, Director, deterministic selection, contract v2, local playable frontend and standalone monitor/narration. The API still serves fixtures and rejects mutations; Supabase Store, migrations, build orchestration and real asset publication are unfinished. Use the reviewed two-dev plans below to integrate existing modules rather than recreate them. Local gameplay is not evidence of live backend integration; F1 in the handoff assigns that missing work. Play/Inspect/Demo currently apply to the local simulator; live monitoring uses a separate attached page.

## Ownership

This domain is now split between two backend developers. Follow [Dev A: playable world](../docs/superpowers/plans/2026-12-05-dev-a-playable-world.md), [Dev B: adaptive encounters](../docs/superpowers/plans/2026-12-05-dev-b-adaptive-encounters.md), and their [shared handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md). The [Supabase design](../docs/superpowers/specs/2026-12-05-supabase-backend-design.md) supersedes earlier local-database assumptions. A owns canonical contracts, PostgreSQL transactions, migrations, security, API and dependency/lock/env changes. B owns Director/selection/orchestration, serial builds and private Storage publication; all state mutations use A's store. Neither implements a second database or queue.

Own `backend/app/`, `contracts/`, backend dependency/lock files, schema export, state/rule tests and Supabase Postgres migrations, grants/RLS and private Storage setup. Coordinate contract changes. Member 3 owns `backend/builder/` and the Blender adapter. You own the only build queue and the only world commit path.

Use FastAPI/Uvicorn, Pydantic, Supabase Postgres via Psycopg and a hosted model's Python SDK. One process/worker for the demo. Use application lifespan to manage the queue consumer and MCP adapter lifecycle. Await Postgres queries within short transactions; never hold them across model, Storage, Blender or browser waits. Keep SSE as the live transport. Serve registered Storage objects through the same-origin asset route; runtime secrets stay server-side.

## Build tasks in order

1. **Freeze interface, first 30 minutes.** Publish schema version 1 and a fixture with WorldSnapshot, two distinct CandidatePlans, SelectionResult, AssetManifest and numbered events. Use the shared guide as source. Obtain coordinate approval from Members 1/3 and event-field approval from Member 4. Confirm model credentials without exposing them.
2. **Truth before AI, by 11:45.** Implement session creation, snapshot, commands, event persistence and SSE. Create initial facts and navigation. Apply move/interact using explicit rules. Record commands with body hash and receipt for idempotency. World changes and their events commit transactionally. Persist job progress separately without incrementing world revision unnecessarily.
3. **Director.** Trigger from committed milestones as defined above. Send source action/outcome evidence, resulting facts/location/inventory, current unfinished objective, supported mechanics and any explicit intent. Require two structured candidates in one call. Validate Pydantic output, legal effects, referenced entities, feasibility and different mechanisms. One bounded repair attempt for malformed/duplicate/impossible output; then explicit rejection. Never accept generated code or fabricate a second candidate.
4. **Darwin selection.** Store both alternatives and all checks. Evaluate hard preconditions first; independently verify supported goal/preference claims against candidate actions/completion conditions. Rank by declared policy. Start with documented component build units, e.g. prepared reuse 0, bell 1, bridge 2. This is a workload heuristic, not measured speed. Stable tie-break; no hidden presenter choice.
5. **State and intent inheritance.** Observed escape remains a fact; an explicit nonviolence instruction becomes a scoped supported predicate. No permanent player classification from one choice. GenerationRecord references parent, source events and inherited facts. Subsequent instructions supersede intent explicitly.
6. **Build integration, by 13:00.** Schedule only the winner. Call Member 3's `build_asset` through the single consumer. Persist returned metadata; validate/upload immutable GLB to private Supabase Storage, verify its checksum, then atomically register its object reference and emit `asset.ready`. Await frontend readiness without blocking ordinary requests. Recheck branch, goal and relevant facts before activation, then commit scene/navigation/objective together.
7. **Judge control and recovery, by 14:00.** Allowlisted intervention invalidates dependent work. Replay creates a separate labelled session from the pre-selection snapshot; preserve original history. Unknown Blender worker state blocks new builds. Restart marks unfinished jobs interrupted instead of guessing completion. No automatic retry of unknown in-flight mutations.
8. **Audio hook.** Give Member 4 approved dialogue and dependencies. Optional TTS orchestration lives server-side through a Member 4-owned adapter; publish audio via the asset registry. TTS failure cannot fail scene activation.

## Endpoints and contracts

Implement exactly the HTTP table and data/event shapes in [the shared guide](SHARED_CONTRACT_AND_INTEGRATION.md). Export generated OpenAPI/JSON Schema once the API exists; the Markdown is currently a specification, not evidence that endpoints work.

- Bound input lengths and queue length; a new goal can supersede older planning. Do not spawn unlimited model tasks from repeated clicks.
- Use same-origin asset IDs; never let a request choose a filesystem path.
- Session snapshot and replay cursor must be mutually consistent.
- Serve SSE replay from persisted events; register/live-poll without losing events between replay and live delivery.
- Compare-and-commit world updates. Unrelated movement triggers precondition recheck, not unconditional generation cancellation.
- Keep API keys and raw secret-bearing requests out of trace output.

## Handoffs

- To Members 1/4: functioning snapshot/commands/events before Director completion.
- To Member 3: typed BuildRequest and progress callback; you persist progress and schedule work.
- From Member 3: BuildResult or structured failure plus worker health, never direct world mutations.
- From Member 1: client load acknowledgment; this is necessary but not sufficient for activation.
- To Member 4: actual candidates, checks, selected ID and source events. No decorative progress percentages.

## Minimum pytest suite and done condition

Test legal escape, seal ownership, unavailable routes/items, no-harm validation, selection ranking/ties, one-observation evidence, relevant vs irrelevant fact changes, duplicate commands/callbacks, stale asset readiness, and transaction rollback on failed activation. Use fake provider/builder only for these rule tests; end-to-end must use real services.

Done: a player-discovered valid route and its committed consequences traverse the full chain without a typed prompt and GenerationRecord explains the same result shown in game. Refresh/retry cannot duplicate effects; interruption cannot silently activate obsolete content. Report measured latency and remaining failures to Member 4.

Cut extra agent roles, elaborate memory and speculative prefetch before hard validation or lineage. Never turn an invalid candidate into a successful result just to finish the demo.
