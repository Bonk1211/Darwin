import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import type {
  CommandReceipt, FixtureBundle, GenerationRecord, InputCommand, Movement, SceneClientResult, SceneRecord, WorldSnapshot,
} from '../../contracts/types';
import { ApiError } from '../src/shared/api.ts';
import { isUncertain, liveView, LiveSession, projectPosition, type LiveApi, type LiveEnvironment } from '../src/shared/liveSession.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const T0 = Date.parse('2026-12-05T10:00:40Z');

interface Deferred<T> { promise: Promise<T>; resolve(value: T): void; reject(error: unknown): void }
function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
const flush = () => new Promise(resolve => setImmediate(resolve));

function snapshot(change: Partial<WorldSnapshot> = {}): WorldSnapshot {
  return { ...structuredClone(fixture.snapshot), ...change };
}

function receipt(body: InputCommand, change: Partial<CommandReceipt> = {}): CommandReceipt {
  return { command_id: body.command_id, status: 'accepted', scene_id: null, revision: 5, movement_seq: 4, movement: null, rejection: null, ...change };
}

class Harness {
  clock = T0;
  timers: { at: number; fn: () => void; id: number }[] = [];
  refreshes = 0;
  storage = new Map<string, string>();
  commands: { body: InputCommand; reply: Deferred<CommandReceipt> }[] = [];
  results: { scene: string; body: SceneClientResult; reply: Deferred<CommandReceipt> }[] = [];
  sceneReads: string[] = [];
  generationReads: string[] = [];
  scenes = new Map<string, SceneRecord>(fixture.scenes.map(record => [record.recipe.scene_id, structuredClone(record)]));
  generations = new Map<string, GenerationRecord>(fixture.generations.map(record => [record.generation_id, structuredClone(record)]));
  private hex = 0;
  private nextTimer = 1;

  api: LiveApi = {
    command: (_session, body) => { const reply = deferred<CommandReceipt>(); this.commands.push({ body, reply }); return reply.promise; },
    scene: async (_session, scene) => { this.sceneReads.push(scene); return structuredClone(this.scenes.get(scene)!); },
    generation: async (_session, generation) => { this.generationReads.push(generation); return structuredClone(this.generations.get(generation)!); },
    sceneClientResult: (_session, scene, body) => {
      const reply = deferred<CommandReceipt>();
      this.results.push({ scene, body: structuredClone(body), reply });
      return reply.promise;
    },
  };

  env: LiveEnvironment = {
    api: this.api,
    now: () => this.clock,
    setTimer: (fn, ms) => { const id = this.nextTimer++; this.timers.push({ at: this.clock + ms, fn, id }); return id; },
    clearTimer: handle => { this.timers = this.timers.filter(timer => timer.id !== handle); },
    storage: { getItem: key => this.storage.get(key) ?? null, setItem: (key, value) => { this.storage.set(key, value); } },
    randomHex: length => (++this.hex).toString(16).padStart(length, '0'),
    requestRefresh: () => { this.refreshes++; },
  };

  advance(ms: number) {
    this.clock += ms;
    for (;;) {
      const due = this.timers.filter(timer => timer.at <= this.clock).sort((a, b) => a.at - b.at)[0];
      if (!due) return;
      this.timers = this.timers.filter(timer => timer !== due);
      due.fn();
    }
  }
}

function start(snap = snapshot()) {
  const harness = new Harness();
  const live = new LiveSession(snap.session_id, harness.env);
  live.applySnapshot(snap);
  return { harness, live };
}

const route = (seq: number, commandId: string): Movement => ({
  mode: 'route', movement_seq: seq, command_id: commandId, path: [[11.5, 2, 12.5], [12.5, 2, 12.5]], speed_mps: 2.5,
  started_at: '2026-12-05T10:00:40Z', arrives_at: '2026-12-05T10:00:40.400Z', pending_interaction: null,
});

test('input sequencing: resumes above the snapshot, strictly increases, one in flight, latest input wins', async () => {
  const { harness, live } = start(snapshot({ last_input_seq: 4 }));
  live.send({ type: 'direction', x: 1, z: 0 });
  assert.equal(harness.commands.length, 1);
  const first = harness.commands[0].body;
  assert.deepEqual(first, { command_id: first.command_id, input_seq: 5, type: 'move_input', payload: { direction: [1, 0] } });
  assert.match(first.command_id, /^in_[0-9a-f]+_5$/);

  // Held-key heartbeats while one command is in flight coalesce: only the newest is sent next.
  live.send({ type: 'direction', x: 0, z: 1 });
  live.send({ type: 'direction', x: -1, z: 0 });
  live.send({ type: 'cancel' }); // Escape: stop replaces the queued direction
  assert.equal(harness.commands.length, 1);
  harness.commands[0].reply.resolve(receipt(first));
  await flush();
  assert.equal(harness.commands.length, 2);
  assert.deepEqual([harness.commands[1].body.type, harness.commands[1].body.input_seq], ['stop', 6]);

  // A use never coalesces away and approach-before-use is requested from the server.
  live.send({ type: 'use', entityId: 'gate_1', action: 'toggle' });
  live.send({ type: 'direction', x: 1, z: 0 });
  harness.commands[1].reply.resolve(receipt(harness.commands[1].body));
  await flush();
  assert.deepEqual(harness.commands[2].body.payload, { entity_id: 'gate_1', interaction_id: 'toggle_gate_1', approach: true });
  harness.commands[2].reply.resolve(receipt(harness.commands[2].body));
  await flush();
  assert.equal(harness.commands[3].body.type, 'move_input');
  const seqs = harness.commands.map(command => command.body.input_seq);
  assert.deepEqual(seqs, [5, 6, 7, 8]);
  assert.equal(new Set(harness.commands.map(command => command.body.command_id)).size, 4);

  // A later snapshot from another tab/reload raises the floor; sequences never go backwards.
  live.applySnapshot(snapshot({ last_input_seq: 20, revision: 6 }));
  harness.commands[3].reply.resolve(receipt(harness.commands[3].body));
  await flush();
  live.send({ type: 'destination', point: [12.5, 2, 12.5] });
  assert.deepEqual([harness.commands[4].body.type, harness.commands[4].body.input_seq], ['move_to', 21]);

  // Blur/Inspect while standing still sends nothing; the scripted rehearsal does not exist live.
  harness.commands[4].reply.resolve(receipt(harness.commands[4].body));
  await flush();
  live.send({ type: 'suspend-input' });
  live.send({ type: 'rehearse-bridge' });
  assert.equal(harness.commands.length, 5);
  assert.ok(live.sentInputs.every(body => ['move_input', 'move_to', 'stop', 'interact'].includes(body.type)));
});

test('receipt reconciliation: newer movement plans win, stop and world changes refetch the snapshot', async () => {
  const { harness, live } = start();
  live.send({ type: 'destination', point: [12.5, 2, 12.5] });
  const body = harness.commands[0].body;
  harness.commands[0].reply.resolve(receipt(body, { movement_seq: 5, movement: route(5, body.command_id) }));
  await flush();
  harness.clock = T0 + 200; // half-way along the 1 m route at 2.5 m/s
  live.frame();
  const middle = live.getState().player.position;
  assert.ok(Math.abs(middle[0] - 12) < 1e-9 && middle[2] === 12.5, `presented ${middle}`);
  assert.equal(live.getState().motion.path.length, 2);

  // An older snapshot (requested before the receipt) cannot restore the previous plan.
  live.applySnapshot(snapshot({ movement_seq: 4, movement: null }));
  live.frame();
  assert.ok(live.getState().player.position[0] > 11.5);

  // The predicted end schedules one reconciliation refresh (motion settles without events).
  const before = harness.refreshes;
  harness.advance(400);
  assert.equal(harness.refreshes, before + 1);
  const arrived = snapshot({ movement_seq: 6, movement: null, player: { ...fixture.snapshot.player, position: [12.5, 2, 12.5], cell: [12, 12] } });
  live.applySnapshot(arrived);
  assert.deepEqual(live.getState().player.position, [12.5, 2, 12.5]);

  // Stop: the server's final position is fetched rather than guessed. World change: refetch too.
  live.send({ type: 'cancel' });
  harness.commands[1].reply.resolve(receipt(harness.commands[1].body, { movement_seq: 7, movement: null }));
  await flush();
  assert.equal(harness.refreshes, before + 2);
  live.send({ type: 'use', entityId: 'gate_1', action: 'toggle' });
  harness.commands[2].reply.resolve(receipt(harness.commands[2].body, { revision: 6, movement_seq: 7 }));
  await flush();
  assert.equal(harness.refreshes, before + 3);

  // Rejections are HUD feedback; STALE_INPUT asks for the snapshot to resume above the server's sequence.
  live.send({ type: 'destination', point: [30, 2, 12.5] });
  harness.commands[3].reply.resolve(receipt(harness.commands[3].body, {
    status: 'rejected', rejection: { code: 'STALE_INPUT', message: 'Input is older than the latest accepted input.' },
  }));
  await flush();
  assert.equal(live.getState().notice, 'Input is older than the latest accepted input.');
  assert.equal(harness.refreshes, before + 4);
});

test('uncertain input delivery retries the identical body unless a newer input supersedes it', async () => {
  const { harness, live } = start();
  live.send({ type: 'use', entityId: 'seal_1', action: 'pickup' });
  const original = harness.commands[0].body;
  harness.commands[0].reply.reject(new TypeError('Failed to fetch'));
  await flush();
  harness.advance(250);
  assert.equal(harness.commands.length, 2);
  assert.deepEqual(harness.commands[1].body, original);
  harness.commands[1].reply.reject(new ApiError(503, 'STORE_UNAVAILABLE', 'Try again.'));
  await flush();
  live.send({ type: 'direction', x: 1, z: 0 }); // newer input arrives during the back-off
  harness.advance(500);
  assert.equal(harness.commands.length, 3);
  assert.equal(harness.commands[2].body.type, 'move_input');
  assert.equal(harness.commands[2].body.input_seq, original.input_seq + 1);
  // Definite refusals are never retried.
  harness.commands[2].reply.reject(new ApiError(422, 'INVALID_REQUEST', 'Request does not match contract v3.'));
  await flush();
  harness.advance(5000);
  assert.equal(harness.commands.length, 3);
  assert.equal(isUncertain(new ApiError(409, 'COMMAND_ID_REUSED', '')), false);
  assert.equal(isUncertain(new ApiError(502, 'HTTP_ERROR', '')), true);
});

test('scene records and placements follow scene_summaries; pending never changes navigation', async () => {
  const { harness, live } = start();
  await flush();
  await flush();
  assert.deepEqual(harness.sceneReads, ['scene_bridge_1']);
  assert.deepEqual(harness.generationReads, ['gen_continuation']);
  const [pending] = live.getScenes();
  assert.equal(pending.status, 'awaiting_client');
  assert.deepEqual(pending.entity?.position, [14.5, 2, 12.5]); // the selected candidate's entity
  assert.equal(live.getState().bridge, 'absent');

  // Activation: the refreshed snapshot owns the entity and the walkable bridge.
  harness.scenes.get('scene_bridge_1')!.status = 'active';
  const bridgeEntity = { ...fixture.generations.at(-1)!.candidates[0].entities[0], status: 'active' as const };
  const active = snapshot({
    revision: 6, last_event_id: 29, facts: { ...fixture.snapshot.facts, 'bridge.active': true },
    entities: [...fixture.snapshot.entities, bridgeEntity],
    scene_summaries: [{ scene_id: 'scene_bridge_1', generation_id: 'gen_continuation', status: 'active' }],
  });
  live.applySnapshot(active);
  await flush();
  const [shown] = live.getScenes();
  assert.equal(shown.status, 'active');
  assert.equal(shown.entity, active.entities.at(-1));
  assert.equal(live.getState().bridge, 'active');

  // Superseded/failed scenes leave the list (the renderer disposes them).
  live.applySnapshot(snapshot({ revision: 7, last_event_id: 30, scene_summaries: [{ scene_id: 'scene_bridge_1', generation_id: 'gen_continuation', status: 'superseded' }] }));
  assert.deepEqual(live.getScenes(), []);
});

test('client-result retry sends the identical body; no duplicate readiness posts', async () => {
  const { harness, live } = start();
  live.reportSceneResult('scene_bridge_1', { status: 'ready', error_code: null });
  live.reportSceneResult('scene_bridge_1', { status: 'failed', error_code: 'RENDER_FAILED' }); // first result wins
  assert.equal(harness.results.length, 1);
  const body = harness.results[0].body;
  assert.deepEqual(Object.keys(body).sort(), ['client_id', 'command_id', 'error_code', 'generation_id', 'status']);
  assert.equal(body.generation_id, 'gen_continuation');
  assert.equal(body.status, 'ready');
  assert.match(body.command_id, /^sr_[0-9a-f]{20}$/);
  assert.equal(body.client_id, live.clientId);

  harness.results[0].reply.reject(new TypeError('network'));
  await flush();
  harness.advance(500);
  assert.equal(harness.results.length, 2);
  assert.deepEqual(harness.results[1].body, body);
  harness.results[1].reply.reject(new ApiError(503, 'STORE_UNAVAILABLE', 'retry'));
  await flush();
  harness.advance(1000);
  assert.deepEqual(harness.results[2].body, body);
  harness.results[2].reply.resolve({ command_id: body.command_id, status: 'accepted', scene_id: 'scene_bridge_1', revision: 6, movement_seq: 4, movement: null, rejection: null });
  await flush();
  live.reportSceneResult('scene_bridge_1', { status: 'ready', error_code: null });
  harness.advance(60_000);
  assert.equal(harness.results.length, 3);

  // A reload in the same tab (same storage) re-sends the identical stored body, never a second one.
  const reloaded = new LiveSession(fixture.snapshot.session_id, harness.env);
  reloaded.applySnapshot(snapshot());
  assert.equal(reloaded.clientId, live.clientId);
  reloaded.reportSceneResult('scene_bridge_1', { status: 'ready', error_code: null });
  assert.deepEqual(harness.results[3].body, body);

  // Nothing is acknowledged for active scenes or unknown scenes.
  const other = start(snapshot({ scene_summaries: [{ scene_id: 'scene_bridge_1', generation_id: 'gen_continuation', status: 'active' }] }));
  other.live.reportSceneResult('scene_bridge_1', { status: 'ready', error_code: null });
  other.live.reportSceneResult('scene_missing', { status: 'ready', error_code: null });
  assert.equal(other.harness.results.length, 0);
});

test('retries stop when the scene is no longer pending, and graphics failure reports an allowlisted code', async () => {
  const { harness, live } = start();
  live.graphicsUnavailable();
  assert.deepEqual(harness.results.map(item => [item.body.status, item.body.error_code]), [['failed', 'WEBGL_UNAVAILABLE']]);
  harness.results[0].reply.reject(new TypeError('network'));
  live.applySnapshot(snapshot({ revision: 6, scene_summaries: [{ scene_id: 'scene_bridge_1', generation_id: 'gen_continuation', status: 'superseded' }] }));
  await flush();
  harness.advance(60_000);
  assert.equal(harness.results.length, 1);
});

test('motion presentation follows server plans and stays out of walls', () => {
  const view = liveView(snapshot(), [1.5, 0, 5], { tick: 0, notice: null, events: [] });
  const closedGate = { ...view, gateOpen: false };
  const north: Movement = {
    mode: 'direction', movement_seq: 5, command_id: 'c', origin: [1.5, 0, 5], direction: [0, 1], speed_mps: 2.5,
    started_at: '2026-12-05T10:00:40Z', expires_at: '2026-12-05T10:00:40.250Z',
  };
  const base = { movementSeq: 5, movement: north, position: [1.5, 0, 5] as [number, number, number], serverAt: T0 };
  const blocked = projectPosition(base, T0 + 250, closedGate);
  assert.ok(blocked[2] < 6 - 0.22 + 1e-6, `closed gate blocks presentation at ${blocked}`);
  const open = projectPosition(base, T0 + 250, { ...view, gateOpen: true });
  assert.ok(Math.abs(open[2] - (5 + 2.5 * 0.25)) < 1e-6, `open gate: ${open}`);
  assert.deepEqual(projectPosition({ ...base, movement: null }, T0 + 999, view), [1.5, 0, 5]);
  // A server snapshot of a pending scene keeps the bridge unwalkable in the shared view.
  assert.equal(liveView(snapshot(), [11.5, 2, 12.5], { tick: 0, notice: null, events: [] }).bridge, 'absent');
});
