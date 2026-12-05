import * as camera from '../src/game/camera.ts';
import assert from 'node:assert/strict';
import test from 'node:test';
import { cameraZoom, followTarget, cameraOffset } from '../src/game/camera.ts';

test('camera follow preserves its target at zero elapsed time', () => {
  assert.deepEqual(followTarget([0, 0, 0], [4.5, 0, 2.5], 0, false), [0, 0, 0]);
});

test('reduced motion immediately follows the bounded three-dimensional position', () => {
  assert.deepEqual(followTarget([0, 0, 0], [4.5, 2, 2.5], 0.1, true), [4.5, 2, 2.5]);
  assert.deepEqual(followTarget([0, 0, 0], [25, 2, -5], 0.1, true), [20, 2, 0]);
});

test('camera zoom uses the limiting viewport dimension and stays finite at zero size', () => {
  assert.equal(cameraZoom(400, 330), 400 / 14);
  assert.equal(cameraZoom(1200, 600), 600 / 11);
  assert.equal(cameraZoom(2000, 2000), 72);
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

test('camera projects equally spaced world axes at equal scale', () => {
  const horizontal = Math.hypot(cameraOffset[0], cameraOffset[2]);
  assert.ok(Math.abs(cameraOffset[0] - cameraOffset[2]) < 1e-9);
  assert.ok(Math.abs(cameraOffset[1] / horizontal - Math.SQRT1_2) < 1e-9);
});

test('camera aim lifts the player without horizontal bias or mutating position', () => {
  const position: [number, number, number] = [4.5, 2, 2.5];
  assert.deepEqual(camera.cameraLookAt(position), [4.5, 2.35, 2.5]);
  assert.deepEqual(position, [4.5, 2, 2.5]);
});
