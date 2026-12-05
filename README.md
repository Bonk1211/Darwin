# Darwin Engine

Shared development scaffold for four members. The game frontend, Evolution Monitor and FastAPI transport run; game rules, persistence, Director, Blender and TTS still need implementation. All supplied data is visibly **MOCK**. The product definition is in [the PRD](MVP_PRD_Offscript.md).

## Current product direction (PRD 3.4)

The visual target is a TUNIC-inspired compact isometric adventure; Zelda-like freedom means flexible use of the supported mechanics. Players can ignore the engine's internal proposals and discover another valid route through gameplay. Darwin records committed consequences, supersedes obsolete plans and generates the next playable storyline from what actually happened. Goal text is optional; candidate cards belong to the monitor as planning evidence. Read the updated [PRD](MVP_PRD_Offscript.md) and [four member guides](implementation/README.md) before implementing. This is the next implementation target; the current scaffold/fixtures do not demonstrate action-driven generation.

## Run the game and monitor

Install Node.js 22.18+ and `uv` with Python 3.11+. Run `make setup`, then start each service in its own terminal:

| Service | Command | URL |
|---|---|---|
| FastAPI | `make backend` | [API docs](http://127.0.0.1:8000/docs) |
| Game | `VITE_DATA_MODE=live make frontend` | [Game](http://127.0.0.1:5173) |
| Evolution Monitor | `make monitor` | [Monitor](http://127.0.0.1:5174) |

From the game, select **Open Evolution Monitor** to pass the game session to the dashboard in a new tab. The monitor can also open an existing session by ID. Opening either frontend in fixture mode shows a labeled read-only preview. The startup and session behavior here supersede the earlier combined layout in the design docs.

“Live” selects HTTP transport. FastAPI still reports **MOCK** and serves the immutable fixture session and numbered event replay. Mutation stubs return `503 NOT_IMPLEMENTED`; judge controls return `403 DEMO_TOOLS_DISABLED` by default.

## Two-developer backend plan

**Current direction: fully Three.js geometry.** The reviewed plans retire external geometry builds and required asset Storage. Dev A owns persistent gameplay/live input; Dev B owns adaptation and trusted procedural scene rendering. Contract v3 is planned; the code below still runs the existing v2 scaffold until implementation.

The backend domain now has two feature owners: [Dev A — persistent gameplay](docs/superpowers/plans/2026-12-05-dev-a-playable-world.md) and [Dev B — adaptive encounters](docs/superpowers/plans/2026-12-05-dev-b-adaptive-encounters.md). Start with the [shared handoff](docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) and [Supabase design](docs/superpowers/specs/2026-12-05-supabase-backend-design.md). The selected target is Supabase Postgres with procedural Three.js scene recipes, with FastAPI retaining authoritative rules, HTTP and SSE. MCP configuration/authentication is complete; database migrations and runtime integration are still planned. Existing MOCK startup commands below/above do not prove Supabase integration.

## Work areas (covered by the two-dev plan)

| Member | Own these files | First working slice | Agreed handoff |
|---|---|---|---|
| **1 — Playable world** | `frontend/src/game/`, `frontend/src/shared/`, app shell and frontend dependencies | Replace the preview with prepared-world movement and interactions | `useRuntime()` / shared API client; use contract entity IDs and snapshots |
| **2 — Darwin backend** | `backend/app/`, `contracts/`, backend dependencies and API/rule tests | Replace MOCK reads with Supabase Postgres session/command/event transactions | Versioned schemas, snapshots, events and validated scene recipes |
| **3 — Procedural scene rendering (Dev B)** | `frontend/src/game/` scene templates; `backend/app/scenes.py` (planned) | Trusted Three.js bridge/bell templates | Validated SceneRecipe, browser readiness and server activation |
| **4 — Evolution and demo** | `frontend/monitor/`, `frontend/src/evolution/`, [integration checklist](tests/INTEGRATION.md) and demo notes | Candidate/lineage/evidence presentation using the shared runtime | Attach to the game session by ID; captions/audio added after core proof |

Member 1 coordinates shell/API-client changes; Member 2 coordinates schema/dependency changes. Dev B requests schema/dependency changes through Dev A. Member 4 owns the standalone monitor frontend. Suggested branches are `codex/member-1-world`, `codex/member-2-engine`, `codex/member-3-scenes`, and `codex/member-4-evolution`; they have not been created.

Each member starts with [their existing implementation guide](implementation/README.md). Integrate small runnable changes into one branch. Do not fork the shared contract or copy fixture types into component files.

## Shared contract and checks

- **Canonical models:** [backend/app/contracts.py](backend/app/contracts.py).
- **TypeScript exports:** [contracts/types.ts](contracts/types.ts).
- **Examples:** [contracts/fixtures/demo.json](contracts/fixtures/demo.json), labelled MOCK. Internal builder metadata stays in a separate fixture.
- **Generated artifacts:** [JSON Schema](contracts/schema.json), [HTTP OpenAPI](contracts/openapi.json).
- **Exact semantics:** [contract README](contracts/README.md) and [integration guide](implementation/SHARED_CONTRACT_AND_INTEGRATION.md).

```sh
make contracts        # regenerate schema/OpenAPI after agreed changes
make test             # Python + frontend checks, build, contract drift checks
```

Update Python models, TypeScript types, fixtures, callers and focused tests together. Keep `contract_version: 1` during this initial agreed scaffold; a breaking change after the first team handoff requires coordination/versioning. Schemas validate shapes; Member 2 must still implement reference, range, reachability, idempotency and activation rules. The CI workflow runs the same checks on pushes/PRs.

## Layout

```text
frontend/src/
  game/              Member 1 scene and asset lifecycle
  shared/            One API client, runtime/store and view preference
  evolution/         Member 4 evidence/dashboard and shared goal input
backend/
  app/               Member 2 models, API and future engine/state
  builder/           Member 3 single-build adapter
contracts/           Version 1 types, schemas and fixtures
tests/               Boundary checks and integration checklist
implementation/      Existing four-member work plans
runtime/             Local export staging/cache only; durable state/assets live in Supabase
```

Keep one backend worker on localhost. Use environment variables from the example files; never put service credentials in `VITE_*` variables. `DARWIN_DEMO_TOOLS_ENABLED=true make backend` enables the gate but the scaffold still returns NOT_IMPLEMENTED. This flag is not authentication.

## Deliberate limits

No database, gameplay authority, model calls, build queue, real GLB, TTS, deployment or measured performance is claimed. Session creation currently opens a fixed fixture; it does not demonstrate durable idempotency. `runtime/` is reserved and ignored rather than populated with pretend outputs. Keep mock mode available for development; the final demonstration must use actual state/events and explicitly disclose any fallback.
