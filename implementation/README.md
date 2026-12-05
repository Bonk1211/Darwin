# Darwin Engine — current implementation plan

Updated 5 December 2026: fully Three.js game geometry with Supabase Postgres persistence. The two feature owners cover the necessary backend and frontend integration.

| Read next | Owner / purpose |
|---|---|
| [Shared handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md) | Current ownership, interfaces, dependencies and release gate |
| [Dev A](../docs/superpowers/plans/2026-12-05-dev-a-playable-world.md) | Supabase transactions, authoritative gameplay, live input/API/SSE/recovery |
| [Dev B](../docs/superpowers/plans/2026-12-05-dev-b-adaptive-encounters.md) | Director/selection, scene recipes, trusted Three.js templates, safe activation and monitor |
| [Supabase / Three.js design](../docs/superpowers/specs/2026-12-05-supabase-backend-design.md) | Planned contract v3, database/security and rendering boundary |

The former external geometry builder role and required Supabase Storage pipeline are removed. Existing legacy adapter code is not part of the new runtime plan. Earlier member guides and PRD implementation sketches are historical wherever they specify file exports, asset jobs or the old four-member split; the four documents above take precedence.

First integrate: agreed scene contract → persistent player consequences → two internal proposals → deterministic selection → immutable scene recipe → trusted Three.js preparation → server recheck/activation → playable next beat. Candidate cards are evidence, not the player's allowed action menu.

Reuse the current local scene/art and separate monitor. A local scripted continuation does not prove live adaptation. Preserve local mode for isolated work; live mode uses the server as authority. Record actual results in [the integration record](../tests/INTEGRATION.md); do not rewrite historical test evidence as if the new design has shipped.
