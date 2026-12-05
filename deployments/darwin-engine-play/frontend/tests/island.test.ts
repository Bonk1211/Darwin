import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { AgentRunRecord, AgentTaskRecord, EngineEvent, FixtureBundle, GenerationRecord, GenerationStatus } from '../../contracts/types';
import { deriveIslandState, newHandoffs, type IslandRole } from '../src/evolution/islandState.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const frames = JSON.parse(readFileSync(new URL('./fixtures/evolution-cycle.json', import.meta.url), 'utf8')) as FixtureBundle[];
const base = fixture.generations.at(-1)!;
function task(role: AgentTaskRecord['role'], status: AgentTaskRecord['status'], patch: Partial<AgentTaskRecord> = {}): AgentTaskRecord {
  return { task_id: `task_${role}`, parent_task_id: null, role, attempt: 1, status, requested_model: 'fixture-model', actual_model: null,
    started_at: null, ended_at: null, duration_ms: null, input_tokens: null, output_tokens: null, cost_usd: null,
    input_artifact: {}, output_artifact: {}, validation_errors: [], ...patch };
}
function run(tasks: AgentTaskRecord[], status: AgentRunRecord['status'] = 'running'): AgentRunRecord {
  return { schema_version: 1, generation_id: base.generation_id, branch_id: base.branch_id, source_revision: base.source_revision, mode: 'team', status, tasks };
}
function input(status: GenerationStatus, patch: Partial<GenerationRecord> = {}) {
  const generation = { ...structuredClone(base), status, ...patch };
  const snapshot = { ...structuredClone(fixture.snapshot), scene_summaries: [],
    generation_summaries: [{ generation_id: generation.generation_id, status, parent_generation_id: null, selected_candidate_id: generation.selection?.selected_candidate_id ?? null }] };
  return { generation, snapshot, events: [] as EngineEvent[], connection: 'connected', scriptedDirector: false, selectedGenerationId: null as string | null };
}
const role = (value: ReturnType<typeof deriveIslandState>, id: IslandRole) => value.roles.find(r => r.id === id)!;

test('actual tasks drive parallel specialist work before selection, with their outputs', () => {
  const i = input('planning', { candidates: [], selection: null, validation: [], scene_id: null });
  const agentRun = run([task('router', 'succeeded', { output_artifact: { choices: { builder: { tier: 'reasoning' } } } }),
    task('director', 'succeeded'), task('builder', 'running'), task('narrative', 'running')]);
  const value = deriveIslandState({ ...i, agentRun });
  assert.deepEqual(value.roles.map(r => [r.id, r.status]), [['router', 'completed'], ['director', 'completed'], ['builder', 'working'],
    ['narrative', 'working'], ['validator', 'waiting'], ['gateway', 'waiting']]);
  assert.deepEqual(role(value, 'router').evidence, ['builder → reasoning']);
  assert.match(role(value, 'narrative').stage, /Writing character/);
  assert.equal(deriveIslandState({ ...input('active'), agentRun }).live, true, 'Narrative can finish after activation');
});

test('missing, loading and mismatched traces never invent model tasks from lifecycle events', () => {
  const i = input('planning', { selection: null });
  for (const agentRun of [null, { ...run([task('director', 'running')]), branch_id: 'other' },
    { ...run([task('director', 'running')]), generation_id: 'other' },
    { ...run([task('director', 'running')]), source_revision: base.source_revision + 1 }]) {
    const value = deriveIslandState({ ...i, agentRun });
    assert.equal(role(value, 'director').status, 'unavailable');
    assert.deepEqual(role(value, 'director').tasks, []);
  }
  assert.match(role(deriveIslandState({ ...i, agentLoading: true }), 'router').stage, /Loading/);
  for (const value of [deriveIslandState({ ...i, generation: null }), deriveIslandState({ ...i, local: true }),
    deriveIslandState({ ...i, selectedGenerationId: 'other' }),
    deriveIslandState({ ...i, generation: { ...i.generation, branch_id: 'other' } })]) {
    assert.equal(value.live, false);
    assert.ok(value.roles.every(r => r.status === 'unavailable'));
  }
});

test('retries preserve failed attempts; skipped and cancelled specialists stay explicit', () => {
  const agentRun = run([task('builder', 'succeeded', { task_id: 'repair', attempt: 2 }),
    task('builder', 'failed', { validation_errors: ['SCENE_SPEC_FIT'] }),
    task('narrative', 'skipped', { output_artifact: { reason: 'Director did not request this specialist.' } }), task('router', 'cancelled')]);
  const value = deriveIslandState({ ...input('awaiting_client'), agentRun });
  assert.equal(role(value, 'builder').status, 'completed');
  assert.match(role(value, 'builder').stage, /Attempt 2/);
  assert.deepEqual(role(value, 'builder').tasks.map(t => t.attempt), [1, 2]);
  assert.deepEqual(role(value, 'builder').errors, ['Attempt 1 · SCENE_SPEC_FIT']);
  assert.equal(role(value, 'narrative').status, 'skipped');
  assert.match(role(value, 'narrative').evidence[0], /did not request/);
  assert.equal(role(value, 'router').status, 'cancelled');
});

test('validator uses recorded rule checks and Gateway owns scene readiness and failures', () => {
  for (const frame of frames) {
    const generation = frame.generations.at(-1)!;
    const agentRun = { ...run([task('builder', 'succeeded')], 'completed'), generation_id: generation.generation_id,
      branch_id: generation.branch_id, source_revision: generation.source_revision };
    const value = deriveIslandState({ snapshot: frame.snapshot, generation, events: [], sceneRecords: frame.scenes,
      connection: 'connected', scriptedDirector: true, selectedGenerationId: null, agentRun });
    assert.equal(role(value, 'builder').status, 'completed', 'A renderer failure must not be attributed to a completed model task');
    assert.equal(role(value, 'validator').status, 'completed');
    assert.ok(role(value, 'validator').evidence.some(e => e.startsWith('Selected:')));
    if (generation.status === 'failed') {
      assert.equal(role(value, 'gateway').status, 'failed');
      assert.ok(role(value, 'gateway').errors.some(e => e.includes('RENDER_FAILED')));
    } else if (generation.status === 'awaiting_client') assert.equal(role(value, 'gateway').status, 'waiting');
    else if (generation.status === 'active') assert.equal(role(value, 'gateway').status, 'completed');
  }
  assert.equal(role(deriveIslandState(input('selecting', { selection: null, validation: [] })), 'validator').status, 'working');
  assert.equal(role(deriveIslandState(input('rejected', { selection: null })), 'validator').status, 'failed');
  const reused = deriveIslandState(input('active', { scene_id: null, candidates: base.candidates.map(c => ({ ...c, scene_spec: null })) }));
  assert.match(role(reused, 'gateway').evidence[0], /reuses/);
  assert.equal(role(reused, 'builder').status, 'unavailable', 'Reuse alone does not claim a specialist was skipped');
});

test('stopped runs, stale reads, offline and historical views cannot animate working tasks', () => {
  const i = input('planning', { candidates: [], selection: null, scene_id: null });
  const agentRun = run([task('director', 'running')]);
  for (const status of ['failed', 'rejected', 'superseded'] as const) {
    const value = deriveIslandState({ ...input(status), agentRun });
    assert.equal(value.live, false);
    assert.ok(value.roles.every(r => r.status !== 'working'));
  }
  const disconnected = deriveIslandState({ ...i, agentRun, connection: 'offline' });
  assert.equal(disconnected.live, false);
  assert.match(role(disconnected, 'director').stage, /last recorded/);
  const stale = deriveIslandState({ ...i, agentRun, agentError: 'Network failed' });
  assert.equal(role(stale, 'director').status, 'unavailable');
  assert.equal(stale.traceReady, false);
  assert.equal(deriveIslandState({ ...i, agentRun, selectedGenerationId: base.generation_id }).live, false);
  assert.equal(deriveIslandState({ ...i, agentRun, scriptedDirector: true }).live, false);
  assert.equal(role(deriveIslandState({ ...i, agentRun: { ...agentRun, status: 'cancelled' } }), 'director').status, 'cancelled');
});

test('task handoffs only animate new recorded delegation, never delayed history or reconnects', () => {
  const i = input('planning', { selection: null });
  const director = task('director', 'succeeded');
  const previous = deriveIslandState({ ...i, agentRun: run([director]) });
  const current = deriveIslandState({ ...i, agentRun: run([director,
    task('builder', 'running', { parent_task_id: director.task_id }), task('narrative', 'running', { parent_task_id: director.task_id })]) });
  assert.deepEqual(newHandoffs(previous, current).map(h => [h.from, h.to]), [['director', 'builder'], ['director', 'narrative']]);
  for (const baseline of [null, current, { ...previous, traceReady: false }, { ...previous, live: false }, { ...previous, scope: 'other' }])
    assert.deepEqual(newHandoffs(baseline, current), []);
});

test('scoped event handoffs and scene errors reject replay and other sessions, generations or scenes', () => {
  const i = input('selecting', { selection: null, validation: [] });
  const e: EngineEvent = { ...fixture.events[0], event_id: 20, revision: i.snapshot.revision,
    generation_id: base.generation_id, type: 'candidates.proposed', payload: { generation_id: base.generation_id } };
  const previous = deriveIslandState({ ...i, snapshot: { ...i.snapshot, last_event_id: 19 } });
  const current = deriveIslandState({ ...i, events: [e] });
  assert.deepEqual(newHandoffs(previous, current).map(h => h.to), ['validator']);
  assert.deepEqual(newHandoffs({ ...previous, cursor: 20 }, current), []);
  for (const bad of [{ ...e, generation_id: 'old' }, { ...e, session_id: 'other' }, { ...e, branch_id: 'other' },
    { ...e, revision: i.snapshot.revision + 1 }, { ...e, event_id: i.snapshot.last_event_id + 1 }]) {
    assert.deepEqual(deriveIslandState({ ...i, events: [bad] }).handoffs, []);
  }
  const oldScene: EngineEvent = { ...e, scene_id: 'replaced-scene', type: 'scene.failed',
    payload: { generation_id: base.generation_id, scene_id: 'replaced-scene', code: 'RENDER_FAILED' } };
  const value = deriveIslandState({ ...input('active'), events: [oldScene] });
  assert.equal(role(value, 'gateway').status, 'completed');
  assert.deepEqual(role(value, 'gateway').errors, []);
});
