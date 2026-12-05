import assert from 'node:assert/strict';
import test from 'node:test';
import { canHandleGameInput, keyDirection, nearestUse } from '../src/game/input.ts';
import { initialState } from '../src/game/local/scenario.ts';

test('WASD and arrow keys follow the camera basis', () => {
  assert.deepEqual(keyDirection(new Set(['KeyW', 'ArrowUp'])), [-Math.SQRT1_2, -Math.SQRT1_2]);
  assert.deepEqual(keyDirection(new Set(['KeyD', 'ArrowRight'])), [Math.SQRT1_2, -Math.SQRT1_2]);
  assert.deepEqual(keyDirection(new Set(['ArrowDown'])), [Math.SQRT1_2, Math.SQRT1_2]);
  assert.deepEqual(keyDirection(new Set(['ArrowLeft'])), [-Math.SQRT1_2, Math.SQRT1_2]);
});

test('opposing keys cancel and unrelated keys do not move the player', () => {
  assert.deepEqual(keyDirection(new Set(['KeyW', 'KeyS', 'ArrowLeft', 'KeyD'])), [0, 0]);
  assert.deepEqual(keyDirection(new Set(['KeyE', 'Escape'])), [0, 0]);
});

test('combining movement axes keeps diagonal speed at one', () => {
  const direction = keyDirection(new Set(['KeyW', 'KeyD']));
  assert.equal(direction[0], 0);
  assert.ok(Math.abs(direction[1] + 1) < 1e-6);
});

test('keyboard movement requires a focused non-editing Play or Demo surface', () => {
  assert.equal(canHandleGameInput('inspect', true, false), false);
  assert.equal(canHandleGameInput('play', true, true), false);
  assert.equal(canHandleGameInput('demo', false, false), false);
  assert.equal(canHandleGameInput('play', true, false), true);
  assert.equal(canHandleGameInput('demo', true, false), true);
});

test('E selects the nearby primary action and never starts a distant approach', () => {
  const state = initialState('input');
  assert.equal(nearestUse(state), null);
  state.player.position = [6.5, 0, 4.5];
  assert.deepEqual(nearestUse(state), { entityId: 'bell_1', action: 'ring' });
});

test('E excludes a gate behind its closed boundary or occupied by the player', () => {
  const state = initialState('input');
  state.player.position = [1.5, 0.25, 6.5];
  assert.equal(nearestUse(state), null);
  state.gateOpen = true;
  state.player.position = [1.5, 0.05, 6.1];
  assert.equal(nearestUse(state), null);
  state.player.position = [1.5, 0, 5.5];
  assert.deepEqual(nearestUse(state), { entityId: 'gate_1', action: 'toggle' });
});

test('E excludes the seal after collection', () => {
  const state = initialState('input');
  state.player.position = [11.5, 2, 12.5];
  assert.deepEqual(nearestUse(state), { entityId: 'seal_1', action: 'pickup' });
  state.sealOwned = true;
  assert.equal(nearestUse(state), null);
});
