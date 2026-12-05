import assert from 'node:assert/strict';
import test from 'node:test';
import { canReach, canTraverse, findPath, surfaceHeight, sweepMove } from '../src/game/local/navigation.ts';
import { initialState } from '../src/game/local/scenario.ts';

const initial = initialState('nav');

test('samples ramp joins, interiors and active bridge support', () => {
  assert.equal(surfaceHeight(6.5, 6, false), 0);
  assert.equal(surfaceHeight(6.5, 8, false), 1);
  assert.equal(surfaceHeight(6.5, 10, false), 2);
  assert.equal(surfaceHeight(14.5, 12.5, false), null);
  assert.equal(surfaceHeight(14.5, 12.5, true), 2);
});

test('requires opening either route to the terrace', () => {
  const target = [11.5, 2, 12.5] as [number, number, number];
  assert.equal(findPath(initial.player.position, target, initial), null);
  for (const state of [{ ...initial, gateOpen: true }, { ...initial, dragon: 'distracted' as const }]) {
    const path = findPath(initial.player.position, target, state);
    assert.ok(path);
    assert.deepEqual(path.at(-1), target);
    let from = initial.player.position;
    for (const point of path) {
      assert.equal(canTraverse(from, point, state), true);
      from = point;
    }
  }
});

test('rejects cliffs and closed edges in both directions', () => {
  assert.equal(canTraverse([2.8, 1, 8], [3.2, 1, 8], initial), false);
  assert.equal(canTraverse([1.5, 0, 5.5], [1.5, 0.25, 6.5], initial), false);
  assert.equal(canTraverse([1.5, 0.25, 6.5], [1.5, 0, 5.5], initial), false);
  assert.equal(canTraverse([6.5, 1.75, 9.5], [6.5, 2, 10.5], initial), false);
  assert.equal(canTraverse([6.5, 2, 10.5], [6.5, 1.75, 9.5], initial), false);
  assert.ok(sweepMove([1.5, 0, 5.5], 0, 2, initial)[2] < 5.78);
});

test('radius cannot cut an outside corner', () => {
  const state = { ...initial, gateOpen: true };
  const position = sweepMove([2.7, 1.95, 9.9], 0.4, 0, state);
  assert.ok(position[0] > 2.7 && position[0] < 2.78);
  assert.ok(Math.abs(position[1] - 1.95) < 1e-9);
  assert.equal(position[2], 9.9);
});

test('rejects invalid destinations', () => {
  const from = initial.player.position;
  assert.equal(findPath(from, [NaN, 0, 3], initial), null);
  assert.equal(findPath(from, [4, NaN, 3], initial), null);
  assert.equal(findPath(from, [30, 0, 3], initial), null);
  assert.equal(findPath(from, [4, 2, 3], initial), null);
});

test('uses stable four-neighbor waypoints and preserves the click endpoint', () => {
  assert.deepEqual(findPath(initial.player.position, [5.7, 0, 3.6], initial),
    [[5.5, 0, 2.5], [5.5, 0, 3.5], [5.7, 0, 3.6]]);
});

test('paths and sweeps can cross an active bridge', () => {
  assert.equal(findPath([12.5, 2, 12.5], [18.5, 2, 12.5], initial), null);
  const active = { ...initial, bridge: 'active' as const };
  assert.ok(findPath([12.5, 2, 12.5], [18.5, 2, 12.5], active));
  assert.deepEqual(sweepMove([12.5, 2, 12.5], 6, 0, active), [18.5, 2, 12.5]);
});

test('sweeps stop a player radius before solid footprint boundaries', () => {
  const position = sweepMove([6.5, 0, 4.5], 2, 0, initial);
  assert.ok(position[0] > 6.5 && position[0] < 6.78);
});

test('interaction reach crosses neither closed edges nor unrelated footprints', () => {
  assert.equal(canReach([1.5, 0.2, 6.4], [1.5, 0, 5.5], initial, 'gate_1'), false);
  assert.equal(canReach([6.5, 0, 4.5], [7.5, 0, 4.5], initial, 'gate_1'), false);
  assert.equal(canReach([6.5, 0, 4.5], [7.5, 0, 4.5], initial, 'bell_1'), true);
});

test('blocks exact player-radius contact with closed guards', () => {
  assert.equal(canTraverse([6.5, 1.89, 9.78], [6.5, 1.89, 9.78], initial), false);
  assert.ok(sweepMove([6.5, 1.875, 9.75], 0, 0.03, initial)[2] < 9.78);
});

test('blocks exact player-radius contact with solid footprints', () => {
  assert.equal(canTraverse([8.22, 0, 4.5], [8.22, 0, 4.5], initial), false);
});

test('blocks exact player-radius contact with outside ledges', () => {
  assert.equal(canTraverse([19.78, 2, 12.5], [19.78, 2, 12.5], initial), false);
});
