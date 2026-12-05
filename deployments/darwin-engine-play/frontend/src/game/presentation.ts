import { SCENARIO } from './local/scenario.ts';
import type { LocalState, Vec3 } from './local/types.ts';

export function avatarPose(previous: Vec3, current: Vec3, heading: number, phase: number, reducedMotion: boolean): {
  heading: number; phase: number; stride: number;
} {
  const dx = current[0] - previous[0];
  const dz = current[2] - previous[2];
  const distance = Math.hypot(dx, dz);
  if (distance <= .002) return { heading, phase, stride: 0 };
  if (distance > .35) return { heading, phase: 0, stride: 0 };
  const nextPhase = phase + distance * 6;
  return { heading: Math.atan2(dx, dz), phase: nextPhase, stride: reducedMotion ? 0 : Math.sin(nextPhase) * .35 };
}

export function dragonLookTarget(mood: LocalState['dragon'], bellPosition?: Vec3): Vec3 | null {
  if (mood === 'distracted') return bellPosition ?? [...SCENARIO.entities.find(entity => entity.id === 'bell_1')!.position];
  if (mood === 'alert') return [6.5, 2, 10];
  return null;
}

export const gateHandlePosition: Vec3 = [.78, .88, .26];
