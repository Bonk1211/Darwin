import assert from 'node:assert/strict';
import test from 'node:test';
import { initialState } from '../src/game/local/scenario.ts';
import { advance, applyCommand } from '../src/game/local/simulation.ts';
import type { Intent, LocalState } from '../src/game/local/types.ts';
import { createLocalRuntime } from '../src/shared/localRuntime.ts';

const stairs = { type: 'destination', point: [6.5, 1.75, 9.5] } satisfies Intent;
const pickup = { type: 'use', entityId: 'seal_1', action: 'pickup' } as const;
const ring = { type: 'use', entityId: 'bell_1', action: 'ring' } as const;
const toggle = { type: 'use', entityId: 'gate_1', action: 'toggle' } as const;

function runActions(runId: string, intents: Intent[], tickBatch: 1 | 6 = 1): LocalState {
  let state = initialState(runId);
  for (const [index, intent] of intents.entries()) {
    const sequence = index + 1;
    const id = runId + ':' + sequence;
    const result = applyCommand(state, { runId, id, sequence, intent });
    state = result.state;
    if (result.receipt.status === 'rejected') {
      assert.deepEqual(intents[0], stairs);
      assert.deepEqual(intent, pickup);
      assert.equal(result.receipt.code, 'UNREACHABLE');
      assert.match(state.notice ?? '', /no reachable approach/);
      continue;
    }
    assert.equal(result.receipt.status, 'accepted');
    for (let ticks = 0; state.motion.path.length > 0 && ticks < 600; ticks += tickBatch) {
      state = advance(state, tickBatch);
    }
    assert.deepEqual(state.motion.path, []);
    assert.equal(state.motion.pendingUse, null);
    if (intent.type === 'destination') assert.deepEqual(state.player.position, intent.point);
  }
  return state;
}

function outcome(state: LocalState) {
  return {
    player: state.player,
    gateOpen: state.gateOpen,
    dragon: state.dragon,
    sealOwned: state.sealOwned,
    sideEntered: state.sideEntered,
    objective: state.objective,
    events: state.events.map(event => event.type),
  };
}

const recipes = [
  {
    name: 'guarded', intents: [stairs, pickup], gateOpen: false, dragon: 'alert',
    sealOwned: false, sideEntered: false, objective: 'retrieve',
    events: ['dragon.alerted', 'command.rejected'],
  },
  {
    name: 'distraction', intents: [ring, pickup], gateOpen: false, dragon: 'distracted',
    sealOwned: true, sideEntered: false, objective: 'explore',
    events: ['dragon.distracted', 'seal.collected'],
  },
  {
    name: 'bypass', intents: [toggle, pickup], gateOpen: true, dragon: 'idle',
    sealOwned: true, sideEntered: true, objective: 'explore',
    events: ['gate.opened', 'route.side_entered', 'seal.collected'],
  },
];

for (const { name, intents, ...expected } of recipes) {
  test(name + ' route repeats across fresh runs and tick batches without a goal', () => {
    const single = runActions(name + '-single', intents);
    const batched = runActions(name + '-batched', intents, 6);
    assert.deepEqual(outcome(single), outcome(batched));
    for (const state of [single, batched]) {
      const { player, ...facts } = outcome(state);
      assert.deepEqual(facts, expected);
      assert.deepEqual(player.inventory, expected.sealOwned ? ['seal_1'] : []);

      const runtime = createLocalRuntime(state.runId, state);
      const freshRun = state.runId + '-reset';
      runtime.reset(freshRun);
      assert.deepEqual(runtime.getState(), initialState(freshRun));
      const lastCommand = state.receipts.at(-1)!.command;
      assert.equal(applyCommand(runtime.getState(), lastCommand).receipt.code, 'WRONG_RUN');
      runtime.dispose();
    }
  });
}
