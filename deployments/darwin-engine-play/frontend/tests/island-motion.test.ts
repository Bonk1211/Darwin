import assert from 'node:assert/strict';
import test from 'node:test';
import { advanceKeeper, createKeeperMotion, home, keeperTask, type KeeperTask } from '../src/evolution/islandMotion.ts';
import { roleIds, type IslandRole, type IslandState } from '../src/evolution/islandState.ts';

test('each work routine walks to meaningful stations and performs its role action', () => {
  const cases: [IslandRole, KeeperTask, string[]][] = [
    ['director', 'plan', ['walk', 'read', 'map']], ['validator', 'validate', ['walk', 'read']],
    ['builder', 'build', ['walk', 'collect', 'hammer']], ['router', 'route', ['walk', 'route']], ['narrative', 'write', ['walk', 'read', 'write']],
  ];
  for (const [id, task, expected] of cases) {
    const m = createKeeperMotion(id);
    const actions = new Set<string>();
    let travelled = 0;
    for (let i = 0; i < 600; i++) {
      const before = [...m.position];
      advanceKeeper(m, task, undefined, true, .05);
      const distance = Math.hypot(m.position[0] - before[0], m.position[2] - before[2]);
      assert.ok(distance <= .058, 'Walking never teleports between work spots');
      assert.ok(Math.hypot(m.position[0], m.position[2]) < 6.2, 'Work stays on the island');
      travelled += distance;
      actions.add(m.action);
    }
    assert.ok(travelled > 3);
    for (const action of expected) assert.ok(actions.has(action), `${id} should ${action}`);
  }
});

test('handoff courier starts at its current position, visits the next station and returns once', () => {
  const m = createKeeperMotion('director');
  for (let i = 0; i < 40; i++) advanceKeeper(m, 'plan', undefined, true, .05);
  const before = [...m.position];
  const delivery = { to: 'validator' as const, id: 'event:21' };
  advanceKeeper(m, null, delivery, true, .05);
  assert.ok(Math.hypot(m.position[0] - before[0], m.position[2] - before[2]) <= .111);
  let delivered = false;
  for (let i = 0; i < 500; i++) {
    advanceKeeper(m, null, delivery, true, .05);
    if (m.action === 'deliver') {
      const destination = home('validator');
      assert.ok(Math.abs(Math.hypot(m.position[0] - destination[0], m.position[2] - destination[2]) - .85) < .01);
      delivered = true;
    }
  }
  assert.ok(delivered);
  assert.deepEqual(m.position, home('director'));
  assert.equal(m.action, 'rest');
});

test('stage changes stop work immediately and cancelled deliveries do not continue', () => {
  const m = createKeeperMotion('builder');
  for (let i = 0; i < 200 && m.action !== 'hammer'; i++) advanceKeeper(m, 'build', undefined, true, .05);
  assert.equal(m.action, 'hammer');
  advanceKeeper(m, null, undefined, true, .05);
  assert.notEqual(m.action, 'hammer');
  advanceKeeper(m, null, { to: 'gateway', id: 'event:22' }, true, .05);
  assert.equal(m.delivering, true);
  advanceKeeper(m, null, undefined, true, .05);
  assert.equal(m.delivering, false);
});

test('disabled motion gives a static resting pose and never replays the same delivery', () => {
  const m = createKeeperMotion('director');
  const delivery = { to: 'validator' as const, id: 'event:21' };
  advanceKeeper(m, 'plan', delivery, true, .05);
  advanceKeeper(m, null, delivery, false, .05);
  assert.deepEqual(m.position, home('director'));
  assert.equal(m.action, 'rest');
  advanceKeeper(m, null, delivery, true, .05);
  assert.equal(m.action, 'rest');
});

test('only live recorded agent work gets contextual routines', () => {
  const state: IslandState = { scope: 'session/branch/gen', cursor: 1, live: true, traceReady: true, handoffs: [], roles: roleIds.map(id => ({
    id, status: 'waiting', stage: '', evidence: [], errors: [], tasks: [],
  })) };
  assert.equal(keeperTask(state, 'gateway'), null);
  state.roles[2].status = 'working';
  assert.equal(keeperTask(state, 'builder'), 'build');
  state.roles[2].status = 'completed';
  assert.equal(keeperTask(state, 'builder'), null, 'Reuse never causes construction');
  assert.equal(keeperTask(state, 'gateway'), null, 'Gateway remains a destination, with no invented worker');
  state.live = false;
  for (const id of roleIds) assert.equal(keeperTask(state, id), null, 'Static, historical and disconnected records do not work');
});
