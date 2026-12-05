import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { EngineEvent, FixtureBundle, GenerationRecord, GenerationStatus } from '../../contracts/types';
import { deriveIslandState, newHandoffs } from '../src/evolution/islandState.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const frames = JSON.parse(readFileSync(new URL('./fixtures/evolution-cycle.json', import.meta.url), 'utf8')) as FixtureBundle[];
const base = fixture.generations.at(-1)!;
function input(status: GenerationStatus, patch: Partial<GenerationRecord> = {}) {
  const generation = { ...structuredClone(base), status, ...patch };
  const snapshot = { ...structuredClone(fixture.snapshot), scene_summaries: [],
    generation_summaries: [{ generation_id: generation.generation_id, status, parent_generation_id: null, selected_candidate_id: generation.selection?.selected_candidate_id ?? null }] };
  return { generation, snapshot, events: [] as EngineEvent[], connection: 'connected', scriptedDirector: false, selectedGenerationId: null as string | null };
}
const states = (value: ReturnType<typeof deriveIslandState>) => value.roles.map(r => r.status);

test('recorded scene lifecycle maps preparation, failure and activation without retained events', () => {
  for (const frame of frames) {
    const generation = frame.generations.at(-1)!;
    const value = deriveIslandState({ snapshot: frame.snapshot, generation, events: [], sceneRecords: frame.scenes,
      connection: 'connected', scriptedDirector: true, selectedGenerationId: null });
    assert.equal(value.live, false);
    assert.equal(value.roles[0].status, 'completed');
    assert.equal(value.roles[1].status, 'completed');
    if (generation.status === 'awaiting_client') {
      assert.equal(value.roles[2].status, 'completed');
      assert.equal(value.roles[3].status, 'waiting');
    } else if (generation.status === 'failed') {
      assert.equal(value.roles[2].status, 'failed');
      assert.ok(value.roles[2].errors.some(e => e.includes('RENDER_FAILED')));
      assert.equal(value.roles[3].status, 'unavailable');
    } else if (generation.status === 'active') assert.deepEqual(states(value), Array(4).fill('completed'));
  }
});

test('start, proposals, selection and preparation advance without simulated durations', () => {
  assert.deepEqual(states(deriveIslandState(input('planning', { candidates: [], selection: null, scene_id: null, validation: [] }))),
    ['working', 'waiting', 'waiting', 'waiting']);
  assert.deepEqual(states(deriveIslandState(input('selecting', { selection: null, scene_id: null, validation: [] }))),
    ['completed', 'working', 'waiting', 'waiting']);
  assert.deepEqual(states(deriveIslandState(input('selecting', { scene_id: null }))), ['completed', 'completed', 'working', 'waiting']);
  assert.deepEqual(states(deriveIslandState(input('awaiting_client'))), ['completed', 'completed', 'completed', 'waiting']);
  assert.deepEqual(states(deriveIslandState(input('completed'))), Array(4).fill('completed'));
});

test('prepared content reuse explicitly skips construction', () => {
  const i = input('active', { scene_id: null, candidates: base.candidates.map(c => ({ ...c, scene_spec: null })) });
  const value = deriveIslandState(i);
  assert.deepEqual(states(value), Array(4).fill('completed'));
  assert.match(value.roles[2].stage, /Skipped construction/);
  const pending = deriveIslandState(input('selecting', { scene_id: null, candidates: i.generation.candidates }));
  assert.equal(pending.roles[2].status, 'completed');
  assert.equal(pending.roles[3].status, 'waiting');
});

test('rejection, director failure, preparation failure and supersession never leave working roles', () => {
  const rejected = deriveIslandState(input('rejected', { selection: null, scene_id: null }));
  assert.equal(rejected.roles[1].status, 'failed');
  assert.equal(rejected.roles[2].status, 'unavailable');
  const failed = deriveIslandState(input('failed', { candidates: [], selection: null, scene_id: null }));
  assert.equal(failed.roles[0].status, 'failed');
  assert.match(failed.roles[0].errors[0], /unavailable/);
  assert.equal(deriveIslandState(input('failed')).roles[2].status, 'failed');
  const superseded = deriveIslandState(input('superseded', { superseded_reason: 'New world evidence' }));
  assert.deepEqual(states(superseded), Array(4).fill('superseded'));
  assert.ok(superseded.roles[3].evidence.includes('New world evidence'));
});

test('missing, mismatched, local and disconnected evidence does not manufacture live activity', () => {
  const i = input('planning', { candidates: [], selection: null, scene_id: null });
  for (const value of [deriveIslandState({ ...i, generation: null }), deriveIslandState({ ...i, local: true }),
    deriveIslandState({ ...i, generation: { ...i.generation, branch_id: 'other' } }),
    deriveIslandState({ ...i, selectedGenerationId: 'other' })]) {
    assert.equal(value.live, false);
    assert.deepEqual(states(value), Array(4).fill('unavailable'));
  }
  const disconnected = deriveIslandState({ ...i, connection: 'offline' });
  assert.equal(disconnected.live, false);
  assert.equal(disconnected.roles[0].status, 'unavailable');
  assert.match(disconnected.roles[0].stage, /last recorded/);
  const unknown = deriveIslandState(input('selecting', { candidates: [], selection: base.selection, scene_id: null }));
  assert.equal(unknown.roles[2].status, 'unavailable');
});

test('historical and scripted records are static, even when their last recorded stage was working', () => {
  const i = input('selecting', { selection: null });
  assert.equal(deriveIslandState(i).live, true);
  assert.equal(deriveIslandState({ ...i, selectedGenerationId: base.generation_id }).live, false);
  assert.equal(deriveIslandState({ ...i, scriptedDirector: true }).live, false);
});

test('only new scoped handoffs animate; late events, replay, scope switches and reconnects do not', () => {
  const i = input('selecting', { selection: null, scene_id: null });
  const e: EngineEvent = { ...fixture.events[0], event_id: 20, revision: i.snapshot.revision,
    generation_id: base.generation_id, type: 'candidates.proposed', payload: { generation_id: base.generation_id } };
  const previous = deriveIslandState({ ...i, snapshot: { ...i.snapshot, last_event_id: 19 } });
  const current = deriveIslandState({ ...i, events: [e] });
  assert.equal(newHandoffs(previous, current).length, 1);
  assert.deepEqual(newHandoffs(null, current), []);
  assert.deepEqual(newHandoffs(current, current), []);
  assert.deepEqual(newHandoffs({ ...previous, scope: 'another-session' }, current), []);
  assert.deepEqual(newHandoffs({ ...previous, live: false }, current), []);
  assert.deepEqual(newHandoffs({ ...previous, cursor: 20 }, current), [], 'Replayed events older than the observed cursor are static');
  for (const bad of [{ ...e, generation_id: 'old' }, { ...e, session_id: 'other' }, { ...e, branch_id: 'other' },
    { ...e, revision: i.snapshot.revision + 1 }, { ...e, event_id: i.snapshot.last_event_id + 1 }]) {
    const value = deriveIslandState({ ...i, events: [bad] });
    assert.deepEqual(value.handoffs, []);
    assert.deepEqual(value.roles, previous.roles);
  }
});

test('a failed scene replaced within the same generation cannot override current activation', () => {
  const i = input('active');
  const oldScene: EngineEvent = { ...fixture.events[0], generation_id: base.generation_id, scene_id: 'replaced-scene',
    type: 'scene.failed', payload: { generation_id: base.generation_id, scene_id: 'replaced-scene', code: 'RENDER_FAILED' } };
  const value = deriveIslandState({ ...i, events: [oldScene] });
  assert.deepEqual(states(value), Array(4).fill('completed'));
  assert.deepEqual(value.roles[2].errors, []);
});

test('errors and scene records cannot cross generation or branch boundaries', () => {
  const i = input('failed');
  const wrongEvent: EngineEvent = { ...fixture.events[0], generation_id: 'other', type: 'scene.failed',
    payload: { generation_id: 'other', scene_id: 'other', code: 'RENDER_FAILED' } };
  const value = deriveIslandState({ ...i, events: [wrongEvent], sceneRecords: frames.flatMap(f => f.scenes).map(s => ({
    ...s, recipe: { ...s.recipe, branch_id: 'other' },
  })) });
  assert.match(value.roles[2].errors[0], /unavailable/);
  assert.ok(!value.roles[2].evidence.some(e => e.startsWith('Persisted recipe')));
});

test('selection and preparation handoffs survive the event arriving before the refreshed record', () => {
  const i = input('selecting', { selection: null, scene_id: null });
  const previous = deriveIslandState({ ...i, snapshot: { ...i.snapshot, last_event_id: 19 } });
  const selection: EngineEvent = { ...fixture.events[0], event_id: 20, generation_id: base.generation_id,
    type: 'selection.completed', payload: { selected_candidate_id: base.selection!.selected_candidate_id } };
  const prepared: EngineEvent = { ...selection, event_id: 21, type: 'scene.prepared', scene_id: base.scene_id,
    payload: { generation_id: base.generation_id, scene_id: base.scene_id! } };
  const current = deriveIslandState({ ...i, events: [selection, prepared] });
  assert.deepEqual(newHandoffs(previous, current).map(h => [h.from, h.to]), [['darwin', 'builder'], ['builder', 'gateway']]);
});
