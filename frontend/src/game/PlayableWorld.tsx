import { Canvas, useThree } from '@react-three/fiber';
import { Component, useCallback, useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent, type ReactNode } from 'react';
import type { GameView } from '../shared/liveSession';
import { useRuntime } from '../shared/runtime';
import { canHandleGameInput, keyDirection, nearestUse } from './input';
import { GameHud } from './GameHud';
import { ScenarioScene, type BridgeArt } from './ScenarioScene';
import type { Action, EntityId, Intent } from './local/types';

const camera = { manual: true, zoom: 12, near: 0.1, far: 100 };
const movementKeys = new Set(['KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowLeft', 'ArrowDown', 'ArrowRight']);
const unreachable = 'That place is not reachable.';

const graphicsUnavailable = {
  local: 'The 3D view is unavailable. Your local run and reset controls are still available.',
  live: 'The 3D view is unavailable. The shared session continues on the server.',
};
type GraphicsStatus = 'loading' | 'ready' | 'lost' | 'failed';

class GraphicsBoundary extends Component<{ children: ReactNode; onFailed: () => void }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch() {
    this.props.onFailed();
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}

function WatchGraphics({ onStatus }: { onStatus: (status: GraphicsStatus) => void }) {
  const canvas = useThree(state => state.gl.domElement);
  useEffect(() => {
    const lose = (event: Event) => {
      event.preventDefault();
      onStatus('lost');
    };
    const restore = () => onStatus('ready');
    canvas.addEventListener('webglcontextlost', lose);
    canvas.addEventListener('webglcontextrestored', restore);
    return () => {
      canvas.removeEventListener('webglcontextlost', lose);
      canvas.removeEventListener('webglcontextrestored', restore);
    };
  }, [canvas, onStatus]);
  return null;
}

/**
 * What the playable ruins need from a game authority: the labelled local simulator, or a live backend
 * session (shared/liveSession.ts) whose snapshots/receipts are authoritative. One sender per world.
 */
export interface GameDriver {
  readonly kind: 'local' | 'live';
  subscribe(listener: () => void): () => void;
  getState(): GameView;
  send(intent: Intent): unknown;
  /** Local simulator only: start a fresh run. */
  reset?(): void;
  /** Live only: this browser cannot run WebGL, so it cannot prepare pending scenes. */
  graphicsUnavailable?(): void;
}

export function PlayableWorld({ runtime, sceneLayer, bridgeArt = 'scripted' }: {
  runtime: GameDriver;
  /** Extra content inside the canvas (live: generated scenes). */
  sceneLayer?: ReactNode;
  bridgeArt?: BridgeArt;
}) {
  const state = useSyncExternalStore(runtime.subscribe, runtime.getState);
  const { viewMode } = useRuntime();
  const surface = useRef<HTMLDivElement>(null);
  const heldKeys = useRef(new Set<string>());
  const heartbeat = useRef<number | undefined>(undefined);
  const [pointerNotice, setPointerNotice] = useState<string | null>(null);
  const [graphics, setGraphics] = useState<GraphicsStatus>('loading');
  const [viewKey, setViewKey] = useState(0);
  const canPlay = graphics === 'ready';

  const stopHeartbeat = useCallback(() => {
    heldKeys.current.clear();
    window.clearInterval(heartbeat.current);
    heartbeat.current = undefined;
  }, []);

  const updateGraphics = useCallback((status: GraphicsStatus) => {
    setGraphics(status);
    if (status === 'ready') return;
    stopHeartbeat();
    setPointerNotice(null);
    runtime.send({ type: 'cancel' });
    if (status === 'failed') runtime.graphicsUnavailable?.();
  }, [runtime, stopHeartbeat]);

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
  }, [runtime, stopHeartbeat]);

  useLayoutEffect(() => {
    if (viewMode !== 'inspect') return;
    stopHeartbeat();
    runtime.send({ type: 'suspend-input' });
  }, [runtime, viewMode, stopHeartbeat]);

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
    if (!canPlay) return;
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
    if (!canPlay) return;
    surface.current?.focus({ preventScroll: true });
    send({ type: 'use', entityId, action });
  }

  return <section className="world local-world" aria-labelledby="local-world-title" onKeyDown={keyDown} onKeyUp={keyUp}
    onBlur={(event) => {
      if (event.currentTarget.contains(event.relatedTarget)) return;
      stopHeartbeat();
      if (!document.hidden) runtime.send({ type: 'suspend-input' });
    }}>
    <div className="ruin-stage">
      <div ref={surface} className="canvas-wrap local-surface" tabIndex={0} role="group"
        aria-label="Playable ruins" aria-describedby="local-controls"
        onPointerDown={() => surface.current?.focus({ preventScroll: true })}>
        <GraphicsBoundary key={viewKey} onFailed={() => updateGraphics('failed')}>
          <Canvas orthographic shadows camera={camera} dpr={[1, 1.5]}
            frameloop={viewMode === 'inspect' ? 'never' : 'always'}
            fallback={<p role="status">{graphicsUnavailable[runtime.kind]}</p>}
            onCreated={() => updateGraphics('ready')} onPointerMissed={(event) => {
              if (!canPlay || event.button !== 0) return;
              send({ type: 'cancel' });
              setPointerNotice(unreachable);
            }}>
            <WatchGraphics onStatus={updateGraphics} />
            <ScenarioScene state={state} onUse={onUse} bridgeArt={bridgeArt} onGroundClick={(point) => {
              if (canPlay) send({ type: 'destination', point });
            }}>{sceneLayer}</ScenarioScene>
          </Canvas>
        </GraphicsBoundary>
      </div>
      {graphics === 'loading' && <p className="ruin-loading" role="status">Preparing the ruins…</p>}
      {(graphics === 'lost' || graphics === 'failed') && <div className="ruin-graphics-message">
        <p role="status">{graphics === 'lost' ? 'The 3D view lost its graphics context. Waiting for recovery.' : graphicsUnavailable[runtime.kind]}</p>
        <button onClick={() => {
          updateGraphics('loading');
          setViewKey(key => key + 1);
        }}>Reload view</button>
      </div>}
      {pointerNotice && <p className="ruin-pointer-message" role="status">{pointerNotice}</p>}
    </div>
    <GameHud state={state} interactionEnabled={canPlay} onUse={onUse} onCancel={() => send({ type: 'cancel' })}
      onRehearse={runtime.kind === 'local' ? () => send({ type: 'rehearse-bridge' }) : undefined}
      onReset={runtime.reset ? () => {
        stopHeartbeat();
        setPointerNotice(null);
        runtime.reset?.();
      } : undefined} />
  </section>;
}
