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
