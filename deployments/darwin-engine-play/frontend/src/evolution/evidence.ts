import type { EngineEvent, GenerationRecord, WorldSnapshot } from '../../../contracts/types';

export function collectEvolutionEvidence(
  snapshot: WorldSnapshot | null,
  generation: GenerationRecord | null,
  events: EngineEvent[],
) {
  const sourceIds = new Set(generation?.source_event_ids);
  const evidenceIds = new Set(generation?.evidence_ids);
  const evidence = (snapshot?.evidence ?? []).filter((item) =>
    generation ? evidenceIds.has(item.evidence_id) || sourceIds.has(item.source_event_id) : !item.superseded,
  );
  for (const item of evidence) sourceIds.add(item.source_event_id);

  const branchEvents = events.filter((event) =>
    event.session_id === snapshot?.session_id && event.branch_id === snapshot.branch_id &&
    (!generation || event.revision <= generation.source_revision),
  );
  const sourceEvents = branchEvents.filter((event) => !generation || sourceIds.has(event.event_id));
  const sourceCommands = new Set(sourceEvents.map((event) => event.command_id));
  sourceCommands.delete(null);

  const describedEvents = new Set(evidence.map((item) => item.source_event_id));
  const commands = sourceEvents
    .filter((event) => event.type === 'command.committed')
    .filter((event) => !describedEvents.has(event.event_id));
  const consequences = branchEvents
    .filter((event) => event.type === 'world.changed' || event.type === 'objective.completed' || event.type === 'outcome.committed')
    .filter((event) => !generation || sourceIds.has(event.event_id) || sourceCommands.has(event.command_id));

  return {
    observations: evidence.filter((item) => item.kind === 'observed'),
    statedGoals: evidence.filter((item) => item.kind === 'stated'),
    commands,
    consequences,
  };
}

export function generationFailure(snapshot: WorldSnapshot | null, generation: GenerationRecord | null, events: EngineEvent[]) {
  if (!snapshot || !generation || generation.branch_id !== snapshot.branch_id ||
      !['failed', 'rejected'].includes(generation.status)) return null;
  const event = events.filter(item => item.session_id === snapshot.session_id && item.branch_id === snapshot.branch_id &&
    item.generation_id === generation.generation_id && item.revision <= snapshot.revision &&
    generation.outcome_event_ids.includes(item.event_id) &&
    ['system.error', 'generation.rejected', 'scene.failed'].includes(item.type)).at(-1);
  if (event?.type === 'system.error') return { eventId: event.event_id, message: `${event.payload.code}: ${event.payload.message}` };
  if (event?.type === 'generation.rejected') return { eventId: event.event_id, message: event.payload.reason };
  if (event?.type === 'scene.failed') return { eventId: event.event_id, message: `Scene preparation failed: ${event.payload.code}` };
  return { eventId: null, message: 'The recorded failure reason is unavailable in retained event history.' };
}
