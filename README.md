# Darwin Engine

Shared development scaffold for four members. The React shell and FastAPI transport run; game rules, persistence, Director, Blender and TTS still need implementation. All supplied data is visibly **MOCK**. The product definition is in [the PRD](MVP_PRD_Offscript.md).

## Current product direction (PRD 3.4)

The visual target is a TUNIC-inspired compact isometric adventure; Zelda-like freedom means flexible use of the supported mechanics. Players can ignore the engine's internal proposals and discover another valid route through gameplay. Darwin records committed consequences, supersedes obsolete plans and generates the next playable storyline from what actually happened. Goal text is optional; candidate cards belong to the monitor as planning evidence. Read the updated [PRD](MVP_PRD_Offscript.md) and [four member guides](implementation/README.md) before implementing. This is the next implementation target; the current scaffold/fixtures do not demonstrate action-driven generation.

## Start in two terminals

Install Node.js 22.18+ and `uv` with Python 3.11+. From this repository:

```sh
make setup
make backend
```

In the second terminal:

```sh
make frontend
```

Open [the app](http://127.0.0.1:5173) and [interactive API docs](http://127.0.0.1:8000/docs). The frontend defaults to a shared fixture and works without a backend. To exercise HTTP/SSE against the scaffold, stop the frontend and run:

```sh
VITE_DATA_MODE=live make frontend
```

“Live” selects the transport; health still identifies this backend as **MOCK**. It opens the same immutable fixture session, exposes fixture generation/job reads and replays numbered SSE events. Mutation stubs return `503 NOT_IMPLEMENTED`; judge controls return `403 DEMO_TOOLS_DISABLED` by default. Fixture GLB URLs intentionally return 404 until Member 3 supplies a real validated asset. No credentials are required to start.

The Play / Inspect / Demo selector changes only layout. It preserves the mounted game preview/dashboard and shared runtime. Inspect does not pause work. The current scene is a prepared, read-only preview, not a playable encounter.

## Four parallel work areas

| Member | Own these files | First working slice | Agreed handoff |
|---|---|---|---|
| **1 — Playable world** | `frontend/src/game/`, `frontend/src/shared/`, app shell and frontend dependencies | Replace the preview with prepared-world movement and interactions | `useRuntime()` / shared API client; use contract entity IDs and snapshots |
| **2 — Darwin backend** | `backend/app/`, `contracts/`, backend dependencies and API/rule tests | Replace MOCK reads with SQLite session/command/event transactions | Versioned schemas, snapshots, events and single builder queue |
| **3 — Blender builder** | `backend/builder/`, `tests/test_builder.py` | Real asymmetric-marker GLB export, then one bridge/bell | `async build_asset(request, emit_progress) -> BuildResult`; stable failure codes |
| **4 — Evolution and demo** | `frontend/src/evolution/`, [integration checklist](tests/INTEGRATION.md) and demo notes | Candidate/lineage/evidence presentation using the shared runtime | No separate session/store/SSE connection; captions/audio added after core proof |

Member 1 coordinates shell/API-client changes; Member 2 coordinates schema/dependency changes. Member 3 requests Python dependencies through Member 2. Member 4 composes inside the existing shell. Suggested branches are `codex/member-1-world`, `codex/member-2-engine`, `codex/member-3-builder`, and `codex/member-4-evolution`; they have not been created.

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
runtime/             Future SQLite/assets; ignored, created when needed
```

Keep one backend worker on localhost. Use environment variables from the example files; never put service credentials in `VITE_*` variables. `DARWIN_DEMO_TOOLS_ENABLED=true make backend` enables the gate but the scaffold still returns NOT_IMPLEMENTED. This flag is not authentication.

## Deliberate limits

No database, gameplay authority, model calls, build queue, real GLB, TTS, deployment or measured performance is claimed. Session creation currently opens a fixed fixture; it does not demonstrate durable idempotency. `runtime/` is reserved and ignored rather than populated with pretend outputs. Keep mock mode available for development; the final demonstration must use actual state/events and explicitly disclose any fallback.
