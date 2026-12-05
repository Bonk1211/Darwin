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

Focus the ruins or click a floor surface to move. WASD and arrow keys steer relative to the fixed-angle camera. E uses the nearby object shown in the HUD. Escape cancels motion and pending use. The reset button starts a fresh run. Startup and reset share a `crypto.getRandomValues` run-ID generator, so local reset does not require the secure-context-only `randomUUID` API.

The dragon guards the main stair landing. It notices nearby approaches without chasing. Ringing the bell distracts it for the rest of the run. The iron gate offers a second way up the side ramp. Traversal records that discovery when the player enters. Either route leads to the royal seal. Picking it up places it in the inventory once.

Stairs render above the same continuous support ramp used by input and collision. The side ramp is open to the sky and has a single walking surface. Decorative ruins and water occupy the perimeter. The sealed gate and the guard each block their authored boundary.

The HUD and Evolution Monitor report facts from the same local run. Inspect releases movement keys and cancels pending object use. The world continues while the browser tab is visible. Goal generation is unavailable in the local run.

## Verification routes

1. From a fresh run, approach the main stairs until the dragon notices you. Retreat, ring the bell and return to the stairs. Confirm that the alerted approach clears and that the seal can be collected.
2. Reset. Open the iron gate, walk up the side ramp and approach the seal from the landing. Confirm that entering the passage records a milestone while the dragon stays undistracted.
3. Switch to Inspect during a pending object approach. Verify that the approach stops and that observed milestones and current facts reflect the existing run. Switch to Play and reset to verify fresh facts and a new run ID.

The authored scene uses original Three.js meshes. At most one warm directional light casts shadows, at 2048 × 2048, with a device pixel ratio capped at 1.5. On graphics context loss, the game cancels movement and object approaches. Reload view recreates the renderer while retaining the local run. The forced-loss exercise verified recovery through Reload view. Reset scenario remains available in the DOM.

## Prepared art evidence

Chrome captures from 5 December 2026 show the courtyard and main stairs at spawn, the open gate and side ramp, the owned seal, the scripted bridge and both Demo layouts. [Play at spawn](evidence/ruin-play-1440.png), [side ramp](evidence/ruin-side-ramp.png), [owned seal](evidence/ruin-seal-owned.png), [scripted bridge](evidence/ruin-scripted-bridge.png), [Demo at 1440 × 900](evidence/ruin-demo-1440.png), [stacked Demo at 500 × 800](evidence/ruin-narrow-500.png). At the smaller viewport the monitor follows the game in the page flow. The fixed-angle camera shows the courtyard and both approaches at spawn. It reveals more of the far landing as the player moves closer.

## Browser checks

- Play and Demo fit the measured viewports. An emulated reduced-motion preference and 200% CSS zoom kept Reset available. Native browser zoom remains unverified. Inspect → resize to 500 × 800 → Play retained the run and a single canvas.
- Keyboard steering and ground clicks traversed both slopes. Object clicks also drove the side-route auto-approach. Five rapid seal mesh clicks after opening the gate yielded one inventory item and one collection event.
- Tab and Enter activated the contextual bell button. A repeated E press issued one use. Inspect during a bell approach cleared the path and pending use without ringing it. Before the local HUD changed, focusing the goal field cleared held direction. The current local goal strip has no editable field. Typing while live gameplay has focus remains a future check.
- Refresh during a seal approach on the side ramp retained the saved slope position, run and open gate, with motion cleared. Reset during an active route restored spawn under a fresh run. Emulated tab visibility loss paused ticks and canceled the pending approach without catching up when visibility resumed.
- Forced WebGL loss blocked movement. Reload view recovered one canvas under the same run ID. Forcing WebGL to be unavailable at startup displayed the fallback and left Reset usable.
- Denied sessionStorage writes showed a save warning and kept the in-memory game usable. Malformed sessionStorage showed a recovery warning and reset the starting facts. The local checks observed zero API requests.
- Mock startup rendered the read-only fixture. Live HTTP startup against the existing mock backend made its regular API calls and kept the scaffold. Both modes stayed outside the local simulation.
- The scripted bridge activated only once when switching to Inspect or reloading during preparation. Reset during preparation invalidated the prior run. The player, bell and camera coordinates stayed fixed during activation. Actual ground clicks across the deck reached the far landing with the seal still owned.

## Coordinates and action scripts

Positions are `[x, y, z]` in metres with Y up at a fixed origin. Bounds are half-open, and each X/Z cell is 1 m square. The player starts at `[4.5, 0, 2.5]`.

| Surface | X | Z | Walking Y |
| --- | --- | --- | --- |
| Courtyard | [0, 9) | [0, 6) | 0 |
| Main stairs | [5, 8) | [6, 10) | 0.5 × (z − 6) |
| Side ramp | [0, 3) | [6, 10) | 0.5 × (z − 6) |
| Side landing | [0, 4) | [10, 13) | 2 |
| Seal terrace | [4, 13) | [10, 15) | 2 |
| Reserved bridge | [13, 16) | [11, 14) | 2 when active |
| Far landing | [16, 20) | [10, 15) | 2 |

| Entity | Use anchor | Actions | Solid X/Z footprint |
| --- | --- | --- | --- |
| `bell_1` | [7.5, 0, 4.5] | inspect, ring | [7, 8) × [4, 5) |
| `gate_1` | [1.5, 0, 5.5] | inspect, toggle | Closed boundary at z=6 over x=[0, 3) |
| `seal_1` | [10.5, 2, 12.5] | inspect, pickup | [10, 11) × [12, 13) |
| `dragon_1` | [9, 2, 11] | inspect | [8, 10) × [10, 12) |

The guard blocks the stair/terrace crossing at z=10 over x=[5, 8). On the stair side the dragon alerts within 2 m horizontally of this edge and returns to idle beyond 3 m. This scenario starts with hearing enabled. The bell clears the guard for the rest of the run. The gate cannot close around the player.

Start each recipe from a fresh run. Wait for each accepted approach to finish before submitting the next intent.

| Recipe | Intents in order | Expected result |
| --- | --- | --- |
| Guarded | `destination [6.5, 1.75, 9.5]`, `use seal_1/pickup` | Alert, `UNREACHABLE` feedback, empty inventory, `retrieve` |
| Distraction | `use bell_1/ring`, `use seal_1/pickup` | Distracted dragon, closed gate, one seal, `explore` |
| Bypass | `use gate_1/toggle`, `use seal_1/pickup` | Open gate, `route.side_entered`, idle dragon, one seal, `explore` |
| Scripted continuation | After either successful recipe, choose **Preview scripted bridge**, wait 60 simulation ticks, then move to `[18.5, 2, 12.5]` | `cross` on activation, `complete` on arrival, seal retained |

The three base recipes passed with both one-tick and six-tick advances, using fresh run IDs. The replay test compares terminal position, inventory, gate, dragon, seal, side-route discovery, objective and the ordered event types. Reset restores the exact initial state of the replacement run. These scripts use gameplay intents alone.

## Local timing, clearance and events

- Movement uses 2.5 m/s on the X/Z plane, diagonal normalization, 1/60 s fixed steps and up to six simulation ticks per rendered frame. Excess stalled-frame time is dropped. Held keys renew direction every 100 ms. Direction expires after 15 ticks (250 ms).
- Navigation uses a 0.22 m player radius, at most 0.05 m per sweep subdivision, and a maximum grade of 0.5. Tests cover slope transitions, cliffs, solid footprints, closed edges and diagonal corner blocking. Stair geometry has eight 0.25 m risers over the continuous walking surface. Overlapping floors, jumping, climbing and combat are outside this slice.
- Immediate use requires up to 1.25 m of distance in 3D and up to 0.5 m of vertical separation. The reach segment checks obstacles and closed edges, with an exception for the target's own footprint. A distant valid use routes to an approach position and rechecks reach on arrival. Escape clears motion. Inspect clears held direction and pending auto-use, while ordinary ground-click paths may continue.
- A run issues increasing sequences from 1 and browser-runtime IDs of the form `runId:sequence`. Exact retries in the receipt history return `duplicate`. An ID reused for a different sequence or intent returns `ID_REUSED`. Older unseen sequences return `STALE_INPUT`. A command for a prior run returns `WRONG_RUN`. Accepted receipts can represent a queued approach. Events and resulting facts establish completion.
- The local event vocabulary is `gate.opened`, `gate.closed`, `dragon.alerted`, `dragon.distracted`, `route.side_entered`, `seal.collected`, `interaction.inspected`, `command.rejected`, `bridge.requested`, `bridge.activated` and `objective.completed`. Local events have integer `id` and `tick`, plus `type` and `text`. The tab retains up to 200 events and 256 receipts. Reload restores validated position and gameplay facts and clears held direction, paths and pending use. In-progress bridge preparation resumes.

## Final-review regression checks

The final fix wave passed all 81 frontend tests and the production build (with the existing large-bundle warning). Five added tests cover run IDs with `randomUUID` unavailable, rejection of an initial save teleported to `[9.5, 2, 12.5]`, recovery after closing a crossed gate, excessive bridge preparation delays with capped history, and a deadline inconsistent with a retained request event. The gate regression uses actual gameplay and checks saved positions throughout the subsequent seal approach, then recovers after the milestone leaves the 200-event history.

Recovery checks reachability from spawn using historically available routes: durable side-entry permits a previously crossed gate, while persistent distraction and bridge activation retain their normal meaning. Current-position collision and queued-path checks still use current facts. A preparing bridge may have at most 60 ticks remaining and must match the request tick plus the authored duration when that event remains available. Capped history cannot prove every prior action; recovery validates consistency, and local saves remain untrusted for live play.

After the fix wave, the normal following camera clearly showed the gold marker from the bridge. Clicking its floor cell completed the objective while retaining the seal. The scripted-bridge screenshot was refreshed to show the marker; other captures and performance measurements predate this fix wave. Reset also succeeded in the browser with `crypto.randomUUID` explicitly unavailable, producing a fresh run at spawn with an empty inventory. This emulates the missing API; a separate LAN device was not tested.

## Sample local states

These excerpts come from the local runtime with run ID `example`, `version: 1`, and six-tick advances. The runtime sent gate toggle, pickup, suspend-input, then pickup again. Positions below are rounded for readability. The dragon stayed `idle` and the bridge stayed `absent` throughout.

| State | Tick / lastSequence / revision | Player position | gateOpen / sideEntered | Inventory / sealOwned / objective | Pending use / path |
| --- | --- | --- | --- | --- | --- |
| Initial | 0 / 0 / 0 | [4.5, 0, 2.5] | false / false | [] / false / retrieve | null / [] |
| Gate open | 120 / 1 / 1 | [1.5, 0, 4.5] | true / false | [] / false / retrieve | null / [] |
| Mid-ramp | 228 / 2 / 2 | [2.5, 1, 8] | true / true | [] / false / retrieve | seal_1/pickup / next [2.5, 1.25, 8.5], ends [9.5, 2, 12.5] |
| Interrupted | 228 / 3 / 2 | [2.5, 1, 8] | true / true | [] / false / retrieve | null / [] |
| Seal owned | 504 / 4 / 3 | [9.5, 2, 12.5] | true / true | [seal_1] / true / explore | null / [] |

The three resulting events carry IDs 0–2 and occur at ticks 120 (`gate.opened`), 180 (`route.side_entered`) and 504 (`seal.collected`). Receipt IDs in order are `example:1`, `example:2`, `example:3` and `example:4`.

## Member 2 and Member 3 handoff

The prepared bridge spans 3 m along X with entry anchor `[13, 2, 12.5]` and exit anchor `[16, 2, 12.5]`. Its deck sits at y=2 inside the reserved 3 m × 3 m footprint. Navigation tests confirm exactly nine one-metre cells become traversable after activation, that the 0.22 m-radius player can cross via the centerline, and that the far landing has no connected approach before activation. Browser traversal completed on far-landing cell `[18, 12]`. A gold floor marker now identifies that arrival cell, and the crossing objective names it. The prepared bridge uses timber tones, perimeter posts and rails. Preserve centerline clearance when replacing its visual geometry.

Use the authored palette as the material reference. Weathered stone is `#9A9C83` and pale stone is `#BCAD8D`. Moss and foliage use `#526B48` and `#355B50`, water uses `#447774`, bronze and seal gold use `#A88043` and `#D9AF53`, and bridge timber uses `#805E44`. The terracotta dragon (`#B86549`), blue cloak (`#648EB5`) and warm light (`#FFE1AA`) establish the readable focal points. Meshes use lit rough surfaces with metallic accents. The authored cutaway substitutes an open ramp and visible gate for the concept's lower passage. Environment outskirts are sparse and the camera reveals more of the far landing as the player approaches.

The TypeScript local state, command and event names are provisional. Member 2 must review canonical wire names, units, schema versioning and retry/recovery semantics. Coordinate fixtures and cross-language parity tests before switching to live authority. Keep the existing shared API and v1 contracts as they are for this slice. In the later adapter, incoming server authority replaces the local simulation. Stop the old clock, discard queued local intent and late callbacks before switching sessions, and keep local completion out of the server's trusted facts.

Follow-up gates remain open for the elevated live contract and parity, live network recovery, GLB parsing/validation and readiness/activation, and the real Darwin/Blender workflow. The local bridge uses prepared geometry and a scripted timer.

## Local performance

The MacBook Pro used an Apple M4 and 24 GB of memory on AC power at 100% charge. Chrome reported version 158.0.0.0 in its user agent. The viewport was 1440 × 900 at DPR 1. Measurements used the local Vite development build with other QA tabs open. Each route had a 10 s warm-up before the 60 s frame interval sample. Draw calls and triangles are renderer counters from a sampled frame.

| Route | Intervals | Median frame time | p95 frame time | Draw calls | Triangles |
| --- | ---: | ---: | ---: | ---: | ---: |
| Guarded main stairs | 6,001 | 10.0 ms | 10.7 ms | 1,091 | 54,122 |
| Bell distraction | 6,001 | 10.0 ms | 10.9 ms | 1,038 | 51,342 |
| Side gate bypass | 6,001 | 10.0 ms | 11.0 ms | 1,038 | 51,342 |

All three samples were within the local p95 target of 33.3 ms. They each included three observed route completions or blocked attempts. Ten consecutive resets produced ten fresh run IDs with one canvas throughout. The renderer reported 15 geometries, 3 textures and 4 programs before and after those resets. The separate target of at least 30 FPS during a real Blender build remains untested. [Raw route measurements](evidence/local-route-benchmarks.json).

## Known recovery limitation from final review

A manually edited save can still skip a traversal milestone: open the side gate while remaining in the courtyard, then change only the saved player position to `[9.5, 2, 12.5]`. Recovery accepts the geometrically reachable position even though `sideEntered` is false and the dragon is idle. Normal gameplay records the milestone; the remaining gap is cross-field validation of edited saves. Before treating recovered facts as trustworthy, require side-route entry or dragon distraction for an upper-side position while preserving legitimate positions below the open gate. The final review remains qualified by this finding. Local facts must never become trusted server facts.

## Environment art correction — 5 December 2026

The user rejected the initial scene's empty background and floating-platform appearance. Reproduction at 1440 × 1000 confirmed a transparent Three.js background over a CSS gradient, short cliff foundations, six mostly off-camera background rocks, and sparse dressing. The reference instead depicts an inhabited ravine with layered terrain, vegetation and weathered masonry. This was missing art scope, not an asset-loading or renderer failure. Earlier playable acceptance did not establish visual parity with the concept.

The first diagnostic change added continuous foundations, surrounding cliffs and a riverbed; the visible scene confirmed that spatial context was the missing layer. The completed environment pass adds rooted trees, distant ruins, mist layers, ivy, edge plants, surface cracks, beveled masonry, chamber architecture and static stream cascades. Scenery uses 24 instanced batches for 1,052 pieces and does not participate in navigation or raycasting. Interaction hitboxes retain separate box geometry. Shared art resources are disposed by the existing scene lifecycle. Shadows now use 2048 × 2048.

[Actual updated scene](evidence/ruin-environment-v2.png). Browser checks found one canvas, finite instance transforms and no decorative raycast hits. Actual mesh clicks opened the gate, traversed the side route and collected the seal with an idle dragon and the side milestone recorded. An interim 10-second development-build sample measured a 10 ms median / 11 ms p95 frame interval; this is a smoke measurement, not a replacement for the earlier three-route benchmark. The final spawn frame recorded 1,187 draw calls and 196,484 triangles. All 81 frontend tests and the production build pass.

This pass corrects the missing environment, but is not visual parity with the concept illustration. The character/dragon remain simple procedural models; hand-authored surface detail, richer foliage silhouettes and animated water remain art-production work. The previous captures and 60-second benchmarks describe the earlier scene. Backend/Blender integration and the known edited-save limitation are unchanged.

## Accepted isometric exploration revision — 5 December 2026

The [TUNIC-inspired runtime review](tunic-view-review.md) supersedes the earlier camera/environment images and performance numbers above. It contains the user-approved framing, actual composed scenery captures and new verification evidence. The camera uses offset `[14,14,14]`, aim lift 0.35 m and responsive zoom `max(12,min(width/14,height/11,72))`. Foreground arches and sanctuary pillars fade visually to preserve the player silhouette; navigation and object-first picking remain unchanged.

The scene now groups lower-contrast stone slabs, cooler vegetation, irregular ravine ledges and distant ruins around a sheltered seal sanctuary. Walking animation follows actual displacement; dragon attention points toward the bell or blocked approach. The local goal strip is removed, while nearby E action, inventory/status, reset and clearly labelled scripted continuation remain. This is TUNIC-inspired presentation with non-combat exploration, not asset parity or AI-generated gameplay. The edited-save limitation above still applies.
