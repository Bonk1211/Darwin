import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { FixtureBundle, GenerationRecord } from '../../contracts/types';
import { judgeAction, judgeConflictMessage } from '../src/evolution/judge.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const snapshot = fixture.snapshot;
const latest = fixture.generations.find(g => g.generation_id === snapshot.generation_summaries.at(-1)?.generation_id)!;

test('committed encounters use a recorded pre-selection replay instead of in-place intervention', () => {
  for (const status of ['active', 'completed', 'superseded', 'failed', 'rejected'] as const) {
    const generation: GenerationRecord = { ...latest, status, pre_selection_revision: 0 };
    assert.deepEqual(judgeAction(snapshot, generation), { replay: true, available: true });
    assert.deepEqual(judgeAction(snapshot, { ...generation, pre_selection_revision: null }), { replay: true, available: false });
  }
});

test('only selected pending work can be intervened on and historical work always replays', () => {
  for (const status of ['selecting', 'building', 'awaiting_client'] as const) {
    const generation: GenerationRecord = { ...latest, status };
    assert.deepEqual(judgeAction(snapshot, generation), { replay: false, available: true });
    assert.deepEqual(judgeAction(snapshot, { ...generation, selection: null }), { replay: false, available: false });
    assert.deepEqual(judgeAction(snapshot, { ...generation, generation_id: 'gen_historical', pre_selection_revision: 0 }),
      { replay: true, available: true });
  }
  assert.deepEqual(judgeAction(snapshot, { ...latest, status: 'planning', selection: null }), { replay: false, available: false });
  assert.equal(judgeAction(snapshot, { ...latest, branch_id: 'another_branch' }).available, false);
  assert.equal(judgeAction(snapshot, { ...latest, status: 'failed', candidates: [], pre_selection_revision: 0 }).available, false);
  assert.equal(judgeAction(null, latest).available, false);
});

test('judge refusals retain their meaning instead of treating every conflict as a stale revision', () => {
  assert.match(judgeConflictMessage('STALE_REVISION', 'Refresh.'), /World revision changed/);
  assert.match(judgeConflictMessage('ENCOUNTER_ALREADY_ACTIVE', 'Use replay.'), /pre-selection replay/);
  assert.equal(judgeConflictMessage('GENERATION_NOT_READY', 'Still planning.'), 'Still planning.');
  assert.equal(judgeConflictMessage('REPLAY_UNAVAILABLE', 'No checkpoint.'), 'No checkpoint.');
});
