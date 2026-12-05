# Game frontend concept v1

Generated with the built-in image_gen tool on 5 December 2026. Art/layout reference for PRD 3.4; not a screenshot of the running game.

![Game frontend concept](game-frontend-v1.png)

The frame shows the game surface alone: original adventurer, dragon/seal ruin, bell, alternate gated passage, compact objective/inventory and optional goal input. The Evolution Monitor remains a distinct surface. This image does not change the frontend architecture.

Treat materials, lighting, silhouettes and HUD hierarchy as the target. The rendered image is more detailed and perspective-like than the initial fixed-angle runtime needs to be. Passage connectivity, navigation elevations, interaction range and camera occlusion require implementation and browser checks; the illustration is not a validated level map. Contextual prompts must appear only when the backend's interaction rules permit use. No visual performance target is proven by this frame.

## Generation prompt

```text
Use case: ui-mockup / stylized-concept.
Create a polished wide landscape 16:9 game frontend concept frame for Darwin Engine. Show ONLY the playable game view, not a dashboard, website, browser window or pitch slide. Visual direction inspired by TUNIC's compact isometric 3D diorama presentation with Zelda-like exploration and multiple physical routes. Use original character and environment design, no copied fox hero, Link or franchise logos. This is a plausible art target for a small stylised 3D browser adventure, not photorealistic AAA.
Scene: one connected ancient mossy stone ruin on a rocky plateau above a misty ravine, readable chunky geometry, teal/green vegetation, warm late-afternoon sun and soft contact shadows. Fixed angled orthographic/isometric camera, close enough to clearly see the small original hooded human adventurer in a muted blue cloak, wearing a small satchel, near a side gate in foreground. Upper-right chamber: a prepared small terracotta-red dragon resting near a golden royal seal on a plinth. Middle: clear main stone stair approach toward the chamber, with a simple bell nearby. A discoverable lower drainage tunnel with a weathered gate and physical lever winds under the chamber; hint at this alternate passage using flowing water and warm reflected light. Make walkable surfaces and their connections spatially coherent. An unfinished crossing into an adjacent ruin area hints at future continuation, without glowing magic paths or generated debug overlays. No combat, no enemies attacking, no flying machines, no object-construction gizmos. Beautiful restrained surfaces, rounded bevels, original silhouettes; no excessive clutter. Characters remain small relative to the scene but legible. Scene fills 90 percent of frame.
Minimal elegant game HUD integrated into safe margins: upper left small title "DARWIN ENGINE", below it a small translucent objective card with exact text "Retrieve the royal seal". Near the lever a discreet keycap prompt "E  Open gate". Bottom left three small inventory slots with a satchel icon and two empty slots. Bottom center a subtle narrow optional input bar reading "Tell Darwin your goal...". Bottom right understated text "CONCEPT ART · NOT LIVE GAMEPLAY". High readability, ivory text, charcoal translucent panels, restrained gold accent, clean modern sans-serif. No health bars, no A/B cards, no candidate selection, no evolution monitor, no model logs. Emphasize the excitement of noticing your own way through the environment. The frame should look like an attractive playable indie adventure screen with deliberately minimal UI, not a marketing illustration.
```

## Runtime reference supersedes framing in this concept

The [approved runtime camera and composed-scene captures](../scenarios/tunic-view-review.md) are the framing authority after the user's camera review. Actual TUNIC screenshots guide composition and material grouping; this generated image supplies mood only. The implemented local slice uses exploration/puzzles and a non-combat dragon, with its existing side ramp rather than the illustrated overlapping tunnel. Local mode omits the optional goal form until backend integration. Do not copy the concept's perspective, HUD or passage geometry literally.
