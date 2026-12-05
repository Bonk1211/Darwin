import { Box3, Ray, Vector3 } from 'three';
import type { Vec3 } from './local/types.ts';

export type Bounds3 = { min: Vec3; max: Vec3 };

export function blocksPlayer(camera: Vec3, player: Vec3, bounds: Bounds3): boolean {
  const box = new Box3(new Vector3(...bounds.min), new Vector3(...bounds.max));
  const origin = new Vector3(...camera);
  if (box.containsPoint(origin)) return true;
  return [1, .45].some(height => {
    const target = new Vector3(player[0], player[1] + height, player[2]);
    const direction = target.clone().sub(origin);
    const length = direction.length();
    if (length === 0) return false;
    const hit = new Ray(origin, direction.divideScalar(length)).intersectBox(box, new Vector3());
    return hit !== null && origin.distanceTo(hit) <= length;
  });
}

export function nextOpacity(current: number, blocked: boolean, dt: number, reducedMotion: boolean): number {
  const target = blocked ? .18 : 1;
  return reducedMotion ? target : current + (target - current) * (1 - Math.exp(-12 * Math.max(0, dt)));
}
