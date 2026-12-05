# TUNIC-inspired exploration view and play

## Decision and reference

The user requests TUNIC-style view and gameplay, and explicitly chose **exploration and puzzles; keep the dragon non-combat** on 5 December 2026. This supersedes the previous suggestion that the generated cinematic concept should determine camera projection. Preserve the earlier choices of keyboard plus click-to-move, stairs/slopes, gentle following and local simulation before backend integration.

Reference actual game presentation using [TUNIC's official site](https://tunicgame.com/) and [publisher Finji's game page and screenshots](https://finji.itch.io/tunic). They establish isometric exploration, environmental secrets and interconnected spaces; they also describe combat, which is deliberately excluded here. Do not claim the proposed numerical camera settings are extracted from TUNIC. They are our calibration baseline. The old `docs/concepts/game-frontend-v1.png` is mood inspiration only, not a gameplay camera or achievable-fidelity acceptance image.

The experience should be: steer a small adventurer through a readable, inhabited ruin; notice the main stair threat, infer the bell's effect, or follow water and a partly concealed gate to find another way. The player discovers through movement and observation. No route-choice menu, mandatory route order, combat HUD or simulated AI claims.

## Current evidence and root problem

The current orthographic camera has offset `[14,16,14]` (~39 degrees elevation), frames 14 vertical world units, and adds `[0.55,0,1.75]` to its follow target. The result shows much of the route layout as a board. Its camera is already broadly isometric: merely lowering it does not create TUNIC's art direction. Large repeating tiles, weak landmark hierarchy, uniform greenery and oversized background columns make the world look assembled rather than authored. The second environment pass adds context but is not accepted visual parity.

Existing local movement, navigation, replay, contextual interaction, reset and scripted bridge work. Reuse them. `ScenarioScene.tsx` now owns both scene orchestration and substantial procedural art. Avoid adding further unrelated behavior to it. The current uncommitted art pass in that file and `docs/scenarios/ruin-v1.md`, plus its screenshot, belongs to the user; preserve it as the baseline and explicitly record which portions are replaced. Do not reset the worktree.

## Binding constraints

- Keep local simulation as the only authority in `VITE_DATA_MODE=local`; make zero backend requests.
- Keep `ruin_v1`, its map coordinates, entity IDs, actions and shared v1 API contracts unchanged.
- Preserve WASD/arrows, click-to-move, distant auto-approach, E interaction and Escape cancellation.
- Keep the dragon non-combat; do not add weapons, dodge, stamina, health, damage or death.
- Preserve 2.5 m/s movement, 0.22 m radius, 1/60 s simulation steps and a six-tick frame cap.
- Keep one walkable surface per X/Z cell, stairs/slopes, fixed camera azimuth and no free rotation.
- Keep Play, Inspect and Demo separate; the monitoring dashboard is never part of the game HUD.
- Add no dependencies, backend services or copied TUNIC assets.
- Target the user's Mac laptop in Chrome; cap DPR at 1.5 and retain reduced-motion and WebGL recovery behavior.

## View specification

Use orthographic projection with fixed offset `[14,14,14]` (45-degree azimuth, ~35.3-degree elevation). This is an isometric-inspired baseline, not a cinematic perspective camera. Keep the existing exponential follow response `1-exp(-8*dt)` and fixed world origin. Remove the extra X/Z look-at bias so the player anchors the frame consistently. Add only a vertical target lift of 0.35 m to keep the feet clear of bottom controls.

Set zoom to `max(12, min(width/14, height/11, 72))`. Use actual canvas dimensions, including Demo layout. At zero size retain finite camera values; update when visible again. This frames a local area rather than explaining the entire level at spawn. At 1440×900, require a projected standing character height of 6–11% of the canvas height. At 500×800 require at least 28 CSS pixels. Measure the rendered silhouette; do not satisfy this by scaling the collider or changing movement speed.

The first deliverable is a camera-only before/after contact sheet at spawn, halfway up each slope and beside the seal. It is a mandatory visual review point before additional art work. If the user rejects framing, revise this task's parameters and its numeric tests together; do not hide the mismatch by adding scenery.

## Composition and art specification

Keep an original blue adventurer and terracotta dragon, but use bold readable silhouettes, restrained color groups and clear material separation. Desired hierarchy: player and actionable prop first, traversable route second, decorative surroundings third. Gold is for the seal/arrival marker, not every decorative edge.

Author three connected visual beats within the current map: quiet entry courtyard; threatening main stair/bell area; sheltered seal sanctuary. Use current regions and collision boundaries. Keep surface relief within 0.03 m above the authoritative support except the already-defined stair risers. Break up the chessboard effect with grouped stone slabs, restrained joints and moss on perimeter faces. New tall decorative solids must remain outside walkable space and must not suggest a traversable continuation across a cliff.

Recompose the current canyon: no isolated tree on a smooth circular cap as a dominant foreground landmark; use connected irregular ledges, asymmetrical clustered foliage and distant ruin silhouettes. Water and hanging greenery support the side-passage clue. Use atmospheric color separation; avoid huge columns or haze covering the player. Reduce detail that does not read at gameplay scale. Reuse geometry/materials and instancing for background repetitions.

Keep one warm directional shadow light (maximum 2048×2048), a cooler fill and DPR cap. No postprocessing dependency is needed for acceptance. Purely decorative water can remain static in this slice; do not sell it as fluid simulation.

## Occlusion and click safety

Player visibility must work at every legal position, particularly at the gate, under arches and beside tall foliage. Fade only explicitly authored foreground visual groups that obstruct the camera-to-player head/torso sightlines. Use head `[x,y+1,z]` and torso `[x,y+0.45,z]` probes. A box intersecting either finite segment counts as an occluder; boxes behind the player or camera do not. Fade opacity toward 0.18 with `1-exp(-12*dt)` and restore to 1 on clearance. Reduced motion changes opacity immediately. Shared materials must never be mutated; clone/dispose only the small set used by designated occluders. Static far scenery must be composed outside the player sightline rather than fading an entire instanced forest.

Visual fading does not alter collision, entity hitboxes, navigation or saved state. Decorative groups never receive pointer events. The player and interactive object must remain readable; avoid opaque tall decoration in the short approach between them. Reset, renderer recovery, Inspect/Play and resize must restore the correct appearance without orphaned materials.

## Exploration and puzzle loop

Retain immediate keyboard steering and normalized diagonals. Improve facing/stride from actual displacement between rendered frames; frame time must not control simulation speed. Standing still must not repeatedly reset facing. Reset initializes presentation, while reloading keeps authoritative facts.

The main stair remains blocked by the dragon. Before reaching it the player can see the dragon silhouette and bell. The dragon's alert pose and feedback explain that it notices the approach; ringing the bell visibly turns its attention toward the bell and opens the guarded route. This is an observation-and-causality puzzle, not a fight or timed race.

The side passage should be hinted by water, an opening and a visible gate handle from the courtyard edge, without a route arrow or an explicit solution prompt. Decorative screening may conceal the full ramp at spawn, but must never hide every clue. Opening the gate alone is not a discovery; actual entry emits `route.side_entered`. A player can bypass with the dragon idle and collect the seal. Distant click-to-use remains supported and follows only currently traversable topology. Do not make click-to-move secretly solve a closed gate or ring the bell.

After pickup, retain the explicitly labeled scripted bridge rehearsal and gold arrival cue. The monitor records what happened. Keep the existing distinction between authored branching possibilities and future Darwin-generated continuation.

HUD: retain a compact objective and inventory, nearby E action and short outcome feedback. Keep reset/help accessible, but remove the permanently disabled local goal strip from the game presentation. Live goal controls remain unchanged. No minimap, quest arrows, A/B choices or new quest journal in this scope.

## Acceptance, evidence and limits

Capture real gameplay at 1440×900 Play, Demo and 500×800. Capture the same five camera positions before/after; record viewport, canvas dimensions and settings. User approval of the first camera frames is required before the environment task. Final frames must satisfy hierarchy, legibility and continuity above; tests alone cannot certify art fidelity.

Replay guarded, distracted and bypass routes using actual inputs. Verify one seal, correct dragon state and discovery events. Check mesh clicks, keyboard interruption, E, blur, native tab hide/return, Inspect resize/return, reduced motion and forced graphics recovery. Use real browser 200% zoom if available; label any emulation. A 10 s warm-up plus 60 s sample per route must meet p95 frame intervals <=33.3 ms on the Mac at DPR <=1.5. Record draw calls, triangles, browser/power/viewport and ten-reset geometry/material stability. Stop short of claiming a Blender-concurrent performance result without running Blender.

The known manually edited open-gate save can skip side-entry evidence. This plan does not broaden persistence changes; preserve the disclosed limitation and never trust local events as server authority. Save-hardening is a separate fix. Backend generation, combat, controller/mobile touch support, new floor layers and franchise asset recreation are excluded.
