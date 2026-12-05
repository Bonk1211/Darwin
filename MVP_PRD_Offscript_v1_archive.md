# OFFSCRIPT — Hackathon MVP PRD

Status: proposed build scope · Event: 5 December 2026 · Build window: 10:00–16:30

## 1. One-line demo story

**The judge skips the dragon, persuades a ferryman to build an unusual escape tool, and uses its newly generated 3D form to escape while the dragon independently responds to the abandoned encounter.**

Pitch: **“You can leave the planned quest. The world keeps going.”**

The demo proves one continuous loop: an unexpected player action changes persistent world state; characters choose their next actions; the director creates a playable continuation; a generated object becomes usable inside that same world.

## 2. Product and player problem

OFFSCRIPT is a voice-driven RPG prototype for players who enjoy improvising beyond prescribed quest routes. The design hypothesis is that preserving unusual choices and showing coherent consequences creates a stronger sense of agency than forcing the player back onto the intended route.

The MVP is one compact encounter, not a general-purpose RPG engine. The intended differentiator is the connection between persistent consequences, autonomous character actions and playable generated content. We do not claim that AI narration, NPC agents or 3D generation individually are new inventions.

## 3. Demo contract

The judge can refuse the fight, leave through an accessible tunnel, speak naturally to the ferryman and influence the appearance of one generated traversal tool. The player cannot request arbitrary new mechanics. The system interprets requests using a small set of supported actions and explains limitations in character.

Escape is a valid success. The player is never teleported back into the boss room. The dragon does not magically know the player's location. New quests do not erase the old world's facts.

### Starting state

- One stylised 3D scene contains a dragon chamber, a tunnel and a riverbank, connected by playable routes.
- Initial objective: retrieve the royal seal from the dragon's chamber.
- The dragon is alive, guards the seal and does not initially know the player has entered.
- A ferryman waits at the riverbank. His boat is broken; he wants to cross safely.
- The player carries scrap wood, rope and a battered shield. These support a simple floating-tool recipe.
- The riverbank and ferryman already exist. Their later appearance must not be presented as newly generated geometry or characters.

### Target demonstration: approximately three minutes

| Beat | Player experience | Actual system operation | Visible evidence |
|---|---|---|---|
| 0:00–0:25 — Establish | The narrator introduces the seal and dragon. The player sees the tunnel. | Load a known starting snapshot. | Proof panel shows starting entities and world revision. |
| 0:25–0:50 — Break the plan | Judge says, for example, “Forget the seal. I sneak through the tunnel.” Player moves into the tunnel. | Interpret intent, validate accessible route, commit movement and abandonment of current objective. | Player location changes; seal stays in chamber; dragon stays alive. |
| 0:50–1:15 — Adapt | At the riverbank, the ferryman reacts to the player's actual account of events. | Director proposes a crossing objective using available actors, materials and supported mechanics. | New quest links back to the escape event. |
| 1:15–1:40 — Personalise | Judge describes a tool, such as “a shield raft with a blue dragon-shaped prow.” Ferryman proposes crafting it. | Validate recipe and floating-tool behaviour; create a pending item and submit a real 3D generation job. | Exact submitted asset description, job ID and elapsed time appear in Live Forge. |
| During generation — World acts | Ferryman talks or prepares the materials. A small world view shows the dragon inspecting its chamber. | After an inspection opportunity, dragon selects a valid action based on what it observes. It may guard the seal or inspect a disturbance. | Goal, available evidence, chosen action and committed result appear. No new player instruction is required. |
| Final reveal — Continue | The generated tool appears, can be inspected, and carries the player across the river. | Validate and load the asset, bind it to the tested floating-tool behaviour, save it, then execute crossing. | Same item ID in Forge, inventory and world; crossing completes the new quest. |

These timings are targets, not measured provider performance. If generation exceeds the presentation window, finish the crossing using a clearly labelled temporary model and show the job as pending. Do not claim a successful live-generation reveal in that case.

## 4. What is adaptive, autonomous and generated?

| Capability | MVP implementation | What would not count as proof |
|---|---|---|
| Adaptive continuation | The director reads the committed escape outcome, inventory and NPC state, then proposes a supported crossing objective and contextual dialogue. | Selecting a fixed paragraph solely because an “escape” button was clicked. |
| Autonomous NPC | On a bounded simulation tick, the dragon chooses among valid actions from its goals and observations; the executor performs the selected action. | A narrator claiming the dragon acted without a state change. |
| Persistent consequences | Location, item ownership, seal state, NPC knowledge and quest status remain consistent after the branch and after reload. | Resetting inconvenient facts to accommodate the next generated sentence. |
| Live generated asset | A judge-influenced prompt produces a new mesh via a real generation job and that mesh is attached to the saved tool. | Selecting a cached model while labelling it newly generated. |
| Playable generated content | The new tool uses a validated floating-object capability to enable crossing. | Showing a model viewer with no gameplay integration. |

The mechanics are deliberately bounded. AI chooses and contextualises actions; deterministic game code enforces their rules. This is a constrained adaptive system, not unlimited world generation.

## 5. Required player and judge interface

### Game view — roughly two-thirds of the screen

- Attractive low-poly diorama with a readable dragon, visible tunnel, river and ferryman.
- Keyboard movement or click-to-move; one interact action.
- Push-to-talk voice input, visible transcript, text-input fallback and narration captions.
- One current objective and a compact inventory.
- Short spoken responses. Play continues while asset generation is pending.
- Clear generation and failure feedback; no progress percentages invented by the UI.

### World proof view — roughly one-third of the screen

- A small map of the actual locations and NPC positions. Existing locations are labelled existing.
- A six-event trail showing action → validation → state change → consequence.
- An entity inspector showing ID, location, goal, knowledge and last update.
- Live Forge showing submitted prompt, provider job ID, real status, elapsed time, loaded model preview and linked item ID.
- Newly proposed quests/items have outlined nodes; committed ones become solid. Backend success, not animation timing, controls this change.

Both views subscribe to the same committed events and saved state. The proof panel must not generate its own narrative of what supposedly happened. Short decision summaries are allowed; hidden model reasoning is not required.

## 6. Minimal system design

```text
Microphone / text
      ↓
Speech recognition → intent + proposed action
                           ↓
                    Rules / validation
                           ↓
                  World state + event log
                     ↙      ↓       ↘
                Game view  Director  Proof view
                              ↓
                   Proposed quest / item
                              ↓
                         Validation

NPC timer → observation + goal → AI action selection → validation → state + event

Validated item → asset job → download / load checks → bind mesh → state + event
```

Use one backend and one local rendering client. Use the same LLM service for intent interpretation, director decisions and NPC decisions with separate bounded inputs; independent deployed agents are unnecessary. Voice transport, model provider and 3D provider are replaceable implementation choices, not required product features.

Rendering and persistence run on the demo laptop. Hosted voice, language-model or asset APIs may be used. Describe that deployment accurately; fully offline AI is out of scope.

### Minimum persistent data

| Record | Required fields |
|---|---|
| World | session ID, revision, simulation time, player location, active quest |
| Entity | ID, type, location, status, goal, known facts, inventory |
| Quest | ID, origin event, objective, supported completion condition, status |
| Item | ID, owner/location, recipe, capability, asset job ID, asset status |
| Event | ID, cause ID, actor, action, outcome, revision, timestamp |
| Asset job | ID, provider job ID, prompt, status, output reference, linked item |

Persist state and events together before broadcasting success. Reject stale mutations using the world revision. Assign request IDs so retries cannot duplicate items or consume materials twice. Narrate successful actions only after they commit.

### Supported mechanics

- Move along a valid route; interact with an entity; speak or ask a question.
- Abandon an objective without erasing its world facts.
- Create a crossing objective with a known completion rule.
- Reserve recipe materials while crafting; consume once on successful crafting; release on failure/cancellation.
- Create one floating tool, inspect it and use it to cross a predefined river route.
- Dragon actions: remain on guard, inspect chamber, investigate an observed disturbance, return to seal.
- Ferryman actions: converse, prepare the tool, deliver completed tool.

The model can choose supported actions and parameters, never execute generated code. Validate entity references, inventory, reachability, recipe and action preconditions server-side. NPC observations expose only facts the character could know.

### Asset handling

Generate one static tool mesh. Apply a fixed tested floating-tool controller and simple collider. Normalise visual scale and position; do not infer physics from arbitrary generated geometry. Check download size, supported format and successful parsing before replacing the temporary model. Keep provider credentials server-side and accept asset downloads only from expected provider locations.

The model is asynchronous. Do not stop the simulation or narration while waiting. A failed request leaves the game playable and visibly reports its failure. A reveal dissolve is presentation animation, not a claim that intermediate geometry was streamed.

## 7. Acceptance criteria and demonstration evidence

| Requirement | Pass condition |
|---|---|
| Valid escape | Player reaches the riverbank without returning to the boss room; the dragon and seal remain in their prior valid states. |
| Adaptive interpretation | At least three previously untested phrasings of escape intent resolve appropriately; unsupported requests receive a clear alternative rather than fictitious success. |
| Context affects continuation | With materially different inventory or NPC knowledge, the continuation changes appropriately or requests missing materials. It must not pretend required items exist. |
| Autonomous action | With no new player input, a scheduled observation/decision produces a valid dragon action and a corresponding world event. |
| Knowledge consistency | Unnoticed escape does not reveal the player's riverbank location to the dragon. |
| Persistent branch | Reload preserves location, quest, item ownership and dragon/ seal status. |
| Actual generation | A newly submitted judge-influenced prompt returns an asset, visibly loads, and is linked to the same usable item. Record elapsed time. |
| Playable tool | Interacting with the tool carries the player along the supported crossing route and completes the quest once. |
| Failure recovery | Simulated generation failure leaves a labelled temporary object, clear job status and a playable continuation. |
| Proof integrity | Map, inspector, inventory and game agree on entity IDs and state revision. |

Before presenting, run one full rehearsal and small assert-based checks for: escape invariants; NPC knowledge boundaries; duplicate crafting callbacks; and failed asset replacement preserving the usable item. Keep a recorded successful run as an explicitly labelled backup, never substitute it silently for a live run.

Judge-facing evidence: one live intervention, one independent NPC action, one actual generated item used in play, and an inspectable event chain connecting them. Report generation completion and latency honestly. No claims about retention, unlimited content or general reliability from this single demo.

## 8. Build order and scope cuts

| Time | Deliverable / gate |
|---|---|
| 10:00–10:30 | Confirm credentials; submit the first real asset request immediately; verify model download/import. If unavailable, mark live mesh generation unsupported and retain procedural assembly as an explicitly labelled fallback. |
| 10:30–11:45 | Playable chamber → tunnel → riverbank; persistent state and events; fixed floating-tool behaviour. |
| 11:45–13:00 | Validated AI actions, adaptive crossing objective, dragon decision loop. Test with text first. |
| 13:00–14:00 | Voice input/narration and asynchronous generated-mesh replacement. |
| 14:00–15:00 | Proof panel, Forge, scene lighting and reveal animation. |
| 15:00–16:00 | Acceptance checks, unseen input trials, provider failure rehearsal and timing. |
| 16:00–16:30 | Freeze scope, record backup, prepare submission and evidence of Codex use. |

This schedule is a target and depends on team capacity and available scaffolding. Prioritise the coherent playable loop over visual polish.

If behind schedule: cut character lip-sync, elaborate particles and camera choreography first. Use push-to-talk instead of interruption handling. Keep text fallback. Never cut state consistency or disguise a cached object as a live generation.

Out of scope: combat system, multiplayer, full open world, arbitrary mechanics, generated executable code, animated generated creatures, unlimited quests, fine-tuning, local model deployment, timeline comparison and a general developer dashboard.

## 9. Pitch and judging alignment

Opening: **“This game expects you to face the dragon. Please refuse.”**

During the escape: **“The seal is still there. The dragon is still alive. Your choice changed the objective, not the facts.”**

During the reveal: **“Your description created this model. It is attached to the same item you can now use in the world.”** Use this line only after a real generation succeeds.

Closing: **“We built a world that can continue when the player leaves the script.”**

- Autonomous & Adaptive AI: inspectable, goal-directed NPC action and context-dependent continuation.
- Build quality: bounded mechanics, persistent state and explicit failure handling.
- Player value: unusual choices remain playable; evaluate this through live trials rather than asserting improved retention.
- Originality: demonstrate the integrated causal loop; do not claim first-ever AI RPG or asset generation.
- Codex usage: retain actual implementation history, meaningful fixes and verification evidence for the submission. Do not invent development claims.

## 10. References and unresolved checks

- Event timing and judging criteria: supplied `Sea x OpenAI Malaysia Participant Materials.pdf`.
- Agora voice integration: https://docs.agora.io/en/ai/platform/build/custom-model-integration/custom-llm
- Meshy asynchronous 3D tasks: https://docs.meshy.ai/en/api/v2/text-to-3d
- Tripo text-to-3D API: https://developers.tripo3d.ai/en/docs/generation-text-to-model/standard

Provider selection, credentials, costs, end-to-end latency and asset quality are unverified for this project. Resolve those in the opening build gate. This PRD is a proposed MVP, not a report of implemented functionality.
