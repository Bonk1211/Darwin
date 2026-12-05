import type { ViewMode } from '../shared/state.ts';
import { SCENARIO } from './local/scenario.ts';
import { interactionStatus } from './local/simulation.ts';
import type { Action, EntityId, LocalState } from './local/types.ts';

export const primaryAction: Record<EntityId, Action> = {
  dragon_1: 'inspect',
  bell_1: 'ring',
  gate_1: 'toggle',
  seal_1: 'pickup',
};

export function nearestUse(state: LocalState): { entityId: EntityId; action: Action } | null {
  const [x, y, z] = state.player.position;
  let nearest: { entityId: EntityId; action: Action } | null = null;
  let nearestDistance = Infinity;

  for (const { id, position: [tx, ty, tz] } of SCENARIO.entities) {
    const action = primaryAction[id];
    if (!interactionStatus(state, id, action, false).enabled) continue;
    const distance = Math.hypot(x - tx, y - ty, z - tz);
    if (distance < nearestDistance || (distance === nearestDistance && nearest && id < nearest.entityId)) {
      nearestDistance = distance;
      nearest = { entityId: id, action };
    }
  }
  return nearest;
}

export function keyDirection(keys: ReadonlySet<string>): [number, number] {
  const right = Number(keys.has('KeyD') || keys.has('ArrowRight'))
    - Number(keys.has('KeyA') || keys.has('ArrowLeft'));
  const forward = Number(keys.has('KeyW') || keys.has('ArrowUp'))
    - Number(keys.has('KeyS') || keys.has('ArrowDown'));
  if (right === 0 && forward === 0) return [0, 0];

  const scale = Math.SQRT1_2 / Math.hypot(right, forward);
  return [(right - forward) * scale, (-right - forward) * scale];
}

export const movementKeys: ReadonlySet<string> = new Set([
  'KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowLeft', 'ArrowDown', 'ArrowRight',
]);

export function canHandleGameInput(mode: ViewMode, editing: boolean): boolean {
  return mode !== 'inspect' && !editing;
}
