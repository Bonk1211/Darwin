# Routed agent team verification — 5 December 2026

Implementation branch: `codex/routed-agent-team`. All live model calls use OpenRouter; persistence uses the existing restricted Supabase runtime role through a verified-TLS session pooler.

## Demonstrated end-to-end result

Session `s_60cc5c02bebd472da239`, generation `gen_724ef9a598b8419380ee`, scene `scene_9ca734933b7f495e8ddc` passed the real browser gate. The browser opened the gate, collected the seal, played the selected bell objective, crossed the generated bridge to `far_landing`, completed the objective and reloaded with durable state. No scene selection was forced and no gameplay state was edited in SQL.

The same generation shows real Luna routing, Director objectives, Builder geometry and Narrative guidance in the [dashboard screenshot](dashboard.png). The [game screenshot](game.png) shows the player across the generated bridge and the delivered character caption. The readiness request preceded the activation event and received HTTP 202. The selected narrative text was observed in `dialogue.ready` after activation. The monitor made zero mutation requests; neither page produced an uncaught error.

Generation started at 05:39:15.101559 UTC, proposals/scene preparation at 05:39:30.236991, activation at 05:39:34.609819: **19.508 seconds start-to-activation**, including persistence and browser readiness. Router 1.100s; Director 7.987s; Builder 2.789s; Narrative 6.061s. Specialist calls overlap. These are task durations including their initial evidence write, not isolated provider latency. The preparation-to-activation span was 4.373s.

## Checks

- Backend: 354 tests passed against disposable local Postgres (29.93s).
- Frontend: 120 tests passed; game and monitor production builds passed.
- Exported JSON schema and OpenAPI checks passed.
- Negative control: the live browser runner rejects rehearsal/mock health before session creation or paid calls.
- Fresh whole-change review: six Important findings fixed with regression coverage; one Minor deferred (initial null trace polling waits for generation status change).
- Supabase checks completed for security, performance and health. No warning/critical finding; informational findings remain: nine [unindexed foreign keys](https://supabase.com/docs/guides/database/database-linter?lint=0001_unindexed_foreign_keys) and three [unused indexes](https://supabase.com/docs/guides/database/database-linter?lint=0005_unused_index). No speculative index deletion was performed.

## Development trials retained

These are debugging runs, not a controlled success-rate sample.

| Trial | Outcome |
| --- | --- |
| 1 | Harness initially opened local preview; excluded from real-provider evidence. |
| 2 | Real generated bridge crossed; all-agent gate failed because Narrative was legitimately skipped. Director delegation prompt clarified. |
| 3 | Shared 30-second deadline expired: Director took about 24s. Shortened brief prose and supplied remaining time to Luna routing; deadline preserved. |
| 4 | Real generated bridge crossed; Narrative returned an extra empty, unrequested candidate twice. Strict validation rejected it. Fixed the worker handoff to contain only assigned briefs. |
| 5 | Backend had not finished startup; no provider trial. Harness orchestration now waits for health. |
| 6 | Full playability, selected narrative delivery, reload and dashboard acceptance passed. |

## Implementation rulings and costs

1. Used this folder on a new branch as the user chose; working-tree edits are shared with any simultaneous local editor.
2. Preserved absent decision probabilities as null because the real API allows omission; the dashboard cannot show probabilities the provider did not report.
3. Preserved the legacy Director transport and added the team's shared transport; two transport paths remain to maintain.
4. Added bounded JSON columns and schema version 2 because Store's KV interface maps explicit columns; old schema-1 binaries must be updated alongside the database.
5. Used verified-TLS Supabase session pooling because direct IPv6 is unreachable here. Session mode is required for the existing advisory lock. Released only the verified idle prior test lock.
6. Used `.mjs` for the browser runner and explicit session URLs; the default frontend preview can otherwise be mistaken for live mode.
7. Requested useful narrative for new geometry while allowing authored-only work to skip it; this adds model work when the Director delegates narrative.
8. Committed orchestration and persistence together because the job lifecycle depends on evidence writes; the change is a larger integration unit.
9. Checked readiness request-before-activation and HTTP 202, not response-before-activation; the acknowledgement follows the atomic commit.
10. Consolidated role requests in one typed `_generate` implementation; role contracts/prompts remain separate but the transport function is shared.
11. Executor owns live/visual/latency verification; the reviewer did not independently repeat hosted trials.
12. Included remaining deadline and concise outputs in model prompts; model choices remain Luna's, and slow reasoning responses can still exhaust the deadline.
13. Filtered specialist input to delegated briefs and rejected extra output keys; a malformed specialist can fail without invalidating an already playable scene.

## Limits

The shared team model deadline remains 30 seconds; this is not a guaranteed browser activation SLA. Persistence and readiness add time. Costs are provider-reported values, with missing values retained as unknown. A reported zero is not proof of free service or a billing reconciliation. Worker failures remain visible; no fabricated contribution substitutes for a skipped or failed role. Models produce constrained scene data rendered by trusted Three.js templates, not arbitrary game code.

## User-requested stop

Repeat testing stopped before completion. Three baseline runs passed; two team runs failed during bounded repair. The third team trial was interrupted and remaining trials were not run. These partial results do not establish a reliable success rate. No further fixes or tests were performed after the stop request. See [partial measurements](../agent-team-latency.json).
