# TUNIC-Inspired Exploration View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the local ruin feel like an original TUNIC-inspired exploration game through player-scale isometric framing, readable scenery and observation-driven non-combat puzzles.

**Architecture:** Keep the current deterministic local simulator and contracts. Replace the presentation's framing and visual hierarchy, introduce explicitly scoped foreground occlusion, and reuse the existing bell/gate/dragon/seal interactions. Separate shared art resources and environment composition from the scene orchestrator only where these tasks need them.

**Tech Stack:** Existing React 19, TypeScript, Vite, Three.js and React Three Fiber; Node's existing test runner; browser verification. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-05-tunic-exploration-view.md` (read in full, including user-confirmed non-combat scope and current dirty-worktree evidence).

## Global Constraints

- Keep local simulation as the only authority in `VITE_DATA_MODE=local`; make zero backend requests.
- Keep `ruin_v1`, its map coordinates, entity IDs, actions and shared v1 API contracts unchanged.
- Preserve WASD/arrows, click-to-move, distant auto-approach, E interaction and Escape cancellation.
- Keep the dragon non-combat; do not add weapons, dodge, stamina, health, damage or death.
- Preserve 2.5 m/s movement, 0.22 m radius, 1/60 s simulation steps and a six-tick frame cap.
- Keep one walkable surface per X/Z cell, stairs/slopes, fixed camera azimuth and no free rotation.
- Keep Play, Inspect and Demo separate; the monitoring dashboard is never part of the game HUD.
- Add no dependencies, backend services or copied TUNIC assets.
- Target the user's Mac laptop in Chrome; cap DPR at 1.5 and retain reduced-motion and WebGL recovery behavior.

## Review Focus

- Narrow or hidden/resized canvas: character, nearby route and E control remain readable when returning from Inspect (Tasks 1, 5).
- Foreground arches/foliage crossing the sightline: fade visuals without making walls traversable or stealing object clicks (Tasks 2, 3).
- Frame-rate changes, stopped movement and reset: animation preserves facing, never changes authoritative position and does not keep walking in place (Task 4).
- A newcomer avoiding the main stair: clues remain discoverable and auto-approach never opens a gate or distracts a dragon on their behalf (Tasks 3, 4, 5).
- Repeated resets/context recovery with cloned materials: restore opacity and input with one canvas and stable GPU resource counts (Tasks 2, 5).

---

## Baseline and file responsibilities

Start from the current `codex/member-one-local-scenario` working tree, not bare `956332b`: uncommitted `ScenarioScene.tsx`, `docs/scenarios/ruin-v1.md` and `ruin-environment-v2.png` contain the previous art work. Before execution, inspect and checkpoint only these task-relevant files plus this approved plan/spec; leave unrelated files untouched. If execution moves to another worktree, carry that reviewed checkpoint with it. Do not discard existing scenery to manufacture a clean base.

| File | Responsibility / change |
| --- | --- |
| `frontend/src/game/camera.ts` | Fixed isometric camera parameters and frame-rate-independent follow |
| `frontend/src/game/ScenarioScene.tsx` | Compose camera, environment, actors, hitboxes and surfaces; wire presentation |
| `frontend/src/game/occlusion.ts` (new) | Pure finite-sightline visibility and opacity policy |
| `frontend/src/game/VisualOccluder.tsx` (new) | Fade designated visual groups; own cloned materials |
| `frontend/src/game/SceneArt.tsx` (new) | Existing shared geometry/material creation, `Part` and lifecycle |
| `frontend/src/game/RuinEnvironment.tsx` (new) | Existing landscape/ruin helpers plus revised authored composition |
| `frontend/src/game/presentation.ts` (new) | Distance-based avatar pose and deterministic dragon-facing cues |
| `frontend/src/game/PlayableWorld.tsx`, `GameHud.tsx` | Presentation wiring and contextual HUD |
| `frontend/src/evolution/GoalInput.tsx` | Hide only the unusable local goal strip |
| `frontend/src/styles.css` | Player-first local layout and accessible controls |
| `frontend/tests/local-camera.test.ts` | Camera dimensions, interpolation and hidden-state invariants |
| `frontend/tests/local-occlusion.test.ts` (new) | Segment bounds and fade behavior |
| `frontend/tests/local-presentation.test.ts` (new) | Animation/feedback behavior independent of simulation |
| `frontend/tests/local-replay.test.ts`, `local-input.test.ts` | Existing route/input regressions; add coverage only for missing scenarios |
| `docs/scenarios/tunic-view-review.md` (new) | Before/after visual checks, route evidence and measured acceptance |
| `docs/scenarios/evidence/tunic-view-*.png` (new) | Actual runtime captures, not generated concept art |
| `implementation/MEMBER_1_PLAYABLE_WORLD.md`, `docs/scenarios/ruin-v1.md`, `docs/concepts/game-frontend-v1.md` | Correct art guidance and reference hierarchy after approval |

No backend, wire-contract or saved-state schema edits are planned. The existing edited-save limitation remains separately disclosed.

### Task 1: Establish and review player-scale camera framing

**Files:** Modify `frontend/src/game/camera.ts`, `ScenarioScene.tsx`; test `frontend/tests/local-camera.test.ts`; create `docs/scenarios/tunic-view-review.md` and camera comparison captures.

**Interfaces:**
- Consumes `LocalState.player.position: Vec3`, actual R3F canvas size, reduced-motion preference.
- Produces existing `cameraOffset: Vec3`, `cameraZoom(width:number,height:number):number`, `followTarget(current:Vec3,player:Vec3,dtSeconds:number,reducedMotion:boolean):Vec3`; add `cameraLookAt(target:Vec3):Vec3` returning `[x,y+0.35,z]`.

- [ ] **Step 1: Pin new framing with failing tests.** Update camera assertions and add:

```ts
assert.deepEqual(cameraOffset, [14, 14, 14]);
assert.equal(cameraZoom(1200, 600), 600 / 11);
assert.equal(cameraZoom(400, 330), 400 / 14);
assert.equal(cameraZoom(2000, 2000), 72);
assert.equal(cameraZoom(0, 0), 12);
assert.deepEqual(cameraLookAt([4.5, 2, 2.5]), [4.5, 2.35, 2.5]);
```

Retain existing zero-time, bounded target, reduced-motion and split-dt interpolation tests. Capture baseline frames before code changes at spawn `[4.5,0,2.5]`, main stair `[6.5,1,8]`, side ramp `[1.5,1,8]`, seal approach `[9.5,2,12.5]`, far landing `[18.5,2,12.5]`; reach positions through gameplay, not by changing application state.

- [ ] **Step 2: Run RED.** `cd frontend && node --test tests/local-camera.test.ts` must fail on the old zoom/offset or missing helper.
- [ ] **Step 3: Implement camera parameters and wiring.** Use the spec values, remove the current `+0.55/+1.75` X/Z bias, and call `cameraLookAt` for both the look-at point and camera offset origin. Preserve orthographic projection, world origin, existing follow interpolation and input's horizontal camera basis.
- [ ] **Step 4: Verify GREEN and visual acceptance.** Rerun the camera test and `npm --prefix frontend run build`. Capture all five positions after the change. At 1440×900 verify character height 6–11% of canvas; at 500×800 >=28 CSS pixels. Check Inspect→resize→Play updates the projection with one canvas. Record measured dimensions and actual screenshots in the review document. Do not claim numerical tests establish visual quality.
- [ ] **Step 5: Commit only Task 1 files.** `git commit -m "feat: frame the local ruin around the explorer"` after explicitly staging the listed edits/captures.
- [ ] **Step 6: Ask for visual review of the actual camera contact sheet.** Continue to Task 2 only after the user accepts framing. This is the spec's explicit checkpoint after two rejected art passes. Keep the preserved subagent-driven execution method; no new execution-method question.

### Task 2: Keep the player visible behind foreground art

**Files:** Create `frontend/src/game/occlusion.ts`, `VisualOccluder.tsx`, `frontend/tests/local-occlusion.test.ts`; modify `ScenarioScene.tsx` for initial arch integration.

**Interfaces:**
- Consumes `Vec3`, player position, current Three camera and explicitly authored visual group bounds.
- Produces `type Bounds3 = { min: Vec3; max: Vec3 }`; `blocksPlayer(camera:Vec3,player:Vec3,bounds:Bounds3):boolean`; `nextOpacity(current:number,blocked:boolean,dt:number,reducedMotion:boolean):number`.
- Produces `VisualOccluder({player, reducedMotion, children}: {player:Vec3; reducedMotion:React.RefObject<boolean>; children:React.ReactNode})` for visual children only. No interactive hitbox may be inside it.

- [ ] **Step 1: Write failing visibility/fade tests.** Use camera `[0,2,10]`, player `[0,0,0]`. Bounds `[-1,0,4]..[1,3,6]` block; `[3,0,4]..[4,3,6]` do not; `[-1,0,-4]..[1,3,-2]` behind the player do not. Test a camera inside the box and both head/torso probe segments. Assert `nextOpacity(1,true,0,false)===1`, `nextOpacity(1,true,1,true)===0.18`, `nextOpacity(.18,false,1,true)===1` and one 0.1 s step equals two 0.05 s steps within `1e-6`.
- [ ] **Step 2: Run RED.** `cd frontend && node --test tests/local-occlusion.test.ts` must fail before the helpers exist.
- [ ] **Step 3: Implement policy and component.** Use Three's `Ray`/`Box3` to test finite segments to the two spec probes, not infinite rays. Clone only designated group materials once; opacity uses the spec's exponential coefficient 12. While faded use transparency and disable depth writes; restore each material's original flags when clear. Dispose clones on unmount, never the shared source materials. Use `dispose={null}` on manually owned resources to avoid duplicate ownership. Keep simulation/collision/pointer behavior unchanged. First wrap only existing foreground decorative arches to make the feature independently reviewable.
- [ ] **Step 4: Verify GREEN and integration.** Run focused tests/build. Walk through the gate/arches; observe fade and restoration. Click visible nearby objects through faded decorative art. Check a sibling using the same original material stays opaque, and reset/context recovery restores appearance. Record before/after material counts across ten resets; counts must settle to baseline, not grow each reset.
- [ ] **Step 5: Commit scoped files.** `git commit -m "feat: fade foreground art that hides the player"`.

### Task 3: Author a coherent isometric ruin around the accepted camera

**Files:** Create `SceneArt.tsx`, `RuinEnvironment.tsx`; modify `ScenarioScene.tsx`; update visual review document/captures.

**Interfaces:**
- Consumes Task 1 framing, Task 2 `VisualOccluder`, unchanged `SCENARIO` regions/solid footprints/palette.
- Produces `SceneArtProvider({children}:{children:React.ReactNode})`, `useSceneArt():Art`, and `Part(props:PartProps)` by moving the current art resource/context/Part implementations without changing their shape/tint/at/size/turn/shadow interface. Export `Art`, `Material`, `PartProps` from `SceneArt.tsx`.
- Produces `RuinEnvironment({player,reducedMotion}:{player:Vec3;reducedMotion:React.RefObject<boolean>})`. It owns the existing Ruin/Landscape/Arch/Fern composition. Actors and interactive hitboxes remain in `ScenarioScene.tsx`.

- [ ] **Step 1: Record failing visual acceptance.** At the approved camera, annotate the current repeated tile grid, isolated circular tree caps, dominant cliff columns and weak sanctuary silhouette. For each, record the exact screenshot location and spec criterion it fails. This is the visual RED case; do not replace it with tests that merely search source text.
- [ ] **Step 2: Extract existing art ownership without redesign.** Move the named units, make the provider the sole owner of shared geometry/material disposal, and use `useSceneArt()` for existing actor hitboxes. Render parts with explicit resource ownership compatible with Task 2. Run all frontend tests/build and capture the same frame; extraction must not alter appearance, route facts or object picking.
- [ ] **Step 3: Recompose environment to the spec.** Replace uniform full-cell checkerboard emphasis with grouped slabs/joints; preserve support planes and 0.03 m relief limit. Compose the courtyard, stair threat and sanctuary. Rework tree caps into irregular connected ledges, reduce foreground column dominance and keep distant silhouettes lower contrast. Add readable bell/dragon and water/gate clues. Keep flowers/ivy at boundaries. Wrap only near foreground occluding art in Task 2's component; retain far scenery instancing. Do not add navigation regions, invisible colliders or unnecessary props to fill the screen.
- [ ] **Step 4: Verify visual GREEN.** Capture the five accepted camera positions and narrow/Demo views. Confirm the main stair and bell are visible before the encounter, the side gate has at least one visible environmental clue, and there is no fake walkable surface over a cliff. Prove actual gate and bell mesh clicks still work. Check the player silhouette stays visible throughout both ramps and no surface decoration floats feet or hides the seal. Record failures and revise composition until the listed criteria pass.
- [ ] **Step 5: Commit reviewed art changes.** `git commit -m "feat: compose an exploration-focused ruin environment"`.

### Task 4: Make exploration feedback readable and responsive

**Files:** Create `frontend/src/game/presentation.ts`, `frontend/tests/local-presentation.test.ts`; modify `ScenarioScene.tsx`, `GameHud.tsx`, `frontend/src/evolution/GoalInput.tsx`, `frontend/src/styles.css`; extend existing input/replay tests only where needed.

**Interfaces:**
- Consumes existing `LocalState`, `nearestUse(state)`, `primaryAction`, real position deltas and local runtime; no new intents or saved fields.
- Produces `avatarPose(previous:Vec3,current:Vec3,heading:number,phase:number,reducedMotion:boolean):{heading:number;phase:number;stride:number}`. Ground displacement <=0.002 m is idle; >0.35 m is a discontinuity. Normal movement sets heading `atan2(dx,dz)`, advances phase by ground distance×6, and sets stride `sin(phase)*0.35`; idle retains heading and returns stride 0, discontinuity retains heading and resets phase/stride to 0, reduced motion keeps heading response but stride 0.
- Produces `dragonLookTarget(mood:LocalState['dragon']):Vec3|null`: distracted returns a copy of bell position; alert returns main stair threshold center `[6.5,2,10]`; idle returns null. Rendering converts the world target into the dragon's parent coordinates before rotating the head; keep the current body/wing pose signals.

- [ ] **Step 1: Write failing pose tests.** Assert moving `[0,0,0]→[0.1,0,0]` yields heading `Math.PI/2` and phase `0.6`; stopped movement preserves heading with stride 0. Assert a 1 m jump returns phase/stride 0. Compare phase after ten 0.1 m steps with twenty 0.05 m steps within `1e-6`. Reduced motion returns stride 0. Assert distracted target equals `[7.5,0,4.5]`, alert equals `[6.5,2,10]`, and idle is null.
- [ ] **Step 2: Run RED.** `cd frontend && node --test tests/local-presentation.test.ts` must fail before implementation.
- [ ] **Step 3: Implement and wire presentation.** Store heading/phase in refs, reset them on run ID change, and derive movement only from authoritative displacement. Replace clock-driven stride and hard-coded distraction yaw with the helpers. No simulation timing changes. Keep short dragon alert / bell / gate / pickup outcomes visible through the existing status region. Local `GoalInput` returns null; mock/live behavior remains unchanged. Retain the nearby keyboard-accessible E button, objective/inventory and reset/help; keep diagnostics out of the game canvas.
- [ ] **Step 4: Verify GREEN and puzzle agency.** Run focused tests, all existing input/replay tests and build. Replay the guarded route: attempting distant seal use must not open the gate or ring the bell. Replay distraction and bypass: one seal each, bypass dragon idle, `route.side_entered` only after actual crossing. Confirm facing stays stable at rest, animations stop with reduced motion, alert/distraction are visibly distinct and keyboard input cancels auto-approach. Check local UI has no disabled goal strip while live/mock controls remain as before.
- [ ] **Step 5: Commit scoped files.** `git commit -m "feat: clarify non-combat exploration feedback"`.

### Task 5: Verify the transformation and publish accurate Member 1 guidance

**Files:** Update `docs/scenarios/tunic-view-review.md`, captures, `docs/scenarios/ruin-v1.md`, `docs/concepts/game-frontend-v1.md`, `implementation/MEMBER_1_PLAYABLE_WORLD.md`. Change runtime code only if a reproduced acceptance failure requires a scoped fix with its own regression.

**Interfaces:** Consumes Tasks 1–4 and existing local route recipes. Produces a reproducible visual/performance handoff, not a new API or proof of generated gameplay.

- [ ] **Step 1: Run final behavior checks.** `npm --prefix frontend test`, `npm --prefix frontend run build`, `make check-contracts`, `git diff --check`. Require zero test/type/contract/diff failures; disclose existing bundle warnings. Use the installed backend environment or the repo's locked setup rather than modifying dependencies to run contract exports.
- [ ] **Step 2: Exercise the actual browser matrix.** Play and Demo at 1440×900; 500×800; native 200% zoom; reduced motion; keyboard/E/mesh click; keyboard interruption; native blur/tab hide; Inspect→resize→Play; save/reload/reset; WebGL loss/recovery. Verify one canvas, no hidden interaction and zero local API calls. Mark unavailable native checks as unverified rather than substituting synthetic evidence silently.
- [ ] **Step 3: Measure all three routes.** On the user's Mac record hardware/browser/power/DPR/canvas dimensions. Warm up 10 s then measure 60 s per guarded/distraction/bypass route; target p95 <=33.3 ms. Record render calls/triangles and resource counts before/after ten resets. If over budget, reduce distant geometry/shadows within spec before removing playable cues. These are new measurements; do not reuse the earlier simpler scene's numbers.
- [ ] **Step 4: Verify discovery with a walkthrough.** Start fresh without describing the solution: confirm a player can identify a blocked main approach, notice either the bell or water/gate clue, and reach the seal using their chosen route. Record actual observations if a human test is available; otherwise label discovery evidence as author walkthrough only. Maintain the explicit scripted-continuation label and known edited-save limitation.
- [ ] **Step 5: Update guidance and commit evidence.** Explain that actual TUNIC screenshots guide presentation, the approved runtime contact sheet fixes framing, and the old generated concept is only mood reference. Document exact final camera values, occluder rules, art/performance limits and run commands. `git commit -m "docs: verify the TUNIC-inspired exploration slice"` after staging only reviewed task artifacts. Do not push or merge without the user's integration instruction.

## Self-review and handoff

Spec mapping: view→Task 1; occlusion→Task 2; composition→Task 3; exploration/input feedback/HUD→Task 4; cross-mode/performance/handoff→Task 5. Each Review Focus line has an owning test or actual-browser check. No new gameplay-state type, backend endpoint or dependency is introduced. New presentation helpers have defined producers and consumers. Existing local save corruption is disclosed, not claimed solved by a visual plan.

The user already selected subagent-driven execution. Ask for review of this plan before implementation, then preserve that method. Task 1 contains a second, explicit visual approval checkpoint before environment production. No implementation changes are authorized merely by saving this plan.
