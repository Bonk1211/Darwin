import type { EngineEvent, WorldSnapshot } from '../../../contracts/types';
export type DialogueEvent = Extract<EngineEvent, { type: 'dialogue.ready' }>;
export function availableDialogue(events: EngineEvent[], snapshot: WorldSnapshot | null): DialogueEvent[] {
  if (!snapshot) return [];
  const scoped = events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id);
  const cancelled = new Set(scoped.filter(e => e.type === 'dialogue.cancelled').map(e => e.payload.dialogue_id));
  const superseded = new Set(snapshot.generation_summaries.filter(g => g.status === 'superseded').map(g => g.generation_id));
  for (const e of scoped) if (e.type === 'generation.superseded') superseded.add(e.payload.generation_id);
  const lines = new Map<string, DialogueEvent>();
  for (const e of [...scoped].sort((a, b) => a.event_id - b.event_id)) {
    if (e.type !== 'dialogue.ready' || e.payload.branch_id !== snapshot.branch_id || e.payload.requires_revision > snapshot.revision || cancelled.has(e.payload.dialogue_id) || (e.generation_id && superseded.has(e.generation_id))) continue;
    const previous = lines.get(e.payload.dialogue_id);
    // Audio can arrive after its caption; retain the first event id so enabling audio never replays old lines.
    if (!previous) lines.set(e.payload.dialogue_id, e);
    else if (e.payload.audio_url) lines.set(e.payload.dialogue_id, { ...previous, payload: e.payload });
  }
  return [...lines.values()];
}

export function availableMusic(events: EngineEvent[], snapshot: WorldSnapshot | null): WorldSnapshot['background_music'] {
  if (!snapshot) return null;
  const music = snapshot.background_music;
  if (!music || music.branch_id !== snapshot.branch_id || music.generation_id !== snapshot.active_generation_id || music.requires_revision > snapshot.revision ||
      snapshot.generation_summaries.some(g => g.generation_id === music.generation_id && ['superseded', 'failed', 'rejected'].includes(g.status)) ||
      events.some(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id && e.type === 'generation.superseded' && e.payload.generation_id === music.generation_id)) return null;
  return music;
}
