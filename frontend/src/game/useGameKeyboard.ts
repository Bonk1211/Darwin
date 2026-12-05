import { useEffect, useEffectEvent } from 'react';
import type { ViewMode } from '../shared/state';
import { canHandleGameInput } from './input';

function isEditing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement
    && (target.isContentEditable || target.matches('input, textarea, select'));
}

export function useGameKeyboard({ mode = 'play', onKeyDown, onKeyUp, suspendInput }: {
  mode?: ViewMode;
  onKeyDown: (event: KeyboardEvent) => void;
  onKeyUp: (event: KeyboardEvent) => void;
  suspendInput: () => void;
}) {
  const keyDown = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey
      || !canHandleGameInput(mode, isEditing(event.target))) return;
    onKeyDown(event);
  });
  const keyUp = useEffectEvent(onKeyUp);
  const focusIn = useEffectEvent((event: FocusEvent) => {
    if (mode !== 'inspect' && isEditing(event.target)) suspendInput();
  });

  useEffect(() => {
    document.addEventListener('keydown', keyDown);
    document.addEventListener('keyup', keyUp);
    document.addEventListener('focusin', focusIn);
    return () => {
      document.removeEventListener('keydown', keyDown);
      document.removeEventListener('keyup', keyUp);
      document.removeEventListener('focusin', focusIn);
    };
  }, []);
}
