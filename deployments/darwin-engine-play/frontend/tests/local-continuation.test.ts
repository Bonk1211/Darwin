import assert from 'node:assert/strict';
import test from 'node:test';
import { canTraverse, findPath } from '../src/game/local/navigation.ts';
import { decodeLocalState, encodeLocalState } from '../src/game/local/persistence.ts';
import { initialState } from '../src/game/local/scenario.ts';
import { advance, applyCommand } from '../src/game/local/simulation.ts';
import type { LocalCommand, Vec3 } from '../src/game/local/types.ts';
import { createLocalRuntime } from '../src/shared/localRuntime.ts';

const rehearse = { type: 'rehearse-bridge' } as const;
const arrival: Vec3 = [18.5, 2, 12.5];
const owned = {
  ...initialState('bridge'),
  sealOwned: true,
  player: { position: [11.5, 2, 12.5] as Vec3, inventory: ['seal_1'] },
  objective: 'explore' as const,
};
const request: LocalCommand = { runId: owned.runId, id: 'bridge:1', sequence: 1, intent: rehearse };

function earnedSeal() {
  const runtime = createLocalRuntime('earned');
  assert.equal(runtime.send({ type: 'use', entityId: 'gate_1', action: 'toggle' }).status, 'accepted');
  for (let frame = 0; frame < 27; frame++) runtime.elapse(100);
  assert.equal(runtime.send({ type: 'use', entityId: 'seal_1', action: 'pickup' }).status, 'accepted');
  for (let frame = 0; frame < 100 && !runtime.getState().sealOwned; frame++) runtime.elapse(100);
  assert.equal(runtime.getState().sealOwned, true);
  return runtime;
}

test('the exact reserved footprint opens after 60 preparation ticks', () => {
  const preparing = applyCommand(owned, request).state;
  assert.equal(preparing.bridge, 'preparing');
  const waiting = advance(preparing, 59);
  assert.equal(waiting.bridge, 'preparing');
  assert.equal(waiting.objective, 'explore');
  assert.equal(findPath(waiting.player.position, arrival, waiting), null);
  const active = advance(waiting, 1);
  assert.equal(active.bridge, 'active');
  assert.equal(active.bridgeReadyTick, null);
  assert.equal(active.objective, 'cross');
  assert.deepEqual(active.player, owned.player);
  assert.equal(active.dragon, owned.dragon);
  assert.equal(active.gateOpen, owned.gateOpen);
  assert.ok(findPath(active.player.position, arrival, active));
  const added: string[] = [];
  for (let x = 0; x < 20; x++) {
    for (let z = 0; z < 15; z++) {
      const cell: Vec3 = [x + .5, 2, z + .5];
      if (!canTraverse(cell, cell, waiting) && canTraverse(cell, cell, active)) {
        added.push(`${x},${z}`);
      }
    }
  }
  assert.deepEqual(added, ['13,11', '13,12', '13,13', '14,11', '14,12', '14,13', '15,11', '15,12', '15,13']);
});

test('rehearsal is unavailable before pickup', () => {
  const result = applyCommand(initialState('bridge'), request);
  assert.equal(result.receipt.code, 'UNAVAILABLE');
  assert.equal(advance(result.state, 60).bridge, 'absent');
});

test('duplicate requests activate the bridge once without resetting its deadline', () => {
  const preparing = advance(applyCommand(owned, request).state, 30);
  const duplicate = applyCommand(preparing, request);
  assert.equal(duplicate.receipt.status, 'duplicate');
  const retry = applyCommand(duplicate.state, { ...request, id: 'bridge:2', sequence: 2 });
  const active = advance(retry.state, 30);
  assert.equal(active.bridge, 'active');
  const late = applyCommand(active, { ...request, id: 'bridge:3', sequence: 3 });
  const settled = advance(late.state, 60);
  assert.equal(settled.bridge, 'active');
  assert.equal(settled.objective, 'cross');
  assert.deepEqual(settled.events.map(event => event.type), ['bridge.requested', 'bridge.activated']);
});

test('reset cannot activate the previous run’s bridge', () => {
  const runtime = earnedSeal();
  assert.equal(runtime.send(rehearse).status, 'accepted');
  const oldRequest = runtime.getState().receipts.at(-1)!.command;
  runtime.reset('new');
  assert.equal(applyCommand(runtime.getState(), oldRequest).receipt.code, 'WRONG_RUN');
  for (let frame = 0; frame < 12; frame++) runtime.elapse(100);
  assert.equal(runtime.getState().bridge, 'absent');
  assert.equal(runtime.getState().events.length, 0);
});

test('reload while preparing restores the remaining ticks', () => {
  const runtime = earnedSeal();
  assert.equal(runtime.send(rehearse).status, 'accepted');
  for (let frame = 0; frame < 5; frame++) runtime.elapse(100);
  const restored = decodeLocalState(encodeLocalState(runtime.getState()));
  assert.ok(restored);
  assert.equal(restored.bridge, 'preparing');
  assert.deepEqual(restored.player.inventory, ['seal_1']);
  assert.equal(restored.bridgeReadyTick! - restored.tick, 30);
  assert.equal(advance(restored, 29).bridge, 'preparing');
  const activated = advance(restored, 30);
  assert.equal(activated.bridge, 'active');
  assert.equal(decodeLocalState(encodeLocalState(activated))?.bridge, 'active');
});

test('the objective completes once upon arrival in far-landing cell [18,12]', () => {
  const active = advance(applyCommand(owned, request).state, 60);
  const walking = applyCommand(active, { ...request, id: 'bridge:2', sequence: 2, intent: { type: 'destination', point: arrival } });
  assert.equal(walking.receipt.status, 'accepted');
  assert.equal(advance(walking.state, 140).objective, 'cross');
  const reached = advance(walking.state, 240);
  assert.deepEqual(reached.player.position, arrival);
  assert.equal(reached.objective, 'complete');
  const retry = applyCommand(reached, { ...request, id: 'bridge:3', sequence: 3 });
  const settled = advance(retry.state, 60);
  assert.equal(settled.objective, 'complete');
  assert.equal(settled.events.filter(event => event.type === 'objective.completed').length, 1);
});


test('recovery bounds preparation delay even when the request event has aged out', () => {
  const runtime = earnedSeal();
  runtime.send(rehearse);
  for (let i = 0; i < 210; i++) runtime.send({ type: 'destination', point: [-1, 0, 0] });
  const state = structuredClone(runtime.getState());
  assert.ok(!state.events.some(event => event.type === 'bridge.requested'));
  assert.ok(decodeLocalState(encodeLocalState(state)));
  state.bridgeReadyTick = state.tick + 61;
  assert.equal(decodeLocalState(encodeLocalState(state)), null);
  state.bridgeReadyTick = state.tick + 1000000;
  assert.equal(decodeLocalState(encodeLocalState(state)), null);
});

test('recovery requires preparation deadline to match a retained request', () => {
  const runtime = earnedSeal();
  runtime.send(rehearse);
  runtime.elapse(100);
  const state = structuredClone(runtime.getState());
  assert.ok(decodeLocalState(encodeLocalState(state)));
  state.bridgeReadyTick! -= 1;
  assert.equal(decodeLocalState(encodeLocalState(state)), null);
});
