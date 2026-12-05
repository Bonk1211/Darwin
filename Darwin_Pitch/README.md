# Darwin pitch

Eight-slide, six-minute HTML pitch: four minutes speaking plus a two-minute demo after Slide 6. A separate four-slide version is available as `Darwin_Pitch_4_slides.html`.

Open `Darwin_Pitch.html` in Chrome. Embedded template assets and fonts; no server needed. Arrow keys/Space/wheel/swipe navigate; Home/End jump; N opens synchronized notes; F enters fullscreen.

Slide 4 reveals the six steps; Slide 5 reveals the branching tree. Re-enter to replay. Reduced motion displays the complete diagrams. The evolution metaphor progresses across all eight slides.

`Pitching_Script.md` has the timed talk and demo run sheet. Sources and recorded evidence are qualified on slides. Sites hosting is planned, not completed.

Run `node check-deck.cjs` to check all eight slides and navigation in isolated Chrome. Theme variables and content remain inline in the HTML.

Artwork: selected branching gateway logo for its clear doorway/branch motif and match with the cover. Supplied cover appears on Slide 2, world key art on Slide 6. All three PNGs are embedded, uncropped and original files are untouched. Concept art is labelled separately from gameplay evidence. Pre-artwork deck preserved as `Darwin_Pitch_before_artwork.html`.

Green theme: full-viewport supplied world key art behind every slide, with dark forest overlays, sage highlights and cream text. Diagrams, controls and evolution animation use the same palette. Previous light version preserved as `Darwin_Pitch_before_green_theme.html`.

Field-journal refinement: see `Design_Review.md` for the audit, changes and Unslop attribution. Codex closing now follows build → interactive test → planned Sites publishing; gameplay routing is separate. Script and speaker notes are synchronized. Backup: `Darwin_Pitch_before_unslop.html`.

Slide 6 contains an embedded 11-second WebM captured from the actual local playable scenario on 5 Dec 2026. It is a recorded preview, not live model output. Muted looping playback runs only on Slide 6; reduced motion leaves the poster visible and manual playback available. Video and poster are embedded in HTML and retained under `assets/`.

Four-slide version: refined with the approved field-journal direction—parchment, forest green, serif headlines and open fact rows. It retains two minutes of speaker notes followed by a four-minute live-demo handoff. Game portraits and the recorded gameplay image are embedded, so the HTML opens offline. Its evolution metaphor is a compact footer rail; branch reveals remain meaningful and respect reduced motion. The eight-slide deck is unchanged by this refinement.

Run `node Darwin_Pitch/check-four-slides.cjs` from the repository root (or `node check-four-slides.cjs` here) to validate all four slides at nine viewport sizes, navigation, notes, focus, reduced motion, print styles and offline assets. Screenshots and validation results are written to `runtime/pitch-four/`. See `Design_Review.md` for the four-slide audit and Unslop credit.
