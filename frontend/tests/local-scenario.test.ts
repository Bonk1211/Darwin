import assert from 'node:assert/strict';
import test from 'node:test';
import { initialState, SCENARIO, validateScenario } from '../src/game/local/scenario.ts';

test('the authored scenario satisfies its data invariants', () => {
  assert.deepEqual(validateScenario(), []);
});

test('a new ruin run starts at the courtyard with the seal still unclaimed', () => {
  const state = initialState('run-a');
  assert.equal(state.runId, 'run-a');
  assert.deepEqual(state.player.position, [4.5, 0, 2.5]);
  assert.deepEqual(state.player.inventory, []);
  assert.equal(state.gateOpen, false);
  assert.equal(state.dragon, 'idle');
  assert.equal(state.sealOwned, false);
  assert.equal(state.bridge, 'absent');
  assert.equal(state.objective, 'retrieve');
  assert.deepEqual([state.tick, state.lastSequence, state.revision, state.nextEventId], [0, 0, 0, 0]);
  assert.deepEqual(state.motion, { direction: [0, 0], expiresAtTick: 0, path: [], pendingUse: null });
  assert.deepEqual(state.events, []);
  assert.deepEqual(state.receipts, []);
});

test('run state is independent across initializations', () => {
  const first = initialState('run-a');
  first.player.position[0] = 0;
  first.player.inventory.push('seal_1');
  const next = initialState('run-b');
  assert.deepEqual(next.player.position, [4.5, 0, 2.5]);
  assert.deepEqual(next.player.inventory, []);
});

test('a run needs a nonempty ID', () => {
  assert.throws(() => initialState(''), /run ID/i);
});

test('validation rejects overlapping region interiors', () => {
  assert.match(validateScenario({
    ...SCENARIO,
    regions: [...SCENARIO.regions, { ...SCENARIO.regions[0], id: 'overlap' }],
  }).join('\n'), /overlap/i);
});

test('validation rejects nonfinite terrain', () => {
  for (const changes of [{ x: [0, Infinity] as const }, { heightAtZ0: NaN }]) {
    assert.match(validateScenario({
      ...SCENARIO,
      regions: [{ ...SCENARIO.regions[0], ...changes }, ...SCENARIO.regions.slice(1)],
    }).join('\n'), /bounds|height/i);
  }
});

test('validation rejects duplicate entity IDs', () => {
  assert.match(validateScenario({
    ...SCENARIO,
    entities: [...SCENARIO.entities, SCENARIO.entities[0]],
  }).join('\n'), /duplicate/i);
});

test('validation checks initial walkable support at the authored elevation', () => {
  assert.match(validateScenario({ ...SCENARIO, spawn: [4.5, 1, 2.5] }).join('\n'), /spawn.*support/i);
  assert.match(validateScenario({ ...SCENARIO, spawn: [14.5, 2, 12.5] }).join('\n'), /spawn.*support/i);
  assert.match(validateScenario({
    ...SCENARIO,
    entities: [{ ...SCENARIO.entities[0], position: [30, 0, 30] }, ...SCENARIO.entities.slice(1)],
  }).join('\n'), /entity.*support/i);
});

test('validation rejects a spawn whose player radius intersects a footprint', () => {
  assert.match(validateScenario({ ...SCENARIO, spawn: [6.9, 0, 4.5] }).join('\n'), /spawn.*obstruct/i);
});

test('validation rejects an entity inside another entity’s footprint', () => {
  assert.match(validateScenario({
    ...SCENARIO,
    entities: SCENARIO.entities.map(entity => entity.id === 'gate_1'
      ? { ...entity, position: [7.5, 0, 4.5] }
      : entity),
  }).join('\n'), /gate_1.*obstruct/i);
});

test('validation rejects an action assigned to the wrong entity', () => {
  assert.match(validateScenario({
    ...SCENARIO,
    entities: SCENARIO.entities.map(entity => entity.id === 'gate_1'
      ? { ...entity, actions: ['pickup'] }
      : entity),
  }).join('\n'), /pickup.*gate_1/i);
});
