import assert from 'node:assert/strict';
import test from 'node:test';
import { createInputQueue, createInputSequencer, sceneResultCommand } from '../src/shared/liveCommands.ts';
import { api } from '../src/shared/api.ts';

test('live sequence resumes above server input and remains ordered across concurrent input and stale snapshots', () => {
  const next = createInputSequencer();
  assert.equal(next({ type: 'stop', payload: {} }, 17, 'cmd_1').input_seq, 18);
  assert.equal(next({ type: 'stop', payload: {} }, 10, 'cmd_2').input_seq, 19);
  assert.equal(next({ type: 'stop', payload: {} }, 30, 'cmd_3').input_seq, 31);
});

test('a delayed input cannot be overtaken and releasing the key drops unsent heartbeats', async () => {
  const enqueue = createInputQueue();
  const next = createInputSequencer();
  const direction = { type: 'move_input', payload: { direction: [1, 0] } } as const;
  const sent: number[] = [];
  let release!: () => void;
  const ack = new Promise<void>(resolve => { release = resolve; });
  const move = () => enqueue({ type: direction.type, payload: { direction: [...direction.payload.direction] } }, async () => {
    sent.push(next({ type: 'move_input', payload: { direction: [1, 0] } }, 108).input_seq);
    await ack;
    return 'moved';
  });
  const first = move();
  const old = move();
  const last = move();
  const stop = enqueue({ type: 'stop', payload: {} }, async () => {
    sent.push(next({ type: 'stop', payload: {} }, 108).input_seq);
    return 'stopped';
  });
  assert.deepEqual(sent, [109]);
  assert.deepEqual(await Promise.all([old, last]), [null, null]);
  release();
  assert.deepEqual(await Promise.all([first, stop]), ['moved', 'stopped']);
  assert.deepEqual(sent, [109, 110]);
});

test('an input transport failure does not strand later actions', async () => {
  const enqueue = createInputQueue();
  const stop = { type: 'stop' as const, payload: {} };
  const failed = enqueue(stop, async () => { throw new Error('offline'); });
  const later = enqueue(stop, async () => 'ack');
  await assert.rejects(failed, /offline/);
  assert.equal(await later, 'ack');
});

test('uncertain scene callback and browser reload reuse identical callback identity and body', () => {
  const entries = new Map<string, string>();
  const storage = { getItem: (key: string) => entries.get(key) ?? null, setItem: (key: string, value: string) => { entries.set(key, value); } };
  let id = 0;
  const first = sceneResultCommand(storage, 'session_1', 'scene_1', 'gen_1', 'ready', null, () => `id_${++id}`);
  const again = sceneResultCommand(storage, 'session_1', 'scene_1', 'gen_1', 'ready', null, () => `id_${++id}`);
  assert.deepEqual(again, first);
  assert.equal(id, 2);
  const other = sceneResultCommand(storage, 'session_2', 'scene_1', 'gen_1', 'failed', 'WEBGL_UNAVAILABLE', () => `id_${++id}`);
  assert.notEqual(other.command_id, first.command_id);
  assert.equal(other.status, 'failed');
});

test('HTTP retries an uncertain mutation with the exact same serialized command', async () => {
  const original = globalThis.fetch;
  const bodies: string[] = [];
  globalThis.fetch = async (_url, options) => {
    bodies.push(String(options?.body));
    if (bodies.length === 1) throw new TypeError('Simulated lost response');
    return new Response(JSON.stringify({ command_id: 'cmd_1', status: 'duplicate', scene_id: null, revision: 0,
      movement_seq: 1, movement: null, rejection: null }), { status: 200 });
  };
  try {
    const receipt = await api.command('session_1', { command_id: 'cmd_1', input_seq: 1, type: 'stop', payload: {} });
    assert.equal(receipt.status, 'duplicate');
    assert.equal(bodies.length, 2);
    assert.equal(bodies[0], bodies[1]);
  } finally { globalThis.fetch = original; }
});


test('HTML gateway failures report backend availability instead of a JSON syntax error', async () => {
  const original = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async () => { calls++; return new Response('<!DOCTYPE html><h1>Bad Gateway</h1>', { status: 502 }); };
  try {
    await assert.rejects(api.health(), /backend is temporarily unavailable/);
    assert.equal(calls, 3);
  } finally { globalThis.fetch = original; }
});
