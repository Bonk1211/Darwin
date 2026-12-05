/**
 * Live (contract v3) game session: the one client-side owner of input commands, motion presentation,
 * scene records and scene readiness for a backend session. No React; time, timers, storage and the
 * HTTP client are injected so the behaviour is unit-tested.
 *
 * Authority: the server snapshot/receipts decide position, facts, navigation and inventory. The
 * client only *presents* motion between authoritative updates (interpolating the server's own
 * movement plan) and never uploads local saves or decides success. Pending scenes never change
 * navigation; readiness posts are rendering evidence the server rechecks.
 */
import type {
  CommandReceipt, EngineEvent, Entity, GenerationRecord, InputCommand, Movement, SceneClientResult, SceneRecord,
  SceneStatus, Vec3, WorldSnapshot,
} from '../../../contracts/types.ts';
import { surfaceHeight, sweepMove } from '../game/local/navigation.ts';
import { SCENARIO } from '../game/local/scenario.ts';
import type { Action, EntityId, Intent, LocalState } from '../game/local/types.ts';
import type { SceneResult } from '../game/sceneRecipes.ts';

export interface LiveApi {
  command(session: string, body: InputCommand): Promise<CommandReceipt>;
  scene(session: string, scene: string, signal?: AbortSignal): Promise<SceneRecord>;
  generation(session: string, generation: string, signal?: AbortSignal): Promise<GenerationRecord>;
  sceneClientResult(session: string, scene: string, body: SceneClientResult): Promise<CommandReceipt>;
}

export interface LiveEnvironment {
  api: LiveApi;
  /** Client wall clock, ms. */
  now(): number;
  setTimer(callback: () => void, ms: number): unknown;
  clearTimer(handle: unknown): void;
  /** Per-frame callback for motion presentation; omit in tests and call `frame()` directly. */
  requestFrame?(callback: () => void): unknown;
  cancelFrame?(handle: unknown): void;
  storage?: Pick<Storage, 'getItem' | 'setItem'> | null;
  /** Hex characters from a CSPRNG. */
  randomHex(length: number): string;
  /** Ask the runtime for a fresh authoritative snapshot (coalesced by the caller). */
  requestRefresh(): void;
}

/** LocalState-shaped view consumed by the shared scene/HUD components, plus live-only labels. */
export interface GameView extends LocalState {
  objectiveText?: string | null;
}

export interface LiveScene {
  readonly sceneId: string;
  readonly generationId: string;
  readonly status: SceneStatus;
  /** Raw server record: validated by the renderer before any allocation. */
  readonly record: unknown;
  /** Entity placement source: the snapshot entity (active) or the selected candidate's entity (pending). */
  readonly entity: Entity | null;
}

type InputDraft = Pick<InputCommand, 'type' | 'payload'> & { type: InputCommand['type'] };

export const INPUT_RETRY_DELAYS_MS = [250, 500, 1000] as const;
export const SCENE_RESULT_RETRY_DELAYS_MS = [500, 1000, 2000, 4000, 8000] as const;
const RECONCILE_MARGIN_MS = 150;
const TICK_HZ = 60;
const MAX_PRESENTED_TICKS = 120;
const LOCAL_IDS = new Set<string>(SCENARIO.entities.map(entity => entity.id));
const CLIENT_ID_KEY = 'darwin.clientId';

/** Network failures, timeouts, 5xx and 429 may or may not have committed: retry the same body. */
export function isUncertain(error: unknown): boolean {
  if (error && typeof error === 'object' && 'status' in error && typeof (error as { status: unknown }).status === 'number') {
    const status = (error as { status: number }).status;
    return status >= 500 || status === 429 || status === 408;
  }
  return true; // fetch TypeError, abort/timeout, unparsable response
}

export interface MotionBase {
  movementSeq: number;
  movement: Movement | null;
  /** Authoritative position at `serverAt` (used when there is no movement). */
  position: Vec3;
  serverAt: number;
}

function slide(position: Vec3, dx: number, dz: number, view: LocalState): Vec3 {
  const target: Vec3 = [position[0] + dx, position[1], position[2] + dz];
  const full = sweepMove(position, dx, dz, view);
  if (Math.hypot(full[0] - target[0], full[2] - target[2]) < 1e-9) return full;
  const alongX = sweepMove(position, dx, 0, view);
  if (Math.abs(alongX[0] - target[0]) < 1e-9 && dx !== 0) return alongX;
  const alongZ = sweepMove(position, 0, dz, view);
  if (Math.abs(alongZ[2] - target[2]) < 1e-9 && dz !== 0) return alongZ;
  return full;
}

function onSurface(point: Vec3, bridgeActive: boolean): Vec3 {
  const height = surfaceHeight(point[0], point[2], bridgeActive);
  return height === null ? point : [point[0], height, point[2]];
}

/** Presentation only: where the server's movement plan puts the player at `serverNow` (ms). */
export function projectPosition(motion: MotionBase, serverNow: number, view: LocalState): Vec3 {
  const movement = motion.movement;
  if (!movement) return motion.position;
  const bridgeActive = view.bridge === 'active';
  const start = Date.parse(movement.started_at);
  if (movement.mode === 'route') {
    const end = Date.parse(movement.arrives_at);
    const path = movement.path;
    if (serverNow >= end) return onSurface(path[path.length - 1], bridgeActive);
    let remaining = movement.speed_mps * Math.max(0, serverNow - start) / 1000;
    for (let index = 1; index < path.length; index++) {
      const a = path[index - 1];
      const b = path[index];
      const length = Math.hypot(b[0] - a[0], b[2] - a[2]);
      if (remaining <= length) {
        const t = length === 0 ? 0 : remaining / length;
        const point: Vec3 = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
        return onSurface(point, bridgeActive);
      }
      remaining -= length;
    }
    return onSurface(path[path.length - 1], bridgeActive);
  }
  const end = Date.parse(movement.expires_at);
  const lastTick = Math.floor((end - start) * TICK_HZ / 1000);
  const ticks = Math.min(lastTick, MAX_PRESENTED_TICKS, Math.max(0, Math.floor((Math.min(serverNow, end) - start) * TICK_HZ / 1000)));
  const step = movement.speed_mps / TICK_HZ;
  let position = onSurface(movement.origin, bridgeActive);
  for (let tick = 0; tick < ticks; tick++) {
    position = slide(position, movement.direction[0] * step, movement.direction[1] * step, view);
  }
  return position;
}

function movementEnd(movement: Movement): number {
  return Date.parse(movement.mode === 'route' ? movement.arrives_at : movement.expires_at);
}

function eventText(event: EngineEvent): string | null {
  switch (event.type) {
    case 'outcome.committed': return event.payload.detail;
    case 'command.rejected': return event.payload.message;
    case 'objective.completed': return 'Objective completed.';
    case 'scene.prepared': return 'Something new is being prepared in the ruins…';
    case 'scene.failed': return 'The new route could not be prepared; the ruins stay as they are.';
    case 'scene.activated': return event.payload.scene_id ? 'A new route has opened.' : 'The ruins have shifted.';
    default: return null;
  }
}

function objectiveOf(snapshot: WorldSnapshot, sealOwned: boolean): LocalState['objective'] {
  switch (snapshot.active_objective?.objective_id) {
    case 'retrieve_seal': return 'retrieve';
    case 'reach_far_landing': return 'cross';
    default: return sealOwned ? 'explore' : 'retrieve';
  }
}

/** Pure projection of an authoritative snapshot onto the shared LocalState-shaped view. */
export function liveView(snapshot: WorldSnapshot, position: Vec3, extra: {
  tick: number; notice: string | null; events: LocalState['events'];
  /** The newest movement plan (a receipt may be newer than the snapshot). Defaults to the snapshot's. */
  movement?: Movement | null;
}): GameView {
  const facts = snapshot.facts;
  const sealOwned = facts['seal.owner'] === snapshot.player.entity_id;
  const movement = extra.movement === undefined ? snapshot.movement : extra.movement;
  let pendingUse: LocalState['motion']['pendingUse'] = null;
  if (movement?.mode === 'route' && movement.pending_interaction && LOCAL_IDS.has(movement.pending_interaction.entity_id)) {
    const { entity_id: entityId, interaction_id: interactionId } = movement.pending_interaction;
    const type = snapshot.entities.find(entity => entity.entity_id === entityId)?.interactions
      .find(interaction => interaction.interaction_id === interactionId)?.type;
    if (type && type !== 'place') pendingUse = { entityId: entityId as EntityId, action: type as Action };
  }
  return {
    version: 1,
    scenarioId: 'ruin_v1',
    runId: snapshot.session_id,
    tick: extra.tick,
    lastSequence: snapshot.last_input_seq,
    revision: snapshot.revision,
    player: { position, inventory: [...snapshot.player.inventory] },
    gateOpen: facts['gate.open'] === true,
    dragon: facts['dragon.distracted'] === true ? 'distracted' : facts['dragon.alert'] === true ? 'alert' : 'idle',
    sealOwned,
    sideEntered: facts['route.side_entered'] === true,
    objective: objectiveOf(snapshot, sealOwned),
    motion: { direction: [0, 0], expiresAtTick: 0, path: movement?.mode === 'route' ? movement.path : [], pendingUse },
    // Only the server's committed fact makes the bridge walkable or visible; pending preparation is not playable.
    bridge: facts['bridge.active'] === true ? 'active' : 'absent',
    bridgeReadyTick: null,
    events: extra.events,
    nextEventId: (extra.events.at(-1)?.id ?? 0) + 1,
    receipts: [],
    notice: extra.notice,
    objectiveText: snapshot.active_objective?.description
      ?? (sealOwned ? 'Seal recovered — explore the ruins' : 'Explore the ruins'),
  };
}

interface StoredResult { body: SceneClientResult; }
interface ResultDelivery { body: SceneClientResult; state: 'sending' | 'retrying' | 'delivered' | 'abandoned'; attempts: number }

export class LiveSession {
  readonly kind = 'live' as const;
  readonly session: string;
  private readonly env: LiveEnvironment;
  private readonly nonce: string;
  readonly clientId: string;
  private listeners = new Set<() => void>();
  private disposed = false;

  private snapshot: WorldSnapshot | null = null;
  private motion: MotionBase | null = null;
  private clockOffset = 0;
  private hasOffset = false;
  private view: GameView | null = null;
  private tick = 0;
  private notice: string | null = null;
  private texts: LocalState['events'] = [];
  private frameHandle: unknown = null;
  private reconcileTimer: unknown = null;

  // Input ordering.
  private nextSeq = 1;
  private queue: InputDraft[] = [];
  private inFlight = false;
  private retryTimer: unknown = null;
  /** Every input command body sent (in order), for diagnostics/tests. */
  readonly sentInputs: InputCommand[] = [];

  // Scenes.
  private sceneRecords = new Map<string, SceneRecord>();
  private sceneFetches = new Set<string>();
  private generations = new Map<string, GenerationRecord>();
  private generationFetches = new Set<string>();
  private scenes: readonly LiveScene[] = [];
  private results = new Map<string, ResultDelivery>();
  /** Every client-result POST (scene ID and body), for diagnostics/tests. */
  readonly sentResults: { sceneId: string; body: SceneClientResult }[] = [];

  constructor(session: string, env: LiveEnvironment) {
    this.session = session;
    this.env = env;
    this.nonce = env.randomHex(12);
    this.clientId = this.loadClientId();
  }

  // ---------------------------------------------------------------- subscription (GameDriver)

  subscribe = (listener: () => void): (() => void) => {
    if (!this.disposed) this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  };

  getState = (): GameView => {
    if (!this.view) throw new Error('Live session has no snapshot yet.');
    return this.view;
  };

  hasState(): boolean {
    return this.view !== null;
  }

  getScenes = (): readonly LiveScene[] => this.scenes;

  dispose(): void {
    this.disposed = true;
    this.listeners.clear();
    if (this.frameHandle !== null) this.env.cancelFrame?.(this.frameHandle);
    this.env.clearTimer(this.reconcileTimer);
    this.env.clearTimer(this.retryTimer);
    for (const entry of this.results.values()) if (entry.state === 'retrying') entry.state = 'abandoned';
  }

  private emit(): void {
    for (const listener of [...this.listeners]) listener();
  }

  private serverNow(): number {
    return this.env.now() + this.clockOffset;
  }

  // ---------------------------------------------------------------- authoritative updates

  /** Accept an authoritative snapshot (from GET/refresh/recovery). Older movement plans never win. */
  applySnapshot(next: WorldSnapshot): void {
    if (this.disposed || next.session_id !== this.session) return;
    const current = this.snapshot;
    if (current && (next.revision < current.revision
        || (next.revision === current.revision && next.last_event_id < current.last_event_id))) return;
    this.snapshot = next;
    const serverAt = Date.parse(next.simulated_at);
    // simulated_at is a lower bound on the server clock when the response arrives (older reads and
    // latency only make it earlier), so keep the largest estimate of server-minus-client time.
    if (Number.isFinite(serverAt)) {
      const offset = serverAt - this.env.now();
      this.clockOffset = this.hasOffset ? Math.max(this.clockOffset, offset) : offset;
      this.hasOffset = true;
    }
    this.nextSeq = Math.max(this.nextSeq, next.last_input_seq + 1);
    if (!this.motion || next.movement_seq >= this.motion.movementSeq) {
      this.setMotion({ movementSeq: next.movement_seq, movement: next.movement, position: next.player.position, serverAt });
    }
    this.syncScenes(true);
    this.rebuild(true);
  }

  /** Text feedback from persisted events (the snapshot refresh itself is triggered by the runtime). */
  applyEvent(event: EngineEvent): void {
    if (this.disposed || event.session_id !== this.session) return;
    const text = eventText(event);
    if (!text || this.texts.some(item => item.id === event.event_id)) return;
    this.texts = [...this.texts, { id: event.event_id, tick: this.tick, type: event.type, text }]
      .sort((a, b) => a.id - b.id).slice(-20);
    if (event.type === 'command.rejected') this.notice = text;
    this.rebuild(true);
  }

  private applyReceipt(receipt: CommandReceipt): void {
    if (this.disposed) return;
    if (receipt.status === 'rejected' && receipt.rejection) {
      this.notice = receipt.rejection.message;
      if (receipt.rejection.code === 'STALE_INPUT') this.env.requestRefresh();
    } else if (receipt.status === 'accepted') {
      this.notice = null;
    }
    if (this.motion && receipt.movement_seq > this.motion.movementSeq) {
      const position = this.presentedPosition();
      this.setMotion({ movementSeq: receipt.movement_seq, movement: receipt.movement, position, serverAt: this.serverNow() });
      // A stop's final position is the server's: fetch it rather than guess.
      if (receipt.movement === null) this.env.requestRefresh();
    }
    if (this.snapshot && receipt.revision > this.snapshot.revision) this.env.requestRefresh();
    this.rebuild(true);
  }

  private setMotion(motion: MotionBase): void {
    this.motion = motion;
    this.env.clearTimer(this.reconcileTimer);
    this.reconcileTimer = null;
    const movement = motion.movement;
    if (!movement) return;
    const seq = motion.movementSeq;
    const delay = Math.max(0, movementEnd(movement) - this.serverNow()) + RECONCILE_MARGIN_MS;
    // Movement that settles without events produces no SSE: reconcile once at its predicted end.
    this.reconcileTimer = this.env.setTimer(() => {
      if (!this.disposed && this.motion?.movementSeq === seq) this.env.requestRefresh();
    }, delay);
    this.startFrames();
  }

  private presentedPosition(): Vec3 {
    if (!this.motion || !this.view) return this.snapshot?.player.position ?? [...SCENARIO.spawn];
    return projectPosition(this.motion, this.serverNow(), this.view);
  }

  private rebuild(force: boolean): void {
    if (!this.snapshot) return;
    const base = this.view ?? liveView(this.snapshot, this.snapshot.player.position, { tick: 0, notice: null, events: [] });
    const position = this.motion ? projectPosition(this.motion, this.serverNow(), base) : this.snapshot.player.position;
    const previous = this.view?.player.position;
    const moved = !previous || Math.hypot(previous[0] - position[0], previous[1] - position[1], previous[2] - position[2]) > 1e-6;
    if (!force && !moved) return;
    if (moved) this.tick++;
    this.view = liveView(this.snapshot, position, { tick: this.tick, notice: this.notice, events: this.texts, movement: this.motion?.movement });
    this.emit();
  }

  /** Advance motion presentation by one rendered frame. */
  frame(): void {
    this.frameHandle = null;
    if (this.disposed) return;
    this.rebuild(false);
    const movement = this.motion?.movement;
    if (movement && this.serverNow() <= movementEnd(movement) + 50) this.startFrames();
  }

  private startFrames(): void {
    if (this.frameHandle !== null || !this.env.requestFrame || this.disposed) return;
    this.frameHandle = this.env.requestFrame(() => this.frame());
  }

  // ---------------------------------------------------------------- input commands

  /** Map a shared game intent onto v3 input commands. Latest input wins. */
  send = (intent: Intent): void => {
    if (this.disposed || !this.snapshot) return;
    switch (intent.type) {
      case 'direction': {
        const { x, z } = intent;
        if (!Number.isFinite(x) || !Number.isFinite(z)) return;
        if (Math.hypot(x, z) < 1e-6) { this.enqueue({ type: 'stop', payload: {} }); return; }
        const clamp = (value: number) => Math.max(-1, Math.min(1, value));
        this.enqueue({ type: 'move_input', payload: { direction: [clamp(x), clamp(z)] } });
        return;
      }
      case 'destination': {
        const point = intent.point;
        if (!point.every(value => Number.isFinite(value) && Math.abs(value) <= 1000)) return;
        this.enqueue({ type: 'move_to', payload: { destination: [point[0], point[1], point[2]] } });
        return;
      }
      case 'use': {
        const interaction = this.snapshot.entities.find(entity => entity.entity_id === intent.entityId)
          ?.interactions.find(item => item.type === intent.action);
        if (!interaction) {
          this.notice = 'That object cannot be used right now.';
          this.rebuild(true);
          return;
        }
        // Approach-before-use is the server's job: it routes to a valid use position and rechecks on arrival.
        this.enqueue({ type: 'interact', payload: { entity_id: interaction.entity_id, interaction_id: interaction.interaction_id, approach: true } });
        return;
      }
      case 'cancel':
        this.enqueue({ type: 'stop', payload: {} });
        return;
      case 'suspend-input':
        // Blur / Inspect / hidden tab: release motion, but don't spam stops while standing still.
        if (this.motion?.movement || this.queue.some(item => item.type !== 'stop')) this.enqueue({ type: 'stop', payload: {} });
        return;
      case 'rehearse-bridge':
        return; // The scripted continuation exists only in the labelled local simulator.
    }
  };

  private enqueue(draft: InputDraft): void {
    const last = this.queue.at(-1);
    // Coalesce: a newer held-direction or stop replaces a queued direction/stop that was never sent.
    if (last && (draft.type === 'move_input' || draft.type === 'stop') && (last.type === 'move_input' || last.type === 'stop')) {
      this.queue[this.queue.length - 1] = draft;
    } else {
      this.queue.push(draft);
    }
    this.pump();
  }

  private pump(): void {
    if (this.inFlight || this.disposed) return;
    const draft = this.queue.shift();
    if (!draft) return;
    const seq = this.nextSeq++;
    const body = { command_id: `in_${this.nonce}_${seq}`, input_seq: seq, type: draft.type, payload: draft.payload } as InputCommand;
    this.inFlight = true;
    this.deliverInput(body, 0);
  }

  private deliverInput(body: InputCommand, attempt: number): void {
    this.sentInputs.push(body);
    this.env.api.command(this.session, body).then(receipt => {
      this.inFlight = false;
      this.applyReceipt(receipt);
      this.pump();
    }, error => {
      if (this.disposed) return;
      const retryable = isUncertain(error) && attempt < INPUT_RETRY_DELAYS_MS.length;
      // A newer input supersedes an uncertain older one (latest wins); otherwise retry the same body.
      if (retryable && this.queue.length === 0) {
        this.retryTimer = this.env.setTimer(() => {
          if (this.disposed) return;
          if (this.queue.length) { this.inFlight = false; this.pump(); return; }
          this.deliverInput(body, attempt + 1);
        }, INPUT_RETRY_DELAYS_MS[attempt]);
        return;
      }
      this.inFlight = false;
      if (!isUncertain(error)) {
        this.notice = error instanceof Error ? error.message : 'The command was refused.';
        this.env.requestRefresh();
        this.rebuild(true);
      }
      this.pump();
    });
  }

  // ---------------------------------------------------------------- scenes

  /** Rebuild the renderable scene list. Fetches happen only for a new snapshot (`fetch`), never in a
   * fetch callback, so a record that disagrees with an older summary cannot cause a request loop. */
  private syncScenes(fetch: boolean): void {
    const snapshot = this.snapshot;
    if (!snapshot) return;
    const current = snapshot.scene_summaries.filter(summary => summary.status === 'awaiting_client' || summary.status === 'active');
    for (const summary of fetch ? current : []) {
      const record = this.sceneRecords.get(summary.scene_id);
      if ((!record || record.status !== summary.status) && !this.sceneFetches.has(summary.scene_id)) this.fetchScene(summary.scene_id);
    }
    const scenes: LiveScene[] = [];
    for (const summary of current) {
      const record = this.sceneRecords.get(summary.scene_id);
      if (!record) continue;
      const recipe = (record as { recipe?: { entity_id?: unknown; generation_id?: unknown; candidate_id?: unknown } }).recipe;
      let entity: Entity | null = null;
      if (summary.status === 'active') {
        entity = snapshot.entities.find(item => item.entity_id === recipe?.entity_id) ?? null;
      } else if (typeof recipe?.generation_id === 'string') {
        const generation = this.generations.get(recipe.generation_id);
        if (!generation && !this.generationFetches.has(recipe.generation_id)) this.fetchGeneration(recipe.generation_id);
        entity = generation?.candidates.find(candidate => candidate.candidate_id === recipe.candidate_id)
          ?.entities.find(item => item.entity_id === recipe.entity_id) ?? null;
        if (!generation) continue; // wait for the candidate's placement
      }
      // Status follows the summary only when the record agrees; a status change triggers a refetch above.
      if (record.status !== summary.status) {
        const previous = this.scenes.find(scene => scene.sceneId === summary.scene_id);
        if (previous) scenes.push(previous);
        continue;
      }
      scenes.push({ sceneId: summary.scene_id, generationId: summary.generation_id, status: summary.status, record, entity });
    }
    const same = scenes.length === this.scenes.length && scenes.every((scene, index) => {
      const old = this.scenes[index];
      return old.sceneId === scene.sceneId && old.status === scene.status && old.record === scene.record && old.entity === scene.entity;
    });
    if (!same) {
      this.scenes = scenes;
      this.emit();
    }
  }

  private fetchScene(sceneId: string): void {
    this.sceneFetches.add(sceneId);
    this.env.api.scene(this.session, sceneId).then(record => {
      this.sceneFetches.delete(sceneId);
      if (this.disposed) return;
      this.sceneRecords.set(sceneId, record);
      this.syncScenes(false);
    }, () => {
      this.sceneFetches.delete(sceneId);
      // Leave it pending: the next snapshot refresh retries the fetch; nothing is shown meanwhile.
    });
  }

  private fetchGeneration(generationId: string): void {
    this.generationFetches.add(generationId);
    this.env.api.generation(this.session, generationId).then(record => {
      this.generationFetches.delete(generationId);
      if (this.disposed) return;
      this.generations.set(generationId, record);
      this.syncScenes(false);
    }, () => { this.generationFetches.delete(generationId); });
  }

  private loadClientId(): string {
    try {
      const existing = this.env.storage?.getItem(CLIENT_ID_KEY);
      if (existing && /^[A-Za-z0-9_-]{1,40}$/.test(existing)) return existing;
    } catch { /* storage optional */ }
    const created = `client_${this.env.randomHex(16)}`;
    try { this.env.storage?.setItem(CLIENT_ID_KEY, created); } catch { /* storage optional */ }
    return created;
  }

  private resultKey(sceneId: string): string {
    return `darwin.sceneResult.${this.session}.${sceneId}`;
  }

  private storedResult(sceneId: string, generationId: string): SceneClientResult | null {
    try {
      const raw = this.env.storage?.getItem(this.resultKey(sceneId));
      if (!raw) return null;
      const stored = JSON.parse(raw) as StoredResult;
      const body = stored.body;
      if (body && body.generation_id === generationId && typeof body.command_id === 'string' && /^[A-Za-z0-9_-]{1,100}$/.test(body.command_id)
          && (body.status === 'ready' || body.status === 'failed')) return body;
    } catch { /* ignore malformed storage */ }
    return null;
  }

  /**
   * Report this browser's preparation result for a pending scene. The first result per scene wins;
   * its body (command_id, client_id, generation_id) is stored so uncertain deliveries and reloads
   * resend the identical body. Delivered results are never posted again.
   */
  reportSceneResult = (sceneId: string, result: SceneResult): void => {
    if (this.disposed) return;
    const existing = this.results.get(sceneId);
    if (existing) return;
    const summary = this.snapshot?.scene_summaries.find(item => item.scene_id === sceneId);
    if (!summary || summary.status !== 'awaiting_client') return; // nothing to acknowledge
    const body = this.storedResult(sceneId, summary.generation_id) ?? {
      command_id: `sr_${this.env.randomHex(20)}`, client_id: this.clientId, generation_id: summary.generation_id,
      status: result.status, error_code: result.error_code,
    } as SceneClientResult;
    try { this.env.storage?.setItem(this.resultKey(sceneId), JSON.stringify({ body })); } catch { /* optional */ }
    this.results.set(sceneId, { body, state: 'sending', attempts: 0 });
    this.deliverResult(sceneId);
  };

  /** GameDriver hook: WebGL could not start, so this browser cannot prepare pending scenes. */
  graphicsUnavailable = (): void => this.reportGraphicsUnavailable();

  /** WebGL could not start: pending scenes cannot be prepared by this browser. */
  reportGraphicsUnavailable(): void {
    for (const summary of this.snapshot?.scene_summaries ?? []) {
      if (summary.status === 'awaiting_client') this.reportSceneResult(summary.scene_id, { status: 'failed', error_code: 'WEBGL_UNAVAILABLE' });
    }
  }

  private deliverResult(sceneId: string): void {
    const entry = this.results.get(sceneId);
    if (!entry || this.disposed) return;
    entry.state = 'sending';
    entry.attempts++;
    this.sentResults.push({ sceneId, body: entry.body });
    this.env.api.sceneClientResult(this.session, sceneId, entry.body).then(() => {
      entry.state = 'delivered';
      this.env.requestRefresh();
    }, error => {
      if (this.disposed) return;
      const stillPending = this.snapshot?.scene_summaries.some(item => item.scene_id === sceneId && item.status === 'awaiting_client');
      if (isUncertain(error) && stillPending && entry.attempts <= SCENE_RESULT_RETRY_DELAYS_MS.length) {
        entry.state = 'retrying';
        this.env.setTimer(() => this.deliverResult(sceneId), SCENE_RESULT_RETRY_DELAYS_MS[entry.attempts - 1]);
        return;
      }
      entry.state = isUncertain(error) ? 'abandoned' : 'delivered';
      this.env.requestRefresh();
    });
  }
}

export function browserLiveEnvironment(api: LiveApi, requestRefresh: () => void): LiveEnvironment {
  let storage: Storage | null = null;
  try { storage = window.sessionStorage; } catch { storage = null; }
  return {
    api,
    now: () => Date.now(),
    setTimer: (callback, ms) => window.setTimeout(callback, ms),
    clearTimer: handle => window.clearTimeout(handle as number),
    requestFrame: callback => window.requestAnimationFrame(callback),
    cancelFrame: handle => window.cancelAnimationFrame(handle as number),
    storage,
    randomHex: length => Array.from(crypto.getRandomValues(new Uint8Array(Math.ceil(length / 2))),
      value => value.toString(16).padStart(2, '0')).join('').slice(0, length),
    requestRefresh,
  };
}
