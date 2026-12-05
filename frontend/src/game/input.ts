import type { ViewMode } from '../shared/state.ts';

export function keyDirection(keys: ReadonlySet<string>): [number, number] {
  const right = Number(keys.has('KeyD') || keys.has('ArrowRight'))
    - Number(keys.has('KeyA') || keys.has('ArrowLeft'));
  const forward = Number(keys.has('KeyW') || keys.has('ArrowUp'))
    - Number(keys.has('KeyS') || keys.has('ArrowDown'));
  if (right === 0 && forward === 0) return [0, 0];

  const scale = Math.SQRT1_2 / Math.hypot(right, forward);
  return [(right - forward) * scale, (-right - forward) * scale];
}

export function canHandleGameInput(mode: ViewMode, gameFocused: boolean, editing: boolean): boolean {
  return (mode === 'play' || mode === 'demo') && gameFocused && !editing;
}
