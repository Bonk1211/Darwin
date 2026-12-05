import type { EngineEvent, WorldSnapshot } from '../../../contracts/types';
export type DialogueEvent = Extract<EngineEvent, { type: 'dialogue.ready' }>;
export function availableDialogue(events: EngineEvent[], snapshot: WorldSnapshot | null): DialogueEvent[] {
  if (!snapshot) return [];
  const scoped = events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id);
  const cancelled = new Set(scoped.filter(e => e.type === 'dialogue.cancelled').map(e => e.payload.dialogue_id));
  const superseded = new Set(snapshot.generation_summaries.filter(g => g.status === 'superseded').map(g => g.generation_id));
  for (const e of scoped) if (e.type === 'generation.superseded') superseded.add(e.payload.generation_id);
  const seen = new Set<string>();
  return scoped.filter((e): e is DialogueEvent => {
    if (e.type !== 'dialogue.ready' || e.payload.branch_id !== snapshot.branch_id || e.payload.requires_revision > snapshot.revision || cancelled.has(e.payload.dialogue_id) || (e.generation_id && superseded.has(e.generation_id)) || seen.has(e.payload.dialogue_id)) return false;
    seen.add(e.payload.dialogue_id); return true;
  }).sort((a,b) => a.event_id - b.event_id);
}
