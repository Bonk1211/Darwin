import assert from 'node:assert/strict';
import test from 'node:test';
import { blocksPlayer, nextOpacity } from '../src/game/occlusion.ts';

test('foreground bounds block the player but off-axis and background bounds do not', () => {
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[-1,0,4],max:[1,3,6]}), true);
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[3,0,4],max:[4,3,6]}), false);
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[-1,0,-4],max:[1,3,-2]}), false);
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[-1,0,11],max:[1,3,12]}), false);
});

test('either head or torso obstruction fades the foreground', () => {
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[-.1,1.45,4.9],max:[.1,1.55,5.1]}), true);
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[-.1,1.20,4.9],max:[.1,1.25,5.1]}), true);
});

test('camera inside foreground bounds counts as occlusion', () => {
  assert.equal(blocksPlayer([0,2,10], [0,0,0], {min:[-1,1,9],max:[1,3,11]}), true);
});

test('opacity does not advance with zero time and reduced motion changes immediately', () => {
  assert.equal(nextOpacity(1,true,0,false),1);
  assert.equal(nextOpacity(1,true,1,true),.18);
  assert.equal(nextOpacity(.18,false,1,true),1);
});

test('opacity fades and restores independently of frame subdivision', () => {
  for (const blocked of [false,true]) {
    const initial=blocked?1:.18;
    const once=nextOpacity(initial,blocked,.1,false);
    const twice=nextOpacity(nextOpacity(initial,blocked,.05,false),blocked,.05,false);
    assert.ok(Math.abs(once-twice)<1e-6);
    assert.ok(once>.18 && once<1);
  }
});
