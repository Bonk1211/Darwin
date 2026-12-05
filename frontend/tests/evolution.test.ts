import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { EngineEvent, FixtureBundle } from '../../contracts/types';
import { collectEvolutionEvidence } from '../src/evolution/evidence.ts';

const { snapshot, generation, events } = JSON.parse(
  readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8'),
) as FixtureBundle;

test('storyline evidence includes linked world changes and keeps stated goals distinct', () => {
  const linkedChange = events.find((event) => event.type === 'world.changed')!;
  const otherBranch = { ...linkedChange, event_id: 9, branch_id: 'replay_branch' };
  const otherCommand = { ...linkedChange, event_id: 10, command_id: 'different_command' };
  const laterChange = {
    ...linkedChange, event_id: 11, revision: generation.source_revision + 1,
    payload: { revision: generation.source_revision + 1 },
  };
  const result = collectEvolutionEvidence(snapshot, generation, [...events, otherBranch, otherCommand, laterChange]);

  assert.deepEqual(result.observations.map((item) => item.source_event_id), [1]);
  assert.deepEqual(result.statedGoals.map((item) => item.source_event_id), [3]);
  assert.deepEqual(result.consequences.map((event) => event.event_id), [2]);
  assert.deepEqual(result.commands, []);
});

test('missing history still shows persisted evidence and only explicitly linked events', () => {
  const change = events.find((event) => event.type === 'world.changed')!;
  const completion: EngineEvent = { ...change, event_id: 12, command_id: null, type: 'objective.completed', payload: { objective_id: 'seal_retrieved' } };
  const limitedHistory = [change, completion];
  const activeGeneration = { ...generation, source_event_ids: [...generation.source_event_ids, completion.event_id] };
  const result = collectEvolutionEvidence(snapshot, activeGeneration, limitedHistory);

  assert.deepEqual(result.observations.map((item) => item.source_event_id), [1]);
  assert.deepEqual(result.statedGoals.map((item) => item.source_event_id), [3]);
  assert.deepEqual(result.consequences.map((event) => event.event_id), [12]);
});
