# Darwin Engine — six-minute pitch and demo

Eight slides. Four minutes speaking, two minutes live demo. Timings are rehearsal targets.

## Slide 1 · 0:00–0:30

**When the adventure runs out of content**

In a survey of 215 Finnish free-to-play gamers, nearly 56 percent selected no new content as a reason they would stop, or had stopped, playing. Garena describes adding modes and content to sustain engagement. Fresh content matters, but it also has to fit the world the player has changed. Darwin asks whether those choices can help create the next encounter.

## Slide 2 · 0:30–0:50

**Your personal game master**

Meet Darwin, your personal AI game master: an adventure shaped by your choices. We tackle the Autonomous and Adaptive AI track. Darwin proposes what comes next from player actions, while the game engine enforces what is allowed.

## Slide 3 · 0:50–1:15

**Borrowing from evolution**

Darwin borrows three ideas from evolution. Variation gives us different encounters to try. Inheritance keeps what happened before: the seal is collected, and the dragon is still alive. Selection checks which continuation can work within the game. We apply those ideas to playable encounters. Passing the checks establishes feasibility; player testing must establish whether the result is enjoyable.

## Slide 4 · 1:15–1:50

**How a choice becomes the next encounter**

Here is our six-step loop. Observe: you find another route and collect the seal. Inherit: the seal stays collected, the passage stays open, and the dragon stays alive. Generate: propose different continuations. Validate: check world facts, supported actions and reachable goals. Select: choose a valid candidate. Express: build it, load it and activate the encounter. The next player action starts the cycle again.

## Slide 5 · 1:50–2:15

**A new encounter must respect what happened**

A generated encounter has to respect what happened. In this illustration, retrieving the seal is rejected because you already collected it. Exploring the ruins can proceed if the route and actions pass the checks. Activation waits for the scene to be ready. In the demo, we will inspect the actual proposals and results.

## Slide 6 · 2:15–2:25 · demo until 4:25

**Step into Darwin’s world**

We will take the passage and collect the seal while the dragon stays alive. Watch the facts, the checks, and the next encounter.

*Slide card: recorded local gameplay preview, not live generation. Switch to the actual game for the demo.*

### Live demo · 2:25–4:25

- 20s: orient and take the alternate route.
- 20s: inspect committed facts.
- 35s: generate and inspect real checks.
- 35s: play the continuation.
- 10s: state the causal result.

If generation exceeds its slot, use a labelled recorded fallback. Never present fallback output as live. Return to the deck and advance to Slide 7.

## Slide 7 · 4:25–5:10

**More to explore. Less to author.**

Who benefits? Players get encounters that carry their decisions forward. Creators can inspect the alternatives and checks instead of accepting an unexplained result. Publishers such as Garena could gain another source of gameplay variety. Our recorded development run activated a continuation in about nineteen and a half seconds, completed the generated encounter, and preserved state after reload. That proves one working cycle, not retention. Next, we measure player enjoyment and creator authoring time, including corrections, against an authored baseline.

## Slide 8 · 5:10–6:00

**From a code change to a playable result**

We chose Codex for the workflow around Darwin: build, test the actual interface, then publish. One example: a narrative worker returned extra output. We narrowed its handoff and verified a complete live run, including crossing the generated bridge and reloading the saved state. Sites is our planned frontend publishing step; the backend stays separate. Gameplay uses a separate model-routing layer through OpenRouter, choosing between fast and reasoning tiers. That is model selection, not a reasoning-effort setting. We also preferred the models’ narrative voice for this world. Darwin is your personal game master: an adventure shaped by your choices.

## Evidence boundaries

Survey and Sea sources are linked on Slide 1. Local verification: `docs/scenarios/evidence/agent-team/verification.md`, 5 Dec 2026. Its timings and test counts are recorded results, not rerun for this presentation. ChatGPT Sites is planned, not deployed. Six steps describe the engineering loop, not a canonical biological framework. No retention, enjoyment or authoring savings have been established.

## Codex evidence cues (not spoken)

- Build: show the scoped narrative handoff fix and its review, commit 990697a.
- Test: use the recorded bridge crossing, objective completion and persisted reload; do not imply this was rerun for the deck.
- Publish: show the Sites frontend only once deployed and reachable. Until then say “planned”. Publishing a frontend does not deploy FastAPI.
- Computer Use is a separate ecosystem capability; this deck does not claim a recorded native-desktop test.
- Current gameplay code selects model tiers through OpenRouter’s Decisions endpoint. It does not set reasoning effort or demonstrate a direct OpenAI Decisions API integration.
- Narrative preference is the team’s assessment, not a comparative quality result.

Sources: [Sites](https://learn.chatgpt.com/docs/sites), [Computer Use](https://learn.chatgpt.com/docs/computer-use), [reasoning settings](https://developers.openai.com/api/docs/guides/reasoning), [Decisions API](https://developers.openai.com/api/docs/guides/decisions). These are separate capabilities, not all App Server features.
