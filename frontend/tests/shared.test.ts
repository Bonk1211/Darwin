import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import type { FixtureBundle } from '../../contracts/types';
import { acceptSnapshot, appendEvent, parseViewMode } from '../src/shared/state.ts';
import { parseEngineEvent } from '../src/shared/api.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;

test('view mode validates saved preferences and defaults to demo', () => {
  for (const value of [null, '', 'invalid', 'DEMO']) assert.equal(parseViewMode(value), 'demo');
  for (const value of ['play', 'inspect', 'demo']) assert.equal(parseViewMode(value), value);
});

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
  for (const bad of [null, {}, { ...event, contract_version: 2 }, { ...event, event_id: '1' }, { ...event, type: 'made.up' }]) {
    assert.throws(() => parseEngineEvent(JSON.stringify(bad), event.session_id));
  }
  assert.throws(() => parseEngineEvent(JSON.stringify(event), 'other_session'));
});
