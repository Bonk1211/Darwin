import { SCENARIO, type GroundBounds, type Region } from './scenario.ts';
import type { Cell, EntityId, LocalState, Vec3 } from './types.ts';

const { regions, rules, solidFootprints } = SCENARIO;
const heightTolerance = 1e-9;
const contactTolerance = 1e-9;
const neighbors: readonly Cell[] = [[1, 0], [0, 1], [-1, 0], [0, -1]];

function cellKey(x: number, z: number): string {
  return `${x},${z}`;
}

const cellRegions = new Map<string, Region>();
for (const region of regions) {
  for (let x = region.x[0]; x < region.x[1]; x++) {
    for (let z = region.z[0]; z < region.z[1]; z++) {
      cellRegions.set(cellKey(x, z), region);
    }
  }
}

function regionAt(x: number, z: number, bridgeActive: boolean): Region | undefined {
  const region = cellRegions.get(cellKey(Math.floor(x), Math.floor(z)));
  return region?.requiresBridge && !bridgeActive ? undefined : region;
}

function heightAt(region: Region, z: number): number {
  return region.heightAtZ0 + region.gradeZ * (z - region.z[0]);
}

export function surfaceHeight(x: number, z: number, bridgeActive: boolean): number | null {
  const region = regionAt(x, z, bridgeActive);
  return region ? heightAt(region, z) : null;
}

function isOnSurface(point: Vec3, state: LocalState): boolean {
  if (!point.every(Number.isFinite)) return false;
  const [x, y, z] = point;
  const height = surfaceHeight(x, z, state.bridge === 'active');
  return height !== null && Math.abs(y - height) <= heightTolerance;
}

function interval(origin: number, delta: number, [low, high]: Readonly<Cell>): Cell {
  if (delta === 0) return origin >= low && origin <= high ? [-Infinity, Infinity] : [Infinity, -Infinity];
  const near = (low - origin) / delta;
  const far = (high - origin) / delta;
  return [Math.min(near, far), Math.max(near, far)];
}

function pointDistanceSquared(px: number, pz: number, { x, z }: GroundBounds): number {
  return Math.max(x[0] - px, 0, px - x[1]) ** 2 + Math.max(z[0] - pz, 0, pz - z[1]) ** 2;
}

function sweptDiskTouches(from: Vec3, to: Vec3, bounds: GroundBounds, radius: number): boolean {
  const [x, , z] = from;
  const dx = to[0] - x;
  const dz = to[2] - z;
  const [xStart, xEnd] = interval(x, dx, bounds.x);
  const [zStart, zEnd] = interval(z, dz, bounds.z);
  if (Math.max(0, xStart, zStart) <= Math.min(1, xEnd, zEnd)) return true;
  if (radius === 0) return false;

  // With disjoint segments, the closest points include an endpoint of one segment.
  const radiusSquared = radius * radius;
  if (pointDistanceSquared(x, z, bounds) <= radiusSquared
    || pointDistanceSquared(to[0], to[2], bounds) <= radiusSquared) return true;

  const lengthSquared = dx * dx + dz * dz;
  if (lengthSquared === 0) return false;
  for (const bx of bounds.x) {
    for (const bz of bounds.z) {
      const t = Math.max(0, Math.min(1, ((bx - x) * dx + (bz - z) * dz) / lengthSquared));
      if ((bx - (x + dx * t)) ** 2 + (bz - (z + dz * t)) ** 2 <= radiusSquared) return true;
    }
  }
  return false;
}

function joins(a: Region | undefined, b: Region | undefined, z0: number, z1: number): boolean {
  return !!a && !!b
    && Math.abs(a.gradeZ) <= rules.maxGrade && Math.abs(b.gradeZ) <= rules.maxGrade
    && Math.abs(heightAt(a, z0) - heightAt(b, z0)) <= heightTolerance
    && Math.abs(heightAt(a, z1) - heightAt(b, z1)) <= heightTolerance;
}

function clearSegment(from: Vec3, to: Vec3, state: LocalState, radius: number, targetId?: EntityId): boolean {
  if (!isOnSurface(from, state) || !isOnSurface(to, state)) return false;
  const bridgeActive = state.bridge === 'active';
  // Keep nominal tangency closed through both grid lookup and distance checks.
  const contactRadius = radius === 0 ? 0 : radius + contactTolerance;
  const minX = Math.ceil(Math.min(from[0], to[0]) - contactRadius) - 1;
  const maxX = Math.floor(Math.max(from[0], to[0]) + contactRadius);
  const minZ = Math.ceil(Math.min(from[2], to[2]) - contactRadius) - 1;
  const maxZ = Math.floor(Math.max(from[2], to[2]) + contactRadius);
  const { gateEdge, guardEdge } = rules;
  for (let x = minX; x <= maxX; x++) {
    for (let z = minZ; z <= maxZ; z++) {
      const region = regionAt(x, z, bridgeActive);
      const west = regionAt(x - 1, z, bridgeActive);
      const north = regionAt(x, z - 1, bridgeActive);
      const gateClosed = !state.gateOpen && z === gateEdge.z && x >= gateEdge.x[0] && x < gateEdge.x[1];
      const guardClosed = state.dragon !== 'distracted' && z === guardEdge.z
        && x >= guardEdge.x[0] && x < guardEdge.x[1];

      if ((region || west) && !joins(region, west, z, z + 1)
        && sweptDiskTouches(from, to, { x: [x, x], z: [z, z + 1] }, contactRadius)) return false;
      if ((region || north) && (gateClosed || guardClosed || !joins(region, north, z, z))
        && sweptDiskTouches(from, to, { x: [x, x + 1], z: [z, z] }, contactRadius)) return false;
    }
  }

  return !solidFootprints.some(footprint => footprint.id !== targetId
    && sweptDiskTouches(from, to, footprint, contactRadius));
}

export function canTraverse(from: Vec3, to: Vec3, state: LocalState): boolean {
  return clearSegment(from, to, state, rules.playerRadius);
}

export function canReach(from: Vec3, to: Vec3, state: LocalState, targetId: EntityId): boolean {
  return canTraverse(from, from, state) && clearSegment(from, to, state, 0, targetId);
}

function cellCenter(x: number, z: number, bridgeActive: boolean): Vec3 | null {
  const height = surfaceHeight(x + 0.5, z + 0.5, bridgeActive);
  return height === null ? null : [x + 0.5, height, z + 0.5];
}

export function findPath(from: Vec3, to: Vec3, state: LocalState): Vec3[] | null {
  if (!canTraverse(from, from, state) || !canTraverse(to, to, state)) return null;
  const startX = Math.floor(from[0]);
  const startZ = Math.floor(from[2]);
  const endX = Math.floor(to[0]);
  const endZ = Math.floor(to[2]);
  if (startX === endX && startZ === endZ && canTraverse(from, to, state)) return [to];

  const bridgeActive = state.bridge === 'active';
  const startCenter = cellCenter(startX, startZ, bridgeActive);
  const endCenter = cellCenter(endX, endZ, bridgeActive);
  if (!startCenter || !endCenter || !canTraverse(from, startCenter, state)
    || !canTraverse(endCenter, to, state)) return null;

  const start = cellKey(startX, startZ);
  const goal = cellKey(endX, endZ);
  const queue = [{ point: startCenter, key: start }];
  const parents = new Map<string, { point: Vec3; key: string } | null>([[start, null]]);
  for (let index = 0; index < queue.length; index++) {
    const current = queue[index];
    if (current.key === goal) {
      const path: Vec3[] = [];
      let waypoint: typeof current | null = current;
      while (waypoint) {
        path.push(waypoint.point);
        waypoint = parents.get(waypoint.key) ?? null;
      }
      path.reverse();
      if (from[0] === startCenter[0] && from[2] === startCenter[2]) path.shift();
      if (to[0] !== endCenter[0] || to[2] !== endCenter[2]) path.push(to);
      return path;
    }

    const x = Math.floor(current.point[0]);
    const z = Math.floor(current.point[2]);
    for (const [dx, dz] of neighbors) {
      const key = cellKey(x + dx, z + dz);
      if (parents.has(key)) continue;
      const point = cellCenter(x + dx, z + dz, bridgeActive);
      if (!point || !canTraverse(current.point, point, state)) continue;
      parents.set(key, current);
      queue.push({ point, key });
    }
  }
  return null;
}

export function sweepMove(from: Vec3, dx: number, dz: number, state: LocalState): Vec3 {
  const steps = Math.ceil(Math.hypot(dx, dz) / rules.maxSweepStep);
  if (!Number.isFinite(steps)) return from;
  let position = from;
  for (let step = 1; step <= steps; step++) {
    const x = from[0] + dx * (step / steps);
    const z = from[2] + dz * (step / steps);
    const height = surfaceHeight(x, z, state.bridge === 'active');
    if (height === null) break;
    const next: Vec3 = [x, height, z];
    if (!canTraverse(position, next, state)) break;
    position = next;
  }
  return position;
}
