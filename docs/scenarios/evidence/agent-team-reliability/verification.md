# Agent-team reliability fixes — 5 December 2026

Code revision: `f22d253` on `codex/agent-team-reliability`.

## Causes and changes

The previous two repeat failures consumed the 30-second job budget during repair. A Director brief tagged a stairs-only objective as `sound_distraction` without a ring interaction. Validation discovered it only after Builder and Narrative had already run. Another malformed structured response lost all field-level error detail before repair.

- Validate Director-owned mechanics, references, grounding, sockets and speakers before specialist calls. The final assembled scene still passes all existing validation.
- Preserve bounded, redacted schema-error paths/messages for repair. Provider refusals and content-filter stops remain terminal.
- Cancel obsolete narrative before regenerating the Director brief. Keep one repair cycle and one shared deadline. Raise the safety cap from 30s to 60s to accommodate a real repair; this is not a latency target or an activation SLA.
- Protect the shared Supabase ownership check from request cancellation, retaining serialization until its query completes. Genuine lock loss still fences the writer; there is no automatic reacquisition.
- Explicitly release the advisory lock before disconnecting a healthy owner, because the session pooler retained an idle test backend after its client closed. Both owner and pool close even if unlocking fails.

The local ignored `.env` now explicitly enables the team, with Luna Decisions routing, Luna fast workers and Astra reasoning workers. The single-Director fallback and checked-in `.env.example` use Luna too. No credential was added to Git.

## Verification method

Fresh sequential sessions use real OpenRouter responses, hosted Supabase persistence, the actual FastAPI API and Three.js renderer. The browser opens the gate, collects the seal, follows a selected bell objective when needed, waits for generated bridge activation, clicks walkable ground through the bridge, completes the objective, reloads and inspects all four contribution cards. It verifies renderer readiness/202, selected narrative delivery after activation, zero monitor mutation calls and zero page errors. No forced candidate selection, direct gameplay state edit, fake Director or generated JavaScript is used.

The updated input queue made the old timed keyboard-chord harness unreliable. Its first post-fix run generated a bridge successfully but failed the traversal gate. Pointer debugging also found that a projected stair point hit the dragon's interaction area. The harness now clicks clear authored ground at x=5.5 and verifies the actual move-to destination and accepted receipt. That existing bridge was then fully crossed. These debugging checks are excluded from the fresh-session sample and are not relabelled as full passes.

The [machine-readable results](../agent-team-reliability.json) retain individual session/generation IDs, selected generation timings, attempts, actual models, token/cost fields and transaction spans. Task durations include initial evidence persistence. Database spans measure whole transactions, not isolated COMMIT. Provider-reported zero costs are not billing verification. Post-objective background generations are outside the selected bridge latency metric.

Screenshots from fresh run 1: [playable crossing](game.png), [four actual contributions](dashboard.png).

## Local regression and review

373 backend tests passed against disposable local Postgres, including early rejection, one-repair/deadline behavior, sanitized feedback, terminal refusal, owner cancellation and pooler cleanup regressions. The agent-team and Store changes received read-only review; the content-filter finding was fixed. The review did not independently run hosted tests. Cancelling shutdown itself while waiting for the ownership mutex is not claimed to be safe; ordinary shutdown first joins runtime and agent tasks.


Two fresh working-frontend sessions passed before unrelated FlyingBricks edits began hot-reloading the shared app. A third session stopped midway through seal pickup during those edits and timed out before bridge generation. It remains recorded as an interrupted client trial. Subsequent repeatability checks use the committed `f22d253` frontend served from a temporary snapshot; the separate frontend work is preserved and is not included in these backend fixes.
