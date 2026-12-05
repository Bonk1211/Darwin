import type { IslandRole, IslandState } from './islandState';

export type Point = [number, number, number];
export type KeeperTask = 'plan' | 'validate' | 'build' | 'watch' | null;
export type KeeperAction = 'rest' | 'walk' | 'read' | 'map' | 'collect' | 'hammer' | 'watch' | 'deliver';
export const actionLabels: Record<KeeperAction, string> = {
  rest: '', walk: 'Walking', read: 'Reading evidence', map: 'Studying the map',
  collect: 'Gathering materials', hammer: 'Preparing the scene', watch: 'Awaiting activation', deliver: 'Handing over',
};
export const stations: Record<IslandRole, Point> = {
  director: [-3.2, 0, -.8], darwin: [-.3, 0, -3.3], builder: [3, 0, -.1], gateway: [.1, 0, 3.2],
};
export const home = (id: IslandRole): Point => [stations[id][0] - .45, .15, stations[id][2] + .8];
const at = (id: IslandRole, x: number, z: number): Point => [stations[id][0] + x, .15, stations[id][2] + z];
const centre: Point = [0, .15, 0];
type Stop = { point: Point; face?: Point; action: KeeperAction; hold: number };
const walk = (point: Point): Stop => ({ point, action: 'walk', hold: 0 });
const stop = (point: Point, face: Point, action: KeeperAction, hold: number): Stop => ({ point, face, action, hold });

// These are illustrative routines, never timers for backend work. Paths stay in
// the station's clear front apron; inter-station trips use the central paths.
function routine(id: IslandRole, task: KeeperTask): Stop[] {
  switch (task) {
    case 'plan': return [walk(home(id)), stop(at(id, -1.3, 1.65), at(id, -1.45, .85), 'read', 2.2),
      walk(home(id)), stop(at(id, .35, .8), at(id, 0, -.1), 'map', 3.2)];
    case 'validate': return [stop(at(id, -.95, .85), at(id, -.6, -.2), 'read', 2.4),
      stop(at(id, .55, .85), at(id, .6, -.2), 'read', 2.8)];
    case 'build': return [stop(at(id, .95, 1.2), at(id, .9, .4), 'collect', 1.5),
      stop(at(id, .1, .8), at(id, .2, -.2), 'hammer', 3.5)];
    case 'watch': return [stop(at(id, -.85, 1.05), at(id, 0, -.3), 'watch', 3),
      stop(at(id, .85, 1.05), at(id, 0, -.3), 'watch', 3)];
    default: return [];
  }
}

/** Waiting at the gate is observation, not invented activation work. */
export function keeperTask(state: IslandState, id: IslandRole): KeeperTask {
  if (!state.live) return null;
  const role = state.roles.find(r => r.id === id);
  if (role?.status === 'working') return id === 'director' ? 'plan' : id === 'darwin' ? 'validate' : id === 'builder' ? 'build' : null;
  if (id === 'gateway' && role?.status === 'waiting' && state.roles.find(r => r.id === 'builder')?.status === 'completed') return 'watch';
  return null;
}

export type Delivery = { to: IslandRole; eventId: number };
export interface KeeperMotion {
  id: IslandRole;
  position: Point;
  yaw: number;
  task: KeeperTask;
  action: KeeperAction;
  actionTime: number;
  elapsed: number;
  route: Stop[];
  hold: number;
  deliveryId: number | null;
  delivering: boolean;
}
export function createKeeperMotion(id: IslandRole): KeeperMotion {
  return { id, position: home(id), yaw: .35, task: null, action: 'rest', actionTime: 0,
    elapsed: 0, route: [], hold: 0, deliveryId: null, delivering: false };
}

export function advanceKeeper(m: KeeperMotion, task: KeeperTask, delivery: Delivery | undefined, enabled: boolean, delta: number) {
  if (!enabled) {
    Object.assign(m, createKeeperMotion(m.id));
    // Re-enabling motion must not replay a delivery that was already visible.
    m.deliveryId = delivery?.eventId ?? null;
    return;
  }
  const dt = Math.min(Math.max(delta, 0), .05);
  m.elapsed += dt;
  if (m.delivering && !delivery) {
    m.route = [walk(home(m.id))];
    m.hold = 0;
    m.delivering = false;
  }
  if (task !== m.task) {
    m.task = task;
    m.route = [walk(home(m.id))];
    m.hold = 0;
    m.delivering = false;
  }
  if (delivery && delivery.eventId !== m.deliveryId) {
    m.deliveryId = delivery.eventId;
    m.delivering = true;
    m.hold = 0;
    const recipient = home(delivery.to);
    // Stop short of the recipient so two keepers never occupy the same place.
    const length = Math.hypot(recipient[0], recipient[2]);
    const doorstep: Point = [recipient[0] * (1 - .85 / length), .15, recipient[2] * (1 - .85 / length)];
    m.route = [walk(home(m.id)), walk([...centre]), stop(doorstep, recipient, 'deliver', .65), walk([...centre]), walk(home(m.id))];
  }
  if (!m.route.length) {
    m.delivering = false;
    m.route = routine(m.id, m.task);
  }
  const target = m.route[0];
  let action: KeeperAction = 'rest';
  if (target) {
    const dx = target.point[0] - m.position[0], dz = target.point[2] - m.position[2];
    const distance = Math.hypot(dx, dz);
    let facing: number | undefined;
    if (distance > .001) {
      const step = Math.min(distance, dt * (m.delivering ? 2.2 : 1.15));
      m.position[0] += dx / distance * step;
      m.position[2] += dz / distance * step;
      facing = Math.atan2(dx, dz);
      action = 'walk';
    } else {
      action = target.action === 'walk' ? 'rest' : target.action;
      if (target.face) facing = Math.atan2(target.face[0] - m.position[0], target.face[2] - m.position[2]);
      m.hold += dt;
      if (m.hold >= target.hold) { m.route.shift(); m.hold = 0; }
    }
    if (facing !== undefined) {
      const turn = Math.atan2(Math.sin(facing - m.yaw), Math.cos(facing - m.yaw));
      m.yaw += turn * Math.min(1, dt * 9);
    }
  }
  m.actionTime = action === m.action ? m.actionTime + dt : 0;
  m.action = action;
}
