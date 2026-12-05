import type { AgentRunRecord, AgentTaskRecord, EngineEvent, GenerationRecord, SceneRecord, WorldSnapshot } from '../../../contracts/types';
import { contributionLines } from './agentEvidence.ts';

// shortcut: music evidence stays in contribution cards; add an island station when visualizing the composer.
export type IslandRole = Exclude<AgentTaskRecord['role'], 'composer'> | 'validator' | 'gateway';
export type IslandStatus = 'waiting' | 'working' | 'completed' | 'failed' | 'skipped' | 'cancelled' | 'superseded' | 'unavailable';
export const roleInfo = {
  router: { name: 'Router', station: 'Model routing', description: 'Chooses model tiers for the Director and specialists, including repair attempts.' },
  director: { name: 'Director', station: 'Map table', description: 'Chooses available actions and objectives, then requests geometry and character guidance.' },
  builder: { name: 'World Builder', station: 'Workshop', description: 'Generates requested geometry and navigation changes before candidate validation.' },
  narrative: { name: 'Narrator', station: 'Writing desk', description: 'Writes dialogue and guidance for the requested characters. Can work alongside World Builder.' },
  validator: { name: 'Validator', station: 'Rule checks', description: 'Deterministic engine checks assess candidate eligibility and select a valid continuation. This role does not call a model.' },
  gateway: { name: 'Gateway', station: 'Activation destination', description: 'Receives the selected scene, waits for client readiness when needed, and records activation.' },
} as const;
export const roleIds = Object.keys(roleInfo) as IslandRole[];
export const agentRoleIds = roleIds.filter(id => id !== 'gateway');
export const statusInfo: Record<IslandStatus, { icon: string; label: string }> = {
  waiting: { icon: '◷', label: 'Waiting' }, working: { icon: '⚒', label: 'Working' },
  completed: { icon: '✓', label: 'Completed' }, failed: { icon: '!', label: 'Failed' },
  skipped: { icon: '—', label: 'Skipped' }, cancelled: { icon: '×', label: 'Cancelled' },
  superseded: { icon: '↺', label: 'Superseded' }, unavailable: { icon: '—', label: 'Unavailable' },
};
export interface RoleState {
  id: IslandRole; status: IslandStatus; stage: string; evidence: string[]; errors: string[];
  tasks: AgentTaskRecord[];
}
export interface IslandState {
  scope: string; cursor: number; live: boolean; traceReady: boolean; roles: RoleState[];
  handoffs: { id: string; eventId: number | null; from: IslandRole; to: IslandRole }[];
}
const taskStatuses: Record<AgentTaskRecord['status'], IslandStatus> = {
  pending: 'waiting', running: 'working', succeeded: 'completed', failed: 'failed', skipped: 'skipped', cancelled: 'cancelled',
};
const activities = { router: 'Choosing model tiers', director: 'Planning actions and objectives',
  builder: 'Generating geometry and navigation', narrative: 'Writing character dialogue and guidance' };

/** Task records own model activity; engine evidence owns validation and activation. */
export function deriveIslandState({ snapshot, generation, events, selectedGenerationId, connection, scriptedDirector, local = false,
  sceneRecords = [], agentRun = null, agentLoading = false, agentError = null }: {
  snapshot: WorldSnapshot | null; generation: GenerationRecord | null; events: EngineEvent[];
  selectedGenerationId: string | null; connection: string; scriptedDirector: boolean; local?: boolean; sceneRecords?: SceneRecord[];
  agentRun?: AgentRunRecord | null; agentLoading?: boolean; agentError?: string | null;
}): IslandState {
  const expected = selectedGenerationId ?? snapshot?.generation_summaries.at(-1)?.generation_id ?? snapshot?.active_generation_id;
  const scope = `${snapshot?.session_id ?? 'local'}/${snapshot?.branch_id ?? ''}/${expected ?? ''}`;
  const roles: RoleState[] = roleIds.map(id => ({ id, status: 'unavailable',
    stage: local ? 'No Game Master connected' : 'No matching generation record available', evidence: [], errors: [], tasks: [] }));
  const result: IslandState = { scope, cursor: snapshot?.last_event_id ?? 0, live: false, traceReady: false, roles, handoffs: [] };
  if (local || !snapshot || !generation || generation.generation_id !== expected ||
    generation.branch_id !== snapshot.branch_id || generation.source_revision > snapshot.revision) return result;
  const g = generation;
  const run = agentRun?.generation_id === g.generation_id && agentRun.branch_id === g.branch_id &&
    agentRun.source_revision === g.source_revision ? agentRun : null;
  result.traceReady = !!run && !agentError;
  const scoped = events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id &&
    e.generation_id === g.generation_id && e.revision <= snapshot.revision && e.event_id <= snapshot.last_event_id &&
    (!e.type.startsWith('scene.') || e.scene_id === g.scene_id)).sort((a, b) => a.event_id - b.event_id);
  const has = (type: EngineEvent['type']) => scoped.some(e => e.type === type);
  const scenes = snapshot.scene_summaries.filter(s => s.generation_id === g.generation_id && s.scene_id === g.scene_id);
  const records = sceneRecords.filter(s => s.recipe.generation_id === g.generation_id && s.recipe.branch_id === snapshot.branch_id &&
    s.recipe.scene_id === g.scene_id && s.recipe.source_revision <= snapshot.revision);
  const status = snapshot.generation_summaries.find(s => s.generation_id === g.generation_id)?.status ?? g.status;
  const stopped = ['failed', 'rejected', 'superseded'].includes(status);
  const terminal = stopped || ['completed', 'active'].includes(status) && run?.status !== 'running';
  result.live = !selectedGenerationId && !scriptedDirector && connection === 'connected' && !terminal;
  const byId = Object.fromEntries(roles.map(r => [r.id, r])) as Record<IslandRole, RoleState>;
  const { validator, gateway } = byId;
  const set = (role: RoleState, status: IslandStatus, stage: string) => Object.assign(role, { status, stage });
  for (const id of ['router', 'director', 'builder', 'narrative'] as const) {
    const role = byId[id];
    role.tasks = (run?.tasks.filter(t => t.role === id) ?? []).slice().sort((a, b) => a.attempt - b.attempt ||
      (a.started_at ?? '').localeCompare(b.started_at ?? ''));
    const task = role.tasks.at(-1);
    if (!task) {
      role.stage = agentError ? 'Agent evidence unavailable' : agentLoading ? 'Loading agent evidence' : run ? 'No task recorded for this agent' : 'No agent trace recorded for this generation';
    } else {
      set(role, taskStatuses[task.status], `Attempt ${task.attempt} · ${task.status === 'running' ? activities[id] : task.status === 'pending' ? 'Task queued' : task.status === 'succeeded' ? 'Output recorded' : task.status === 'skipped' ? 'Specialist not requested' : task.status === 'cancelled' ? 'Task cancelled' : 'Task failed'}`);
      role.evidence.push(...contributionLines(task));
      for (const t of role.tasks) role.errors.push(...t.validation_errors.map(e => `Attempt ${t.attempt} · ${e}`));
      if (['pending', 'running'].includes(task.status) && (run?.status !== 'running' || stopped))
        set(role, run?.status === 'cancelled' || status === 'superseded' ? 'cancelled' : 'unavailable', `Last recorded: ${role.stage} · run stopped`);
    }
    if (agentError) {
      role.errors.push(agentError);
      if (role.status === 'working') set(role, 'unavailable', `Last recorded: ${role.stage} · activity refresh unavailable`);
    }
  }
  const choice = g.candidates.find(c => c.candidate_id === g.selection?.selected_candidate_id);
  const selected = !!g.selection || has('selection.completed');
  const prepared = has('scene.prepared') || scenes.some(s => ['awaiting_client', 'active'].includes(s.status)) || status === 'awaiting_client';
  const activated = has('scene.activated') || ['active', 'completed'].includes(status) || scenes.some(s => s.status === 'active');
  const reuse = choice?.scene_spec === null && g.scene_id === null;
  set(validator, 'waiting', 'Awaiting candidate proposals');
  if (selected) set(validator, 'completed', 'Continuation validated and selected');
  else if (g.validation.length) set(validator, 'completed', 'Candidate checks recorded · no selection recorded');
  else if (status === 'selecting' || has('candidates.proposed')) set(validator, 'working', 'Checking candidate rules and eligibility');
  validator.evidence.push(...g.validation.flatMap(v => [`${v.candidate_id}: ${v.eligible ? 'Eligible' : 'Ineligible'}`,
    ...v.checks.map(c => `${c.passed ? 'Pass' : 'Fail'} · ${c.code}: ${c.detail}`)]));
  if (g.selection) validator.evidence.push(`Selected: ${choice?.title ?? g.selection.selected_candidate_id}`, g.selection.reason);
  set(gateway, activated ? 'completed' : 'waiting', activated ? 'Scene activated' : prepared ? 'Awaiting game-client readiness and activation' :
    reuse && selected ? 'Awaiting prepared-content activation' : 'Awaiting a validated, prepared scene');
  if (reuse) gateway.evidence.push('Selected continuation reuses the prepared world. No new geometry or browser readiness is required.');
  gateway.evidence.push(...scenes.map(s => `${s.scene_id}: ${s.status}`));
  for (const record of records) gateway.evidence.push(`Persisted recipe: ${record.recipe.spec.template} v${record.recipe.spec.template_version} · entity ${record.recipe.entity_id}`);
  for (const e of scoped) {
    if (['candidates.proposed', 'selection.completed', 'generation.rejected'].includes(e.type)) validator.evidence.push(`Event #${e.event_id}: ${e.type}`);
    if (e.type.startsWith('scene.')) gateway.evidence.push(`Event #${e.event_id}: ${e.type}`);
  }
  if (status === 'rejected') {
    set(validator, 'failed', 'Generation rejected');
    validator.errors.push(scoped.filter(e => e.type === 'generation.rejected').at(-1)?.payload.reason ?? 'Rejection reason unavailable in retained history.');
  }
  const sceneFailed = scoped.filter(e => e.type === 'scene.failed').at(-1);
  if (sceneFailed || scenes.some(s => s.status === 'failed') || records.some(s => s.status === 'failed')) {
    set(gateway, 'failed', 'Scene could not be activated');
    gateway.errors.push(sceneFailed?.payload.code ?? records.find(s => s.status === 'failed')?.error_code ?? 'Scene failure details unavailable.');
  } else if (status === 'failed') {
    set(gateway, 'unavailable', 'Generation failed before activation');
    const error = scoped.filter(e => e.type === 'system.error').at(-1);
    gateway.errors.push(error ? `${error.payload.code}: ${error.payload.message}` : 'Failure details unavailable in retained history.');
  }
  if (status === 'superseded') {
    for (const role of [validator, gateway]) set(role, 'superseded', 'Historical generation · superseded');
    gateway.evidence.push(g.superseded_reason ?? 'Supersession reason unavailable.');
  } else if (stopped) {
    roles.filter(r => ['waiting', 'working'].includes(r.status)).forEach(r => set(r, 'unavailable', `Run stopped · last recorded: ${r.stage}`));
  }
  if (connection !== 'connected') roles.filter(r => r.status === 'working').forEach(r =>
    set(r, 'unavailable', `Connection ${connection} · last recorded: ${r.stage}`));
  // Task relationships describe actual delegation, not a serial specialist pipeline.
  for (const task of run?.tasks ?? []) {
    if (task.status === 'skipped' || task.status === 'pending') continue;
    const parent = run?.tasks.find(t => t.task_id === task.parent_task_id);
    if (parent?.status === 'succeeded' && parent.role !== 'composer' && task.role !== 'composer' && parent.role !== task.role) result.handoffs.push({
      id: `task:${task.task_id}`, eventId: null, from: parent.role, to: task.role,
    });
  }
  for (const e of scoped) {
    if (e.type === 'candidates.proposed') result.handoffs.push({ id: `event:${e.event_id}`, eventId: e.event_id, from: 'director', to: 'validator' });
    if (e.type === 'scene.prepared' || e.type === 'selection.completed' && reuse)
      result.handoffs.push({ id: `event:${e.event_id}`, eventId: e.event_id, from: 'validator', to: 'gateway' });
  }
  return result;
}

/** Replayed history, initial trace loads, remounts and reconnects establish a baseline. */
export function newHandoffs(previous: IslandState | null, current: IslandState) {
  if (!previous || previous.scope !== current.scope || !previous.live || !current.live) return [];
  const seen = new Set(previous.handoffs.map(h => h.id));
  return current.handoffs.filter(h => !seen.has(h.id) && (h.eventId === null
    ? previous.traceReady && current.traceReady : h.eventId > previous.cursor));
}
