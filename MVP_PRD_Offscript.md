# DARWIN ENGINE — Hackathon MVP PRD

> **Current Three.js-only direction — 5 December 2026:** The [two-dev handoff](docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) and [Supabase/Three.js design](docs/superpowers/specs/2026-12-05-supabase-backend-design.md) supersede the build/export/asset-Storage pipeline and old ownership assignments below. Use trusted Three.js templates and persisted scene recipes, with server-authoritative activation. These older implementation details describe the former design; current code still needs the coordinated v3 migration. Gameplay/story requirements remain unless explicitly replaced.


Version 3.4 · Updated 5 December 2026 · TUNIC-inspired visuals, Zelda-like player freedom; runtime behaviour remains proposed

Event: 5 December 2026, 10:00–16:30 build window. Team: four people. Demo device: MacBook Pro M4; memory configuration unconfirmed.

## Current implementation direction: authored gameplay before generation

Member 1 first builds a resettable, authored 3D scenario and establishes the art direction and generation guardrails. Static means authored content, not a still image or forced action sequence. Players can approach, distract or discover the alternate path using consistent rules. The [scenario-first plan](docs/authored-scenario-and-generation-guardrails.md) defines deliverables, ownership and acceptance.

A labelled local simulator allows independent frontend work; Members 1/2 agree interface examples early. Connect deterministic backend endpoints and replay the same actions before enabling the Game Master/Director and Darwin. Generated continuations must obey the validated art, asset, placement and mechanic constraints established by the playable reference. Scripted continuations are test fixtures, never evidence of live generation.

Confirmed controls are keyboard plus click-to-move, with approach-before-use interactions. Walkable stairs/slopes provide real elevation, without overlapping floors. The noncombat dragon notices and blocks its route; distraction or bypass gets past it. A fixed-angle camera gently follows the player. Initial target is this Mac's laptop screen. The user chose ambition without a time cap; historical event-day schedules below are not current build deadlines. Current executable contracts still need coordinated revision for these controls and surfaces.


## 1. Identity, product promise and one-line demo

**Darwin Engine** is the system identity. The player-facing game name remains undecided; “Elsewhere” is an optional suggestion, not an approved name. Keep this existing document path so shared links still work.

**One-line demo: The player discovers a valid path outside Darwin’s current proposals; Darwin records what actually happened, retires obsolete plans and generates the next playable storyline from the resulting world state.**

Pitch: **“The story follows the path you discover—even when it wasn’t the path the game expected.”**

Primary achievement: player decisions cause meaningful changes to subsequent encounters. Equally important: the evolution is inspectable, from evidence to alternatives to selected playable result. Live Blender geometry supports this proof.

### What “evolution” means here

```text
OBSERVE                 Commit actual actions, outcomes and optional stated intent
    ↓
VARIATION               Generate two internal next-storyline proposals from those consequences
    ↓
SELECTION               Reject impossible candidates; rank feasible candidates
    ↓
INHERITANCE             Preserve world facts and record the selected plan's lineage
    ↓
EXPRESSION              Build and play the selected encounter
    ↓
FEEDBACK                Player may bypass the plan; actual consequences seed the next chapter
```

This is an evolution-inspired software design, not a biological simulation, genetic algorithm, model training or demonstrated long-term learning. Candidates are encounter plans, not evolved model weights. “Generation 1” means the first selected continuation from this session.

### Player-discovered paths are the core loop

The game presents a situation the player can explore. Candidate A and B are internal planning alternatives shown in the Evolution Monitor; they are never a mandatory player choice menu. A player may use either, combine existing interactions, ignore both or discover another valid route. No “choose neither” button or typed goal is required to make that action count.

**Worked example:** the dragon guards the seal. Pending proposals anticipate a bell distraction or an alternate bridge. The player discovers a prepared drainage passage, opens its gate using a supported interaction, enters from below and collects the seal. The backend commits the passage traversal, gate state and item transfer. The dragon remains alive. Retrieval plans are now obsolete; Darwin generates a new continuation from the player’s real location, inventory, opened passage and surviving characters. The continuation could concern the player’s onward journey through the opened ruins; its objective, route and dialogue must be generated and validated against that state, not selected from a hardcoded “drain ending.”

The drainage route is prepared traversable level design, not proof that AI invented a new movement mechanic. What is generated is the subsequent story beat and supported encounter composition. The MVP needs at least one independently discoverable route outside the current proposals; the player must actually traverse/use it. That route must remain available without selecting a candidate, submitting a prompt or waiting for a new asset.

“Unexpected” means outside the current proposals, not unknowable to the level designer. Do not manufacture a surprise label when the actual proposals already include the route. Do not infer a permanent stealth/pacifist personality from this one action. Preserve unfinished goals and explicit preferences; if the seal is already owned, never regenerate its retrieval quest or silently assign a new player preference. Offer the next situation for exploration, retaining the freedom to depart again.

A new storyline is generated one playable beat at a time. New text alone is insufficient: at least one supported objective, route, interaction or executable NPC behaviour must change because of committed consequences. The game remains bounded by existing mechanics, world rules and validated geometry.

### Player evidence and selection policy

- Record observed actions as facts: “left chamber without taking seal.” Do not infer a permanent pacifist/stealth personality from a single escape.
- Record explicit intent separately: “retrieve the seal without hurting the dragon.” Preserve its source event and scope; a later instruction can supersede it.
- Hard validation comes first: legal actions, existing references, reachable routes, objective feasibility, world consistency, explicit prohibitions and resource budgets.
- Among valid plans, prefer those satisfying the current unfinished objective and any applicable stated goal; then those matching a relevant expressed preference; then the smaller estimated build workload. Completed goals cannot be reissued. If no explicit goal exists, ground the next encounter in committed consequences and the current exploration context; do not invent a preference. Use stable candidate order for a final tie. Estimated workload is not a latency guarantee.
- Use structured predicates and code checks for supported goals/preferences. If free text cannot be mapped confidently, request a short clarification rather than inventing a preference.
- If neither candidate is valid, allow one bounded regeneration attempt with actual rejection reasons, then explain the limitation. Never relax a safety or world invariant to force a winner.
- Observed behaviour can inform the Director's alternatives, but the MVP does not claim validated psychological profiling. Explicit intent outranks tentative inference.

The player-value hypothesis is agency and relevant challenges, not automatically increased difficulty. Never punish every successful workaround or rewrite facts so the preferred story wins. Different playthroughs may diverge; no promise of an unspoilerable or unlimited game.

This is the only current PRD. Archived copies were removed at the user's request. See the [implementation pack](implementation/README.md) for the four member guides and [shared API contract](implementation/SHARED_CONTRACT_AND_INTEGRATION.md).

## 2. MVP boundary

### Two main user-facing deliverables

| Deliverable | Purpose and required output | Owner |
|---|---|---|
| **Playable Game Frontend** | Experience exploration, interactions, NPC dialogue, the selected generated encounter and persistent consequences. | Member 1 |
| **Game Logic Evolution Dashboard (Evolution Monitor)** | Inspect observed decisions, inherited facts, candidate logic, validation, selection, build progress and committed before/after changes. | Member 4 |

Both are required for the MVP. They are views within one application backed by the same Darwin Engine state/event stream, not separate products or independently simulated worlds. Members 2 and 3 supply shared backend and asset capabilities. The dashboard must show changes to objectives, routes, interactions and world facts; agent activity cards alone do not satisfy this deliverable.


Build a TUNIC-inspired stylised 3D diorama with a fixed angled/isometric camera with gentle player follow, keyboard and click-to-move, elevation-aware navigation for stairs/slopes, one authored starting encounter and one generated continuation. Provide text instructions and ordinary interactions. Speaking is optional; NPC text-to-speech and captions are the initial voice feature.

### Approved visual and play direction

**TUNIC-inspired presentation + Zelda-like player freedom + Darwin consequence-driven continuation.** TUNIC is the reference for a compact, readable isometric adventure; modern Zelda is the reference for exploration and flexible use of consistent world rules. These are design references, not a promise of either game's scope or mechanics. Use original characters, environments and interface artwork.

- **Camera/composition:** fixed angled/isometric view over a small connected ruin. Keep the player, relevant objects and traversable space legible at presentation size. Conceal routes through composition and environmental clues without making interaction targets unreadable; handle foreground occlusion. Do not add a free camera, climbing or jumping for this direction change.
- **Art:** simple sculpted silhouettes, restrained geometry, mossy stone, muted green/teal surroundings, warm light and gold objective accents. Use an original small adventurer and prepared dragon. Keep contact shadows and depth cues readable; atmosphere must not hide routes or suggest collision that does not exist. Establish one material/scale palette across prepared and generated assets.
- **Game HUD:** compact objective at upper left, small inventory, a nearby interaction prompt and optional goal/caption controls. The scene gets most of the frame. Candidate comparisons, generation logs and validation belong to the Evolution Monitor; no A/B choice cards on the game surface. A full-width Play concept frame does not imply separate deployed frontend applications.
- **Freedom:** players can move, inspect, pick up/place, operate switches and create supported sound distractions in any legal order. Rules depend on position, ownership and world state rather than membership in a generated plan. Multiple routes and combinations of these mechanics support independent discovery; do not promise arbitrary construction, freeform physics, burning, vehicles or universal object interaction.
- **Darwin's role:** record the consequences of the actual approach and generate the next supported story beat. Visual resemblance and a hidden passage alone do not prove adaptation. Preserve the player's achievements when their approach invalidates pending plans.

First art target: one coherent dragon/seal ruin containing a main approach, a discoverable gated drainage route and an adjacent continuation area. A bell and bridge remain the initial generated asset vocabulary. Prioritize readable navigation, consistent interaction cues and one convincing reveal over extra scenery or combat. Validate camera readability, generated/prepared asset consistency and frame rate in the actual browser; visual targets are unmeasured.

Reference frame: [game frontend concept v1](docs/concepts/game-frontend-v1.md), generated with image_gen. It is an art/layout reference, not a runtime screenshot, validated level map or evidence of implemented mechanics.

### Existing starting world

- A dragon guards a royal seal in a chamber. Initial objective: retrieve the seal.
- The player can leave through an accessible tunnel into a small playable transition area.
- The dragon, seal, tunnel, base terrain, one reusable NPC model and core interactions already exist. Label them as prepared content.
- A bounded adjacent build area provides space for the generated continuation.
- Include a prepared, discoverable alternate passage and gate connected to the same authoritative navigation/interactions. Its use can bypass the current proposals; its consequences are not a hardcoded storyline ending.
- Exiting preserves the dragon and seal. The player is not teleported back.

### Supported game grammar

- Move across validated walkable cells; inspect; pick up or place an item.
- Interact with a switch/door; emit an audible distraction; have an NPC investigate a perceived event.
- Build a simple bridge/platform and activate its validated crossing route.
- Speak to an NPC or receive a short line; abandon or complete an objective.
- Completion conditions: reach a location, possess an item, activate an interaction, or satisfy a short conjunction of these conditions.

Free-form requests are accepted as input, but only these capabilities are executable. Unsupported requests receive a clear limitation and a feasible alternative. No generated gameplay code or arbitrary new physics.

Valid unconventional play changes the story. Engine faults, such as falling outside collision, trigger recovery to the last valid position; narrative adaptation does not replace bug handling.

## 3. Judge demo: show evolution, not just generation

Target: three minutes. Times are rehearsal budgets, not measured performance. The examples below are supported possibilities, not fixed whole-story branches. Opening proposals must come from the actual starting snapshot and retain their real status; do not fabricate anticipated routes to stage a surprise. If generation includes the discovered route, show that honestly and still continue from the resulting consequences.

| Time | Stage | Live action and expected evidence |
|---|---|---|
| 0:00–0:20 | Situation | Show the prepared dragon/seal encounter and current internal proposals in the monitor, with their real status. The game offers movement and interactions, not candidate-selection buttons. |
| 0:20–0:50 | Player discovery | Judge explores a valid alternate passage, operates its gate and retrieves the seal through ordinary gameplay. No new goal submission or debug fact toggle is needed. |
| 0:50–1:10 | Observe and inherit | Show committed action IDs and before/after state: gate open, seal owned, dragon alive. Mark incompatible pending plans superseded with a concrete reason. |
| 1:10–1:40 | Next storyline | A real Director request uses that resulting state to propose two internal next-beat candidates. Validate/select one; do not regenerate the completed retrieval objective. |
| 1:40–2:20 | Expression | Build only the selected new asset if needed; show real stages, load acknowledgment and backend activation while existing exploration continues. |
| 2:20–2:45 | Play | Enter/use the new continuation and show a gameplay consequence causally connected to the discovered route. |
| 2:45–3:00 | Explain | Trace actual action → facts → superseded assumptions → generated continuation. A judge fact-change replay is a supplementary stress test, not the main proof of player freedom. |

Suggested presenter lines:

- Opening: **“The engine has ideas about what comes next. You can find your own way.”**
- Variation: **“You took another route. These new continuations start from what actually happened.”**
- Selection: **“Here is why this plan is feasible and why it was selected.”**
- Inheritance: **“The world kept the consequences: the dragon did not disappear because you chose another route.”**
- Closing: **“Darwin Engine carries your decisions forward into the next playable encounter.”**

### A meaningful live challenge

Choose a condition relevant to a candidate that actually appeared: if a plan depends on sound, toggle the dragon's hearing; if it needs wood, remove the unspent wood. The UI permits only existing capabilities, resources or goals. Label this as a judge/debug intervention, not a player superpower.

Perform it before activation when the live sequence allows. Otherwise, use a clearly labelled replay from the pre-selection snapshot. Do not retroactively undo a collected seal or pretend a completed build is still pending. Revalidate stored candidates first; a new model call is needed only if none remains feasible.

A deaf dragon must not be distracted by sound. An unaffected plan may remain selected; do not force a different outcome for theatre. If the chosen plan changes, any obsolete queued result is marked superseded. All build statuses remain truthful.

### Evidence limits and fallback

The proof is the connection between a player-discovered valid approach, committed consequences, obsolete plans, freshly generated internal alternatives and a playable continuation. A typed prompt or judge fact toggle alone does not demonstrate this loop. A decorative branching tree or random variation alone does not demonstrate adaptation. Do not claim this one cycle proves long-term personalisation.

On missed generation deadlines, keep the existing scene playable and disclose use of a prepared fallback. The fixed transition must not become an endless corridor. Report whether the live build succeeded; a fallback is not evidence that it did.

## 4. What the agent team actually does

| Role | Responsibility | Implementation |
|---|---|---|
| Director | Read committed action outcomes, unfinished goals and inherited facts; propose two internal next-storyline beats using supported mechanics. | One hosted-model call returning two distinct structured candidates, each with a short dialogue draft. |
| World Builder | Turn an approved specification into procedural geometry and a GLB export. | Python orchestration through Blender MCP and approved modelling operations. |
| Character Performer | Deliver approved dialogue with captions and appropriate existing animation. | TTS and presentation; reuse Director dialogue instead of requiring another model call. |
| Validator | Enforce state/mechanics/reachability/budgets; select feasible candidates using the declared policy. | Pydantic plus explicit code checks. Optional model review is not a correctness/security boundary. |

These are responsibilities in one backend, not four independent services. Display real stages honestly; do not imply every stage is a separate thinking model.

Autonomy means the team completes plan → build → validate → activate after the player's decision without requiring manual developer approval at each stage. Include one event-driven NPC decision/action if the core loop is stable; a large autonomous society is out of scope.

## 5. Selected technical architecture

Persistence revision, 5 December 2026: use the [Supabase design](docs/superpowers/specs/2026-12-05-supabase-backend-design.md) and [two-developer handoff](docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md). Backend Dev A owns persistent gameplay/migrations; Dev B owns adaptation/build publication. This is the selected implementation plan, not a completed runtime migration. Supabase MCP access is development tooling; FastAPI uses separate runtime credentials. No new browser Auth/Realtime or Edge Function runtime is required.

| Layer | Choice |
|---|---|
| Client | React, Vite, TypeScript |
| Game renderer | Three.js through React Three Fiber; lightweight scene helpers |
| Backend | FastAPI, Uvicorn; one worker for the local demo |
| Schemas / rules | Pydantic; explicit deterministic game-rule functions |
| AI | Hosted model via its Python SDK; provider/model selected after access and latency checks |
| Asset creation | Local Blender + pinned Blender MCP installation + official MCP Python client |
| Persistence | Supabase Postgres, short row-locked transactions for state, receipts and events |
| Asset storage | Private Supabase Storage; validated GLBs served through the existing backend asset route |
| Live updates | HTTP POST commands; Server-Sent Events for backend events |
| Audio | Direct hosted TTS initially; optional Agora conversational integration after the core loop works |
| Verification | pytest for state/rules/jobs; manual browser and full-demo rehearsals |

Assumption: cloud inference/voice is acceptable; confirm credentials and budget at the opening gate. Rendering, FastAPI and Blender run locally; Supabase Postgres and private Storage are hosted. Gameplay persistence requires network access. This is not an offline demo claim.

```text
Player explores → authoritative action/outcome commit → milestone trigger
    → retire incompatible plans → two internal next-beat proposals → validate + select
                                                │
                         ┌──────────────────────┴──────────────┐
                         ↓                                     ↓
                 Serial Blender queue                 Dialogue / TTS
                         ↓                                     │
             MCP client → server → Blender                     │
                         ↓                                     │
                   GLB + manifest                              │
                         ↓                                     │
          Asset / route checks + private Storage upload                          │
                         ↓                                     │
                  Browser load-ready                           │
                         └──────────────┬──────────────────────┘
                                        ↓
                         Revalidate current state → commit
                                        ↓
                              Supabase Postgres + numbered events
                                        ↓
                            Game + proof panel update
```

Blender is the workshop; Three.js is the playable runtime. Blender Python executes inside Blender. No long Blender operation runs synchronously in the FastAPI request handler. Return a job ID promptly and process it through a managed queue.

## 6. Shared scene and state contract

Agree on these fields before four people build separate components:

- `session_id`, `branch_id`, `generation_id`, `parent_generation_id`, `plan_id`, `source_revision`, `command_id`.
- Evidence: source event, observed action, explicit intent, supported intent predicates, scope and superseded status.
- Candidate set: two plan IDs, parent revision, preconditions, mechanic tags, rule results, ranking factors, selected ID and selection reason.
- Inherited facts and eventual outcome event IDs. Persist alternatives and rejection reasons, not just the winner.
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

### Action-driven generation and supersession

Generation follows meaningful committed milestones: entering a new encounter region, opening a consequential route, acquiring the objective item or completing/abandoning an objective through supported rules. Ordinary footsteps, failed commands, repeated interactions, refresh and SSE replay do not each trigger a model call. A passage traversal is derived from validated positions/region transitions; typing “I found a tunnel” is only stated evidence.

Member 2 persists a deduplicated milestone trigger with its source event IDs, resulting snapshot revision and relevant dependencies. Coalesce related actions while planning/building so the newest meaningful state is considered without unbounded requests. Keep at most one pending continuation and one serial Blender operation. Optional `set_goal` refines intent; it is not the sole generation trigger.

When a meaningful action invalidates a pending plan’s objective, route assumptions or dependencies, record why it is superseded, retire queued jobs and suppress stale dialogue. Never activate a late load/build result. An uncertain running Blender job remains serially blocking until it finishes or is safely reset. Existing committed world content and player achievements are preserved; superseding a future plan never rewrites history. Unrelated movement does not invalidate a compatible plan.

Generate fresh alternatives when actual consequences require a new story beat, including when the old objective is already complete. Do not merely re-rank obsolete retrieval plans. Relevant fact interventions can still revalidate stored candidates when their objective remains applicable. Record source action/outcome events in the next GenerationRecord; parent lineage follows the actual committed encounter, while superseded proposal records remain inspectable history.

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
2. Story decisions: call the Director after deduplicated committed milestones, with optional explicit goals; not every frame or ordinary movement.
3. Background construction: Blender builds while the player explores the current area.

Generate one beat, not a whole story. Send relevant facts, recent events, inventory, goals and the mechanics catalogue; keep full history in storage. Ask for two compact candidates and short dialogue drafts in the same call. Validate and select one; build only that winner. Do not run two Blender builds to illustrate variation. Validate in code, then prepare dialogue/audio and geometry concurrently where their dependencies permit.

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

### Play / Inspect / Demo display modes

A persistent, keyboard-accessible mode selector is visible in all three modes. “Full-width” means the application content area, not the browser Fullscreen API.

| Mode | Layout | Purpose |
|---|---|---|
| **Play** | Game fills the content area; dashboard hidden. | Experience the adventure with objective, controls, goal input and captions available. |
| **Inspect** | Evolution Dashboard fills the content area; game hidden. | Read candidate logic, validation, selection and inherited consequences in detail. |
| **Demo** | Game approximately two-thirds, dashboard one-third at presentation width. | Default on a fresh launch; judges see action and explanation together. |

Modes are presentation state, not separate sessions. Switching preserves the player, inventory, objective, generation, job, event cursor, camera and dashboard selection. It must not remount/reset the game, reconnect SSE, trigger a model/build request or replay audio. Resize the canvas/camera when returning to a visible game view. Keep shared state, loaders and job acknowledgments running while a view is hidden.

Inspect disables new movement/interact input; an already accepted movement, simulation timers and backend generation continue. It is not a pause mode. Clearly indicate “World continues live” and allow returning to Play/Demo. Suppress game shortcuts whenever focus is in a text input, dashboard or mode selector. Narration/captions use one shared queue and stay available in every mode; toggling a mode never restarts a line.

At narrow widths, Demo stacks game then dashboard; each remains usable without horizontal overflow. Store the selected mode in sessionStorage for refresh; missing/invalid values fall back to Demo. Restoring a view does not replace normal world snapshot recovery.

The display mode does not grant judge privileges. Intervention/replay controls are available in Inspect/Demo only when the backend's separate demo-tools setting permits them; changing the UI tab cannot enable those endpoints.

Member 1 owns mode state, shell, shared client/store and canvas lifecycle. Member 4 owns responsive dashboard content and shared audio/caption presentation. Member 2 keeps APIs mode-independent and enforces judge-tool permissions; Member 3's build lifecycle continues in every mode.

### Content of the two deliverables

Game: fixed angled/isometric scene, compact objective, small inventory, contextual interaction cues, optional goal input, captions and mute control. Optional push-to-talk only after the core loop. Critical audio has visual equivalents.

Proof view:

- Main heading: **Darwin Engine — Evolution Monitor**.
- A compact causal lineage: actual player action → committed consequences → internal next-beat proposals → selected continuation. Show earlier superseded proposals alongside their reasons. Rejected/unbuilt proposals remain distinguishable from actual world locations.
- **Observed / Stated / Inherited** strip distinguishes action evidence, player instruction and persistent facts.
- Candidate cards show supported mechanism, validation checks and selection factors. No invented “fitness 97%” score or arbitrary personality bars.
- Winner label links to the actual built scene; pending, superseded and failed jobs retain their true status.
- A **What survived?** panel shows inherited facts before/after play, and **What changed?** shows committed consequences.
- Expandable Director, Builder, Validator and Performer details are driven by actual backend events.
- Exact judge instruction and real job/request identifiers, elapsed times and sanitized structured outputs. Exclude credentials and hidden reasoning traces.
- Prepared vs speculative vs newly committed content labels.
- Validation results with concrete reasons, never a staged rejection.
- Before/after world facts, plus a short numbered event trail.
- Asset preview linked to the same ID used in the playable scene; optional Blender viewport shown separately during the reveal.

Both views consume the same state and event stream. On reconnect load a consistent snapshot and replay later event IDs; deduplicate events.

Evidence sequence: judge discovers a route outside current proposals → commits a gameplay outcome → inspect resulting facts and superseded plans → inspect fresh continuation generation/validation → play the new beat. Optional goals and judge interventions are supplementary. A colourful progress panel alone is not evidence. Explain that mechanics and modelling operations are programmed while plans and compositions are generated. Source inspection and logs support the claim; a short demo cannot prove the absence of every possible hidden script.

## 10. Acceptance and stress tests

| Test | Required result |
|---|---|
| Two deliverables | Playable game and Evolution Dashboard both work against the same session; dashboard shows actual logic/fact changes, not only activity. |
| Display modes | Play, Inspect and Demo render their stated layouts; default is Demo; keyboard navigation and narrow-width stacking work. |
| Mid-build mode switch | Switch Demo → Inspect → Play during generation: one request/job/stream, no reset, no duplicate acknowledgment, asset activates once. |
| Mode input/audio | Inspect blocks new game movement; accepted work continues. Typing never moves the player; captions remain available and narration does not replay. |
| Mode refresh | Mode preference restores alongside authoritative world/job recovery; IDs and state agree across both views. |
| Judge-tool separation | Selecting Inspect/Demo never enables backend-disabled intervention/replay endpoints. |
| Player-discovered route | Player ignores both internal proposals, traverses another valid route and changes the world without a candidate choice or typed prompt. |
| Action-driven continuation | A committed milestone triggers fresh next-beat generation with source event IDs and resulting state. |
| Completed objective | Already-owned seal stays owned; obsolete retrieval plans are superseded and a new beat is generated. |
| Trigger deduplication | Retry, replay and refresh cause no extra generation; unrelated movement preserves compatible plans. |
| Escape | New location reached; dragon/ seal facts preserved; no forced reset. |
| Variation | One real request yields two mechanically distinct proposals; duplicates trigger one bounded retry or an explicit inability to provide alternatives. |
| Selection | Stored rule results and declared ranking policy reproduce the selected candidate; no presenter-picked winner. |
| Evidence calibration | One escape remains one observation; explicit intent is recorded separately and can be superseded. |
| Inheritance | Generation 1 references its parent and source events; world facts persist unless changed by a committed action. |
| Causal comparison | From the same snapshot and stored candidates, changing a relevant precondition invalidates its dependent plan; irrelevant changes do not force a new winner. |
| Bounded cost | Two candidate proposals cause at most one active Blender build; no branching explosion. |
| Ten unseen requests within advertised scope | Valid playable plan or honest rejection; no invalid committed state. |
| Judge changes a relevant capability | Incompatible plan is revised/rejected, not merely reworded. |
| Goal changes during Blender build | Stale output never activates. |
| Fresh asset round trip | Real Blender job exports; browser loads; supported interaction works with the same entity ID. |
| Unreachable bridge / invalid item references | Validator rejects before activation. |
| Duplicate command or callback | Exactly one effect/resource charge. |
| Blender disconnect/hang | Current game stays responsive; failure visible; queue does not overlap unknown running work. |
| Network outage | Model/voice failure leaves supported gameplay available while the backend is reachable; backend outage preserves the scene but cannot authorize new movement. |
| Browser refresh during generation | Snapshot and replay restore consistent state and job status. |
| Backend restart | Saved world restored; interrupted jobs are marked, never silently completed. |
| Ten asset replacements | Retained asset count remains bounded; observe frame rate and memory trend. |
| Five complete rehearsals | No hidden resets/manual database repairs; record latency and fallback use. |

Required discovery cases: ignore both current proposals and finish through the prepared alternate route without typing; change an important fact mid-build; complete the objective before its queued asset arrives; repeat a trigger via retry/reconnect; move without changing relevant facts; refresh after the new continuation activates. Verify one committed outcome, bounded generation, preserved achievements and no stale activation.

Implement focused pytest checks for escape invariants, plan preconditions, stale result rejection, idempotency, selection policy, inherited facts and failure preservation. Perform real Blender/browser round trips; mocks alone cannot validate that boundary. A recorded backup must be labelled recorded.

## 11. Four-member task delegation and integration gates

Detailed instructions: [Member 1 — game](implementation/MEMBER_1_PLAYABLE_WORLD.md), [Member 2 — backend](implementation/MEMBER_2_DARWIN_BACKEND.md), [Member 3 — Blender](implementation/MEMBER_3_BLENDER_BUILDER.md), [Member 4 — proof/demo](implementation/MEMBER_4_EVOLUTION_DEMO.md). All members use the [shared contract and integration guide](implementation/SHARED_CONTRACT_AND_INTEGRATION.md).

Assign actual names at kickoff. These are human team responsibilities, not four independent AI services. One shared contract and one runnable integration branch are mandatory.

| Member | Owns | Concrete deliverables | Done when |
|---|---|---|---|
| **1 — Playable world** | React/Three.js game scene | Starting chamber, independently discoverable passage and transition; keyboard and click-to-move with stairs/slopes; inventory and supported interactions; GLB loading; readiness callback; collision activation and disposal. | Receives a valid manifest, loads a new bridge/prop without restart, and the player completes its supported objective. |
| **2 — Darwin Engine/backend** | FastAPI, Director, authoritative state and selector | Pydantic contract; milestone detection/deduplication and internal next-beat generation; evidence/intent separation; deterministic selection; Supabase Postgres commits/events; precondition checks; idempotency and stale-job protection. | A committed discovery/outcome triggers fresh grounded variants and a valid next beat without a typed prompt; rule tests pass. |
| **3 — Blender construction** | Local asset pipeline | Working pinned MCP setup; restricted primitive/modelling operations; serial jobs; bridge/prop export; dimensions/anchors/budget validation; failure/reset procedure. | Five fresh simple builds export and load through Member 1's interface; timing and failures are recorded. |
| **4 — Evolution proof and demo** | React proof UI, audio integration and end-to-end verification | Actual-versus-anticipated path and supersession proof; lineage/candidate cards; evidence and inheritance inspector; live event replay; judge intervention control; short NPC TTS/captions; stress matrix and presenter runbook. | Judge can trace one action through actual candidates, selection, build and playable result; refresh and failure status are truthful. |

Member 4 is integration/rehearsal coordinator, not sole owner of all testing. Each member verifies their boundary and fixes its failures. If overloaded, cut TTS before cutting the evolution proof; captions/text remain.

Display-mode handoff: Member 1 supplies `viewMode` and `setViewMode` through the shared shell; Member 4 builds the dashboard to occupy either full width or the Demo panel. These are frontend-only values, not additions to the world/API schema. All four verify a mode change during a real build before the demo.

### Shared contract in the first 30 minutes

Member 2 updates the versioned fixture to include the pre-discovery proposals, committed alternate-route outcome, supersession reason and fresh continuation, using WorldSnapshot, Evidence, CandidatePlans, SelectionResult, AssetManifest and numbered EngineEvents. Keep the phases distinctly labelled; the current scaffold fixture does not yet cover this sequence. Member 1 approves coordinates, units, walkability and readiness semantics. Member 3 approves geometry limits and export conventions. Member 4 approves event fields needed to display real evidence.

Implementation ownership boundaries (scaffold paths exist; live behaviour remains to implement):

- Member 1: `frontend/src/game/`.
- Member 2: `backend/app/` and shared contract definitions/fixtures.
- Member 3: `backend/builder/` and Blender scripts; fixed backend adapter contract with Member 2.
- Member 4: `frontend/src/evolution/`, audio presentation, integration scenarios and demo notes.

Avoid concurrent edits to central schemas. Member 2 coordinates schema changes; all consumers update in the same integration checkpoint. Use a shared fixture for early development, visibly labelled mock data; the final demo must use real calls and events.

### Required handoffs

1. **2 → 1 and 4:** initial snapshot and event stream; both screens show the same revision.
2. **2 → 3:** selected job only, with branch ID, manifest specification, bounded parameters and output directory.
3. **3 → 2 → 1:** ready asset manifest; frontend reports load-ready or load-failed. Backend revalidates before activation.
4. **1 → 2:** player command and interaction result through authoritative rules; browser cannot simply award success.
5. **2 → 4:** persisted candidates, actual validation results, selected ID and inherited-fact changes.

### Schedule and checkpoints

| Time | Four-person integration gate |
|---|---|
| 10:00–10:30 | Agree contract and names; verify model/TTS access; Member 3 starts Blender export immediately; Member 1 loads the sample GLB. Pin working versions. |
| 10:30–11:45 | Parallel component work. By 11:45: playable starting scene, real candidate/selection output, one exported asset, and proof panel consuming the agreed fixture. |
| 11:45–13:00 | First integrated loop: discovered route → committed outcome → milestone → fresh internal proposals → validation/selection → one Blender job if needed → playable next beat. Real events replace fixtures. |
| 13:00–14:00 | Complete lineage/inheritance proof, judge intervention and optional NPC TTS. Demonstrate stale result rejection. |
| 14:00–15:00 | Tighten latency and visual reveal; optional one-step prefetch only after the base loop is stable. No new mechanics. |
| 15:00–16:00 | All four run unseen-input and failure trials; measure five rehearsals where feasible. Cut features if targets fail and record incomplete tests. |
| 16:00–16:30 | Freeze; record labelled backup; prepare submission and actual Codex development evidence. |

### Cut order and release gate

Cut optional voice input, lip-sync, speculative prefetch, autonomous background NPC extras and elaborate effects first. Preserve player-discovered routes, action-driven continuation, two real internal candidates, explicit selection, inherited facts, one playable result and its evidence trail: these are the Darwin Engine claim.

If Blender fails the opening gate, explicitly revise the demo to browser procedural assembly; keep the evolution loop but do not claim Blender success. Do not call the full MVP complete if it has only generated dialogue or a noninteractive model preview.

Out of scope: full combat, multiplayer, arbitrary executable code, unlimited worlds, newly animated generated characters, local model inference, genetic algorithms/model training, large candidate populations, Redis/Celery infrastructure, separate agent services, vector database and a full timeline browser. One stored pre-selection snapshot for the judge's causal check is in scope.

## 12. Remaining unknowns and references

Name/trademark availability has not been checked. The evolution-inspired mechanism is a design hypothesis, not a verified novelty claim.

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
