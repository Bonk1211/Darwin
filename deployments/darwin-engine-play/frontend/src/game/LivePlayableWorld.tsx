import { Canvas, useFrame } from '@react-three/fiber';
import { useCallback, useEffect, useRef, useState } from 'react';
import type { Entity, SceneErrorCode, SceneRecord, SceneSummary, Vec3, WorldSnapshot } from '../../../contracts/types';
import { api } from '../shared/api';
import { useRuntime } from '../shared/runtime';
import type { InputIntent } from '../shared/liveCommands';
import { keyDirection, movementKeys } from './input';
import { useGameKeyboard } from './useGameKeyboard';
import { ScenarioScene, type ScenePresentation } from './ScenarioScene';
import { GeneratedScene } from './GeneratedScene';
import { PlanningBricks } from './FlyingBricks';
import { ScenePreparationError, validateSceneRecipe } from './sceneRecipes';
import { GraphicsBoundary, WatchGraphics, type GraphicsStatus } from './PlayableWorld';
import { actionLabel, guardedStairsApproach, playerGuidance, type GuidanceTarget } from './playerGuidance';

const camera = { manual: true, zoom: 12, near: .1, far: 100 };
type Report = (sceneId: string, status: 'ready' | 'failed', errorCode: SceneErrorCode | null) => void;

function SceneLoader({ snapshot, summary, report, onUse }: {
  snapshot: WorldSnapshot; summary: SceneSummary; report: Report; onUse: (entityId: string) => void;
}) {
  const [prepared, setPrepared] = useState<{ record: SceneRecord; entity: Entity } | null>(null);
  const onResult = useRef(report); onResult.current = report;
  useEffect(() => {
    const controller = new AbortController();
    let retry: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const record = await api.scene(snapshot.session_id, summary.scene_id, controller.signal);
        const recipe = validateSceneRecipe(record.recipe);
        if (recipe.scene_id !== summary.scene_id || recipe.generation_id !== summary.generation_id || recipe.branch_id !== snapshot.branch_id) {
          throw new ScenePreparationError('INVALID_RECIPE', 'Scene identity does not match the session.');
        }
        const generation = await api.generation(snapshot.session_id, recipe.generation_id, controller.signal);
        const candidate = generation.candidates.find(candidate => candidate.candidate_id === recipe.candidate_id);
        const entity = candidate?.entities.find(entity => entity.entity_id === recipe.entity_id);
        if (!candidate || !entity || generation.branch_id !== recipe.branch_id || generation.scene_id !== recipe.scene_id
          || generation.selection?.selected_candidate_id !== recipe.candidate_id || candidate.source_revision !== recipe.source_revision
          || entity.template !== recipe.spec.template || !entity.position.every(Number.isFinite) || !Number.isFinite(entity.yaw)
          || candidate.scene_spec?.template !== recipe.spec.template || candidate.scene_spec?.template_version !== recipe.spec.template_version
          || candidate.scene_spec?.detail !== recipe.spec.detail || candidate.scene_spec?.dimensions_m.some((value, index) => value !== recipe.spec.dimensions_m[index])) {
          throw new ScenePreparationError('INVALID_RECIPE', 'Scene does not match its selected candidate.');
        }
        if (!controller.signal.aborted) setPrepared({ record: { ...record, recipe }, entity });
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error instanceof ScenePreparationError) {
          onResult.current(summary.scene_id, 'failed', error.code);
        } else retry = setTimeout(load, 2000);
      }
    }
    void load();
    return () => { controller.abort(); clearTimeout(retry); };
  }, [snapshot.session_id, snapshot.branch_id, summary.scene_id, summary.generation_id]);
  if (!prepared) return null;
  const entity = snapshot.entities.find(entity => entity.entity_id === prepared.entity.entity_id) ?? prepared.entity;
  const active = summary.status === 'active' && entity.status === 'active';
  return <>
    <GeneratedScene record={{ ...prepared.record, status: summary.status }} entity={entity} onResult={report} released={!!snapshot.facts['dragon.freed']} />
    {active && !(entity.template === 'shackle' && snapshot.facts['dragon.freed']) && entity.interactions.length > 0 && <mesh position={[entity.position[0], entity.position[1] + .8, entity.position[2]]}
      onClick={event => { event.stopPropagation(); onUse(entity.entity_id); }}>
      <boxGeometry args={[1, 1.6, 1]} /><meshBasicMaterial visible={false} />
    </mesh>}
  </>;
}

function ObjectiveWaypoint({ target, player, onActivate }: { target: GuidanceTarget; player: Vec3; onActivate: () => void }) {
  const dx = target.position[0] - player[0], dz = target.position[2] - player[2];
  return <group name="objective-waypoint">
    <group position={target.position}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, .055, 0]}>
        <ringGeometry args={[.72, .84, 32]} /><meshBasicMaterial color="#ffd574" toneMapped={false} />
      </mesh>
      <mesh position={[0, target.interaction ? 2.45 : .8, 0]} scale={[1, 1.55, 1]}
        onClick={event => { event.stopPropagation(); onActivate(); }}>
        <octahedronGeometry args={[.22]} /><meshBasicMaterial color="#ffe39c" toneMapped={false} />
      </mesh>
    </group>
    {Math.hypot(dx, dz) > 3 && <group position={player} rotation={[0, Math.atan2(dx, dz), 0]}>
      <mesh position={[0, .34, 1.05]} rotation={[Math.PI / 2, 0, 0]}>
        <coneGeometry args={[.17, .45, 4]} /><meshBasicMaterial color="#ffe39c" toneMapped={false} />
      </mesh>
    </group>}
  </group>;
}

function LiveScene({ snapshot, target, report, onUse, onGroundClick }: {
  snapshot: WorldSnapshot; target?: GuidanceTarget; report: Report; onUse: (entityId: string) => void; onGroundClick: (point: Vec3) => void;
}) {
  const [position, setPosition] = useState(snapshot.player.position);
  const positionRef = useRef(position);
  const tick = useRef(0);
  useFrame((_, delta) => {
    const target = snapshot.player.position;
    const current = positionRef.current;
    const amount = 1 - Math.exp(-24 * Math.min(delta, .1));
    if (Math.hypot(...current.map((value, index) => value - target[index])) < .001) return;
    // Presentation follows committed samples; it never predicts collisions or changes gameplay facts.
    const next = current.map((value, index) => value + (target[index] - value) * amount) as Vec3;
    positionRef.current = next; tick.current++; setPosition(next);
  });
  const state: ScenePresentation = {
    runId: snapshot.session_id, tick: tick.current,
    player: { position, inventory: snapshot.player.inventory },
    gateOpen: snapshot.facts['gate.open'] === true,
    dragon: snapshot.facts['dragon.distracted'] ? 'distracted' : snapshot.facts['dragon.alert'] ? 'alert' : 'idle',
    sealOwned: snapshot.player.inventory.includes('seal_1'), bridge: snapshot.facts['bridge.active'] ? 'active' : 'absent',
  };
  const planning = snapshot.generation_summaries.filter(generation => ['planning', 'selecting'].includes(generation.status)).at(-1);
  return <ScenarioScene state={state} snapshot={snapshot} onUse={() => {}} onLiveUse={onUse} onGroundClick={onGroundClick}>
    {planning && <PlanningBricks key={planning.generation_id} position={snapshot.player.position} />}
    {target && <ObjectiveWaypoint target={target} player={position}
      onActivate={() => target.interaction ? onUse(target.id) : onGroundClick(target.position)} />}
    {snapshot.scene_summaries.filter(scene => scene.status === 'active' || scene.status === 'awaiting_client').map(summary =>
      <SceneLoader key={summary.scene_id} snapshot={snapshot} summary={summary} report={report} onUse={onUse} />)}
  </ScenarioScene>;
}

export function LivePlayableWorld() {
  const runtime = useRuntime();
  const { snapshot, connection } = runtime;
  const latest = useRef(runtime); latest.current = runtime;
  const surface = useRef<HTMLDivElement>(null);
  const held = useRef(new Set<string>());
  const heartbeat = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const moving = useRef(false);
  const pendingInputs = useRef(0);
  const mounted = useRef(true);
  const callbacks = useRef(new Map<string, { status: 'ready' | 'failed'; code: SceneErrorCode | null; timer?: ReturnType<typeof setTimeout>; done?: boolean }>());
  const [notice, setNotice] = useState('');
  const [graphics, setGraphics] = useState<GraphicsStatus>('loading');
  const [viewKey, setViewKey] = useState(0);
  const canPlay = graphics === 'ready' && connection === 'connected';
  const alreadyAlerted = runtime.events.some(e => e.type === 'milestone.recorded' && e.payload.kind === 'dragon_alerted');
  const guidance = snapshot && playerGuidance(snapshot, alreadyAlerted);
  const target = guidance?.target;
  const stairDestination = snapshot && guardedStairsApproach(snapshot, alreadyAlerted);

  const clearKeys = useCallback(() => { held.current.clear(); clearInterval(heartbeat.current); heartbeat.current = undefined; }, []);
  const send = useCallback((intent: InputIntent) => {
    moving.current = intent.type === 'move_to' || intent.type === 'move_input' || intent.type === 'interact' && intent.payload.approach;
    pendingInputs.current++;
    void latest.current.sendInput(intent).then(receipt => {
      if (!receipt) return;
      if (receipt.status === 'rejected') setNotice(receipt.rejection?.code === 'STALE_INPUT'
        ? 'A newer input was already applied. Try your action again.' : receipt.rejection?.message ?? 'The server rejected this action.');
      else setNotice('');
    }).catch(error => setNotice(error instanceof Error ? error.message : 'Command could not be confirmed.'))
      .finally(() => { pendingInputs.current--; });
  }, []);
  const suspend = useCallback(() => {
    clearKeys();
    if ((moving.current || latest.current.snapshot?.movement) && latest.current.snapshot) send({ type: 'stop', payload: {} });
  }, [clearKeys, send]);
  const setGraphicsStatus = useCallback((status: GraphicsStatus) => { setGraphics(status); if (status !== 'ready') suspend(); }, [suspend]);
  const graphicsFailed = useCallback(() => setGraphicsStatus('failed'), [setGraphicsStatus]);
  useEffect(() => {
    const visibility = () => { if (document.hidden) suspend(); };
    window.addEventListener('blur', suspend); document.addEventListener('visibilitychange', visibility);
    return () => { window.removeEventListener('blur', suspend); document.removeEventListener('visibilitychange', visibility); suspend(); };
  }, [suspend]);
  useEffect(() => { if (connection !== 'connected') suspend(); }, [connection, suspend]);

  const report = useCallback<Report>((sceneId, status, code) => {
    if (!mounted.current) return;
    if (status === 'failed') {
      setNotice(`Scene could not be prepared (${code}). The existing world is retained.`);
      if (latest.current.snapshot?.scene_summaries.some(scene => scene.scene_id === sceneId && scene.status === 'active')) {
        graphicsFailed();
        return;
      }
    }
    if (callbacks.current.has(sceneId)) return;
    const result = { status, code, done: false, timer: undefined as ReturnType<typeof setTimeout> | undefined };
    callbacks.current.set(sceneId, result);
    async function deliver() {
      if (!mounted.current) return;
      const summary = latest.current.snapshot?.scene_summaries.find(scene => scene.scene_id === sceneId);
      if (!summary || summary.status !== 'awaiting_client') return;
      try {
        await latest.current.reportScene(sceneId, summary.generation_id, result.status, result.code);
        result.done = true;
        if (result.status === 'failed') setNotice(`Scene could not be prepared (${result.code}). The existing world is retained.`);
      } catch (error) {
        setNotice(error instanceof Error ? error.message : 'Scene readiness has not been confirmed.');
        if (mounted.current) result.timer = setTimeout(deliver, 2000);
      }
    }
    void deliver();
  }, [graphicsFailed]);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; for (const result of callbacks.current.values()) clearTimeout(result.timer); callbacks.current.clear(); };
  }, []);
  useEffect(() => {
    if (graphics !== 'lost' && graphics !== 'failed') return;
    for (const scene of snapshot?.scene_summaries ?? []) if (scene.status === 'awaiting_client') {
      report(scene.scene_id, 'failed', graphics === 'lost' ? 'WEBGL_CONTEXT_LOST' : 'WEBGL_UNAVAILABLE');
    }
  }, [graphics, snapshot?.scene_summaries, report]);

  function sendDirection() {
    const direction = keyDirection(held.current);
    send(direction.some(Boolean) ? { type: 'move_input', payload: { direction } } : { type: 'stop', payload: {} });
  }
  const onUse = useCallback((entityId: string) => {
    const entity = latest.current.snapshot?.entities.find(entity => entity.entity_id === entityId && entity.status !== 'pending' && entity.status !== 'carried');
    const interaction = (target?.id === entityId ? target.interaction : undefined)
      ?? entity?.interactions.find(item => item.type !== 'inspect') ?? entity?.interactions[0];
    if (!interaction) return;
    clearKeys(); surface.current?.focus({ preventScroll: true });
    send({ type: 'interact', payload: { entity_id: entityId, interaction_id: interaction.interaction_id, approach: true } });
  }, [clearKeys, send, target]);
  function walkTo(destination: Vec3) {
    if (!canPlay) return;
    clearKeys(); surface.current?.focus({ preventScroll: true });
    send({ type: 'move_to', payload: { destination } });
  }
  function keyDown(event: KeyboardEvent) {
    if (event.code === 'Escape') { event.preventDefault(); if (!event.repeat) suspend(); return; }
    if (!canPlay) return;
    if (event.code === 'KeyE' && !event.repeat && snapshot) {
      const nearby = snapshot.entities.filter(entity => entity.status !== 'pending' && entity.status !== 'carried' && entity.interactions.length
        && Math.abs(entity.position[1] - snapshot.player.position[1]) <= .5)
        .map(entity => ({ entity, distance: Math.hypot(entity.position[0] - snapshot.player.position[0], entity.position[2] - snapshot.player.position[2]) }))
        .filter(item => item.distance <= 1.25).sort((a, b) => a.distance - b.distance)[0];
      if (nearby) { event.preventDefault(); onUse(nearby.entity.entity_id); }
    }
    if (!movementKeys.has(event.code)) return;
    event.preventDefault();
    if (event.repeat || held.current.has(event.code)) return;
    held.current.add(event.code); sendDirection();
    if (heartbeat.current === undefined) heartbeat.current = setInterval(() => {
      // Hosted commits can take longer than a heartbeat; keep stops and direction changes immediate.
      if (pendingInputs.current === 0) sendDirection();
    }, 100);
  }
  function keyUp(event: KeyboardEvent) {
    if (!held.current.delete(event.code)) return;
    event.preventDefault(); sendDirection();
    if (!held.current.size) clearKeys();
  }
  useGameKeyboard({ onKeyDown: keyDown, onKeyUp: keyUp, suspendInput: suspend });

  if (!snapshot) return <section className="world"><p role="status">Waiting for the live server session…</p></section>;
  const preparing = snapshot.generation_summaries.some(generation => ['planning', 'selecting', 'awaiting_client'].includes(generation.status));
  return <section className="world local-world" aria-labelledby="live-world-title">
    <div className="ruin-stage">
      <div ref={surface} className="canvas-wrap local-surface" role="group" tabIndex={0} aria-label="Live playable ruins" aria-describedby="live-controls"
        onPointerDown={() => surface.current?.focus({ preventScroll: true })}>
        <GraphicsBoundary key={viewKey} onFailed={graphicsFailed}>
          {/* Canvas fallback is mounted as HTML even when WebGL works. Renderer errors reach GraphicsBoundary. */}
          <Canvas orthographic shadows camera={camera} dpr={[1, 1.5]} onCreated={() => setGraphicsStatus('ready')}
            fallback={<p>This browser cannot display the 3D view. The server world is retained.</p>}>
            <WatchGraphics onStatus={setGraphicsStatus} />
            <LiveScene snapshot={snapshot} target={target} report={report} onUse={entityId => { if (canPlay) onUse(entityId); }} onGroundClick={walkTo} />
          </Canvas>
        </GraphicsBoundary>
      </div>
      {(graphics === 'lost' || graphics === 'failed') && <div className="ruin-graphics-message"><p role="alert">The 3D view is unavailable. The server world is retained.</p>
        <button onClick={() => { setGraphicsStatus('loading'); setViewKey(key => key + 1); }}>Reload view</button></div>}
    </div>
    <div className="ruin-objective"><h2 id="live-world-title">{snapshot.active_objective?.description ?? 'Explore the ruins'}</h2>
      <p className="ruin-guidance" role="status" data-guidance-target={target?.id}>{guidance?.text}</p>
      <span>Royal seal <strong>{snapshot.player.inventory.includes('seal_1') ? '1' : '0'} / 1</strong></span></div>
    <div className="world-footer ruin-hud"><div className="ruin-feedback"><p role="status">{notice ||
      (snapshot.movement?.mode === 'route' && snapshot.movement.pending_interaction ? 'Walking to the selected object…' : '') ||
      (preparing ? 'The next chapter is taking shape…' : '')}</p>
      <div className="local-actions" role="group" aria-label="Live world actions">
        {snapshot.entities.filter(entity => entity.status !== 'pending' && entity.status !== 'carried' && !(entity.template === 'shackle' && snapshot.facts['dragon.freed']) && entity.interactions.length > 0).map(entity => {
          const guided = entity.entity_id === target?.id && !!target.interaction;
          const interaction = (guided ? target.interaction : undefined) ?? entity.interactions.find(item => item.type !== 'inspect') ?? entity.interactions[0];
          return <button key={entity.entity_id} disabled={!canPlay} data-entity-id={entity.entity_id} data-guided={guided || undefined} onClick={() => onUse(entity.entity_id)}>
            {actionLabel(entity, interaction, snapshot)}
          </button>;
        })}
        {target && !target.interaction && <button data-guided="true" disabled={!canPlay} onClick={() => walkTo(target.position)}>Walk to marker</button>}
        {stairDestination && <button disabled={!canPlay} onClick={() => walkTo(stairDestination)}>Approach guarded stairs</button>}
        <button disabled={!snapshot.movement} onClick={suspend}>Cancel walk</button>
      </div></div>
      <div className="ruin-help"><p id="live-controls">WASD / arrows · Click to walk · E to use · Esc to cancel</p><span>Live server · {snapshot.player.region_id}</span></div>
    </div>
  </section>;
}
