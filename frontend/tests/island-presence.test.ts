import assert from 'node:assert/strict';
import test from 'node:test';
import { advanceKeeper, createKeeperMotion, home } from '../src/evolution/islandMotion.ts';
import { islandPresence, keeperMood, type KeeperMood } from '../src/evolution/islandPresence.ts';

test('connection and history take precedence without changing recorded outcomes', () => {
  assert.equal(islandPresence('offline', false, false), 'disconnected');
  assert.equal(islandPresence('reconnecting', false, false), 'connecting');
  assert.equal(islandPresence('connected', false, false), 'connected');
  assert.equal(islandPresence('connected', false, true), 'local');
  assert.equal(islandPresence('connected', true, false), 'recorded');
  assert.equal(keeperMood('disconnected', 'working', true), 'disconnected');
  assert.equal(keeperMood('connecting', 'completed', false), 'connecting');
  assert.equal(keeperMood('recorded', 'working', true), 'recorded');
  assert.equal(keeperMood('connected', 'working', false), 'paused');
  assert.equal(keeperMood('connected', 'working', true), 'working');
  assert.equal(keeperMood('connected', 'failed', false), 'failed');
  assert.equal(keeperMood('connected', 'completed', false), 'success');
  assert.equal(keeperMood('connected', 'waiting', true), 'idle');
});

test('idle includes looking, stretching and bounded strolls, with less movement than work', () => {
  const idle = createKeeperMotion('director', 'idle');
  const work = createKeeperMotion('director', 'working');
  const actions = new Set<string>();
  let idleDistance = 0, workDistance = 0;
  for (let i = 0; i < 1200; i++) {
    const a = [...idle.position], b = [...work.position];
    advanceKeeper(idle, null, undefined, true, .05, 'idle');
    advanceKeeper(work, 'plan', undefined, true, .05, 'working');
    const step = Math.hypot(idle.position[0] - a[0], idle.position[2] - a[2]);
    assert.ok(step <= .018, 'Idle moves no faster than 0.35 units per second');
    assert.ok(Math.hypot(idle.position[0] - home('director')[0], idle.position[2] - home('director')[2]) < .5);
    idleDistance += step;
    workDistance += Math.hypot(work.position[0] - b[0], work.position[2] - b[2]);
    actions.add(idle.action);
  }
  for (const action of ['look', 'stretch', 'stroll', 'rest']) assert.ok(actions.has(action), action);
  assert.ok(idleDistance > 1);
  assert.ok(idleDistance < workDistance / 3);
});

test('lost connection, failures and paused records stop in place and suppress stale deliveries', () => {
  for (const mood of ['disconnected', 'connecting', 'failed', 'paused', 'recorded'] as KeeperMood[]) {
    const m = createKeeperMotion('builder', 'working');
    for (let i = 0; i < 40; i++) advanceKeeper(m, 'build', undefined, true, .05, 'working');
    const position = [...m.position];
    const delivery = { to: 'gateway' as const, id: 'old-event' };
    for (let i = 0; i < 200; i++) advanceKeeper(m, 'build', delivery, true, .05, mood);
    assert.deepEqual(m.position, position);
    assert.equal(m.action, 'rest');
    assert.equal(m.delivering, false);
    advanceKeeper(m, null, delivery, true, .05, 'idle');
    assert.equal(m.delivering, false, 'Recovery never replays the stale delivery');
  }
});

test('reactions run once on a transition; opening recorded completion does not celebrate', () => {
  const m = createKeeperMotion('director', 'success');
  assert.ok(m.moodTime > 2);
  advanceKeeper(m, 'plan', undefined, true, .05, 'working');
  advanceKeeper(m, null, undefined, true, .05, 'success');
  assert.equal(m.moodTime, 0);
  for (let i = 0; i < 100; i++) advanceKeeper(m, null, undefined, true, .05, 'success');
  assert.ok(m.moodTime > 2);
  advanceKeeper(m, null, undefined, true, .05, 'disconnected');
  advanceKeeper(m, null, undefined, true, .05, 'idle');
  assert.equal(m.greeting, true);
  assert.equal(m.moodTime, 0);
});

test('reduced motion remains static while the pose still reflects the status', () => {
  const m = createKeeperMotion('director', 'idle');
  for (let i = 0; i < 100; i++) advanceKeeper(m, 'plan', undefined, false, .05, 'disconnected');
  assert.deepEqual(m.position, home('director'));
  assert.equal(m.mood, 'disconnected');
  assert.equal(m.elapsed, 0);
  assert.equal(m.action, 'rest');
  assert.ok(m.moodTime > 2);
});
