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
