import { Canvas } from '@react-three/fiber';
import { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent } from 'react';
import type { LocalRuntime } from '../shared/localRuntime';
import { useRuntime } from '../shared/runtime';
import { canHandleGameInput, keyDirection, nearestUse, primaryAction } from './input';
import { ScenarioScene } from './ScenarioScene';
import type { Action, EntityId, Intent } from './local/types';

const camera = { manual: true, zoom: 12, near: 0.1, far: 100 };
const movementKeys = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowLeft', 'ArrowDown', 'ArrowRight']);
const unreachable = 'That place is not reachable.';

export function PlayableWorld({ runtime }: { runtime: LocalRuntime }) {
  const state = useSyncExternalStore(runtime.subscribe, runtime.getState);
  const { viewMode } = useRuntime();
  const surface = useRef<HTMLDivElement>(null);
  const heldKeys = useRef(new Set<string>());
  const heartbeat = useRef<number | undefined>(undefined);
  const [pointerNotice, setPointerNotice] = useState<string | null>(null);

  function stopHeartbeat() {
    heldKeys.current.clear();
    window.clearInterval(heartbeat.current);
    heartbeat.current = undefined;
  }

  useEffect(() => {
    const suspend = () => {
      stopHeartbeat();
      if (!document.hidden) runtime.send({ type: 'suspend-input' });
    };
    const onVisibility = () => {
      // The runtime provider sends the visibility suspension while this owner clears DOM keys.
      if (document.hidden) stopHeartbeat();
    };
    window.addEventListener('blur', suspend);
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      window.removeEventListener('blur', suspend);
      document.removeEventListener('visibilitychange', onVisibility);
      stopHeartbeat();
      runtime.send({ type: 'suspend-input' });
    };
  }, [runtime]);

  useLayoutEffect(() => {
    if (viewMode !== 'inspect') return;
    stopHeartbeat();
    runtime.send({ type: 'suspend-input' });
  }, [runtime, viewMode]);

  function sendDirection() {
    const [x, z] = keyDirection(heldKeys.current);
    runtime.send({ type: 'direction', x, z });
  }

  function send(intent: Intent) {
    stopHeartbeat();
    setPointerNotice(null);
    return runtime.send(intent);
  }

  function keyDown(event: KeyboardEvent<HTMLElement>) {
    const target = event.target;
    const editing = target instanceof HTMLElement
      && (target.isContentEditable || target.matches('input, textarea, select'));
    if (!canHandleGameInput(viewMode, event.currentTarget.contains(document.activeElement), editing)
      || event.altKey || event.ctrlKey || event.metaKey) return;

    if (event.code === 'Escape') {
      event.preventDefault();
      if (!event.repeat) send({ type: 'cancel' });
      return;
    }
    if (event.code === 'KeyE' && !event.repeat) {
      const target = nearestUse(runtime.getState());
      if (target) {
        event.preventDefault();
        onUse(target.entityId, target.action);
      }
      return;
    }
    if (!movementKeys.has(event.code)) return;
    event.preventDefault();
    if (event.repeat || heldKeys.current.has(event.code)) return;
    heldKeys.current.add(event.code);
    setPointerNotice(null);
    sendDirection();
    if (heartbeat.current === undefined) heartbeat.current = window.setInterval(sendDirection, 100);
  }

  function keyUp(event: KeyboardEvent<HTMLElement>) {
    if (!heldKeys.current.delete(event.code)) return;
    event.preventDefault();
    sendDirection();
    if (!heldKeys.current.size) stopHeartbeat();
  }

  function onUse(entityId: EntityId, action: Action) {
    send({ type: 'use', entityId, action });
  }

  return <section className="world local-world" aria-labelledby="local-world-title" onKeyDown={keyDown} onKeyUp={keyUp}
    onBlur={(event) => {
      if (event.currentTarget.contains(event.relatedTarget)) return;
      stopHeartbeat();
      if (!document.hidden) runtime.send({ type: 'suspend-input' });
    }}>
    <div className="panel-heading"><h2 id="local-world-title">The ruins</h2></div>
    <div ref={surface} className="canvas-wrap local-surface" tabIndex={0} role="group"
      aria-label="Playable ruins" aria-describedby="local-controls"
      onPointerDown={() => surface.current?.focus({ preventScroll: true })}>
      <Canvas orthographic camera={camera} dpr={[1, 1.5]} onPointerMissed={(event) => {
        if (event.button !== 0) return;
        send({ type: 'cancel' });
        setPointerNotice(unreachable);
      }}>
        <ScenarioScene state={state} onUse={onUse} onGroundClick={(point) => {
          if (send({ type: 'destination', point }).code === 'UNREACHABLE') setPointerNotice(unreachable);
        }} />
      </Canvas>
    </div>
    <div className="world-footer">
      <p id="local-controls">Focus the ruins and move with WASD or the arrow keys, or click a surface. E interacts nearby. Escape stops movement.</p>
      <div className="local-actions" aria-label="World actions" role="group">
        <button onClick={() => onUse('dragon_1', primaryAction.dragon_1)}>Inspect dragon</button>
        <button onClick={() => onUse('bell_1', primaryAction.bell_1)}>Ring bell</button>
        <button onClick={() => onUse('gate_1', primaryAction.gate_1)}>{state.gateOpen ? 'Close gate' : 'Open gate'}</button>
        {!state.sealOwned && <button onClick={() => onUse('seal_1', primaryAction.seal_1)}>Pick up seal</button>}
      </div>
      <p role="status">{pointerNotice ?? state.notice ?? state.events.at(-1)?.text ?? 'Retrieve the royal seal.'}</p>
    </div>
  </section>;
}
