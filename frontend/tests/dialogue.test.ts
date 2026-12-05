import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { EngineEvent, FixtureBundle } from '../../contracts/types';
import { availableDialogue } from '../src/evolution/dialogue.ts';
const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const ready: EngineEvent = { ...fixture.events[0], event_id: 20, generation_id: fixture.generations.at(-1)!.generation_id, type: 'dialogue.ready', payload: { dialogue_id: 'line1', speaker_id: 'guide', text: 'The seal is yours.', audio_url: null, requires_revision: 4, branch_id: fixture.snapshot.branch_id } };
test('captions reject another session, branch, future revision and deduplicate', () => {
  assert.deepEqual(availableDialogue([ready, ready, { ...ready, session_id: 'other' }, { ...ready, branch_id: 'other' }, { ...ready, payload: { ...ready.payload, dialogue_id: 'future', requires_revision: 999 } }], fixture.snapshot), [ready]);
});
test('cancellation and supersession remove previously eligible dialogue', () => {
  const cancel: EngineEvent = { ...ready, event_id: 21, type: 'dialogue.cancelled', payload: { dialogue_id: 'line1' } };
  assert.deepEqual(availableDialogue([ready, cancel], fixture.snapshot), []);
  const stale: EngineEvent = { ...ready, event_id: 22, type: 'generation.superseded', payload: { generation_id: fixture.generations.at(-1)!.generation_id, reason: 'Seal already owned' } };
  assert.deepEqual(availableDialogue([ready, stale], fixture.snapshot), []);
  assert.deepEqual(availableDialogue([ready], { ...fixture.snapshot, generation_summaries: [{ ...fixture.snapshot.generation_summaries.at(-1)!, status: 'superseded' }] }), []);
});
