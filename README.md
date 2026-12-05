# Darwin Engine

Darwin Engine is an adaptive 3D adventure where player actions and written goals shape what happens next. Explore floating ruins, distract a dragon, collect the royal seal and discover new routes as AI agents propose encounters, build playable scene recipes and write NPC guidance.

The project has two connected views:

- **Playable game:** a Three.js world with movement, interactions, generated bridge, bell and guardian-shackle scenes, and optional NPC speech and music.
- **Evolution Monitor:** a companion dashboard showing generation history, alternative proposals, selection reasons, agent contributions and recorded outcomes for the same session.

FastAPI validates gameplay and scene changes before committing them to Supabase Postgres. Models run through OpenRouter; their bounded outputs become playable geometry through trusted browser templates. The optional five-agent team coordinates model routing, direction, world building, narrative and music. Scripted rehearsal and a separate offline simulator support demos without model access.

## UI feature tour

These captures show the playable game and its companion Evolution Monitor. Live-demo captures and fixture-based UI examples are labelled below; some captures use an earlier navigation layout.

### Explore the 3D world

Move with WASD, arrow keys or click-to-walk, then interact with the dragon, bell, gate and royal seal. The HUD shows the current objective, inventory progress and available actions. Session controls can be hidden to give the game more space, and **Full screen** expands the view.

![Game overview with the dragon, objective HUD, interaction buttons and fullscreen control](docs/images/darwin-game-overview.png)

*Fixture-based UI capture of the expanded game layout.*

### Watch generated routes become playable

Validated scene recipes add bridge, bell and guardian-rescue encounters to the world. Scene pieces assemble on activation, and the server commits the resulting navigation and objective changes. This live-demo capture shows the player at the far landing after collecting the seal and crossing a generated bridge.

![Live gameplay showing a generated bridge connecting the ruins to the far landing](docs/images/darwin-gameplay.png)

### Guide the adventure and hear the world

Enter a written goal in **Your next goal** to guide the next continuation. The session panel also provides **Start demo audio**, **Mute**, NPC captions and caption history. Optional generated speech and background music accompany the scene; captions remain available if audio generation fails. **Judge controls** expose fact interventions and pre-selection replay when demo tools are enabled.

![Live-demo goal input, accepted-command status, NPC guidance and audio controls beside the game](docs/images/darwin-goals-audio.png)

*Live-demo capture with background music enabled. Judge controls are collapsed in this capture.*

### Inspect the Agent Island

The interactive island presents the pipeline as stations: direction, validation, building and activation. Select a keeper to inspect its recorded results and status. The animation visualizes recorded work; it does not establish that a model call succeeded.

![Agent Island with selectable keepers, pipeline status cards and recorded Director results](docs/images/darwin-agent-island.png)

*Fixture-based UI capture of the pipeline stations.*

### Follow the evolving story

The evolution tree connects generations and their proposals. Solid paths show the selected story path; dashed paths retain alternatives and rejected proposals. Select a proposal to inspect its evidence, pin a historical generation or follow the latest one.

![Evolution tree showing selected continuations and ineligible alternative proposals across generations](docs/images/darwin-evolution-tree.png)

*Fixture-based UI capture of decision history.*

### Understand why a proposal passed or failed

The Evidence view connects planning facts, player actions and obsolete objectives to the competing proposals. Compare eligibility checks and proposed gameplay changes to see why a continuation was selected or rejected.

![Evidence view comparing world facts, player actions and validation checks for two proposals](docs/images/darwin-validation-evidence.png)

*Fixture-based UI capture of proposal validation.*

### Review the agent team's actual work

The monitor records model routing, Director proposals, World Builder output, NPC guidance, speech and music contributions. Each contribution exposes its status, model, timing and retained validation or usage evidence, including failures, retries and skipped work.

<details>
<summary>Show the full agent-contribution capture</summary>

![Live-demo monitor showing generation history and agent contributions with failures, retries, NPC speech and music generation](docs/images/darwin-agent-contributions.png)

*Live-demo capture. Expand individual evidence disclosures in the app to inspect retained outputs and usage.*

</details>

## System architecture

The game and Evolution Monitor are separate React entry points connected to one authoritative FastAPI backend. The backend owns world rules, generation orchestration and persistence; the game renders and prepares scenes, while the monitor explains the recorded decisions.

```mermaid
flowchart TD
    subgraph Browser[Browser applications]
        Game[Playable game — React + React Three Fiber + Three.js]
        Monitor[Evolution Monitor — React + Three.js]
        Runtime[Shared TypeScript runtime and API client]
        Game --- Runtime
        Monitor --- Runtime
    end

    Runtime -->|HTTP commands and queries| API[FastAPI /api/v1 — Pydantic contracts]
    API -->|SSE committed events| Runtime
    API --> Rules[Gameplay rules and generation engine]
    Rules <-->|Transactions via psycopg| DB[(Supabase Postgres)]
    Rules -->|Facts, goals and decision history| Team[Agent orchestration and model router]
    Team <-->|Server-side model requests| Models[OpenRouter — text, speech and music models]
    Team -->|Structured candidate plans| Validate[Deterministic validation and selection]
    Validate -->|Selected scene recipe| Game
    Game -->|Scene preparation result| API
    API --> Activate[Revalidate current state and activate atomically]
    Activate --> DB
    Team --> Audio[Local MP3 assets — runtime/audio]
    Audio -->|FastAPI asset endpoint| Game
```

### Tech stack

| Layer | Technology | Role in Darwin |
|---|---|---|
| Application UI | React 19, TypeScript 7, Vite 8 | Game shell, goals, captions, dashboard and shared session state; separate game and monitor builds. |
| 3D rendering | Three.js, React Three Fiber 9 | Authored ruins, player and agent-island rendering; trusted procedural bridge, bell and shackle templates. |
| Backend | Python 3.11+, FastAPI, Uvicorn, asyncio | Authoritative commands, movement and interaction rules, background generation and scene activation. |
| Contracts and validation | Pydantic 2, JSON Schema, OpenAPI, shared TypeScript types | Contract v3 request/response validation and bounded model outputs; deterministic gameplay eligibility checks. |
| Persistence | Supabase Postgres, psycopg 3 connection pool, SQL migrations | Transactional world state, events, generations, scene recipes and agent records. |
| Client/server updates | HTTP JSON APIs and Server-Sent Events (SSE) | Commands and queries over HTTP; committed events streamed to both frontends. |
| AI orchestration | Custom Python agent orchestration, OpenAI Python SDK through OpenRouter | Model routing, Director proposals, World Builder recipes and Character/Narrative output. Text model IDs are environment-configurable. |
| Generated audio | Eleven v4 speech and Lyria 3 Clip music through OpenRouter | Optional NPC speech and scene music, stored as local MP3 files and served by FastAPI. |
| Development and verification | uv, npm, Make, pytest, Node test runner, Playwright browser scenarios | Dependency management, backend/frontend checks, production builds and browser regressions. |

### How an adaptive scene reaches the player

1. **Observe:** player commands pass through server rules; committed facts, outcomes, goals and prior decisions form the next generation context.
2. **Propose:** the Director proposes two continuations. With the agent team enabled, the router selects text models and specialists supply scene recipes and narrative.
3. **Validate and select:** deterministic checks assess supported interactions, objectives, geometry and reachability before a candidate is selected.
4. **Prepare and activate:** the game builds the selected recipe with trusted Three.js templates and reports readiness. The backend rechecks current state before committing activation and streaming the result.
5. **Explain and narrate:** the monitor exposes proposals, selection evidence and agent records. Optional speech and music play in the game.

Models produce constrained data rather than executable scene code. Database and model credentials stay on the backend. The offline simulator uses browser session storage separately from live server state. The current runtime uses local audio files; it does not require Blender, exported GLB assets or Supabase Storage.

## Setup

Install Node.js 22.18+, Python 3.11+ and `uv`, then run `make setup`.

1. Copy `backend/.env.example` to `backend/.env` if the local file does not exist. The `.env` file is ignored by Git; never commit credentials.
2. Apply the SQL migration and provision the restricted runtime role as described in [Supabase setup](supabase/README.md). Use the actual direct or session-pooler connection string from your Supabase project. Runtime startup does not run migrations.
3. Fill in the backend environment:

   ```dotenv
   SUPABASE_DB_URL=postgresql://<restricted-role>:<password>@<actual-host>:5432/postgres?sslmode=verify-full
   OPENROUTER_API_KEY=<your-openrouter-key>
   DARWIN_DIRECTOR_MODEL=openai/gpt-4.1-mini
   DARWIN_DIRECTOR_TIMEOUT_SECONDS=20
   DARWIN_DEMO_TOOLS_ENABLED=false
   ```

The model is configurable but must use an `openai/` identifier available to your OpenRouter account. The SDK is explicitly pinned to `https://openrouter.ai/api/v1`; it does not silently route to a direct OpenAI endpoint. Requests use the [OpenRouter Responses API](https://openrouter.ai/docs/api/api-reference/responses/create-responses) with strict structured output with one repair maximum and a 30-second total proposal deadline. Missing model credentials leave gameplay available and generation honestly unconfigured. Missing database credentials prevent live backend startup.

To rehearse without model credentials, set `DARWIN_DIRECTOR=rehearsal`. It uses the scripted Director, makes no model calls, and health reports `status: "mock"` so the UI labels it as scripted. The default is `openai`; any other value fails startup.

Start each service in its own terminal:

| Service | Command | URL |
|---|---|---|
| FastAPI | `make backend` | http://127.0.0.1:8000/docs |
| Live Three.js game | `VITE_DATA_MODE=live make frontend` | http://127.0.0.1:5173 |
| Evolution Monitor | `make monitor` | http://127.0.0.1:5174 |

`make backend` loads `backend/.env`. Open the monitor from the game to attach the same session. The monitor consumes state/events; it does not acknowledge scene readiness. The game defaults to live mode. `VITE_DATA_MODE=local make frontend` runs the separately labelled offline simulator, with no backend writes.

### Five-agent demo with speech and music

Set `DARWIN_AGENT_TEAM_ENABLED=true` in `backend/.env` to enable the router, Director, World Builder, Character/Narrative agent and Music Composer. The router selects the text models configured by `DARWIN_ROUTER_MODEL`, `DARWIN_FAST_MODEL` and `DARWIN_REASONING_MODEL`; the single-Director setting above only applies when the team is disabled.

The Narrative agent writes approved NPC dialogue, then calls **Eleven v4** (`elevenlabs/eleven-v4`, George voice) to speak it. The Music Composer calls **Lyria 3 Clip** (`google/lyria-3-clip-preview`) for a 30-second instrumental score based on each activated scene. Both use the existing server-side `OPENROUTER_API_KEY`. The monitor records their model calls, timing, results and provider-reported usage. Audio generation is optional: captions and gameplay continue if a provider fails.

Click **Start demo audio** in the game before triggering new dialogue. Music loops and becomes quieter during NPC speech; **Mute** controls both. Scene and branch changes discard obsolete audio. The monitor stays silent. Rehearsal and offline modes make no audio-model calls.

Generated MP3s live in ignored `runtime/audio/` and are served from `/assets/audio_<hash>.mp3`. Keep that directory when restarting so saved music remains playable. Vite proxies these URLs during development; a deployment must forward `/assets/audio_*.mp3` to FastAPI and preserve the audio directory. No new database migration is required beyond the existing team schema version 2.

## Runtime flow

```text
Player movement / interaction → FastAPI rules → Postgres state + events
                                             ↓
                       OpenRouter → two validated proposals → selection
                                             ↓
                    scene recipe → Three.js preparation → ready callback
                                             ↓
                         server revalidation → atomic activation → SSE
```

Replay currently rejects checkpoints that already contain generated entities; earlier authored-world checkpoints remain replayable. This prevents a replay from inheriting walkable geometry without its scene provenance.

Rendering readiness alone cannot change navigation, inventory or achievements. The server rechecks the selected candidate against current state before activation. Refresh reconstructs scenes from stored recipes. Local saves are never uploaded as live state.

## Development and validation

The [two-developer handoff](docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) divides ownership into persistent gameplay (A) and adaptive procedural scenes (B). The [design](docs/superpowers/specs/2026-12-05-supabase-backend-design.md) records the intended acceptance criteria. Historical member guides describe earlier architecture and are not runtime setup instructions.

- Canonical wire models: `backend/app/contracts.py`, contract **v3**, HTTP prefix `/api/v1`.
- Browser types: `contracts/types.ts`.
- Generated schema/OpenAPI and labelled examples: `contracts/`.
- Database migration and local test setup: `supabase/`.
- Backend rules, selector, Director, persistence and orchestration: `backend/app/`.
- Authored art, controls and procedural scene templates: `frontend/src/game/`.

```sh
make contracts       # regenerate schema and OpenAPI
make test            # Python, frontend, build and schema drift checks
```

Database integration tests require a disposable loopback Postgres database via `DARWIN_TEST_DB_URL`; see Supabase setup. Tests must never reset a hosted database. CI supplies Postgres. A passing fake-provider test does not establish real OpenRouter access, model quality, hosted connectivity or frame-rate/latency targets.

Keep the backend on localhost with one owner process. Demo tools are disabled by default and their feature flag is not authentication. Public hosting needs an explicit authentication/authorization design. Database and OpenRouter secrets stay server-side and must never use `VITE_*` variables.
