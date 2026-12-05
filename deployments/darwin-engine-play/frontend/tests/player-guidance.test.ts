import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { Entity, FixtureBundle, Predicate, WorldSnapshot } from '../../contracts/types';
import { actionLabel, guardedStairsApproach, playerGuidance } from '../src/game/playerGuidance.ts';

const fixture: FixtureBundle = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8'));
const ownsSeal: Predicate = { type: 'owns_item', parameters: { owner_id: 'player_1', item_id: 'seal_1' } };
const newBell: Entity = {
  entity_id: 'lookout_bell', template: 'bell', status: 'active', position: [6.5, 0, 4.5], yaw: 0,
  interactions: [{ interaction_id: 'ring_lookout', type: 'ring', entity_id: 'lookout_bell', parameters: { target_entity_id: 'dragon_1' } }],
};
function worldWith(...predicates: Predicate[]): WorldSnapshot {
  const world = structuredClone(fixture.snapshot);
  Object.assign(world.player, { inventory: [], region_id: 'courtyard', position: [4.5, 0, 2.5], cell: [4, 2] });
  Object.assign(world.facts, { 'gate.open': false, 'route.side_entered': false, 'seal.owner': 'seal_plinth' });
  world.entities.find(e => e.entity_id === 'seal_1')!.status = 'prepared';
  world.active_objective = { objective_id: 'test_goal', description: 'Current goal', all_of: predicates };
  world.generation_summaries = [];
  return world;
}

test('seal guidance offers both routes, then points through the gate to the terrace', () => {
  const world = worldWith(ownsSeal);
  const initial = playerGuidance(world, false);
  assert.equal(initial.target?.id, 'gate_1');
  assert.match(initial.text, /guarded stairs/);
  assert.deepEqual(guardedStairsApproach(world, false), [6.5, 1.25, 8.5]);
  world.facts['gate.open'] = true;
  assert.equal(playerGuidance(world, false).target?.id, 'cell:1,6');
  world.player.region_id = 'side_ramp';
  assert.equal(playerGuidance(world, false).target?.id, 'seal_1');
  world.player.inventory.push('seal_1');
  assert.equal(playerGuidance(world, false).target, undefined);
});

test('the stair approach follows the player’s route, then hides stale targets while Darwin prepares', () => {
  const world = worldWith(ownsSeal);
  world.movement = { mode: 'route', path: [[6.5, 1.25, 8.5]], pending_interaction: null,
    movement_seq: 1, command_id: 'walk', speed_mps: 2, started_at: world.simulated_at, arrives_at: world.simulated_at };
  assert.equal(playerGuidance(world, false).target?.id, 'cell:6,8');
  world.facts['dragon.alert'] = true;
  world.generation_summaries.push({ generation_id: 'response', status: 'awaiting_client', selected_candidate_id: null, parent_generation_id: null });
  assert.match(playerGuidance(world, true).text, /spotted/);
  assert.equal(playerGuidance(world, true).target, undefined);
  assert.equal(guardedStairsApproach(world, true), undefined);
  world.generation_summaries[0].status = 'rejected';
  assert.equal(playerGuidance(world, true).target?.id, 'gate_1');
});

test('the guard route requires a hearing dragon and respects an explicit player goal', () => {
  const world = worldWith(ownsSeal);
  world.facts['dragon.can_hear'] = false;
  assert.equal(guardedStairsApproach(world, false), undefined);
  world.facts['dragon.can_hear'] = true;
  world.evidence.push({ kind: 'stated', text: 'Get the seal', evidence_id: 'stated', source_event_id: 8, predicates: [], superseded: false });
  assert.equal(guardedStairsApproach(world, false), undefined);
});

test('only the active requested bell is marked and its committed use survives reconnects', () => {
  const world = worldWith(ownsSeal, { type: 'interaction_activated', parameters: { interaction_id: 'ring_lookout' } });
  const bell = structuredClone(newBell);
  bell.status = 'pending';
  world.entities.push(bell);
  assert.notEqual(playerGuidance(world, true).target?.id, bell.entity_id);
  bell.status = 'active';
  const cue = playerGuidance(world, true);
  assert.equal(cue.target?.id, bell.entity_id);
  assert.equal(cue.target?.interaction?.interaction_id, 'ring_lookout');
  assert.equal(actionLabel(bell, cue.target!.interaction!, world), 'Ring new bell');
  const authored = world.entities.find(e => e.entity_id === 'bell_1')!;
  assert.equal(actionLabel(authored, authored.interactions[0], world), 'ring bell');
  world.facts['dragon.distracted'] = true;
  world.activated_interaction_ids = ['ring_lookout'];
  assert.equal(playerGuidance(structuredClone(world), true).target?.id, 'seal_1');
});

test('only an available, unfinished landing produces a walk target at its real surface height', () => {
  const world = worldWith({ type: 'at_cell', parameters: { cell: [17, 13], entity_id: 'player_1' } });
  assert.equal(playerGuidance(world, false).target, undefined);
  world.navigation.regions.find(r => r.region_id === 'far_landing')!.active = true;
  const cue = playerGuidance(world, false);
  assert.deepEqual(cue.target?.position, [17.5, 2, 13.5]);
  assert.match(cue.text, /Cross the bridge/);
  world.player.cell = [17, 13];
  assert.equal(playerGuidance(world, false).target, undefined);
});
