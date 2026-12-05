# The ruins · `ruin_v1`

## Visual acceptance

- Player silhouette and navigable route stay visible in Play and Demo.
- The blue hood and satchel, horned dragon, bell, gate and royal seal read by shape.
- Sunlit stone leads the eye uphill. Greenery sits at edges and gold distinguishes the objective.
- Contextual controls are legible by keyboard and at narrow widths.
- Water and the gate hint at the side passage without a route arrow.
- The Evolution Monitor stays outside the game view.

Compare the running scene with the [approved art concept](../concepts/game-frontend-v1.md). The opening blockout fails the silhouette and material checks.

## Rules of play

Focus the ruins or click a floor surface to move. WASD and arrow keys steer relative to the fixed-angle camera. E uses the nearby object shown in the HUD. Escape cancels motion and pending use. The reset button starts a fresh run.

The dragon guards the main stair landing. It notices nearby approaches without chasing. Ringing the bell distracts it for the rest of the run. The iron gate offers a second way up the side ramp. Traversal records that discovery when the player enters. Either route leads to the royal seal. Picking it up places it in the inventory once.

Stairs render above the same continuous support ramp used by input and collision. The side ramp is open to the sky and has a single walking surface. Decorative ruins and water occupy the perimeter. The sealed gate and the guard each block their authored boundary.

The HUD and Evolution Monitor report facts from the same local run. Inspect releases movement keys and cancels pending object use. The world continues while the browser tab is visible. Goal generation is unavailable in the local run.

## Verification routes

1. From a fresh run, approach the main stairs until the dragon notices you. Retreat, ring the bell and return to the stairs. Confirm that the alerted approach clears and that the seal can be collected.
2. Reset. Open the iron gate, walk up the side ramp and approach the seal from the landing. Confirm that entering the passage records a milestone while the dragon stays undistracted.
3. Switch to Inspect during a pending object approach. Verify that the approach stops and that observed milestones and current facts reflect the existing run. Switch to Play and reset to verify fresh facts and a new run ID.

The authored scene uses original Three.js meshes. At most one warm directional light casts shadows, at 1024 × 1024, with a device pixel ratio capped at 1.5. On graphics context loss, the game cancels movement and object approaches. The display recovers when WebGL restores its context. Reload view recreates the renderer while retaining the local run. Reset scenario remains available in the DOM.

## Prepared art evidence

Chrome captures from 5 December 2026 show the [Play layout at 1440 × 900](evidence/ruin-play-1440.png), [Demo layout at 1440 × 900](evidence/ruin-demo-1440.png) and [stacked Demo layout at 500 × 800](evidence/ruin-narrow-500.png). At the smaller viewport the monitor follows the game in the page flow. The fixed-angle camera shows the courtyard and both approaches at spawn. It reveals more of the far landing as the player moves closer.

The browser checks found no horizontal overflow at those viewports or with 200% CSS zoom. Native browser zoom was not verified. The reduced-motion preference was emulated and confirmed active. Tab and Enter activated the contextual bell button. Reset restored the starting facts under a new run ID. Forced graphics loss blocked movement and view reload recovered one canvas under the same run ID. These checks establish rendering and layout behavior without measuring frame time.
