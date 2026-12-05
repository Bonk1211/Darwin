# Member 4 — Evolution Monitor, audio and integration demo

Read the [latest PRD](../MVP_PRD_Offscript.md) and [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md). Your outcome: the judge can inspect how their decision produced alternatives, a selection, a real build and inherited consequences, then challenge one assumption.

## Deliverable and display-mode ownership

You own **Deliverable 2: Game Logic Evolution Dashboard (Evolution Monitor)**. Member 1 owns **Deliverable 1: Playable Game Frontend** and the shared shell. Show changes to objectives, routes, interactions and inherited facts; agent status cards alone are insufficient.

Consume Member 1's `viewMode` / `setViewMode`: Play hides your dashboard, Inspect gives it full width, Demo places it beside the game (~one-third width, stacking on narrow screens). Preserve selected generation, entity and expanded evidence across mode changes. Keep dashboard content readable in both sizes; no second store/SSE stream.

Place narration/captions and shared goal input above the mode-specific layout with Member 1 so they remain available in Play, Inspect and Demo. Do not replay audio on remount/resize. Inspect displays “World continues live”; it is not a pause button. Put intervention/replay controls in Inspect/Demo only when backend demo tools are enabled; display mode itself grants no authority.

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
7. **Integration and rehearsal, 15:00–16:00.** Coordinate five full trials where time permits; log per-stage timings, FPS observations, failures and fallback use. Teammates bring unseen requests within the advertised grammar. Do not silently fix the database between trials.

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

Start in Demo to show both deliverables. Briefly use Play for the playable reveal, then Inspect for the detailed selection/inheritance explanation; return to Demo for the judge intervention. Switching must preserve the current session and job, never replay prepared results or start another generation. Member 1 implements the selector; you rehearse the presentation and verify its evidence remains consistent.

1. **0:00–0:20:** “This is the prepared encounter. The dragon guards the seal.” Point to initial facts.
2. **0:20–0:40:** Judge leaves and supplies an original goal using supported actions.
3. **0:40–1:20:** Show two generated alternatives, feasibility checks and selection. Explain the actual reason, not a memorized winner.
4. **1:20–2:10:** Watch the selected Blender job while moving in the existing scene. No loading loop disguised as gameplay.
5. **2:10–2:35:** Play the result and inspect what changed versus what survived.
6. **2:35–3:00:** Judge changes a relevant assumption. Revalidate/replay the selection; a second full build is not required within the time slot.

If timing differs, show actual status. If fallback is used, say so. Opening goal examples help explain the supported grammar, but the judge supplies the actual input.

## Joint release checklist

Own the record, not every fix:

- Both deliverables and all three layouts work; mode switching mid-build preserves one session/job/stream: Members 1/2/3/4.
- Keyboard focus, narrow layout, captions and non-replayed audio work across modes: Members 1/4.
- Backend-disabled judge tools stay disabled regardless of display mode: Members 2/4.

- Fresh instruction yields two real distinct candidates and deterministic selection: Member 2.
- Actual generated geometry is usable: Members 1/3.
- Meaningful fact intervention affects dependent plans, not just wording: Member 2.
- Refresh, replay and stale result displays agree with game: Members 1/2/4.
- Kill/disconnect Blender; retain usable game and honest failure: Members 2/3.
- Duplicate input does not duplicate effects: Members 1/2.
- Network/TTS failure preserves controls/captions: Members 2/4.
- Record each rehearsal's first meaningful response, GLB load/activation time and fallback use.

Done: judge traces one real cycle without relying on presenter claims, and the team has a labelled recording backup. Cut narration and visual flourishes before the evidence trail. Do not claim long-term learning or unlimited generation from one adaptation cycle.
