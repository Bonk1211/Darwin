# Darwin Engine — two-minute slide script

Ten pages, including a silent meme opener and an architecture appendix. The eight numbered slides have a two-minute speaking target. Time the live demo separately and resume at Slide 7. These are rehearsal timings for the short script.

## Meme opener · before the timer

*Let the audience see the meme for a beat, then click or tap the image. Start the spoken timer on Slide 1.*

## Slide 1 · 0:00–0:23

**What if the next quest followed your choices?**

In a survey of 215 Finnish free-to-play players, 55.8% cited a lack of new content as a reason to stop playing. Garena’s Solara map took nearly two years to make. That got us thinking. What if an RPG could create the next quest from what you did?

## Slide 2 · 0:23–0:38

**Your personal game master**

Meet Darwin, your AI game master. It proposes new encounters based on your actions, and the engine checks what can work. This Agent Island screenshot shows the agents and their progress.

## Slide 3 · 0:38–0:49

**Borrowing from evolution**

We borrow three ideas from evolution. Variation creates alternatives. Inheritance keeps what happened. Selection picks a continuation that fits the game’s rules.

## Slide 4 · 0:49–1:04

**How a choice becomes the next encounter**

Our loop has six steps: observe the action, inherit the world state, generate alternatives, validate them, select a valid candidate, and express it as a playable encounter. Validation checks world facts, supported actions and reachable goals before activation.

## Slide 5 · 1:04–1:14

**A new encounter must respect what happened**

Here, asking you to retrieve the same seal is rejected because you already collected it. Exploring the ruins can proceed if the route and actions pass validation.

## Slide 6 · 1:14–1:21

**Step into Darwin’s world**

Let’s collect the seal while keeping the dragon alive, then inspect the checks and play the next encounter.

*Pause the slide timer. The slide card is a recorded gameplay preview; switch to the actual game for the live demo. Return to Slide 7 afterward.*

### Live demo · separate from the two-minute slide allowance

- 20s: orient and take the alternate route.
- 20s: inspect committed facts.
- 35s: generate and inspect real checks.
- 35s: play the continuation.
- 10s: state the causal result.

If generation exceeds its slot, use a labelled recorded fallback. Never present fallback output as live.

## Slide 7 · 1:21–1:40

**What adaptive games could change**

For developers, measure time per approved quest, including corrections. For players, test whether choices feel consequential and encourage replay. Shared validation and review tools could help studios support adaptive quests after launch.

*If asked for evidence, cite one recorded playable continuation in 19.5 seconds. Authoring time, enjoyment and replay value still need testing.*

## Slide 8 · 1:40–2:00

**From a code change to a playable result**

We used Codex to build and test Darwin. When a narrative worker returned extra output, we narrowed its handoff and verified bridge crossing and saved-state reload. This pitch is published on ChatGPT Sites. The game runs separately. Darwin turns your choices into the next playable adventure.

## Appendix · Q&A

*Open the system architecture diagram if asked how a proposed encounter becomes playable. FastAPI calls OpenRouter Decisions to choose a tier. The OpenAI Python SDK sends structured Responses requests to OpenRouter. Luna was used in the recorded run. Astra is the configured reasoning option. Speech and music use separate calls. Game rules validate the result before activation.*

## Evidence boundaries

The survey and PocketGamer.biz interview are linked on Slide 1. The meme is an opening joke. The Agent Island screenshot is a recorded view of the dashboard. Local verification: `docs/scenarios/evidence/agent-team/verification.md`, 5 Dec 2026. Its timings and test counts are recorded results, not rerun for this presentation. The pitch is published on ChatGPT Sites. The final slide labels publication of the playable frontend as planned. Six steps describe the engineering loop, not a canonical biological framework. No retention, enjoyment or authoring savings have been established.

## Codex evidence cues (not spoken)

- Build: show the scoped narrative handoff fix and its review, commit 990697a.
- Test: use the recorded bridge crossing, objective completion and persisted reload; do not imply this was rerun for the deck.
- Publish: show the Sites frontend only once deployed and reachable. Until then say “planned”. The FastAPI backend is deployed separately from the frontend.
- Computer Use is a separate ecosystem capability; this deck does not claim a recorded native-desktop test.
- Current gameplay code selects model tiers through OpenRouter’s Decisions endpoint. It does not set reasoning effort or demonstrate a direct OpenAI Decisions API integration.
- Narrative preference is the team’s assessment, not a comparative quality result.

Sources: [Sites](https://learn.chatgpt.com/docs/sites), [Computer Use](https://learn.chatgpt.com/docs/computer-use), [reasoning settings](https://developers.openai.com/api/docs/guides/reasoning), [Decisions API](https://developers.openai.com/api/docs/guides/decisions). These are separate capabilities, not all App Server features.
