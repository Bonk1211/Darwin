# Darwin routed agent team

Status: approved organisational direction; implementation design proposed for review on 5 December 2026. This document does not claim the team exists yet.

## Outcome

Make three contributions independently inspectable: Director chooses the next gameplay objective, World Builder supplies its playable geometry, and Character/Narrative supplies useful, fact-consistent guidance. Luna assigns a model to each role. The dashboard connects their actual outputs to validation, scene activation and player completion. This is constrained runtime adaptation using supported mechanics, not an autonomous studio that invents arbitrary game code.

## Baseline and scope

The existing Director produces two complete candidates, including geometry and dialogue. `engine.py` validates/selects them, prepares a recipe, waits for Three.js readiness and activates server-authoritative changes. Preserve this working path, existing provider injection, explicit fake rehearsal mode, Supabase persistence and the uncommitted proposal/repair fixes. No Blender, framework migration, new services or new game mechanics.

Ship the backend first with a read-only evidence API; ship the dashboard as a dependent, independently testable task. Dev B owns agents/provider code; Dev A owns Engine, persistence/API and dashboard integration. Commit shared contracts before parallel work. Human developer ownership is separate from runtime agent roles.

## Routing and provider facts

All model requests use the existing OpenRouter API key. One initial routing request asks three named choice questions: `director`, `builder`, `narrative`. Options are `fast` and `reasoning`, mapped to configured model IDs. No keyword rules, difficulty thresholds, role-specific forced tiers, auto-router substitution or silent fallback. Execute the returned choices; incomplete/refused/invalid routing fails visibly while existing gameplay continues.

Use `openai/gpt-6-luna-decisions` for routing. It returns typed probabilities and choices, not narrative explanations. Record probabilities and question text; do not invent a rationale or present probabilities as measured task-success rates. Proposed initial worker IDs: fast `openai/gpt-6-luna`, reasoning `openai/gpt-6-astra`; these are configurable and require real capability probes before enabling the team. Existing single-Director mode keeps its current model setting.

Verified public documentation on 5 December 2026 (not account-level access tests):
- [Luna Decisions](https://openrouter.ai/openai/gpt-6-luna-decisions): dedicated decision model.
- [Decisions request API](https://openrouter.ai/docs/api/api-reference/alphadecisions/submit-a-decisions-request): `POST https://openrouter.ai/api/alpha/decisions`.
- [Decisions schema](https://openrouter.ai/docs/guides/features/decisions-schema): named typed answers and refusal handling.
- [Luna](https://openrouter.ai/openai/gpt-6-luna) and [Astra](https://openrouter.ai/openai/gpt-6-astra): proposed worker options, not latency guarantees.

One provider does not mean one HTTP request: Decisions uses the alpha path, worker generation uses the existing Responses path. Reuse one credential and one owned HTTP transport, not a direct OpenAI account. Do not send Decisions through `responses.parse`.

## Responsibilities and handoffs

Director returns exactly two different-mechanism briefs. Each contains the existing objective, preconditions, authored interactions, grounding, intent matches, an optional geometry request (template, socket and local entity ID), and an optional narrative brief (existing speaker and purpose). Director does not author dimensions or dialogue lines. A bridge objective identifies the player and the authored arrival cell.

Builder receives both geometry requests in one call and returns entries keyed by stable candidate keys. It owns new entities, scene specification and navigation patch. Candidates reusing authored content need no Builder call and receive empty entity/navigation additions. Assembly must reject missing, extra or mismatched keys and any attempted objective mutation. Both complete candidates still pass the current diversity and semantic checks before selection; never select a brief that has not passed geometry validation.

Narrative receives both briefs concurrently with Builder, returning up to two lines per candidate, at most 200 characters each, with existing predicate conditions and existing speakers. It cannot change objectives, inventory or geometry. Store lines separately from immutable candidate plans. Only the selected candidate's lines may be released; require generation activation plus each line's predicates. If Narrative finishes after activation, evaluate immediately against current committed state. Omit invalid/late narrative rather than blocking a valid scene. No unsupported character animations or NPC behaviour are implied by this role.

```mermaid
flowchart TD
    E[Engine captures committed context] --> R[Luna assigns all three models]
    R --> D[Director: two objective briefs]
    D --> B[Builder: scene specifications]
    D --> N[Narrative: conditional guidance]
    B --> V[Existing deterministic validation and selection]
    V --> T[Three.js prepares scene]
    T --> A[Engine activates scene]
    N --> Q[Validate and retain lines]
    Q --> G[Release only selected, activated, fact-valid lines]
    A --> G
```

## Global constraints

- Python >=3.11; existing FastAPI, Pydantic v2, Psycopg, React, TypeScript and Three.js; no new orchestration framework.
- Supabase remains server-side; Engine is the sole authority for committed gameplay state.
- No model/network waits while holding a database transaction or session lock.
- All LLM calls use OpenRouter; Luna Decisions chooses model tiers without deterministic complexity routing.
- Exactly two normal candidates; retain trusted bridge/bell templates and all current geometry/navigation limits.
- A 60-second shared proposal deadline includes routing, Director, Builder and any repair; Narrative shares that deadline but never blocks activation.
- At most one repair cycle per generation; one rerouting request for failed roles and one retry per failed role within that cycle; no SDK hidden retries.
- Cancel or ignore superseded work; never undo committed achievements or emit late dialogue for obsolete plans.
- Keep existing v3 gameplay contracts readable; agent evidence is a new read-only API, not a breaking generation/event change.
- Persist sanitized outputs and concise task briefs, never secrets, hidden chain-of-thought or full provider error bodies.

## Repair, lifetime and evidence

Schema/brief errors belong to Director; geometry/reference failures introduced by Builder belong to Builder; invalid dialogue belongs to Narrative. Pair-level objective/diversity errors return to Director. On a Director repair, invalidate dependent outputs and rebuild required specialists; count that as the one repair cycle, not further repair opportunities. Failure attribution follows ownership of output fields, never chooses a model. Luna reroutes the affected roles, including dependencies invalidated by a Director repair. A timeout/refusal is a visible failure, not permission to silently substitute a model. A single remaining valid candidate can still be selected under the current eligibility policy after the bounded repair.

One Engine-owned generation job tracks child tasks, shared deadline and repair consumption; no detached tasks or shared mutable `last_trace` on provider objects. Shutdown/supersession cancels children. Startup marks abandoned tasks cancelled without repeating paid calls. Historical generations retain their evidence and cannot publish into the active branch.

Persist evidence in existing session KV storage under `agent_run:<generation_id>`, via short serialized commits. The record contains schema version 1, generation/branch/source revision, execution mode, run status and ordered task attempts. Each attempt has task/parent IDs, role, status, requested/actual model, UTC start/end, monotonic duration, optional usage/cost, sanitized input/output artifacts and validation errors. Unknown cost stays null. Routing includes actual probabilities. Missing legacy trace means 'No agent trace recorded', not a fabricated team run.

`GET /api/v1/sessions/{session_id}/generations/{generation_id}/agents` returns this evidence; verify generation ownership first. Return 404 for an unknown generation and 200 with null for an existing legacy generation. Poll only while pending work exists; dashboard reads never trigger generation. Trace writes must not advance gameplay revision or supersede their own generation.

## Dashboard and acceptance

Three main contribution cards: Director objective, Builder geometry preview/reference, Narrative conditional lines. Supporting Luna routing and validation timeline show actual model IDs, elapsed time, attempts and failures. Each card shows its relevant candidate/scene/event IDs. Distinguish proposed, validated, prepared, activated and completed. An assigned but unused role is skipped, never 'completed'. Historical/pinned generations stay historical.

Live acceptance: user intent -> Luna choices -> two candidates -> valid selection -> Three.js ready -> activation -> actual traversal -> objective completion -> reload persistence, with no monitor mutations. Record all failures, not just successful rehearsals. Compare five matched single-Director and five team runs; report every duration, success count, median and maximum for routing, worker calls, persistence, readiness and trigger-to-playable. Five trials are exploratory, not a reliable p95 estimate. Keep the same budget and game scenario. No promised speedup before measurement.


Reliability revision (5 December 2026): reject Director-owned structural errors before specialist calls; retain bounded field-level schema feedback; cancel obsolete Narrative before regenerating its Director brief. Keep exactly one repair cycle. The shared model-work deadline increased from 30s to 60s because measured repair paths exhausted 30s; this is a safety cap, not a latency target or browser-activation SLA. Persistence and readiness can add time. Luna still selects every worker tier.
