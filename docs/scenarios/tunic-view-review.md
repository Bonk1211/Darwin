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
