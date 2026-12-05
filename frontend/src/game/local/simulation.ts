import { canReach, canTraverse, findPath, surfaceHeight, sweepMove } from './navigation.ts';
import { SCENARIO, type ScenarioEntity } from './scenario.ts';
import type { Action, Cell, EntityId, Intent, LocalCommand, LocalState, Receipt, RejectCode, Vec3 } from './types.ts';

const { rules, entities } = SCENARIO;
const distancePerTick = rules.playerSpeed * rules.stepSeconds;
const directionLifetime = 15;
const { bridgePreparationTicks } = rules;
const invalidAction = 'That action is unavailable for this target.';
const idleMotion: LocalState['motion'] = { direction: [0, 0], expiresAtTick: 0, path: [], pendingUse: null };

function event(state: LocalState, type: string, text: string): LocalState {
  return {
    ...state,
    revision: state.revision + Number(type !== 'command.rejected'),
    notice: text,
    nextEventId: state.nextEventId + 1,
    events: [...state.events, { id: state.nextEventId, tick: state.tick, type, text }].slice(-rules.maxEvents),
  };
}

function reject(state: LocalState, reason: string): LocalState {
  return event(state, 'command.rejected', reason);
}

function entityFor(entityId: EntityId, action: Action): ScenarioEntity | undefined {
  return entities.find(entity => entity.id === entityId && entity.actions.includes(action));
}

function validateIntent(intent: Intent): Intent | null {
  switch (intent?.type) {
    case 'direction':
      return Number.isFinite(intent.x) && Number.isFinite(intent.z)
        ? { type: intent.type, x: intent.x, z: intent.z } : null;
    case 'destination': {
      const { point } = intent;
      if (!Array.isArray(point) || point.length !== 3) return null;
      const [x, y, z] = point;
      return [x, y, z].every(Number.isFinite) ? { type: intent.type, point: [x, y, z] } : null;
    }
    case 'use':
      return entityFor(intent.entityId, intent.action)
        ? { type: intent.type, entityId: intent.entityId, action: intent.action } : null;
    case 'cancel':
    case 'suspend-input':
    case 'rehearse-bridge':
      return { type: intent.type };
    default:
      return null;
  }
}

function canUse(state: LocalState, from: Vec3, entity: ScenarioEntity): boolean {
  const [x, y, z] = entity.position;
  return withinRange(from, entity) && canReach(from, [x, y, z], state, entity.id);
}

function withinRange([x, y, z]: Vec3, entity: ScenarioEntity): boolean {
  const [tx, ty, tz] = entity.position;
  return Math.abs(y - ty) <= rules.interactionHeightDelta
    && Math.hypot(x - tx, y - ty, z - tz) <= rules.interactionDistance;
}

function groundDistance(a: Vec3, b: Vec3): number {
  return Math.hypot(a[0] - b[0], a[2] - b[2]);
}

function approachPath(state: LocalState, entity: ScenarioEntity): Vec3[] | null {
  const [tx, , tz] = entity.position;
  const radius = rules.interactionDistance;
  const candidates: Cell[] = [];
  for (let x = Math.ceil(tx - radius - 0.5) + 0.5; x <= tx + radius; x++) {
    for (let z = Math.ceil(tz - radius - 0.5) + 0.5; z <= tz + radius; z++) {
      candidates.push([x, z]);
    }
  }
  const footprint = SCENARIO.solidFootprints.find(solid => solid.id === entity.id);
  if (footprint) {
    // Leave a centimetre beyond radius contact when approaching a solid face.
    const offset = rules.playerRadius + 0.01;
    candidates.push(
      [footprint.x[0] - offset, tz], [footprint.x[1] + offset, tz],
      [tx, footprint.z[0] - offset], [tx, footprint.z[1] + offset],
    );
  }
  candidates.sort(([ax, az], [bx, bz]) => ax - bx || az - bz);

  let closest: Vec3[] | null = null;
  let best = Infinity;
  for (const [x, z] of candidates) {
    const y = surfaceHeight(x, z, state.bridge === 'active');
    if (y === null || !canUse(state, [x, y, z], entity)) continue;
    const path = findPath(state.player.position, [x, y, z], state);
    if (!path) continue;
    const length = path.reduce((total, point, index) =>
      total + groundDistance(index === 0 ? state.player.position : path[index - 1], point), 0);
    if (length < best - 1e-9) {
      best = length;
      closest = path;
    }
  }
  return closest;
}

function interaction(state: LocalState, entityId: EntityId, action: Action, allowsApproach: boolean):
  { code: RejectCode; reason: string } | { approach: Vec3[] | null } {
  const entity = entityFor(entityId, action);
  if (!entity) return { code: 'INVALID', reason: invalidAction };
  if (entityId === 'seal_1' && (state.sealOwned || state.player.inventory.includes(entityId))) {
    return { code: 'UNAVAILABLE', reason: 'The royal seal has already been collected.' };
  }

  const { position } = state.player;
  if (withinRange(position, entity)) {
    if (!canUse(state, position, entity)) return { code: 'OUT_OF_REACH', reason: 'The way to this target is blocked.' };
    if (action === 'toggle' && state.gateOpen && !canTraverse(position, position, { ...state, gateOpen: false })) {
      return { code: 'GATE_OCCUPIED', reason: 'Step away from the gate before closing it.' };
    }
    return { approach: null };
  }
  if (!allowsApproach) return { code: 'OUT_OF_REACH', reason: 'This target is out of reach.' };
  const approach = approachPath(state, entity);
  return approach ? { approach } : { code: 'UNREACHABLE', reason: 'There is no reachable approach to this target.' };
}

export function interactionStatus(state: LocalState, entityId: EntityId, action: Action, allowsApproach = true):
  { enabled: boolean; reason: string | null; approach: Vec3[] | null } {
  const result = interaction(state, entityId, action, allowsApproach);
  return 'code' in result
    ? { enabled: false, reason: result.reason, approach: null }
    : { enabled: true, reason: null, approach: result.approach };
}

const inspectionText: Record<EntityId, string> = {
  dragon_1: 'The dragon guards the upper stairs.',
  bell_1: 'The courtyard bell can draw the dragon’s attention.',
  gate_1: 'The old gate opens onto a narrow side ramp.',
  seal_1: 'The royal seal rests on a stone plinth.',
};

function performUse(state: LocalState, entityId: EntityId, action: Action): LocalState {
  switch (action) {
    case 'inspect':
      return event(state, 'interaction.inspected', inspectionText[entityId]);
    case 'ring':
      return rules.canHear && state.dragon !== 'distracted'
        ? event({ ...state, dragon: 'distracted' }, 'dragon.distracted', 'The bell distracts the dragon. The main stairs are clear.')
        : { ...state, notice: 'The bell rings.' };
    case 'toggle':
      return state.gateOpen
        ? event({ ...state, gateOpen: false }, 'gate.closed', 'The side gate closes.')
        : event({ ...state, gateOpen: true }, 'gate.opened', 'The side gate opens.');
    case 'pickup':
      return event({
        ...state,
        sealOwned: true,
        objective: 'explore',
        player: { ...state.player, inventory: [...state.player.inventory, entityId] },
      }, 'seal.collected', 'The royal seal is recovered.');
  }
}

function clampDirection(value: number): number {
  return Math.max(-1, Math.min(1, value));
}

function applyIntent(state: LocalState, intent: Intent): { state: LocalState; code?: RejectCode } {
  switch (intent.type) {
    case 'direction': {
      const x = clampDirection(intent.x);
      const z = clampDirection(intent.z);
      const magnitude = Math.max(Math.abs(x), Math.abs(z));
      // A neutral update releases held keys without interrupting a route.
      if (magnitude === 0) return { state: { ...state, motion: { ...state.motion, direction: [0, 0], expiresAtTick: 0 } } };
      const dx = x / magnitude;
      const dz = z / magnitude;
      const length = Math.hypot(dx, dz);
      const motion: LocalState['motion'] = {
        ...idleMotion,
        direction: [dx / length, dz / length],
        expiresAtTick: state.tick + directionLifetime,
      };
      return { state: { ...state, motion } };
    }
    case 'destination': {
      const path = findPath(state.player.position, intent.point, state);
      const stopped = { ...state, motion: idleMotion };
      return path
        ? { state: { ...stopped, motion: { ...idleMotion, path } } }
        : { state: reject(stopped, 'That destination is unreachable.'), code: 'UNREACHABLE' };
    }
    case 'use': {
      const stopped = { ...state, motion: idleMotion };
      const result = interaction(state, intent.entityId, intent.action, true);
      if ('code' in result) return { state: reject(stopped, result.reason), code: result.code };
      return { state: result.approach
        ? { ...stopped, motion: { ...idleMotion, path: result.approach, pendingUse: { entityId: intent.entityId, action: intent.action } } }
        : performUse(stopped, intent.entityId, intent.action) };
    }
    case 'cancel':
      return { state: { ...state, motion: idleMotion } };
    case 'suspend-input':
      return { state: { ...state, motion: state.motion.pendingUse
        ? idleMotion : { ...idleMotion, path: state.motion.path } } };
    case 'rehearse-bridge':
      if (!state.sealOwned) {
        return { state: reject(state, 'Recover the royal seal to preview the scripted bridge.'), code: 'UNAVAILABLE' };
      }
      if (state.bridge !== 'absent') return { state };
      return { state: event({
        ...state, bridge: 'preparing', bridgeReadyTick: state.tick + bridgePreparationTicks,
      }, 'bridge.requested', 'Preparing the scripted bridge.') };
  }
}

function sameIntent(a: Intent, b: Intent): boolean {
  switch (a.type) {
    case 'direction': return b.type === a.type && a.x === b.x && a.z === b.z;
    case 'destination': return b.type === a.type && a.point.every((value, index) => value === b.point[index]);
    case 'use': return b.type === a.type && a.entityId === b.entityId && a.action === b.action;
    default: return a.type === b.type;
  }
}

export function applyCommand(state: LocalState, command: LocalCommand): { state: LocalState; receipt: Receipt } {
  const id = typeof command?.id === 'string' ? command.id : '';
  if (typeof command?.runId !== 'string' || !command.runId.trim() || !id.trim()) {
    return { state, receipt: { id, status: 'rejected', code: 'INVALID' } };
  }
  if (command.runId !== state.runId) return { state, receipt: { id, status: 'rejected', code: 'WRONG_RUN' } };

  if (!Number.isSafeInteger(command.sequence) || command.sequence < 0) {
    return { state, receipt: { id, status: 'rejected', code: 'INVALID' } };
  }
  const intent = validateIntent(command.intent);
  if (!intent) {
    return {
      state: command.intent?.type === 'use' ? reject(state, invalidAction) : state,
      receipt: { id, status: 'rejected', code: 'INVALID' },
    };
  }
  const cached = state.receipts.find(entry => entry.command.id === id);
  if (cached) {
    return { state, receipt: cached.command.sequence === command.sequence && sameIntent(cached.command.intent, intent)
      ? { ...cached.receipt, status: 'duplicate' }
      : { id, status: 'rejected', code: 'ID_REUSED' } };
  }
  if (command.sequence <= state.lastSequence) return { state, receipt: { id, status: 'rejected', code: 'STALE_INPUT' } };

  const result = applyIntent({ ...state, notice: null }, intent);
  const receipt: Receipt = result.code
    ? { id, status: 'rejected', code: result.code }
    : { id, status: 'accepted' };
  return {
    receipt,
    state: {
      ...result.state,
      lastSequence: command.sequence,
      receipts: [...state.receipts, { command: { runId: state.runId, id, sequence: command.sequence, intent }, receipt }]
        .slice(-rules.maxReceipts),
    },
  };
}

function updateEncounters(state: LocalState, from: Vec3): LocalState {
  const [x, , z] = state.player.position;
  const { gateEdge, guardEdge } = rules;
  let next = state;
  if (!next.sideEntered && next.gateOpen && from[2] < gateEdge.z && z >= gateEdge.z
    && x >= gateEdge.x[0] && x < gateEdge.x[1]) {
    next = event({ ...next, sideEntered: true }, 'route.side_entered', 'You discovered the side passage.');
  }
  if (next.dragon === 'distracted') return next;

  const distance = Math.hypot(Math.max(guardEdge.x[0] - x, 0, x - guardEdge.x[1]), z - guardEdge.z);
  const onMainStairs = x >= guardEdge.x[0] && x < guardEdge.x[1] && z < guardEdge.z;
  if (next.dragon === 'idle' && onMainStairs && distance <= rules.alertDistance) {
    return event({ ...next, dragon: 'alert' }, 'dragon.alerted', 'The dragon has noticed you on the main stairs.');
  }
  return next.dragon === 'alert' && distance > rules.retreatDistance ? { ...next, dragon: 'idle', revision: next.revision + 1 } : next;
}

function step(state: LocalState): LocalState {
  let { position } = state.player;
  let motion = state.motion;
  if (state.tick < motion.expiresAtTick) {
    const [x, z] = motion.direction;
    position = sweepMove(position, x * distancePerTick, z * distancePerTick, state);
    if (state.tick + 1 === motion.expiresAtTick) motion = idleMotion;
  }

  let remaining = distancePerTick;
  while (remaining > 0 && motion.path.length > 0) {
    const waypoint = motion.path[0];
    const distance = groundDistance(position, waypoint);
    const arrives = distance <= remaining + 1e-9;
    if (arrives && canTraverse(position, waypoint, state)) {
      position = waypoint;
      remaining -= distance;
      motion = { ...motion, path: motion.path.slice(1) };
      continue;
    }
    const scale = Math.min(1, remaining / distance);
    const next = sweepMove(position, (waypoint[0] - position[0]) * scale, (waypoint[2] - position[2]) * scale, state);
    if (next === position) motion = idleMotion;
    position = next;
    break;
  }

  let next = updateEncounters({ ...state, tick: state.tick + 1, motion, player: { ...state.player, position } }, state.player.position);
  if (motion.pendingUse && motion.path.length === 0) {
    const { entityId, action } = motion.pendingUse;
    next = { ...next, motion: idleMotion };
    const result = interaction(next, entityId, action, false);
    next = 'code' in result ? reject(next, result.reason) : performUse(next, entityId, action);
  }
  if (next.bridgeReadyTick !== null && next.tick >= next.bridgeReadyTick) {
    next = event({ ...next, bridge: 'active', bridgeReadyTick: null, objective: 'cross' },
      'bridge.activated', 'The scripted bridge is open.');
  }
  const [arrivalX, arrivalZ] = rules.arrivalCell;
  if (next.objective === 'cross' && Math.floor(position[0]) === arrivalX && Math.floor(position[2]) === arrivalZ) {
    next = event({ ...next, objective: 'complete' }, 'objective.completed', 'You reached the far landing.');
  }
  return next;
}

export function advance(state: LocalState, ticks: number): LocalState {
  if (!Number.isInteger(ticks) || ticks < 0 || ticks > 600) throw new RangeError('Ticks must be an integer from 0 to 600.');
  for (let tick = 0; tick < ticks; tick++) state = step(state);
  return state;
}
