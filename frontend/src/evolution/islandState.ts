import type { EngineEvent, GenerationRecord, SceneRecord, WorldSnapshot } from '../../../contracts/types';

export type IslandRole = 'director' | 'darwin' | 'builder' | 'gateway';
export type IslandStatus = 'waiting' | 'working' | 'completed' | 'failed' | 'superseded' | 'unavailable';
export const roleInfo = {
  director: { name: 'Director', station: 'Map table', description: 'Proposes next steps using recorded world events.' },
  darwin: { name: 'Darwin', station: 'Validation archive', description: 'Checks proposals and selects an eligible next step.' },
  builder: { name: 'Builder', station: 'Workshop', description: 'Prepares the selected scene when new geometry is needed.' },
  gateway: { name: 'Gateway', station: 'Scene activation', description: 'Waits for the game to load the scene, then records activation.' },
} as const;
export const roleIds = Object.keys(roleInfo) as IslandRole[];
export const statusInfo: Record<IslandStatus, { icon: string; label: string }> = {
  waiting: { icon: '◷', label: 'Waiting' }, working: { icon: '⚒', label: 'Working' },
  completed: { icon: '✓', label: 'Completed' }, failed: { icon: '!', label: 'Failed' },
  superseded: { icon: '↺', label: 'Superseded' }, unavailable: { icon: '—', label: 'Unavailable' },
};
export interface RoleState {
  id: IslandRole;
  status: IslandStatus;
  stage: string;
  evidence: string[];
  errors: string[];
}
export interface IslandState {
  scope: string;
  cursor: number;
  live: boolean;
  roles: RoleState[];
  handoffs: { eventId: number; from: IslandRole; to: IslandRole }[];
}

/** Presentation only. No clocks, commands, requests, or inferred progress percentages. */
export function deriveIslandState({ snapshot, generation, events, selectedGenerationId, connection, scriptedDirector, local = false, sceneRecords = [] }: {
  snapshot: WorldSnapshot | null; generation: GenerationRecord | null; events: EngineEvent[];
  selectedGenerationId: string | null; connection: string; scriptedDirector: boolean; local?: boolean; sceneRecords?: SceneRecord[];
}): IslandState {
  const expected = selectedGenerationId ?? snapshot?.generation_summaries.at(-1)?.generation_id ?? snapshot?.active_generation_id;
  const scope = `${snapshot?.session_id ?? 'local'}/${snapshot?.branch_id ?? ''}/${expected ?? ''}`;
  const roles = roleIds.map(id => ({ id, status: 'unavailable' as IslandStatus,
    stage: local ? 'No Game Master connected' : 'No matching generation record available', evidence: [] as string[], errors: [] as string[] }));
  const result: IslandState = { scope, cursor: snapshot?.last_event_id ?? 0, live: false, roles, handoffs: [] };
  if (local || !snapshot || !generation || generation.generation_id !== expected ||
      generation.branch_id !== snapshot.branch_id || generation.source_revision > snapshot.revision) return result;
  const g = generation;
  const generationEvents = events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id &&
    e.generation_id === g.generation_id && e.revision <= snapshot.revision && e.event_id <= snapshot.last_event_id)
    .sort((a, b) => a.event_id - b.event_id);
  const scoped = generationEvents.filter(e => !e.type.startsWith('scene.') || e.scene_id === g.scene_id);
  const has = (type: EngineEvent['type']) => scoped.some(e => e.type === type);
  const scenes = snapshot.scene_summaries.filter(s => s.generation_id === g.generation_id && s.scene_id === g.scene_id);
  const records = sceneRecords.filter(s => s.recipe.generation_id === g.generation_id && s.recipe.branch_id === snapshot.branch_id &&
    s.recipe.scene_id === g.scene_id && s.recipe.source_revision <= snapshot.revision);
  const status = snapshot.generation_summaries.find(s => s.generation_id === g.generation_id)?.status ?? g.status;
  const terminal = ['completed', 'active', 'failed', 'rejected', 'superseded'].includes(status);
  result.live = !selectedGenerationId && !scriptedDirector && connection === 'connected' && !terminal;
  const [director, darwin, builder, gateway] = roles;
  const set = (role: RoleState, status: IslandStatus, stage: string) => Object.assign(role, { status, stage });
  const choice = g.candidates.find(c => c.candidate_id === g.selection?.selected_candidate_id);
  const activated = has('scene.activated') || ['active', 'completed'].includes(status) || scenes.some(s => s.status === 'active');
  const proposed = g.candidates.length > 0 || has('candidates.proposed');
  const selected = !!g.selection || has('selection.completed');
  const prepared = has('scene.prepared') || scenes.some(s => ['awaiting_client', 'active'].includes(s.status)) || status === 'awaiting_client';
  const reuse = choice?.scene_spec === null && g.scene_id === null;

  if (proposed || selected) set(director, 'completed', 'Continuations proposed');
  else if (status === 'planning' || has('generation.started')) set(director, 'working', 'Planning from world evidence');
  if (selected) set(darwin, 'completed', 'Continuation selected');
  else if (proposed || status === 'selecting') set(darwin, 'working', 'Validating and selecting candidates');
  else if (director.status === 'working') set(darwin, 'waiting', 'Awaiting proposals');
  if (reuse && selected) set(builder, 'completed', 'Skipped construction · prepared content reused');
  else if (prepared || (activated && choice?.scene_spec)) set(builder, 'completed', 'Scene recipe prepared');
  else if (selected && choice?.scene_spec) set(builder, 'working', 'Preparing scene recipe');
  else if (!selected && (proposed || director.status === 'working')) set(builder, 'waiting', 'Awaiting selection');
  if (activated) set(gateway, 'completed', 'Scene activated');
  else if (prepared) set(gateway, 'waiting', 'Awaiting game-client readiness and activation');
  else if (reuse && selected) set(gateway, 'waiting', 'Awaiting prepared-content activation');
  else if (director.status !== 'unavailable') set(gateway, 'waiting', 'Awaiting prepared scene');

  director.evidence.push(`Trigger: ${g.trigger.kind}`, `Planning revision: ${g.source_revision}`,
    ...g.candidates.map(c => `Proposed: ${c.title}`));
  darwin.evidence.push(...g.validation.flatMap(v => [
    `${v.candidate_id}: ${v.eligible ? 'Eligible' : 'Ineligible'}`,
    ...v.checks.map(c => `${c.passed ? 'Pass' : 'Fail'} · ${c.code}: ${c.detail}`),
  ]));
  if (g.selection) darwin.evidence.push(`Selected: ${choice?.title ?? g.selection.selected_candidate_id}`, g.selection.reason);
  if (reuse) builder.evidence.push('The selected continuation reuses the prepared world. No new geometry or browser readiness is required.');
  if (choice?.scene_spec) builder.evidence.push(`Recipe: ${choice.scene_spec.template} v${choice.scene_spec.template_version}`,
    `Dimensions: ${choice.scene_spec.dimensions_m.join(' × ')} metres`);
  if (g.scene_id) builder.evidence.push(`Scene: ${g.scene_id}`);
  for (const record of records) builder.evidence.push(`Persisted recipe: ${record.recipe.spec.template} v${record.recipe.spec.template_version} · entity ${record.recipe.entity_id}`);
  gateway.evidence.push(...scenes.map(s => `${s.scene_id}: ${s.status}`));
  const owner: Partial<Record<EngineEvent['type'], RoleState>> = {
    'generation.started': director, 'candidates.proposed': director, 'selection.completed': darwin,
    'generation.rejected': darwin, 'scene.prepared': builder, 'scene.failed': builder, 'scene.activated': gateway,
  };
  for (const e of scoped) owner[e.type]?.evidence.push(`Event #${e.event_id}: ${e.type}`);
  if (status === 'rejected') {
    set(darwin, 'failed', 'Generation rejected');
    darwin.errors.push(scoped.filter(e => e.type === 'generation.rejected').at(-1)?.payload.reason ?? 'Rejection reason unavailable in retained history.');
  }
  const sceneFailed = scoped.filter(e => e.type === 'scene.failed').at(-1);
  if (status === 'failed' || sceneFailed || scenes.some(s => s.status === 'failed')) {
    const failed = sceneFailed || g.scene_id || (selected && choice?.scene_spec) ? builder : !proposed ? director : !selected ? darwin : null;
    const error = scoped.filter(e => e.type === 'system.error').at(-1);
    if (failed) {
      set(failed, 'failed', failed === builder ? 'Scene preparation failed' : 'Generation failed');
      failed.errors.push(sceneFailed ? sceneFailed.payload.code : records.find(s => s.status === 'failed')?.error_code ??
        (error ? `${error.payload.code}: ${error.payload.message}` : 'Failure reason unavailable in retained history.'));
    } else {
      set(gateway, 'unavailable', 'Generation failed · failing stage unknown');
      gateway.errors.push(error ? `${error.payload.code}: ${error.payload.message}` : 'Failure details unavailable in retained history.');
    }
  }
  if (status === 'superseded') {
    roles.forEach(r => { set(r, 'superseded', 'Historical generation · superseded'); });
    gateway.evidence.push(g.superseded_reason ?? 'Supersession reason unavailable.');
  } else if (status === 'failed' || status === 'rejected') {
    roles.filter(r => ['waiting', 'working'].includes(r.status)).forEach(r => set(r, 'unavailable', 'Pipeline stopped before this stage completed'));
  }
  if (connection !== 'connected') {
    roles.filter(r => r.status === 'working').forEach(r => set(r, 'unavailable', `Connection ${connection} · last recorded: ${r.stage}`));
  }
  // Event payloads can arrive before the refreshed generation record. Capture
  // that handoff now; the cursor prevents replaying it when the record catches up.
  result.handoffs = generationEvents.flatMap<IslandState['handoffs'][number]>(e => {
    if (e.type === 'candidates.proposed') return [{ eventId: e.event_id, from: 'director' as const, to: 'darwin' as const }];
    if (e.type === 'selection.completed') {
      const candidate = g.candidates.find(c => c.candidate_id === e.payload.selected_candidate_id);
      if (candidate) return [{ eventId: e.event_id, from: 'darwin', to: candidate.scene_spec === null ? 'gateway' : 'builder' }];
    }
    if (e.type === 'scene.prepared' && (!g.scene_id || e.scene_id === g.scene_id)) return [{ eventId: e.event_id, from: 'builder' as const, to: 'gateway' as const }];
    return [];
  });
  return result;
}

// Only new evidence in an already observed live scope may animate. Replayed history,
// remounts, reconnection and generation switches establish a baseline instead.
export function newHandoffs(previous: IslandState | null, current: IslandState) {
  if (!previous || previous.scope !== current.scope || !previous.live || !current.live) return [];
  const seen = new Set(previous.handoffs.map(h => h.eventId));
  return current.handoffs.filter(h => !seen.has(h.eventId) && h.eventId > Math.max(previous.cursor, ...seen));
}
