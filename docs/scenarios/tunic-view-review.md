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
