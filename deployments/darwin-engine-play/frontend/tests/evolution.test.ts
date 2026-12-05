import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { EngineEvent, Evidence, FixtureBundle } from '../../contracts/types';
import { collectEvolutionEvidence, generationFailure } from '../src/evolution/evidence.ts';

const fixture = JSON.parse(
  readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8'),
) as FixtureBundle;
const { events } = fixture;
const generation = fixture.generations.at(-1)!;

// The demo fixture records observed actions only; add one stated goal so the test still proves the two stay distinct.
const statedGoal: Evidence = {
  evidence_id: 'ev_stated_goal', source_event_id: generation.source_event_ids[0], kind: 'stated',
  text: 'Get the seal without hurting the dragon.', predicates: [], superseded: false,
};
const snapshot = { ...fixture.snapshot, evidence: [...fixture.snapshot.evidence, statedGoal] };
const withGoal = { ...generation, evidence_ids: [...generation.evidence_ids, statedGoal.evidence_id] };
const observedIds = fixture.snapshot.evidence.filter((item) => item.kind === 'observed').map((item) => item.source_event_id);
const sourceCommands = new Set(events.filter((event) => generation.source_event_ids.includes(event.event_id)).map((event) => event.command_id));

test('storyline evidence includes linked world changes and keeps stated goals distinct', () => {
  const linkedChange = events.find((event) => event.type === 'world.changed')!;
  const otherBranch = { ...linkedChange, event_id: 101, branch_id: 'replay_branch' };
  const otherCommand = { ...linkedChange, event_id: 102, command_id: 'different_command' };
  const laterChange = {
    ...linkedChange, event_id: 103, revision: generation.source_revision + 1,
    payload: { revision: generation.source_revision + 1 },
  };
  const result = collectEvolutionEvidence(snapshot, withGoal, [...events, otherBranch, otherCommand, laterChange]);
  const expectedConsequences = events
    .filter((event) => event.type === 'world.changed' || event.type === 'objective.completed' || event.type === 'outcome.committed')
    .filter((event) => generation.source_event_ids.includes(event.event_id) || sourceCommands.has(event.command_id))
    .map((event) => event.event_id);

  assert.deepEqual(result.observations.map((item) => item.source_event_id), observedIds);
  assert.deepEqual(result.statedGoals.map((item) => item.evidence_id), [statedGoal.evidence_id]);
  assert.ok(expectedConsequences.length > 0);
  assert.deepEqual(result.consequences.map((event) => event.event_id), expectedConsequences);
  assert.deepEqual(result.commands, []);
});

test('missing history still shows persisted evidence and only explicitly linked events', () => {
  const change = events.find((event) => event.type === 'world.changed')!;
  const completion: EngineEvent = { ...change, event_id: 112, command_id: null, type: 'objective.completed', payload: { objective_id: 'seal_retrieved' } };
  const limitedHistory = [change, completion];
  const activeGeneration = { ...withGoal, source_event_ids: [...withGoal.source_event_ids, completion.event_id] };
  const result = collectEvolutionEvidence(snapshot, activeGeneration, limitedHistory);

  assert.deepEqual(result.observations.map((item) => item.source_event_id), observedIds);
  assert.deepEqual(result.statedGoals.map((item) => item.evidence_id), [statedGoal.evidence_id]);
  assert.deepEqual(result.consequences.map((event) => event.event_id), [112]);
});

test('discovered-route fixture links committed completion without a stated goal', () => {
  const frames = JSON.parse(readFileSync(new URL('./fixtures/evolution-cycle.json', import.meta.url), 'utf8')) as FixtureBundle[];
  for (const frame of frames) {
    const result = collectEvolutionEvidence(frame.snapshot, frame.generations.at(-1)!, frame.events);
    assert.equal(result.statedGoals.length, 0);
    assert.ok(result.observations.length > 0);
    assert.ok(result.consequences.some(e => e.type === 'outcome.committed' && e.payload.kind === 'seal_collected'));
    const recovered = collectEvolutionEvidence(frame.snapshot, frame.generations.at(-1)!, []);
    assert.equal(recovered.observations.length, result.observations.length);
    assert.deepEqual(recovered.consequences, []); // Missing event details must not be fabricated.
  }
});

test('generation failure survives replay and never borrows another generation or branch error', () => {
  const failed = { ...generation, status: 'failed' as const, outcome_event_ids: [901] };
  const error: EngineEvent = { ...events[0], event_id: 901, generation_id: failed.generation_id,
    type: 'system.error', payload: { code: 'DIRECTOR_UNAVAILABLE', message: 'Director is not configured.' } };
  assert.deepEqual(generationFailure(snapshot, failed, [error]), { eventId: 901, message: 'DIRECTOR_UNAVAILABLE: Director is not configured.' });
  for (const unrelated of [{ ...error, generation_id: 'other_generation' }, { ...error, branch_id: 'other_branch' },
    { ...error, session_id: 'other_session' }, { ...error, event_id: 902 }, { ...error, revision: snapshot.revision + 1 }]) {
    assert.equal(generationFailure(snapshot, failed, [unrelated])?.eventId, null);
  }
  assert.equal(generationFailure(snapshot, generation, [error]), null);
  assert.match(generationFailure(snapshot, failed, [])!.message, /unavailable/);
});
