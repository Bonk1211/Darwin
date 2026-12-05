# Darwin Engine

Darwin Engine is an adaptive 3D adventure where player actions and written goals shape what happens next. Explore floating ruins, distract a dragon, collect the royal seal and discover new routes as AI agents propose encounters, build playable scene recipes and write NPC guidance.

The project has two connected views:

- **Playable game:** a Three.js world with movement, interactions, generated bridge and bell scenes, and optional NPC speech and music.
- **Evolution Monitor:** a companion dashboard showing generation history, alternative proposals, selection reasons, agent contributions and recorded outcomes for the same session.

FastAPI validates gameplay and scene changes before committing them to Supabase Postgres. Models run through OpenRouter; their bounded outputs become playable geometry through trusted browser templates. The optional five-agent team coordinates model routing, direction, world building, narrative and music. Scripted rehearsal and a separate offline simulator support demos without model access.

## Project screenshot

![Darwin Engine gameplay showing floating ruins, a generated bridge, the player character and NPC guidance](docs/images/darwin-gameplay.png)

*Captured live-session demo: the player has collected the royal seal and crossed the generated bridge to the far landing.*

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
