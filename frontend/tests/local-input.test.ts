import assert from 'node:assert/strict';
import test from 'node:test';
import { canHandleGameInput, keyDirection } from '../src/game/input.ts';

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
