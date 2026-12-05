# TUNIC-inspired view: execution evidence

## Task 1 — camera (5 December 2026)

The user accepted the closer isometric framing after seeing the actual spawn screenshot and five-position comparison. Camera-only changes: offset `[14,14,14]`, vertical aim lift 0.35 m without X/Z bias, zoom `max(12,min(width/14,height/11,72))`. World coordinates, navigation and prior art remain unchanged at this stage.

[Before/after contact sheet](tunic-view-comparison.html). Captures use an emulated 1440×900 CSS-pixel viewport at DPR 1 (not a claim about native monitor resolution). The five viewpoints were reached using actual ground clicks, object interactions and keyboard input. All before/after positions match to floating-point precision except the after main stair, reached by keyboard at `[6.5,1.0417,8.0833]` rather than `[6.5,1,8]` because the dragon's hitbox overlaps that floor point in the new projection. The 0.083 m difference is disclosed; no application-state teleporting was used. This overlap is tracked for the interaction/readability work.

| Check | Observed |
| --- | --- |
| Desktop canvas | 1366×576 CSS pixels |
| Desktop zoom | 52.3636 |
| Projected standing silhouette | 59.24 CSS pixels / 10.28% of canvas height |
| Narrow viewport / canvas | 500×800 / 466×416 CSS pixels |
| Narrow zoom / silhouette | 33.2857 / 38.89 CSS pixels |
| Unit verification | 83 frontend tests pass (old zoom, projection and absent aim helper first failed) |
| Build | Pass; existing large-bundle warning |

The silhouette measurement projects actual player mesh vertices into CSS pixel space, rather than assuming a collider height. Visual acceptance is the user's decision; the numbers alone do not establish resemblance to TUNIC. Images are JPEG captures to keep the comparison small. Foreground occlusion and scene composition remain pending Tasks 2–3.

Inspect→500×800 resize→Play preserved the same run with one canvas and updated zoom 33.2857. The first automatic tool approval for returning to Play timed out; retry succeeded. No permission denial or application failure was inferred from that timeout.

## Task 2 — foreground visibility

At `[1.5,0,5.4]` the gate arch faded to opacity 0.1800001 with transparency enabled and depth writes disabled; all five sibling arch groups remained fully opaque. The open gate handle still received its mesh click through faded decoration and closed the gate. Reset restored arch opacity to 1. Ten resets produced ten distinct run IDs and stable resource counts: 61 scene materials, 16 renderer geometries, 3 textures, 7 shader programs and one canvas. Tests cover finite sightlines (including bounds behind the camera/player), head/torso probes, camera-inside bounds, reduced-motion opacity and frame subdivision.

## Task 3 — composition RED case

At the accepted camera in `tunic-view-after-spawn.jpg`, the repeated contrasting tile grid dominates the center; the isolated circular green tree cap dominates the right third; the tall pale background columns fill the top/right frame; the sanctuary has no clear sheltered visual grouping. These violate the spec's material grouping, irregular connected ledges, background hierarchy and sanctuary composition criteria. This is the pre-change visual failure record.

Task 2 forced WebGL loss/reload preserved the run and rebuilt one canvas with 61 scene materials, 16 geometries and 3 textures. Shader programs were 6 immediately after recovery versus 7 after exercising both opaque/faded variants; this is shader warm-up, not a resource leak claim.

### Composition result

The art extraction preserved the baseline view and passed 88 tests/build before visual changes. Shared resources now belong to `SceneArtProvider`; cloned foreground materials belong to `VisualOccluder`. The revision uses larger, lower-contrast stone slabs, pale mineral stone against cooler greenery, a double stone inlay around the seal, irregular tree ledges, lower distant terrain and one broken distant ruin instead of seven repeated pillar islands. The foreground tree that obscured the bell area was removed. Sanctuary pillars join the arch cutaways.

Actual composed captures: [spawn](evidence/tunic-view-composed-spawn.jpg), [main stair](evidence/tunic-view-composed-main-stair.jpg), [side ramp](evidence/tunic-view-composed-side-ramp.jpg), [seal sanctuary](evidence/tunic-view-composed-seal.jpg), [far landing](evidence/tunic-view-composed-far-landing.jpg), [Demo](evidence/tunic-view-composed-demo.jpg), [narrow Demo](evidence/tunic-view-composed-narrow.jpg). Main stair, bell and gate opening are readable from the courtyard; the chamber and seal inlay establish the destination. Fade preserves the player silhouette at the sanctuary foreground arch. The visual support planes/map coordinates are unchanged; slab relief is 0.012 m and the stone inlay reaches 0.026 m above the terrace.

Real mesh clicks opened the gate, traversed the side ramp, collected one seal with an idle dragon, and crossed the scripted bridge to completion. A fresh run's bell click produced `dragon.distracted`. The former stair click ambiguity is an entity-in-front-of-floor projection, not a navigation bypass; visible floor or keyboard reaches the same stair position. This remains the normal object-first picking rule rather than adding an undisclosed click modifier.

## Task 4 — exploration feedback

Heading follows authoritative ground displacement and stays stable at rest. Stride advances with distance, resets on discontinuities/run reset, and stops under reduced motion. Browser reproduction found 38 unwanted stride resets in 102 render frames when pose was recalculated between simulation ticks; updating pose only on a new tick produced zero resets in 99 frames and zero stride after key release. Dragon head targets are converted from world coordinates: the bell when distracted, the main stair threshold when alert. Existing status, nearby E action, inventory and reset controls already meet the compact HUD requirement and are retained. The disabled local goal strip and its unused CSS are removed; mock/live form logic is unchanged.

All 94 frontend tests pass, including guarded/distraction/bypass recipes, keyboard interruption and the six new presentation tests. Build passes with the existing large-bundle warning. Actual guarded approach reached `[6.5,1.75,9.5]`; a seal click was rejected, with gate closed, dragon alert and no seal collected.

## Task 5 — final verification

Browser route walkthrough (author/tool-driven, not a newcomer study): the main approach showed the dragon and rejected the seal request; the bell route collected exactly one seal with the gate closed and dragon distracted; the gate route recorded gate opening, actual side entry and one seal collection while the dragon stayed idle. The water/gate and bell clues were visible in the captured courtyard, but this does not establish unaided human discovery. The continuation remains labelled SCRIPTED CONTINUATION.

Local mode issued zero `/api/` resource requests. Separate mock and live-mode browser instances retained the goal input and disabled submit state; the running backend reports mock health, so live mode correctly displays MOCK and disables commands. This checks preserved controls, not production command submission.

Frontend: 94 tests pass; backend: 29 tests pass. TypeScript/Vite build and both contract/OpenAPI export checks pass. Backend checks used the original checkout's installed virtualenv without changing dependencies. Existing warnings: Vite's 1.21 MB JavaScript bundle (335 KB gzip) and Starlette's test-client deprecation. No backend/contract files changed.

Final browser matrix: keyboard input cancelled a pending gate auto-approach without opening it; E near the bell emitted `dragon.distracted`. Synthetic blur cleared direction/path/pending use. Save/reload preserved run ID, distracted state and exact position. Forced WebGL loss exposed recovery controls; Reload view preserved the run and recreated one canvas with 17 geometries. Inspect→500×800 resize→Play preserved the run with one 466×416 canvas, zoom 33.2857 and no horizontal overflow. Play and Demo were captured at 1440×900 and narrow Demo at 500×800.

Native-check limits: the browser automation's tab focus operation left the original page visible/focused, and Meta-plus left viewport/DPR unchanged. Native tab-hide/blur and true 200% browser zoom are therefore unverified; the blur check above is synthetic. Reduced-motion helper tests pass, but an OS/browser preference toggle was unavailable through this tool and is not claimed as a fresh browser check. No unaided human discovery or concurrent Blender workload was tested.

Ten final-scene resets produced ten distinct run IDs with unchanged counts: 76 scene materials, 17 renderer geometries, 3 textures, 7 shader programs, one canvas. Material count drops to 75 after pickup because the seal is removed, not because resources leaked.

### Final scene performance

Apple M4 / 24 GiB, Chrome 158.0.0.0, Vite development build, emulated viewport 1440×900 at DPR 1, canvas 1366×576. `pmset` reported AC Power, battery 88% and discharging; do not interpret this as a controlled power benchmark. Each route was traversed using actual inputs, then sampled at its endpoint after 10 seconds warm-up for 60 seconds. These are settled route-scene measurements, not continuous traversal stress; other QA tabs and brief build/test commands were active.

| Route scene | Intervals | Median ms | p95 ms | Draw calls | Triangles |
| --- | ---: | ---: | ---: | ---: | ---: |
| Guarded threshold | 7201 | 8.3 | 9.1 | 1114 | 216768 |
| Bell / seal collected | 7201 | 8.3 | 9.2 | 1133 | 219218 |
| Side route / seal collected | 7200 | 8.3 | 9.2 | 1133 | 219218 |

All p95 results are below 33.3 ms. [Machine-readable measurements](evidence/tunic-route-benchmarks.json). Final captures: [Play](evidence/tunic-view-final-play.jpg), [Demo](evidence/tunic-view-final-demo.jpg), [narrow Demo](evidence/tunic-view-final-narrow.jpg), [collected seal](evidence/tunic-view-final-seal.jpg). Earlier captures remain historical comparison evidence.

### Final independent review and correction

A fresh code reviewer found the gate's gold handle outside the E interaction radius. The handle and open-state click target now share an inward offset of `[0.78,0.88,0.26]` relative to the unchanged authoritative gate anchor. A regression checking E from both sides of the handle in both gate states failed at the old offset and passes after the correction; all 95 frontend tests and the build pass. Existing screenshots/benchmarks precede this small handle relocation; no camera, geometry count, navigation or gameplay-rule change was made. No Critical or Minor review findings were raised. Native checks and the edited-save limitation remain as disclosed above.

After correction, actual keyboard traversal reached `[2.266,0,5.266]`; E opened and closed the gate at the same position, with the correct nearby prompt in each state. Mesh clicks also opened and closed it successfully. The final Play capture was refreshed after this fix; other comparison captures remain pre-fix.
