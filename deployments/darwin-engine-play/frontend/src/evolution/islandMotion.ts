import type { IslandRole, IslandState } from './islandState';
import type { KeeperMood } from './islandPresence';

export type Point = [number, number, number];
export type KeeperTask = 'plan' | 'validate' | 'build' | 'route' | 'write' | null;
export type KeeperAction = 'rest' | 'walk' | 'read' | 'map' | 'collect' | 'hammer' | 'route' | 'write' | 'deliver' | 'look' | 'stretch' | 'stroll';
export const stations: Record<IslandRole, Point> = {
  router: [-3.2, 0, -2], director: [0, 0, -3.6], builder: [3.3, 0, -1.5],
  narrative: [-3.4, 0, 1.6], validator: [3.1, 0, 2], gateway: [0, 0, 3.8],
};
export const home = (id: IslandRole): Point => [stations[id][0] - .45, .15, stations[id][2] + .8];
const at = (id: IslandRole, x: number, z: number): Point => [stations[id][0] + x, .15, stations[id][2] + z];
const centre: Point = [0, .15, 0];
type Stop = { point: Point; face?: Point; action: KeeperAction; hold: number };
const walk = (point: Point): Stop => ({ point, action: 'walk', hold: 0 });
const stop = (point: Point, face: Point, action: KeeperAction, hold: number): Stop => ({ point, face, action, hold });

// Short, slow movements on the clear apron in front of the keeper's station.
// Long pauses make this quieter than any recorded work routine.
function idleRoutine(id: IslandRole): Stop[] {
  const base = home(id);
  const offset = Object.keys(stations).indexOf(id);
  return [stop(base, at(id, .8, 2), 'look', 5 + offset * .6),
    stop([base[0] + .26, base[1], base[2] + .12], centre, 'stretch', 2),
    stop([base[0] - .18, base[1], base[2] + .18], at(id, -1, 2), 'look', 4.5),
    stop(base, at(id, 0, 2), 'rest', 4)];
}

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
    case 'route': return [stop(at(id, -.65, .85), at(id, 0, -.1), 'route', 2.4),
      stop(at(id, .45, .85), at(id, 0, -.1), 'route', 2.4)];
    case 'write': return [stop(at(id, -.8, .85), at(id, -.5, -.2), 'read', 1.8),
      stop(at(id, .35, .85), at(id, 0, -.1), 'write', 3.5)];
    default: return [];
  }
}

/** Only recorded work gives an agent a work routine. Gateway is a destination. */
export function keeperTask(state: IslandState, id: IslandRole): KeeperTask {
  if (!state.live) return null;
  const role = state.roles.find(r => r.id === id);
  if (role?.status === 'working') return id === 'director' ? 'plan' : id === 'validator' ? 'validate' : id === 'builder' ? 'build' : id === 'router' ? 'route' : id === 'narrative' ? 'write' : null;
  return null;
}

export type Delivery = { to: IslandRole; id: string };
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
  deliveryId: string | null;
  delivering: boolean;
  mood: KeeperMood;
  moodTime: number;
  greeting: boolean;
}
export function createKeeperMotion(id: IslandRole, mood: KeeperMood = 'still'): KeeperMotion {
  return { id, position: home(id), yaw: .35, task: null, action: 'rest', actionTime: 0,
    elapsed: 0, route: [], hold: 0, deliveryId: null, delivering: false, mood, moodTime: 3, greeting: false };
}

export function advanceKeeper(m: KeeperMotion, task: KeeperTask, delivery: Delivery | undefined, enabled: boolean, delta: number, mood: KeeperMood = 'still') {
  if (!enabled) {
    Object.assign(m, createKeeperMotion(m.id, mood));
    // Re-enabling motion must not replay a delivery that was already visible.
    m.deliveryId = delivery?.id ?? null;
    return;
  }
  const dt = Math.min(Math.max(delta, 0), .05);
  m.elapsed += dt;
  if (mood !== m.mood) {
    m.greeting = ['disconnected', 'connecting'].includes(m.mood) && ['idle', 'success'].includes(mood);
    m.mood = mood;
    m.moodTime = 0;
    if (!m.task && !m.delivering) { m.route = []; m.hold = 0; }
  } else m.moodTime += dt;
  if (['disconnected', 'connecting', 'failed', 'paused', 'recorded'].includes(mood)) {
    // Stop in place immediately; neither a failure nor lost connection is a handoff.
    m.task = null;
    m.route = [];
    m.hold = 0;
    m.delivering = false;
    m.deliveryId = delivery?.id ?? m.deliveryId;
    m.action = 'rest';
    m.actionTime = 0;
    return;
  }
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
  if (delivery && delivery.id !== m.deliveryId) {
    m.deliveryId = delivery.id;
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
    m.route = m.task ? routine(m.id, m.task) : ['idle', 'success'].includes(mood) ? idleRoutine(m.id) : [];
  }
  const target = m.route[0];
  let action: KeeperAction = 'rest';
  if (target) {
    const dx = target.point[0] - m.position[0], dz = target.point[2] - m.position[2];
    const distance = Math.hypot(dx, dz);
    let facing: number | undefined;
    if (distance > .001) {
      const strolling = !m.task && !m.delivering && ['idle', 'success'].includes(mood);
      const step = Math.min(distance, dt * (m.delivering ? 2.2 : strolling ? .35 : 1.15));
      m.position[0] += dx / distance * step;
      m.position[2] += dz / distance * step;
      facing = Math.atan2(dx, dz);
      action = strolling ? 'stroll' : 'walk';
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
