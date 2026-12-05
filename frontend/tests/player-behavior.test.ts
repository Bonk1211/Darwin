import assert from 'node:assert/strict';
import test from 'node:test';
import type { OutcomeKind } from '../../contracts/types.ts';
import { emptyBehavior, recordOutcome, summarizeBehavior } from '../src/shared/playerBehavior.ts';

function play(kinds: OutcomeKind[]) {
  return kinds.reduce((state, kind, index) => recordOutcome(state, index + 1,
    { kind, entity_id: 'dragon_1', region_id: null, detail: '' }), emptyBehavior());
}

test('distinguishes player choices from automatic outcomes', () => {
  const state = play(['bridge_activated', 'region_entered', 'dragon_alerted', 'objective_completed',
    'seal_collected', 'guardian_inspected_with_seal', 'guardian_freed']);
  assert.deepEqual(state.recent.map(choice => choice.eventId), [7, 6, 5]);
  assert.equal(summarizeBehavior(state).headline, 'Tried 3 different activities once each');
});

test('keeps totals across a long session with bounded evidence', () => {
  const state = play([...Array<OutcomeKind>(110).fill('entity_inspected'), 'guardian_inspected_with_seal']);
  assert.equal(state.recent.length, 6);
  assert.equal(state.recent[1].text, 'Inspected the dragon');
  const summary = summarizeBehavior(state);
  assert.equal(summary.total, 111);
  assert.equal(summary.headline, 'Inspecting the world was the most frequent activity');
});

test('handles no data, a single choice and tied repeat activities', () => {
  assert.equal(summarizeBehavior(play(['dragon_calmed'])).total, 0);
  assert.equal(summarizeBehavior(play(['dragon_distracted'])).headline, 'First interaction recorded');
  const state = play(['gate_opened', 'gate_closed', 'entity_inspected', 'guardian_inspected_with_seal']);
  assert.equal(summarizeBehavior(state).headline, '2 activities tied at 2 times each');
});
