import type { Vec3 } from './local/types.ts';

export const cameraOffset: Vec3 = [14, 14, 14];

export function followTarget(current: Vec3, player: Vec3, dtSeconds: number, reducedMotion: boolean): Vec3 {
  const target: Vec3 = [Math.max(0, Math.min(20, player[0])), player[1], Math.max(0, Math.min(15, player[2]))];
  if (reducedMotion) return target;
  const amount = 1 - Math.exp(-8 * dtSeconds);
  return [
    current[0] + (target[0] - current[0]) * amount,
    current[1] + (target[1] - current[1]) * amount,
    current[2] + (target[2] - current[2]) * amount,
  ];
}

export function cameraZoom(width: number, height: number): number {
  return Math.max(12, Math.min(width / 14, height / 11, 72));
}

export function cameraLookAt(target: Vec3): Vec3 {
  return [target[0], target[1] + 0.35, target[2]];
}
