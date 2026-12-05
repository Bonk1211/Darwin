# Member 4 — Evolution Monitor, audio and integration demo

**Current ownership update:** main `797115b` adopts the [two-developer handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) and [Supabase / Three.js design](../docs/superpowers/specs/2026-12-05-supabase-backend-design.md). Dev B now owns the monitor/evidence responsibilities previously assigned to Member 4. Those documents supersede the Blender, GLB and four-member portions below. Main `4b5e55f` has now landed the canonical v3 scene contract and migrated consumers. The monitor loads persisted scene recipes/status/errors and displays real preparation/readiness/activation evidence without issuing readiness itself. Live graphical controls, trusted scene rendering and Supabase persistence remain the shared handoffs before full rehearsals. Do not implement a parallel wire schema or treat legacy export work as a current release gate. Historical implementation and test evidence below remains labelled as such.

**Later handoff, main `1e5187a`:** live controls, trusted Three.js rendering and Postgres persistence have landed. They supersede the missing-implementation status above. Hosted connection configuration and Windows startup were checked locally; shared-backend HTTP access is still needed for five real model/browser rehearsals and a successful backup recording. Both frontends now support the same `DARWIN_BACKEND_URL` development proxy setting. See the latest [integration evidence](../tests/INTEGRATION.md) for verified scope and remaining gates.

**Local testing update:** the user selected native PostgreSQL instead of hosted Supabase or Docker. The existing migration and restricted role now run on local PostgreSQL 17.12; backend 8000 and both frontend apps are connected. All 315 backend tests pass, and a real initial proposal plus restart recovery were verified. The former backend-address blocker is resolved locally. Five full model/browser rehearsals and a successful backup recording remain open.

Read the [latest PRD](../MVP_PRD_Offscript.md) and [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md). Your outcome: the judge can inspect how their decision produced alternatives, a selection, a real build and inherited consequences, then challenge one assumption.

## Authored-scenario handoff

Use Member 1's repeatable scenario scripts and labelled local traces to build the monitor independently. Distinguish LOCAL SCENARIO, SCRIPTED CONTINUATION and live backend/AI evidence. Coordinate replay of the same actions against deterministic endpoints, then real generation. A hardcoded next beat is an integration fixture, never proof that Darwin generated a story.

Follow the [shared scenario and guardrails plan](../docs/authored-scenario-and-generation-guardrails.md). Correctness gates supersede the historical timed checkpoints below; the user has removed the implementation time cap.


## Deliverable and display-mode ownership

You own **Deliverable 2: Game Logic Evolution Dashboard (Evolution Monitor)**. Member 1 owns **Deliverable 1: Playable Game Frontend** and the shared shell. Show changes to objectives, routes, interactions and inherited facts; agent status cards alone are insufficient.

Consume Member 1's `viewMode` / `setViewMode`: Play hides your dashboard, Inspect gives it full width, Demo places it beside the game (~one-third width, stacking on narrow screens). Preserve selected generation, entity and expanded evidence across mode changes. Keep dashboard content readable in both sizes; no second store/SSE stream.

Place narration/captions and shared goal input above the mode-specific layout with Member 1 so they remain available in Play, Inspect and Demo. Do not replay audio on remount/resize. Inspect displays “World continues live”; it is not a pause button. Put intervention/replay controls in Inspect/Demo only when backend demo tools are enabled; display mode itself grants no authority.

## Show the player's discovery, then the new story

The game is not a choose-A-or-B story menu. Label candidate cards **Internal proposals** and provide no player/presenter winner button. Lead the monitor with **What actually happened**, backed by committed source events and before/after facts; then show **What became obsolete** and **What Darwin generated next**.

When current proposals omit the player's route, show that comparison truthfully. If proposals already include it, do not stage a surprise label. Distinguish prepared route geometry from a freshly generated continuation and distinguish observed actions from optional stated goals. A single route is evidence of this action, not a permanent stealth/pacifist profile.

Rehearse a run with no goal submission: judge discovers the passage, opens its gate and retrieves the seal; monitor shows the authoritative consequences, superseded retrieval plans and fresh next-beat request/output. The new beat must change supported gameplay and preserve completed achievements. Judge fact intervention remains a separate stress test, not a substitute for this action-driven proof. Refresh must reconstruct the same causal evidence and statuses.

## Keep the game immersive and the monitor explanatory

PRD 3.4 uses TUNIC-inspired visuals and Zelda-like player freedom. The game surface shows the compact objective/inventory/contextual prompts and optional goal/captions; keep candidate cards, validation and build diagnostics in the Evolution Monitor. Coordinate a restrained palette with Member 1 without reducing dashboard text contrast or evidence readability.

Explain the references precisely: the compact angled presentation is the visual inspiration; freedom comes from consistent supported interactions, not arbitrary Zelda mechanics. The core proof remains the player's actual route and the new continuation it causes. Rehearse an alternate action sequence without selecting a proposal or typing a goal, then show the resulting evidence in the monitor.

Any generated concept frame must be labelled concept art, never a screenshot of the working game. During rehearsal verify that the real scene's prompts, routes and generated geometry communicate the same supported capabilities; record missing polish separately from missing gameplay. Do not use visual polish as evidence of adaptation.

## Ownership

Own `frontend/src/evolution/`, captions/audio presentation, a server-side TTS adapter in an agreed Member 4-owned module, integration scenarios and demo notes. Member 1 owns the app shell/shared API store; Member 2 owns endpoints and authoritative events. You coordinate integration, but each owner fixes/tests their component.

Do not implement a parallel game state, fake agent progress, a separate frontend application or a large workflow diagramming dependency. Two candidate cards and a small lineage fit ordinary React/CSS/SVG.

## Build tasks in order

1. **Agree shared props, first 30 minutes.** With Member 1 define how you read snapshot/events/generation and submit commands. With Member 2 identify fields for evidence, candidate validation, selection and asset status. Create labelled MOCK fixture presentation while endpoints are built.
2. **Evolution Monitor, by 11:45.** Show Generation 0 → two candidate cards → selected Generation 1. Display Observed / Stated / Inherited separately. Candidate cards show mechanism, actual hard checks and selection factors. Unbuilt candidates must never look like existing world locations.
3. **Input and proof.** Provide short free-text goal entry, submit status and honest errors. Show exact judge instruction, source event IDs, selected plan and generation ID. Optional expanded details include sanitized model output and real job stages/timings. No hidden reasoning display, fabricated confidence bars or staged rejection animation.
4. **Real backend integration, by 13:00.** Consume Member 1's shared event connection. Fetch GenerationRecord when candidates/selection update; use latest JobRecord for asset progress. Replace fixture mode on the live route. Refresh must reconstruct candidate/selection/status cards from persistence, not just events held in browser memory.
5. **Judge intervention, by 14:00.** Allow a relevant existing fact change in Inspect/Demo only when the backend demo-tools setting permits the API. Explain that this is a judge control. If the encounter is already completed, create a labelled replay from its pre-selection snapshot instead of mutating past success. Keep both histories distinct. When no candidate depends on the changed fact, show unchanged selection truthfully.
6. **Audio after core proof.** Use approved short lines, captions and mute. Agree with Member 2 a TTS adapter that accepts approved text, returns a registered audio ID, and publishes `dialogue.ready`; credentials remain server-side. Provide a Start Demo click to unlock browser audio. Queue one important line at a time; cancel superseded lines on `dialogue.cancelled`/branch change. TTS failure leaves captions and gameplay intact. Optional voice input/Agora is out of scope until everything else passes.
7. **Integration and rehearsal, 15:00–16:00.** Coordinate five full trials where time permits; log per-stage timings, FPS observations, failures and fallback use. Teammates try alternate valid action sequences and optional unseen goals within the advertised grammar. Do not silently fix the database between trials.

## API use

Use the exact routes in [the shared contract](SHARED_CONTRACT_AND_INTEGRATION.md): goal commands, GenerationRecord, job status, intervention and replay. The same client/store is shared with the game. Selection is made by backend policy, never by a UI winner button.

Event-derived display mapping:

| Evidence | Display |
|---|---|
| `generation.started` | Director preparing alternatives. |
| `candidates.proposed` | Fetch and show both actual plans. |
| `selection.completed` | Show winner and recorded check/ranking results. |
| `job.updated` | Actual Blender stage, elapsed time, pending/failure status. |
| `asset.ready` | Export exists; game loading, not yet active. |
| `scene.activated` | Result is committed and playable. |
| `objective.completed` | Show inherited facts and committed outcome. |
| `generation.superseded` | Stop presenting obsolete output/audio as current. |

Actor summary cards are real work stages, not claims of four separate thinking models. Sanitized technical detail stays expandable so the main view is readable.

## Three-minute runbook

Start in Demo to show both deliverables. Briefly use Play for the playable reveal, then Inspect for the detailed selection/inheritance explanation; return to Demo for the new continuation. Switching must preserve the current session and job, never replay prepared results or start another generation. Member 1 implements the selector; you rehearse the presentation and verify its evidence remains consistent.

1. **0:00–0:20:** “This is the prepared encounter. The dragon guards the seal.” Point to initial facts.
2. **0:20–0:50:** Judge discovers another valid passage, operates the gate and retrieves the seal through gameplay; no candidate choice or typed goal.
3. **0:50–1:40:** Show committed consequences and obsolete retrieval plans, then fresh internal next-beat proposals, actual validation and selection.
4. **1:40–2:20:** Watch the selected continuation build if needed while exploration continues; validate, load and activate it.
5. **2:20–2:45:** Play the next beat; confirm the seal remains owned and the dragon remains alive.
6. **2:45–3:00:** Trace action → facts → retired assumptions → new storyline. Use judge fact-change replay only as a supplementary test outside this core sequence.

If timing differs, show actual status. If fallback is used, say so. Explain which routes/mechanics are prepared and which continuation was freshly generated. Optional text goals supplement the core gameplay demonstration.

## Joint release checklist

Own the record, not every fix:

- Both deliverables and all three layouts work; mode switching mid-build preserves one session/job/stream: Members 1/2/3/4.
- Keyboard focus, narrow layout, captions and non-replayed audio work across modes: Members 1/4.
- Backend-disabled judge tools stay disabled regardless of display mode: Members 2/4.

- A discovered route triggers a fresh continuation without typed input; internal candidates are grounded in actual outcomes: Members 1/2/4.
- Completed objectives remain completed; obsolete builds/dialogue cannot activate: Members 1/2/3/4.
- Actual generated geometry is usable: Members 1/3.
- Meaningful fact intervention affects dependent plans, not just wording: Member 2.
- Refresh, replay and stale result displays agree with game: Members 1/2/4.
- Kill/disconnect Blender; retain usable game and honest failure: Members 2/3.
- Duplicate input does not duplicate effects: Members 1/2.
- Network/TTS failure preserves controls/captions: Members 2/4.
- Record each rehearsal's first meaningful response, GLB load/activation time and fallback use.

Done: judge traces one real cycle without relying on presenter claims, and the team has a labelled recording backup. Cut narration and visual flourishes before the evidence trail. Do not claim long-term learning or unlimited generation from one adaptation cycle.

## Standalone implementation update (2026-12-05)

The confirmed architecture supersedes this guide's original Play/Inspect/Demo layout: retain the game on 5173 and monitor on 5174, attached to the same backend session with one SSE connection per application. The game alone owns narration playback. Monitor captions are silent. Verify opening/refreshing the monitor during a build rather than restoring the old mode selector.

Implemented frontend slices: session-scoped generation selection, follow-latest mode, evidence disclosure preferences, supersession display, build/activation status, source/outcome references, gated judge intervention and replay controls, caption history, and game narration queue. Optional TTS adapter is in `backend/app/narration.py`; Member 2 must supply approved text, synthesis/registry callbacks, current-generation checks and event-envelope publication. Payloads are validated against the existing contracts. No new schema fields, endpoints or event types are introduced.

Limitations: the backend remains a read-only MOCK. Its mutation and asset routes do not implement the real cycle. With the latest contract v2, supersession reasons are loaded from historical GenerationRecords. Detailed outcome events still depend on the retained event stream. The current contract has no historical-event lookup; show missing evidence explicitly rather than adding fields or inventing records. Member 2's persistence and replay implementation remains a prerequisite for live completion.

### Demo and handoff checklist

1. Member 1 supplies versioned guarded/distraction/discovered-route traces and a playable scene.
2. Member 2 supplies committed outcomes, supersession, fresh generation, selection, durable replay and enabled judge endpoints using the existing contract.
3. Member 3 supplies actual exports, failure states and recorded build times.
4. Run the original three-minute discovery demonstration with game and monitor side by side. Retrieve the seal without a typed goal, inspect the new continuation, activate and play it, then verify seal ownership and dragon survival.
5. Run the hearing intervention separately. Completed or historical encounters create a labelled replay; preserve the original session.
6. Perform five fresh-session trials, recording first response, build/export/load/activation timestamps, FPS observations, errors and fallback use. Capture a labelled backup recording only after a real cycle succeeds.

No live rehearsal or recording is claimed by frontend fixtures. Audio provider integration is optional after the evidence trail passes; voice input remains out of scope.

Contract update: main was pulled to f190f6b and Member 4 now consumes its v2 schema unchanged. Candidate navigation uses region activation/barrier updates; committed outcomes and triggers are displayed directly; replay requires a recorded pre-selection revision. The earlier v1 compatibility notes describe the pre-pull state, not the current implementation.

Latest handoff check: Member 2's `76d58c0` supplies real deterministic commands, SQLite persistence and SSE on its branch. An isolated merge with Member 1's `e65c865` passed real side-route/distraction API-to-monitor checks, duplicate-command handling, refresh, and recovery of events committed during a disconnect. The shared runtime now marks browser-offline views stale immediately. See [the integration record](../tests/INTEGRATION.md#live-deterministic-handoff-check-2026-12-05) for timings and exact scope. Member 1 was subsequently merged into main; the SQLite backend remains unmerged and does not implement the new Supabase plan. Neither check counts as a full generated-story rehearsal.
