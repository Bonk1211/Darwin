# Former builder role — superseded by Three.js scene rendering

The external geometry-build role is removed from the current plan at the user's request (5 December 2026). This filename remains only to preserve existing links; it no longer assigns build/export work.

Follow [Dev B — adaptive Three.js encounters](../docs/superpowers/plans/2026-12-05-dev-b-adaptive-encounters.md), especially B4, and the [shared handoff](../docs/superpowers/plans/2026-12-05-two-dev-backend-handoff.md).

Dev B reuses the authored React Three Fiber art and implements trusted bridge/bell templates from validated scene recipe JSON. No extra developer, external geometry worker, GLB delivery or asset bucket is required. The browser prepares rendering; the backend alone commits navigation, objectives and other gameplay changes.

This documentation change does not delete legacy adapter source files or migrate runtime contracts.
