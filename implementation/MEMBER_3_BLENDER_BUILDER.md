# Member 3 — Blender construction and asset delivery

Read the [latest PRD](../MVP_PRD_Offscript.md) and [shared contract](SHARED_CONTRACT_AND_INTEGRATION.md), especially the BuildRequest/BuildResult boundary. Your outcome: a selected structured scene specification becomes a validated, correctly oriented GLB that Member 1 can use in a running game.

## Authored-scenario handoff

Member 1 establishes the authored playable world and owns its art direction. Supply the marker GLB and representative bridge/bell early, then match the versioned palette, dimensions, anchors, clearance and tested performance budgets. A prepared sample supports scripted integration before live generation; label it honestly. Enforce the agreed bounds in templates/export validation, and reject incompatible placement rather than changing gameplay through appearance.

Follow the [shared scenario and guardrails plan](../docs/authored-scenario-and-generation-guardrails.md). Correctness gates supersede the historical timed checkpoints below; the user has removed the implementation time cap.


## Supporting the two deliverables across display modes

Your output feeds **Deliverable 1: Playable Game Frontend**; real job stages/metadata feed **Deliverable 2: Game Logic Evolution Dashboard**. The application supports Play (game), Inspect (dashboard) and Demo (both).

A view switch must never enqueue, cancel or restart Blender work. Keep job/asset IDs stable regardless of whether the game is visible. With Members 1/2, test starting a build in Demo, viewing progress in Inspect and returning to Play: one export, one acknowledgment effect and one activation. Inspect must show genuine progress while the hidden game loader still processes the asset. The Blender viewport is optional supplementary evidence, not a third required deliverable.

## Construction after player discovery

The player may bypass the encounter your current job was meant to support. Member 2 decides whether that plan is obsolete and supplies a new selected continuation; you never choose the story or schedule a second queue. Keep every output tied to its original job/generation/candidate/asset IDs. Never relabel an old bridge as the new storyline's asset.

The discoverable alternate passage is prepared world geometry owned with Member 1 and must work before a new build is ready. Generate only the selected next beat's approved bridge/bell specification; reuse prepared assets when no new geometry is needed. A new storyline does not authorize arbitrary mechanics or Blender code.

Joint failure test: start a retrieval-related build → player obtains the seal through another valid route → backend supersedes that job → let its result arrive late. It must not activate, erase the player’s route, reset the seal or overlap an uncertain running Blender operation. The next build starts only when the serial worker is safe, using fresh IDs and current placement constraints.

## Asset art direction: TUNIC-inspired, mechanically explicit

Follow PRD 3.4: compact stylised silhouettes, restrained geometry, mossy stone/wood materials, muted natural colours and warm accents. Match Member 1's prepared world's scale, palette and lighting assumptions. Use original forms; the game-frame concept is a visual reference, not an exact mesh specification or proof of a Blender export.

Keep bridge and bell as the generated vocabulary. Establish appearance through trusted templates and the existing bounded dimensions/colour/detail fields; do not introduce a new style enum or interpret arbitrary style text as executable operations. Avoid baking, intricate shaders and dense sculpting. Rails, entry/exit anchors and walking surfaces must remain legible from the fixed angled camera.

Zelda-like freedom does not make every decorative mesh climbable, movable or physically simulated. Coordinate affordances and simple colliders with Members 1/2 so visual cues match supported interactions. Verify one real generated asset beside prepared assets for palette, metre scale, silhouette and route clearance in the browser.

## Ownership

Own `backend/builder/`, trusted Blender modelling/export scripts and compatibility/setup notes. Member 2 owns queue scheduling, persistent jobs and world activation. You own one build operation and its diagnostics, not another backend or a second job queue.

Blender is the workshop, not the game runtime. Keep the approved operation library small: bridge and bell first. The Director can choose dimensions, supported details, placement and colour within bounds; it cannot submit arbitrary Python. Procedural composition is the honest generation claim.

## Build tasks in order

1. **Prove compatibility immediately.** Record exact Blender, add-on, MCP server and Python SDK versions. Start Blender with the required add-on/GUI and connect via the official MCP client through the configured transport. Create a simple asymmetric marker, export GLB and send it to Member 1. Do not spend the first hour polishing models before proving the import boundary.
2. **Restricted operations.** Implement bridge and bell builders using trusted Python and validated typed parameters. Clamp by rejecting invalid dimensions, object counts and enum values—not by silently changing what was requested. No player-selected paths, imports, network fetches or executable script fragments. Backend serializes validated data into trusted code; never interpolate untrusted strings as Python expressions.
3. **Coordinate/export agreement, by 11:45.** Test metre scale, Y-up exported coordinates, bridge X-axis span, local origin, entry/exit anchors and applied transforms. Blender starts Z-up; let export conversion handle it once. Include a rail or asymmetrical marker to prove orientation. Use simple export-compatible materials; no baking or complex shader dependency.
4. **Implement adapter.** Provide `async build_asset(request, emit_progress) -> BuildResult` from the shared contract. Create one collection per job; operate only on its objects. Set actual stages, export into a configured job directory, check output and return metadata. FastAPI must remain responsive while awaiting MCP. Never run Blender API work on arbitrary Python threads inside Blender.
5. **Validate before publication.** Export selected job collection only. Check nonempty output, file-size/triangle/object/dimension budgets, finite bounds and anchors. Write a temporary output then finalize the completed file. Return internal local path; Member 2 registers its public ID. Preview by parsing in the real browser, not only by looking at Blender.
6. **Failure behaviour, by 14:00.** Translate disconnected socket, modelling error, timeout, invalid export and oversized output into stable error codes. A timeout does not mean Blender stopped. Return `worker_state:unknown` when uncertain; Member 2 blocks new jobs. Document manual reset/reconnect procedure and prove late output cannot overwrite a newer asset.
7. **Benchmark.** Run five fresh modest parameter variations, recording MCP start, model completion, export completion and browser readiness with Members 1/2. Keep failed trials. Target ≤30 seconds loaded in four of five trials; this is unverified until tested.

## Adapter details

Use the exact spec and result in [the shared guide](SHARED_CONTRACT_AND_INTEGRATION.md). Initial caps: 30 objects, 20,000 triangles, 10 MiB export, 0.1–12 m dimensions. Treat them as proposed safety/performance budgets; change once at the opening benchmark with Member 2 and document the decision.

Required progress callback payload: `{stage:"modeling"|"exporting"|"checking",message}`. Member 2 adds IDs/timestamps and persists it. Do not produce invented percentage progress. Avoid passing raw code/output containing sensitive environment data into the proof panel.

`BuildResult` must return the same job/asset IDs; bounds and local anchors describe the exported orientation, not Blender's unconverted coordinates. Member 2 validates world placement; Member 1 validates load and renders. You do not create colliders by guessing from arbitrary silhouettes: agree the simple box footprint and expected walking surface from the same trusted geometry parameters.

## Handoffs

- First 30 minutes → Member 1: marker GLB, known dimensions and expected orientation.
- By 11:45 → Member 2: adapter with one successful bridge and one intentional failure result.
- By 13:00 → all: fresh selected spec produces job-scoped GLB, manifest and live import.
- By 15:00 → Member 4: setup/run/reset steps, real timing records and screenshot/preview if useful. Screenshots supplement actual exports; they are not playable assets.

Coordinate system mismatch belongs to you and Member 1 together. Metadata or job-state mismatch belongs to you and Member 2. Fix the boundary once; do not patch offsets independently on both ends.

## Completion checks

- Five fresh builds attempted and timed; success/failure honestly reported.
- Assets import with intended scale, orientation and materials.
- Bridge supports the expected approved walking surface in game.
- A failing request does not erase the base scene or previous assets.
- No concurrent Blender writer; unknown running job blocks the queue.
- Rejected or superseded files never activate.
- Browser can continue playing while Blender builds.

Cut asset detail before export reliability. If the round trip fails, notify the team at the first gate and use the PRD's explicitly labelled procedural-browser fallback; do not spend the whole event debugging an optional visual pipeline silently.
