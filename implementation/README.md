# Darwin Engine — implementation pack

Start with the [latest MVP PRD](../MVP_PRD_Offscript.md). The repository keeps one current PRD; older archive copies have been removed at the user's request.

The [runnable project scaffold](../README.md) now supplies startup commands, shared types/fixtures, API stubs and ownership paths. Use it to begin parallel development; the full member deliverables below remain to be built.

| Read next | Owner / purpose |
|---|---|
| [Shared contract and integration guide](SHARED_CONTRACT_AND_INTEGRATION.md) | Everyone: API routes, schemas, coordinates, events, activation and integration gates. |
| [Member 1 — Playable world](MEMBER_1_PLAYABLE_WORLD.md) | Game, frontend shell, shared store and asset loading. |
| [Member 2 — Darwin backend](MEMBER_2_DARWIN_BACKEND.md) | FastAPI, Director, selection, persistence and authoritative rules. |
| [Member 3 — Blender builder](MEMBER_3_BLENDER_BUILDER.md) | Restricted procedural construction, MCP integration and GLB export. |
| [Member 4 — Evolution proof/demo](MEMBER_4_EVOLUTION_DEMO.md) | Candidate/lineage UI, audio, judge controls and rehearsals. |

## Two deliverables, three display modes

1. **Playable Game Frontend** — Member 1: experience the evolving encounters.
2. **Game Logic Evolution Dashboard (Evolution Monitor)** — Member 4: inspect the evidence, candidate logic, selection and inherited consequences.

One application/session supports **Play** (full-width game), **Inspect** (full-width dashboard) and **Demo** (both, default). Member 1 owns the mode selector and shared runtime; Member 4 owns responsive dashboard content and audio/captions. Members 2/3 keep backend/build jobs independent of the display mode. Switching never resets the world, restarts generation or grants judge permissions. See the [shared view contract](SHARED_CONTRACT_AND_INTEGRATION.md) for lifecycle, input and integration checks.

## First 30 minutes

1. Assign actual names; agree scope and available credentials/device.
2. Member 2 publishes contract schemas/fixtures; Members 1/3 approve coordinates and manifest, Member 4 approves evidence fields.
3. Members 1/3 prove a tiny GLB round trip immediately.
4. Member 1 creates the one frontend shell/store; Member 4 mounts inside it.
5. Confirm ownership and checkpoints; integrate state/events before adding AI polish.

## What to integrate first

**Prepared discoverable world → player takes their own route → committed consequences → retire obsolete plans → two internal next-storyline proposals → deterministic selection → one build if needed → browser readiness/backend activation → playable next beat.**

Candidate cards are monitor evidence, not a mandatory player menu. Prove this loop without typing a goal. Each member guide now assigns discovery, milestone, supersession and causal-proof responsibilities; the current MOCK scaffold has not implemented them.

Integrate at 11:45, 13:00 and 14:00; freeze new mechanics by 14:00. Keep 15:00–16:00 for real trials and 16:00–16:30 for submission. The full schedule remains in the PRD.

These are the full implementation targets. The scaffold contains labelled mock data and boundary checks, not a completed engine or measured Blender/game performance. Track live handoff results in [the integration record](../tests/INTEGRATION.md).
