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

export function comparePreparedRoute(snapshot: WorldSnapshot | null, records: GenerationRecord[], events: EngineEvent[]) {
  if (!snapshot || snapshot.scenario_id !== 'ruin_v1') return null;
  const scoped = events.filter(event => event.session_id === snapshot.session_id &&
    event.branch_id === snapshot.branch_id && event.revision <= snapshot.revision);
  const route = scoped.find(event => event.type === 'outcome.committed' && event.payload.kind === 'route_side_entered');
  if (!route || route.type !== 'outcome.committed') return null;
  // Compare against the last proposals actually published before the action, not
  // the continuation generated from its outcome or an older available record.
  const proposed = scoped.filter(event => event.type === 'candidates.proposed' && event.event_id < route.event_id)
    .sort((a, b) => b.event_id - a.event_id)[0];
  const record = records.find(item => item.generation_id === proposed?.generation_id &&
    item.branch_id === snapshot.branch_id && item.source_revision <= route.revision);
  return {
    route,
    proposed,
    record,
    candidates: record?.candidates.map(candidate => ({
      id: candidate.candidate_id,
      title: candidate.title,
      gateInteractions: [...candidate.interactions, ...candidate.entities.flatMap(entity => entity.interactions)]
        .filter(interaction => interaction.entity_id === 'gate_1')
        .map(interaction => `${interaction.type} (${interaction.interaction_id})`),
      activatesSideRamp: candidate.navigation_patch.activate_region_ids.includes('side_ramp'),
      gateBarrier: candidate.navigation_patch.barrier_updates.find(barrier => barrier.barrier_id === 'gate_edge'),
    })) ?? [],
  };
}
