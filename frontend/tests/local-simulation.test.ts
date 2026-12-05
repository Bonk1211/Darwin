import assert from 'node:assert/strict';
import test from 'node:test';
import { initialState } from '../src/game/local/scenario.ts';
import { advance, applyCommand, interactionStatus } from '../src/game/local/simulation.ts';
import type { Intent, LocalCommand, LocalState, Vec3 } from '../src/game/local/types.ts';

function at(position: Vec3): LocalState {
  const state = initialState('sim');
  return { ...state, player: { ...state.player, position } };
}

function submit(state: LocalState, intent: Intent) {
  const sequence = state.lastSequence + 1;
  return applyCommand(state, { runId: state.runId, id: `c${sequence}`, sequence, intent });
}

function accept(state: LocalState, intent: Intent): LocalState {
  const result = submit(state, intent);
  assert.equal(result.receipt.status, 'accepted', result.state.notice ?? undefined);
  return result.state;
}

test('commands are ordered and direction expires after 15 ticks', () => {
  const state = initialState('sim');
  const command: LocalCommand = { runId: 'sim', id: 'c1', sequence: 1, intent: { type: 'direction', x: 2, z: 0 } };
  const result = applyCommand(state, command);
  assert.equal(result.receipt.status, 'accepted');
  assert.equal(applyCommand(result.state, command).receipt.status, 'duplicate');
  assert.equal(applyCommand(result.state, { ...command, id: 'c2', sequence: 0 }).receipt.code, 'STALE_INPUT');
  assert.equal(applyCommand(state, { ...command, runId: 'old' }).receipt.code, 'WRONG_RUN');
  assert.equal(applyCommand(result.state, { ...command, intent: { type: 'cancel' } }).receipt.code, 'ID_REUSED');
  const stopped = advance(result.state, 60);
  assert.ok(Math.abs(stopped.player.position[0] - 5.125) < 1e-6);
  assert.deepEqual(advance(result.state, 120).player.position, stopped.player.position);
  assert.deepEqual(state, initialState('sim'));
});

test('invalid commands do not consume sequence', () => {
  const state = initialState('sim');
  for (const intent of [
    { type: 'direction', x: Infinity, z: 0 },
    { type: 'destination', point: [4, , 2] },
    { type: 'use', entityId: 'gate_1', action: 'ring' },
  ] as Intent[]) {
    const result = submit(state, intent);
    assert.equal(result.receipt.code, 'INVALID');
    assert.equal(result.state.lastSequence, 0);
    if (intent.type === 'use') assert.match(result.state.notice ?? '', /unavailable for this target/);
  }
  assert.equal(applyCommand(state, { runId: 'old', id: 'c1', sequence: 999, intent: { type: 'cancel' } }).state.lastSequence, 0);
});

test('diagonal_has_equal_speed', () => {
  const state = initialState('sim');
  const distance = (z: number, directionX = 1) => {
    const [x, , endZ] = advance(accept(state, { type: 'direction', x: directionX, z }), 6).player.position;
    return Math.hypot(x - 4.5, endZ - 2.5);
  };
  assert.ok(Math.abs(distance(1) - distance(0)) < 1e-6);
  assert.ok(Math.abs(distance(0) - 0.25) < 1e-6);
  assert.ok(Math.abs(distance(Number.MIN_VALUE, Number.MIN_VALUE) - 0.25) < 1e-6);
});

const pickup = { type: 'use', entityId: 'seal_1', action: 'pickup' } as const;
const ring = { type: 'use', entityId: 'bell_1', action: 'ring' } as const;
const toggle = { type: 'use', entityId: 'gate_1', action: 'toggle' } as const;
const inspect = { type: 'suspend-input' } as const;

test('auto_use_rechecks_target', () => {
  const queued = accept(at([8.5, 2, 12.5]), pickup);
  assert.equal(queued.motion.pendingUse?.entityId, 'seal_1');
  const collected = advance(queued, 90);
  assert.deepEqual(collected.player.inventory, ['seal_1']);
  assert.equal(collected.events.filter(event => event.type === 'seal.collected').length, 1);
  const alreadyOwned = { ...collected, player: { ...collected.player, position: queued.player.position }, motion: queued.motion };
  const arrival = advance(alreadyOwned, 90);
  assert.equal(arrival.motion.pendingUse, null);
  assert.deepEqual(arrival.player.inventory, ['seal_1']);
  assert.equal(arrival.events.filter(event => event.type === 'seal.collected').length, 1);
  assert.equal(submit(arrival, pickup).receipt.code, 'UNAVAILABLE');
  assert.equal(submit(arrival, { type: 'destination', point: [10.5, 2, 12.5] }).receipt.code, 'UNREACHABLE');
});

test('replaying the successful pickup command grants one seal and one event', () => {
  const state = at([8.5, 2, 12.5]);
  const command: LocalCommand = { runId: state.runId, id: 'pickup', sequence: 1, intent: pickup };
  const queued = applyCommand(state, command);
  assert.equal(queued.receipt.status, 'accepted');
  const collected = advance(queued.state, 90);
  const replayed = applyCommand(collected, command);
  assert.equal(replayed.receipt.status, 'duplicate');
  assert.deepEqual(replayed.state.player.inventory, ['seal_1']);
  assert.equal(replayed.state.events.filter(event => event.type === 'seal.collected').length, 1);
});

test('keyboard_cancels_pending_use', () => {
  const queued = accept(initialState('sim'), ring);
  const moved = advance(accept(queued, { type: 'direction', x: -1, z: 0 }), 120);
  assert.equal(moved.motion.pendingUse, null);
  assert.equal(moved.dragon, 'idle');
  assert.ok(moved.player.position[0] < queued.player.position[0]);
});

test('gate_cannot_close_on_player', () => {
  const state = { ...at([1.5, 0, 5.9]), gateOpen: true };
  const result = submit(state, toggle);
  assert.equal(result.receipt.code, 'GATE_OCCUPIED');
  assert.equal(result.state.gateOpen, true);
  assert.equal(interactionStatus(state, 'gate_1', 'toggle').enabled, false);
});

test('through_wall_use_rejected', () => {
  const state = at([1.5, 0.2, 6.4]);
  assert.equal(submit(state, toggle).receipt.code, 'OUT_OF_REACH');
  assert.equal(interactionStatus(state, 'gate_1', 'toggle').enabled, false);
});

test('bypass_preserves_undistracted_dragon', () => {
  const opened = advance(accept(initialState('sim'), toggle), 160);
  assert.equal(opened.gateOpen, true);
  const collected = advance(accept(opened, pickup), 600);
  assert.equal(collected.sealOwned, true);
  assert.equal(collected.objective, 'explore');
  assert.equal(collected.dragon, 'idle');
  assert.equal(collected.sideEntered, true);
  assert.equal(collected.events.filter(event => event.type === 'route.side_entered').length, 1);
});

test('bell_unlocks_main_approach', () => {
  const state = initialState('sim');
  assert.equal(submit(state, pickup).receipt.code, 'UNREACHABLE');
  const distracted = advance(accept(state, ring), 160);
  assert.equal(distracted.dragon, 'distracted');
  const collected = advance(accept(distracted, pickup), 600);
  assert.equal(collected.sealOwned, true);
  assert.equal(collected.sideEntered, false);
});

test('inspect_preserves_plain_route_but_cancels_auto_use', () => {
  const state = initialState('sim');
  const point: Vec3 = [5.5, 0, 2.5];
  const plain = accept(state, { type: 'destination', point });
  assert.deepEqual(advance(accept(plain, inspect), 60).player.position, point);
  const queued = accept(state, ring);
  const inspected = advance(accept(queued, inspect), 120);
  assert.equal(inspected.motion.pendingUse, null);
  assert.deepEqual(inspected.player.position, state.player.position);
  assert.equal(inspected.dragon, 'idle');
});

test('route simulation is independent of tick batching', () => {
  const queued = accept(at([5.5, 0, 4.5]), ring);
  let single = queued;
  let batch = queued;
  for (let i = 0; i < 60; i++) single = advance(single, 1);
  for (let i = 0; i < 10; i++) batch = advance(batch, 6);
  assert.deepEqual(single, batch);
  assert.equal(batch.dragon, 'distracted');
});

test('advance validates its tick count and rehearsal stays unavailable', () => {
  const state = initialState('sim');
  for (const count of [-1, 1.5, 601, Infinity, NaN]) {
    assert.throws(() => advance(state, count), RangeError);
  }
  assert.equal(advance(state, 0), state);
  assert.equal(submit(state, { type: 'rehearse-bridge' }).receipt.code, 'UNAVAILABLE');
});

test('guard alerts once at the threshold and returns to idle on retreat', () => {
  const stairs = at([7.5, 1.75, 9.5]);
  const alerted = advance(stairs, 10);
  assert.equal(alerted.dragon, 'alert');
  assert.equal(alerted.events.filter(event => event.type === 'dragon.alerted').length, 1);
  const retreat = accept(alerted, { type: 'destination', point: [7.5, 0, 5.5] });
  assert.equal(advance(retreat, 120).dragon, 'idle');
});


test('object inspection waits for a reachable approach', () => {
  const state = at([5.5, 0, 4.5]);
  const inspecting = accept(state, { type: 'use', entityId: 'bell_1', action: 'inspect' });
  assert.equal(inspecting.events.length, 0);
  assert.equal(inspecting.motion.pendingUse?.entityId, 'bell_1');
  const reached = advance(inspecting, 60);
  assert.equal(reached.events[0]?.type, 'interaction.inspected');
  assert.equal(reached.dragon, 'idle');
});

test('duplicate gameplay rejection retains its original receipt and event count', () => {
  const state = initialState('sim');
  const command = { runId: 'sim', sequence: 1, id: 'c1', intent: pickup };
  const rejected = applyCommand(state, command);
  assert.equal(rejected.receipt.code, 'UNREACHABLE');
  const current = accept(rejected.state, toggle);
  const retried = applyCommand(current, command);
  assert.deepEqual(retried.receipt, { id: 'c1', status: 'duplicate', code: 'UNREACHABLE' });
  assert.equal(retried.state, current);
});

test('distant dragon inspection finds a valid approach near its solid body', () => {
  const distracted = advance(accept(initialState('sim'), ring), 160);
  const inspectDragon = { type: 'use', entityId: 'dragon_1', action: 'inspect' } as const;
  const approach = interactionStatus(distracted, inspectDragon.entityId, inspectDragon.action);
  assert.equal(approach.enabled, true);
  assert.ok(approach.approach?.length);
  const inspected = advance(accept(distracted, inspectDragon), 600);
  assert.equal(inspected.events.filter(event => event.type === 'interaction.inspected').length, 1);
  assert.equal(inspected.dragon, 'distracted');
  assert.equal(inspected.motion.pendingUse, null);
});
