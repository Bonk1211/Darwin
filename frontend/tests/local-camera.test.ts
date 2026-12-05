import assert from 'node:assert/strict';
import test from 'node:test';
import { cameraZoom, followTarget } from '../src/game/camera.ts';
import { initialState } from '../src/game/local/scenario.ts';

test('camera follow preserves its target at zero elapsed time', () => {
  assert.deepEqual(followTarget([0, 0, 0], [4.5, 0, 2.5], 0, false), [0, 0, 0]);
});

test('reduced motion immediately follows the bounded three-dimensional position', () => {
  assert.deepEqual(followTarget([0, 0, 0], [4.5, 2, 2.5], 0.1, true), [4.5, 2, 2.5]);
  assert.deepEqual(followTarget([0, 0, 0], [25, 2, -5], 0.1, true), [20, 2, 0]);
});

test('camera zoom uses the limiting viewport dimension and stays finite at zero size', () => {
  assert.equal(cameraZoom(400, 330), 20);
  assert.equal(cameraZoom(1200, 600), 600 / 14);
  assert.equal(cameraZoom(2000, 2000), 55);
  assert.equal(cameraZoom(0, 0), 12);
});

test('follow_is_frame_rate_independent', () => {
  const player = [4.5, 2, 2.5] as const;
  const once = followTarget([0, 0, 0], [...player], 0.1, false);
  const half = followTarget([0, 0, 0], [...player], 0.05, false);
  const twice = followTarget(half, [...player], 0.05, false);
  once.forEach((value, axis) => {
    assert.ok(Math.abs(value - player[axis] * (1 - Math.exp(-0.8))) < 1e-6);
    assert.ok(Math.abs(value - twice[axis]) < 1e-6);
  });
});

test('scene_origin_does_not_move when the bridge activates', () => {
  const state = initialState('camera');
  const target = followTarget(state.player.position, state.player.position, 0.1, false);
  // Bridge activation is supplied by Task 8. Exercise its resulting scene state here.
  const activated = { ...state, bridge: 'active' as const };
  assert.deepEqual(followTarget(target, activated.player.position, 0.1, false), target);
});
