# OFFSCRIPT — Hackathon MVP PRD

Version 2 · Updated 4 December 2026 · Proposed, not implemented

Event: 5 December 2026, 10:00–16:30 build window. Team: four people. Demo device: MacBook Pro M4; memory configuration unconfirmed.

## 1. Product promise and one-line demo

**The judge leaves the intended boss encounter, supplies an unexpected goal, and watches an AI developer team construct a playable continuation—with inspectable decisions, validation and live Blender asset creation.**

Pitch: **“Leave the script. Watch the game build what happens next.”**

Primary achievement: a meaningful player decision changes the playable continuation. Equally important: judges can inspect the real work that caused that change. A new 3D object supports this proof; it is not the entire product.

The player-value hypothesis is greater agency: unconventional choices can remain playable without resetting the world. Different playthroughs may diverge; do not promise an unspoilerable, unexploitable or unlimited game.

This replaces the fixed ferryman-and-raft demo in version 1. The prior PRD is preserved in `MVP_PRD_Offscript_v1_archive.md`.

## 2. MVP boundary

Build a stylised top-down 3D diorama with click-to-move, a simple walkability grid, one starting encounter and one generated continuation. Provide text instructions and ordinary interactions. Speaking is optional; NPC text-to-speech and captions are the initial voice feature.

### Existing starting world

- A dragon guards a royal seal in a chamber. Initial objective: retrieve the seal.
- The player can leave through an accessible tunnel into a small playable transition area.
- The dragon, seal, tunnel, base terrain, one reusable NPC model and core interactions already exist. Label them as prepared content.
- A bounded adjacent build area provides space for the generated continuation.
- Exiting preserves the dragon and seal. The player is not teleported back.

### Supported game grammar

- Move across validated walkable cells; inspect; pick up or place an item.
- Interact with a switch/door; emit an audible distraction; have an NPC investigate a perceived event.
- Build a simple bridge/platform and activate its validated crossing route.
- Speak to an NPC or receive a short line; abandon or complete an objective.
- Completion conditions: reach a location, possess an item, activate an interaction, or satisfy a short conjunction of these conditions.

Free-form requests are accepted as input, but only these capabilities are executable. Unsupported requests receive a clear limitation and a feasible alternative. No generated gameplay code or arbitrary new physics.

Valid unconventional play changes the story. Engine faults, such as falling outside collision, trigger recovery to the last valid position; narrative adaptation does not replace bug handling.

## 3. Three-minute demo and judge intervention

The examples below illustrate supported outcomes, not scripts to hardcode as whole branches.

| Beat | Player/judge action | Required system behaviour | Proof |
|---|---|---|---|
| Establish | See dragon, seal and escape route. | Load known starting state. | Prepared entities and world revision are visible. |
| Depart | Judge abandons the encounter and leaves. | Commit escape; preserve existing facts. | Location changes; dragon alive; seal remains. |
| Surprise | Judge supplies a goal, e.g. “Get the seal without hurting the dragon.” | Director composes a next encounter from current state and supported mechanics. | Show exact input, sanitized model request/output and plan ID. |
| Build | Player explores the transition area. | Builder constructs one small structure/prop in Blender; dialogue is prepared concurrently after plan validation. | Actual job stages, elapsed time, Blender result and exported asset ID. |
| Challenge | Judge changes one relevant fact through a clearly labelled demo intervention, e.g. “The dragon cannot hear.” | Validate and commit the intervention; revise or reject an incompatible plan. | A sound-based distraction cannot remain a valid solution. |
| Play | Judge tries the generated continuation. | Activate validated geometry and mechanics; complete or fail the objective through play. | Same entities and events appear in game, inspector and event log. |

A permitted intervention changes an existing capability, inventory fact or goal; it cannot add unsupported mechanics. It is a judge/debug control, not an unexplained player power.

For example, an audible-distraction plan becomes invalid for a deaf dragon. The system may instead provide a supported crossing to an accessible retrieval point, or explain why no supported solution currently exists. It must not fabricate success.

Keep the last playable scene available during replanning. A fixed transition area must not become an endless corridor used to hide loading.

## 4. What the agent team actually does

| Role | Responsibility | Implementation |
|---|---|---|
| Director | Interpret meaningful decisions; propose objective, scene specification, character action and short dialogue. | One hosted-model call with structured output. |
| World Builder | Turn an approved specification into procedural geometry and a GLB export. | Python orchestration through Blender MCP and approved modelling operations. |
| Character Performer | Deliver approved dialogue with captions and appropriate existing animation. | TTS and presentation; reuse Director dialogue instead of requiring another model call. |
| Validator | Enforce state, supported mechanics, reachability and resource budgets. | Pydantic plus explicit code checks. Optional model review is not a correctness/security boundary. |

These are responsibilities in one backend, not four independent services. Display real stages honestly; do not imply every stage is a separate thinking model.

Autonomy means the team completes plan → build → validate → activate after the player's decision without requiring manual developer approval at each stage. Include one event-driven NPC decision/action if the core loop is stable; a large autonomous society is out of scope.

## 5. Selected technical architecture

| Layer | Choice |
|---|---|
| Client | React, Vite, TypeScript |
| Game renderer | Three.js through React Three Fiber; lightweight scene helpers |
| Backend | FastAPI, Uvicorn; one worker for the local demo |
| Schemas / rules | Pydantic; explicit deterministic game-rule functions |
| AI | Hosted model via its Python SDK; provider/model selected after access and latency checks |
| Asset creation | Local Blender + pinned Blender MCP installation + official MCP Python client |
| Persistence | SQLite, short transactions for world changes and events |
| Live updates | HTTP POST commands; Server-Sent Events for backend events |
| Audio | Direct hosted TTS initially; optional Agora conversational integration after the core loop works |
| Verification | pytest for state/rules/jobs; manual browser and full-demo rehearsals |

Assumption: cloud inference/voice is acceptable; confirm credentials and budget at the opening gate. Rendering, backend, persistence and Blender run locally. This is not an offline-AI claim.

```text
Player action → FastAPI → Director proposal → rules validate
                                                │
                         ┌──────────────────────┴──────────────┐
                         ↓                                     ↓
                 Serial Blender queue                 Dialogue / TTS
                         ↓                                     │
             MCP client → server → Blender                     │
                         ↓                                     │
                   GLB + manifest                              │
                         ↓                                     │
                 Asset / route checks                          │
                         ↓                                     │
                  Browser load-ready                           │
                         └──────────────┬──────────────────────┘
                                        ↓
                         Revalidate current state → commit
                                        ↓
                              SQLite + numbered events
                                        ↓
                            Game + proof panel update
```

Blender is the workshop; Three.js is the playable runtime. Blender Python executes inside Blender. No long Blender operation runs synchronously in the FastAPI request handler. Return a job ID promptly and process it through a managed queue.

## 6. Shared scene and state contract

Agree on these fields before four people build separate components:

- `session_id`, `branch_id`, `plan_id`, `source_revision`, `command_id`.
- Referenced facts/preconditions, objective and supported completion condition.
- Entities: stable ID, existing/new status, template, transform, material parameters and bounded asset specification.
- Interactions: target entity, allowed action and validated parameters.
- Walkability/collision footprint and entry/exit anchors.
- NPC knowledge, action and dialogue dependencies.
- Asset job IDs, immutable output paths and status.
- Origin event IDs for every new objective, item and action.

Backend is authoritative. Agents propose; one commit function validates and mutates state. Persist the state change and its event together. Deduplicate command/callback IDs to prevent duplicate item grants or resource consumption.

At activation, check branch identity and relevant preconditions against the latest state. A changed revision triggers revalidation, not automatic acceptance or rejection: unrelated movement must not invalidate every background build. A superseded goal or contradicted required fact makes the plan stale. Stale results never silently activate.

NPCs receive only available observations. A player's claim is recorded as reported information, not automatically as world truth.

## 7. Blender build constraints and guardrails

- One serial build queue and one collection per job. No concurrent writers to the same Blender scene.
- Runtime model output is a bounded specification. Trusted Python translates it into approved Blender operations; do not expose unrestricted `execute_blender_code` directly to player-driven output.
- Initial asset scope: one simple bridge/platform, wall arrangement, sign, chest or geometric prop. No new animated creatures, baking or detailed sculpting.
- Set explicit object, triangle, file-size and dimension budgets during the opening benchmark; enforce them before activation.
- Export GLB to a temporary file, validate, then publish under an immutable job-specific path. Browser must parse successfully before activation.
- Geometry provides appearance. Collision/walkability is explicitly supplied and checked against entrance, exit and clearance requirements.
- Generation deadline is bounded. A timeout marks the job failed but does not prove Blender stopped; block additional builds until the operation finishes or the worker is safely reset. Late results cannot activate.
- On failure retain existing playable state; use an explicitly labelled prepared/procedural fallback where available. Never report fallback content as a successful live Blender build.
- Dispose of replaced browser geometry, materials and textures. Keep only the current encounter and one prepared continuation.

A separate workspace or another AI reviewer is not a sandbox for arbitrary Python. The restricted operation interface is part of the MVP trust boundary.

## 8. Latency strategy

### Three speeds

1. Immediate local interaction: movement, inspection, existing doors and audio feedback require no model call.
2. Story decisions: call the Director on meaningful changes, not every frame or ordinary movement.
3. Background construction: Blender builds while the player explores the current area.

Generate one beat, not a whole story. Send relevant facts, recent events, inventory, goals and the mechanics catalogue; keep full history in storage. Ask for a compact plan and a short line. Validate in code, then prepare dialogue/audio and geometry concurrently where their dependencies permit.

A short response about an already committed escape can play before the next encounter exists. Dialogue promising a bridge or completed build must wait for the corresponding commitment. Cancel or suppress superseded audio.

### Limited preparation

When the player approaches an exit, prepare at most one likely continuation from the current state. Display it as speculative. On actual departure, revalidate it against the player's goal and current facts. Judge intervention invalidates incompatible prepared content.

This is live prefetching, not a prepared story branch. It is optional optimisation after the basic loop works. Do not spend scarce build time predicting many futures.

### Instrumentation and proposed targets

Record action received, plan returned, validation completed, first audible response, Blender start/end, export ready, browser loaded and scene activated.

- Immediate local input acknowledgement; no model needed.
- First meaningful spoken response target: 2–3 seconds for an ordinary story decision.
- Simple generated asset loaded target: within 30 seconds in at least four of five trials.
- Target at least 30 FPS during a background build at the actual presentation resolution.

These are acceptance targets, not measured performance. Report median, slowest response and failures from rehearsals. If construction misses the target, move it off the required path and disclose fallback usage. Do not stall players behind an indefinitely locked exit or filler dialogue loop.

## 9. Interface and proof of live generation

Game occupies approximately two-thirds of the screen; developer-team proof view occupies one-third.

Game: top-down scene, objective, inventory, text input, captions, mute control, interaction cues. Optional push-to-talk only after the core loop. Critical audio has visual equivalents.

Proof view:

- Director, Builder, Validator and Performer cards driven by actual backend events.
- Exact judge instruction and real job/request identifiers, elapsed times and sanitized structured outputs. Exclude credentials and hidden reasoning traces.
- Prepared vs speculative vs newly committed content labels.
- Validation results with concrete reasons, never a staged rejection.
- Before/after world facts, plus a short numbered event trail.
- Asset preview linked to the same ID used in the playable scene; optional Blender viewport shown separately during the reveal.

Both views consume the same state and event stream. On reconnect load a consistent snapshot and replay later event IDs; deduplicate events.

Evidence sequence: judge supplies an unprepared goal → inspect request/output → inspect validation → play result → judge changes a relevant condition → inspect and play the revised result. A colourful progress panel alone is not evidence. Explain that mechanics and modelling operations are programmed while plans and compositions are generated. Source inspection and logs support the claim; a short demo cannot prove the absence of every possible hidden script.

## 10. Acceptance and stress tests

| Test | Required result |
|---|---|
| Escape | New location reached; dragon/ seal facts preserved; no forced reset. |
| Ten unseen requests within advertised scope | Valid playable plan or honest rejection; no invalid committed state. |
| Judge changes a relevant capability | Incompatible plan is revised/rejected, not merely reworded. |
| Goal changes during Blender build | Stale output never activates. |
| Fresh asset round trip | Real Blender job exports; browser loads; supported interaction works with the same entity ID. |
| Unreachable bridge / invalid item references | Validator rejects before activation. |
| Duplicate command or callback | Exactly one effect/resource charge. |
| Blender disconnect/hang | Current game stays responsive; failure visible; queue does not overlap unknown running work. |
| Network outage | Existing mechanics remain playable; model/voice failure is explicit. |
| Browser refresh during generation | Snapshot and replay restore consistent state and job status. |
| Backend restart | Saved world restored; interrupted jobs are marked, never silently completed. |
| Ten asset replacements | Retained asset count remains bounded; observe frame rate and memory trend. |
| Five complete rehearsals | No hidden resets/manual database repairs; record latency and fallback use. |

Implement focused pytest checks for escape invariants, plan preconditions, stale result rejection, idempotency and failure preservation. Perform real Blender/browser round trips; mocks alone cannot validate that boundary. A recorded backup must be labelled recorded.

## 11. Four-person ownership and delivery gates

| Owner | Responsibility |
|---|---|
| 1 — Game | Scene, movement grid, interactions, loading and asset disposal. |
| 2 — Backend | Director, shared schemas, rules, persistence and commits. |
| 3 — Builder/audio | Blender MCP, approved operations, export, job recovery and TTS. |
| 4 — Proof/integration | Live panel, event replay, judge controls, stress trials and demo evidence. |

Adjust owners to actual skills; do not split the shared contract into incompatible implementations.

| Time | Gate |
|---|---|
| 10:00–10:30 | Agree scene contract. Verify model/TTS access and submit a simple Blender → GLB → browser trial immediately. Pin working versions. |
| 10:30–11:45 | Parallel work: playable starting/transition scene; state/events; one reliable Blender asset; proof panel using clearly labelled development fixtures. |
| 11:45–13:00 | Integrate text action → Director → validation → scene activation. Real events replace fixtures. |
| 13:00–14:00 | Live Blender integration, NPC speech and judge fact intervention. |
| 14:00–15:00 | Tighten visual reveal, failure recovery and latency; optional one-step prefetch only if the base loop is stable. |
| 15:00–16:00 | Stress tests, fresh judge requests and full rehearsals; reduce scope if targets fail. |
| 16:00–16:30 | Freeze, record labelled backup and prepare submission with actual Codex usage evidence. |

First cut optional voice input, lip-sync, speculative prefetch and elaborate effects. Keep text control, captions, inspectable events and state validation. If Blender fails the opening gate, explicitly revise the demo promise to procedural assembly in the browser; do not claim the Blender feature is complete.

Out of scope: full combat, multiplayer, arbitrary executable code, unlimited worlds, newly animated generated characters, local model inference, Redis/Celery infrastructure, separate agent services, vector database and timeline comparison.

## 12. Remaining unknowns and references

Unverified: exact Mac RAM; teammate experience; model/TTS credentials and budget; cloud approval; pinned Blender/MCP compatibility; round-trip latency; geometric playability and sustained frame rate. The M4 is a plausible host for this bounded cloud-assisted design, not a verified performance guarantee.

References used during design review:

- Event brief: `Sea x OpenAI Malaysia Participant Materials.pdf`.
- [React Three Fiber](https://r3f.docs.pmnd.rs/getting-started/introduction)
- [FastAPI deployment concepts](https://fastapi.tiangolo.com/deployment/concepts/)
- [FastAPI background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Community Blender MCP](https://github.com/ahujasid/mcp-for-blender)
- [Reported long-running Blender MCP issue](https://github.com/ahujasid/mcp-for-blender/issues/430) — a failure mode to test, not evidence our installation has the same bug.
- [Agora custom tools](https://docs.agora.io/en/ai/platform/build/tools/custom-tools) — optional; hosted tools require reachable HTTPS endpoints.

This document specifies intended behaviour. No implementation, benchmark or successful rehearsal is implied.
