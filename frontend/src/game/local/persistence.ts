import { canTraverse, findPath } from './navigation.ts';
import { SCENARIO } from './scenario.ts';
import type { Action, LocalState, Vec3 } from './types.ts';

export const LOCAL_STATE_KEY = 'darwin.local.ruin_v1';

const eventTypes = new Set([
  'gate.opened', 'gate.closed', 'dragon.alerted', 'dragon.distracted', 'seal.collected',
  'route.side_entered', 'bridge.requested', 'bridge.activated', 'objective.completed',
  'interaction.inspected', 'command.rejected',
]);
const commandRejections = new Set(['UNREACHABLE', 'OUT_OF_REACH', 'UNAVAILABLE', 'GATE_OCCUPIED']);
const { maxEvents, maxReceipts } = SCENARIO.rules;
const maxPathPoints = SCENARIO.regions.reduce((total, { x, z }) => total + (x[1] - x[0]) * (z[1] - z[0]), 1);

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function counter(value: unknown): value is number {
  return finite(value) && Number.isSafeInteger(value) && value >= 0 && value < Number.MAX_SAFE_INTEGER - 600;
}

function nonempty(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0;
}

function point(value: unknown): value is Vec3 {
  return Array.isArray(value) && value.length === 3 && value.every(finite);
}

function allowedUse(value: unknown): boolean {
  return record(value) && SCENARIO.entities.some(entity =>
    entity.id === value.entityId && entity.actions.includes(value.action as Action));
}

function validIntent(value: unknown): boolean {
  if (!record(value)) return false;
  switch (value.type) {
    case 'direction': return finite(value.x) && finite(value.z);
    case 'destination': return point(value.point);
    case 'use': return allowedUse(value);
    case 'cancel':
    case 'suspend-input':
    case 'rehearse-bridge': return true;
    default: return false;
  }
}

function validReceipts(value: unknown, runId: string, lastSequence: number): boolean {
  if (!Array.isArray(value) || value.length > maxReceipts) return false;
  let sequence = 0;
  for (const entry of value) {
    if (!record(entry) || !record(entry.command) || !record(entry.receipt)) return false;
    const { command, receipt } = entry;
    if (command.runId !== runId || !counter(command.sequence) || command.sequence <= sequence
      || command.id !== `${runId}:${command.sequence}` || receipt.id !== command.id
      || !validIntent(command.intent)) return false;
    if (receipt.status === 'accepted' ? receipt.code !== undefined
      : receipt.status !== 'rejected' || typeof receipt.code !== 'string' || !commandRejections.has(receipt.code)) return false;
    sequence = command.sequence;
  }
  return sequence === lastSequence;
}

function validEvents(value: unknown, nextEventId: number, tick: number): boolean {
  if (!Array.isArray(value) || value.length !== Math.min(nextEventId, maxEvents)) return false;
  let id = nextEventId - value.length;
  let previousTick = 0;
  for (const event of value) {
    if (!record(event) || event.id !== id++ || !counter(event.tick) || event.tick > tick || event.tick < previousTick
      || typeof event.type !== 'string' || !eventTypes.has(event.type) || !nonempty(event.text)) return false;
    previousTick = event.tick;
  }
  return true;
}

function validMotion(value: unknown, tick: number): boolean {
  if (!record(value) || !Array.isArray(value.direction) || value.direction.length !== 2
    || !value.direction.every(finite) || !counter(value.expiresAtTick)
    || !Array.isArray(value.path) || value.path.length > maxPathPoints || !value.path.every(point)) return false;
  const [x, z] = value.direction;
  if (x === 0 && z === 0 ? value.expiresAtTick !== 0
    : Math.abs(Math.hypot(x, z) - 1) > 1e-9 || value.expiresAtTick <= tick || value.path.length > 0) return false;
  return value.pendingUse === null || (value.path.length > 0 && allowedUse(value.pendingUse));
}

function hasValidShape(value: unknown): value is LocalState {
  if (!record(value) || value.version !== 1 || value.scenarioId !== SCENARIO.id || !nonempty(value.runId)
    || !counter(value.tick) || !counter(value.lastSequence) || !counter(value.revision) || !counter(value.nextEventId)
    || typeof value.gateOpen !== 'boolean' || typeof value.sealOwned !== 'boolean' || typeof value.sideEntered !== 'boolean'
    || (value.dragon !== 'idle' && value.dragon !== 'alert' && value.dragon !== 'distracted')
    || (value.notice !== null && typeof value.notice !== 'string')
    || !record(value.player) || !point(value.player.position) || !Array.isArray(value.player.inventory)) return false;

  const { inventory } = value.player;
  if (value.sealOwned ? inventory.length !== 1 || inventory[0] !== 'seal_1' : inventory.length !== 0) return false;
  switch (value.bridge) {
    case 'absent':
      if (value.bridgeReadyTick !== null || value.objective !== (value.sealOwned ? 'explore' : 'retrieve')) return false;
      break;
    case 'preparing':
      if (!value.sealOwned || value.objective !== 'explore' || !counter(value.bridgeReadyTick)
        || value.bridgeReadyTick <= value.tick
        || value.bridgeReadyTick - value.tick > SCENARIO.rules.bridgePreparationTicks) return false;
      break;
    case 'active':
      if (!value.sealOwned || value.bridgeReadyTick !== null || (value.objective !== 'cross' && value.objective !== 'complete')) return false;
      break;
    default: return false;
  }

  return validMotion(value.motion, value.tick)
    && validEvents(value.events, value.nextEventId, value.tick)
    && validReceipts(value.receipts, value.runId, value.lastSequence);
}

export function encodeLocalState(state: LocalState): string {
  return JSON.stringify(state);
}

export function decodeLocalState(raw: string): LocalState | null {
  try {
    const saved: unknown = JSON.parse(raw);
    if (!hasValidShape(saved)) return null;
    const { position } = saved.player;
    const farLanding = SCENARIO.regions.find(region => region.id === 'far_landing');
    if (farLanding && position[0] >= farLanding.x[0] && saved.bridge !== 'active') return null;

    // Only a complete history must contain every milestone that produced a durable fact.
    const completeHistory = saved.events.length === saved.nextEventId;
    let gateOpen = completeHistory ? false : undefined;
    const milestones = new Map([
      ['dragon.distracted', saved.dragon === 'distracted'],
      ['seal.collected', saved.sealOwned],
      ['route.side_entered', saved.sideEntered],
      ['bridge.requested', saved.bridge !== 'absent'],
      ['bridge.activated', saved.bridge === 'active'],
      ['objective.completed', saved.objective === 'complete'],
    ]);
    const seen = new Set<string>();
    for (const { type, tick } of saved.events) {
      if (type === 'bridge.requested' && saved.bridge === 'preparing'
        && saved.bridgeReadyTick !== tick + SCENARIO.rules.bridgePreparationTicks) return null;
      if (type === 'gate.opened' || type === 'gate.closed') gateOpen = type === 'gate.opened';
      if (milestones.has(type) && (!milestones.get(type) || seen.has(type))) return null;
      seen.add(type);
    }
    if (gateOpen !== undefined && gateOpen !== saved.gateOpen) return null;
    if (completeHistory) {
      for (const [type, achieved] of milestones) if (achieved && !seen.has(type)) return null;
      if (saved.dragon === 'alert' && !seen.has('dragon.alerted')) return null;
    }

    // Side entry survives closing the gate and expiration of its event history.
    const historicalRoutes = { ...saved, gateOpen: saved.gateOpen || saved.sideEntered };
    if (!findPath([...SCENARIO.spawn], position, historicalRoutes)) return null;

    let previous = position;
    if (!canTraverse(position, position, saved)) return null;
    for (const waypoint of saved.motion.path) {
      if (!canTraverse(previous, waypoint, saved)) return null;
      previous = waypoint;
    }
    return { ...saved, motion: { direction: [0, 0], expiresAtTick: 0, path: [], pendingUse: null } };
  } catch {
    return null;
  }
}
