import assert from 'node:assert/strict';
import test from 'node:test';
import { decodeLocalState, encodeLocalState } from '../src/game/local/persistence.ts';
import { initialState } from '../src/game/local/scenario.ts';
import { applyCommand } from '../src/game/local/simulation.ts';
import type { LocalState } from '../src/game/local/types.ts';
import { createLocalRunId, createLocalRuntime } from '../src/shared/localRuntime.ts';

test('reset_rejects_prior_run', () => {
  const runtime = createLocalRuntime('first');
  runtime.send({ type: 'destination', point: [5.5, 0, 2.5] });
  const old = runtime.getState().receipts[0].command;
  runtime.reset('second');
  assert.deepEqual(runtime.getState(), initialState('second'));
  assert.equal(applyCommand(runtime.getState(), old).receipt.code, 'WRONG_RUN');
});

test('dispose_stops_notifications', () => {
  const runtime = createLocalRuntime('first');
  let notifications = 0;
  runtime.subscribe(() => notifications++);
  runtime.send({ type: 'cancel' });
  runtime.dispose();
  const disposed = runtime.getState();
  runtime.elapse(1000);
  runtime.reset('second');
  assert.equal(runtime.send({ type: 'cancel' }).status, 'rejected');
  assert.equal(notifications, 1);
  assert.equal(runtime.getState(), disposed);
});

test('stalled_frame_is_bounded', () => {
  const runtime = createLocalRuntime('first');
  runtime.elapse(10000);
  assert.equal(runtime.getState().tick, 6);
  runtime.elapse(1);
  assert.equal(runtime.getState().tick, 6);
  runtime.elapse(16);
  assert.equal(runtime.getState().tick, 7);
});

test('a frame just beyond the tick cap drops its excess time', () => {
  const runtime = createLocalRuntime('first');
  runtime.elapse(110);
  assert.equal(runtime.getState().tick, 6);
  runtime.elapse(7);
  assert.equal(runtime.getState().tick, 6);
});

test('recovery releases held direction and retains a capped receipt history', () => {
  const runtime = createLocalRuntime('saved');
  for (let index = 0; index < 270; index++) runtime.send({ type: 'direction', x: 1, z: 0 });
  const restored = decodeLocalState(encodeLocalState(runtime.getState()))!;
  assert.deepEqual(restored.motion.direction, [0, 0]);
  assert.equal(restored.receipts.length, 256);
  assert.equal(restored.lastSequence, 270);
});

test('recovery_clears_motion and continues sequencing', () => {
  const runtime = createLocalRuntime('saved');
  assert.equal(runtime.send({ type: 'use', entityId: 'gate_1', action: 'toggle' }).status, 'accepted');
  for (let frame = 0; frame < 27; frame++) runtime.elapse(100);
  assert.equal(runtime.getState().gateOpen, true);
  assert.equal(runtime.send({ type: 'use', entityId: 'seal_1', action: 'pickup' }).status, 'accepted');
  for (let frame = 0; frame < 100; frame++) runtime.elapse(100);
  assert.equal(runtime.getState().sealOwned, true);
  runtime.send({ type: 'use', entityId: 'bell_1', action: 'ring' });
  const moving = runtime.getState();
  assert.ok(moving.motion.pendingUse && moving.motion.path.length);
  const restored = decodeLocalState(encodeLocalState(moving))!;
  assert.deepEqual(restored.player.position, moving.player.position);
  assert.deepEqual(restored.player.inventory, ['seal_1']);
  assert.deepEqual(restored.motion, { direction: [0, 0], expiresAtTick: 0, path: [], pendingUse: null });
  const resumed = createLocalRuntime('saved', restored);
  assert.equal(resumed.send({ type: 'cancel' }).status, 'accepted');
  assert.equal(resumed.getState().lastSequence, moving.lastSequence + 1);
});

test('decoding handles malformed, unsupported and valid initial saves', () => {
  assert.equal(decodeLocalState('{broken'), null);
  assert.equal(decodeLocalState(JSON.stringify({ version: 99 })), null);
  assert.deepEqual(decodeLocalState(encodeLocalState(initialState('saved')))!.player.position, [4.5, 0, 2.5]);
});

test('decoding rejects corrupt positions, facts, intents and histories', () => {
  const runtime = createLocalRuntime('saved');
  runtime.send({ type: 'use', entityId: 'bell_1', action: 'ring' });
  const moving = runtime.getState();
  const corruptions: Array<[string, (state: LocalState) => void]> = [
    ['nonfinite position', state => { state.player.position[0] = Infinity; }],
    ['off-surface player', state => { state.player.position = [13.5, 2, 12.5]; }],
    ['occupied footprint', state => { state.player.position = [7.5, 0, 4.5]; }],
    ['unconnected far landing', state => { state.player.position = [18.5, 2, 12.5]; }],
    ['off-surface path', state => { state.motion.path[0] = [30, 0, 0]; }],
    ['unsupported target', state => { Object.assign(state.motion.pendingUse!, { entityId: 'missing' }); }],
    ['unsupported action', state => { Object.assign(state.receipts[0].command.intent, { action: 'pickup' }); }],
    ['impossible inventory', state => { state.player.inventory = ['seal_1']; }],
    ['missing ownership milestone', state => { state.sealOwned = true; }],
    ['invalid events', state => { state.events = [{ id: 1, tick: 0, type: 'job.updated', text: 'bad' }]; }],
    ['mismatched receipt', state => { state.receipts[0].receipt.id = 'unrelated'; }],
    ['wrong receipt run', state => { state.receipts[0].command.runId = 'unrelated'; }],
    ['missing receipt', state => { state.receipts = []; }],
  ];
  for (const [label, corrupt] of corruptions) {
    const state = structuredClone(moving);
    corrupt(state);
    assert.equal(decodeLocalState(encodeLocalState(state)), null, label);
  }
  assert.equal(decodeLocalState(encodeLocalState(moving).replace('[4.5,0,2.5]', '[1e999,0,2.5]')), null);
});

test('history cannot contradict current gate, seal, or dragon facts', () => {
  const runtime = createLocalRuntime('saved');
  const state = runtime.getState();
  for (const type of ['gate.opened', 'seal.collected', 'dragon.distracted']) {
    const corrupt = { ...state, events: [{ id: 0, tick: 0, type, text: 'Claimed outcome' }], nextEventId: 1 };
    assert.equal(decodeLocalState(encodeLocalState(corrupt)), null, type);
  }
});

test('a forged receipt cannot reserve the next generated command ID', () => {
  const runtime = createLocalRuntime('saved');
  runtime.send({ type: 'cancel' });
  const forged = structuredClone(runtime.getState());
  forged.receipts[0].command.id = 'saved:2';
  forged.receipts[0].receipt.id = 'saved:2';
  assert.equal(decodeLocalState(encodeLocalState(forged)), null);
});

test('complete history must include the events that granted current facts', () => {
  const state = initialState('saved');
  const owned = { ...state, sealOwned: true, player: { ...state.player, inventory: ['seal_1'] } };
  const forged: LocalState[] = [
    { ...state, gateOpen: true },
    { ...state, sideEntered: true },
    { ...state, dragon: 'distracted' },
    { ...owned, objective: 'explore' },
    { ...owned, objective: 'explore', bridge: 'preparing', bridgeReadyTick: 60 },
  ];
  for (const candidate of forged) assert.equal(decodeLocalState(encodeLocalState(candidate)), null);
});

test('recovery retains facts whose milestone has aged out of the event history', () => {
  const runtime = createLocalRuntime('saved');
  runtime.send({ type: 'use', entityId: 'gate_1', action: 'toggle' });
  for (let frame = 0; frame < 27; frame++) runtime.elapse(100);
  assert.equal(runtime.getState().gateOpen, true);
  for (let index = 0; index < 200; index++) runtime.send({ type: 'destination', point: [-1, 0, 0] });
  const restored = decodeLocalState(encodeLocalState(runtime.getState()));
  assert.equal(restored?.events[0].id, 1);
  assert.equal(restored?.gateOpen, true);
});

test('local startup and reset IDs work without secure-context randomUUID', t => {
  const descriptor = Object.getOwnPropertyDescriptor(crypto, 'randomUUID');
  Object.defineProperty(crypto, 'randomUUID', { configurable: true, value: undefined });
  t.after(() => {
    if (descriptor) Object.defineProperty(crypto, 'randomUUID', descriptor);
    else Reflect.deleteProperty(crypto, 'randomUUID');
  });
  const first = createLocalRunId();
  const runtime = createLocalRuntime(first);
  runtime.reset(createLocalRunId());
  assert.match(first, /^[0-9a-f]{32}$/);
  assert.notEqual(runtime.getState().runId, first);
  assert.deepEqual(runtime.getState().player.position, [4.5, 0, 2.5]);
});

test('recovery rejects an initial save teleported beyond both closed routes', () => {
  const state = initialState('saved');
  state.player.position = [9.5, 2, 12.5];
  assert.equal(decodeLocalState(encodeLocalState(state)), null);
});

test('recovery permits a crossed gate closed from the upper side, even after history rolls over', () => {
  const runtime = createLocalRuntime('saved');
  runtime.send({ type: 'use', entityId: 'gate_1', action: 'toggle' });
  for (let i = 0; i < 30; i++) runtime.elapse(100);
  runtime.send({ type: 'destination', point: [1.5, .25, 6.5] });
  for (let i = 0; i < 12; i++) runtime.elapse(100);
  assert.equal(runtime.getState().sideEntered, true);
  runtime.send({ type: 'use', entityId: 'gate_1', action: 'toggle' });
  assert.equal(runtime.getState().gateOpen, false);
  runtime.send({ type: 'use', entityId: 'seal_1', action: 'pickup' });
  for (let i = 0; i < 100; i++) {
    runtime.elapse(100);
    assert.ok(decodeLocalState(encodeLocalState(runtime.getState())), `route frame ${i}`);
  }
  assert.equal(runtime.getState().sealOwned, true);
  for (let i = 0; i < 210; i++) runtime.send({ type: 'destination', point: [-1, 0, 0] });
  assert.ok(runtime.getState().events[0].id > 0);
  assert.equal(decodeLocalState(encodeLocalState(runtime.getState()))?.sealOwned, true);
});
