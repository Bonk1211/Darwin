import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import type { FixtureBundle } from '../../contracts/types';
import { acceptSnapshot, appendEvent, parseViewMode, resolveDataMode } from '../src/shared/state.ts';
import { parseEngineEvent } from '../src/shared/api.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;

test('snapshot recovery rejects older revisions and progress cursors', () => {
  const current = fixture.snapshot;
  assert.equal(acceptSnapshot(current, { ...current, revision: current.revision - 1 }), current);
  assert.equal(acceptSnapshot(current, { ...current, last_event_id: current.last_event_id - 1 }), current);
  assert.equal(acceptSnapshot(current, { ...current, session_id: 'other_session' }), current);
  const progress = { ...current, last_event_id: current.last_event_id + 1 };
  assert.equal(acceptSnapshot(current, progress), progress);
});

test('events are deduplicated and sorted without duplicating replay effects', () => {
  const events = fixture.events;
  assert.equal(appendEvent(events, events[0]), events);
  const extra = { ...events[0], event_id: events.at(-1)!.event_id + 1 };
  assert.equal(appendEvent(events, extra).at(-1), extra);
});

test('event parser rejects wrong version, wrong session and malformed envelope', () => {
  const event = fixture.events[0];
  assert.deepEqual(parseEngineEvent(JSON.stringify(event), event.session_id), event);
  for (const bad of [null, {}, { ...event, contract_version: 1 }, { ...event, event_id: '1' }, { ...event, type: 'made.up' }]) {
    assert.throws(() => parseEngineEvent(JSON.stringify(bad), event.session_id));
  }
  assert.throws(() => parseEngineEvent(JSON.stringify(event), 'other_session'));
});

test('event parser accepts v3 scene events and rejects contract v2 job/asset events', () => {
  const prepared = fixture.events.find(e => e.type === 'scene.prepared')!;
  assert.equal(prepared.scene_id, fixture.scenes[0].recipe.scene_id);
  assert.deepEqual(parseEngineEvent(JSON.stringify(prepared), prepared.session_id), prepared);
  const failed = { ...prepared, type: 'scene.failed', payload: { ...prepared.payload, code: 'RENDER_FAILED' } };
  assert.equal(parseEngineEvent(JSON.stringify(failed), prepared.session_id).type, 'scene.failed');
  for (const bad of [{ ...prepared, contract_version: 2 }, { ...prepared, type: 'job.updated' }, { ...prepared, type: 'asset.ready' },
    { ...prepared, scene_id: 7 }]) {
    assert.throws(() => parseEngineEvent(JSON.stringify(bad), prepared.session_id));
  }
  assert.equal(fixture.snapshot.contract_version, 3);
  assert.deepEqual(fixture.snapshot.scene_summaries.map(s => s.status), ['awaiting_client']);
  assert.equal('jobs' in fixture.snapshot, false);
});


test('local view preferences do not change monitor data-source selection', () => {
  assert.equal(parseViewMode('inspect'), 'inspect');
  assert.equal(parseViewMode(null), 'demo');
  assert.equal(resolveDataMode('local'), 'local');
  assert.equal(resolveDataMode('live'), 'live');
  assert.equal(resolveDataMode('mock'), 'mock');
  assert.equal(resolveDataMode('local', 'session_1'), 'live');
  assert.equal(resolveDataMode('live', undefined, true), 'mock');
  assert.equal(resolveDataMode('local', undefined, true), 'mock');
  assert.equal(resolveDataMode('invalid'), null);
});
