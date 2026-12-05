import assert from 'node:assert/strict';
import test from 'node:test';
import { avatarPose, dragonLookTarget } from '../src/game/presentation.ts';

test('movement turns toward travel and advances stride by distance', () => {
  const pose=avatarPose([0,0,0],[.1,0,0],0,0,false);
  assert.equal(pose.heading,Math.PI/2);
  assert.ok(Math.abs(pose.phase-.6)<1e-12);
  assert.ok(Math.abs(pose.stride-Math.sin(.6)*.35)<1e-12);
});

test('standing still keeps facing without walking in place', () => {
  assert.deepEqual(avatarPose([1,0,1],[1,0,1],.7,.6,false),{heading:.7,phase:.6,stride:0});
});

test('a discontinuous move resets stride without spinning the avatar', () => {
  assert.deepEqual(avatarPose([0,0,0],[1,0,0],.7,.6,false),{heading:.7,phase:0,stride:0});
});

test('distance based stride has the same phase across frame rates', () => {
  let slow={heading:0,phase:0,stride:0},fast={heading:0,phase:0,stride:0};
  for(let i=0;i<10;i++)slow=avatarPose([i*.1,0,0],[(i+1)*.1,0,0],slow.heading,slow.phase,false);
  for(let i=0;i<20;i++)fast=avatarPose([i*.05,0,0],[(i+1)*.05,0,0],fast.heading,fast.phase,false);
  assert.ok(Math.abs(slow.phase-6)<1e-12);
  assert.ok(Math.abs(slow.phase-fast.phase)<1e-12);
});

test('reduced motion keeps direction feedback but removes stride', () => {
  const pose=avatarPose([0,0,0],[0,0,-.1],0,0,true);
  assert.equal(Math.abs(pose.heading),Math.PI);
  assert.equal(pose.stride,0);
});

test('dragon attention points to the causal prop or guarded threshold', () => {
  assert.deepEqual(dragonLookTarget('distracted'),[7.5,0,4.5]);
  assert.deepEqual(dragonLookTarget('distracted', [5.5, 0, 3.5]), [5.5, 0, 3.5]);
  assert.deepEqual(dragonLookTarget('alert'),[6.5,2,10]);
  assert.equal(dragonLookTarget('idle'),null);
  const first=dragonLookTarget('distracted')!;
  first[0]=100;
  assert.deepEqual(dragonLookTarget('distracted'),[7.5,0,4.5]);
});

test('standing beside either side of the gate handle offers E for opening and closing', async () => {
  const { gateHandlePosition } = await import('../src/game/presentation.ts');
  const { nearestUse } = await import('../src/game/input.ts');
  const { initialState, SCENARIO } = await import('../src/game/local/scenario.ts');
  const gate = SCENARIO.entities.find(entity => entity.id === 'gate_1')!;
  for (const open of [false, true]) {
    for (const side of [-.18, .18]) {
      const state = initialState('handle');
      state.gateOpen = open;
      state.player.position = [gate.position[0] + gateHandlePosition[0] + side, 0, gate.position[2] + .05];
      assert.deepEqual(nearestUse(state), { entityId: 'gate_1', action: 'toggle' });
    }
  }
});
