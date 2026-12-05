import { useFrame, type ThreeEvent } from '@react-three/fiber';
import { useEffect, useMemo, useRef, type ReactNode } from 'react';
import type { WorldSnapshot } from '../../../contracts/types';
import { Vector3, type Group, type OrthographicCamera } from 'three';
import { cameraLookAt, cameraOffset, cameraZoom, followTarget } from './camera';
import { avatarPose, dragonLookTarget, gateHandlePosition } from './presentation';
import { primaryAction } from './input';
import { SCENARIO, type Region } from './local/scenario';
import type { Action, EntityId, LocalState, Vec3 } from './local/types';
import { Part, SceneArtProvider, useSceneArt, type Material } from './SceneArt';
import { RuinEnvironment } from './RuinEnvironment';
import { FlyingAssembly } from './FlyingBricks';
const { palette, rules } = SCENARIO;

function FollowCamera({ position, reducedMotion }: { position: Vec3; reducedMotion: React.RefObject<boolean> }) {
  const target = useRef(position);

  useFrame(({ camera, size }, delta) => {
    const view = camera as OrthographicCamera;
    const { width, height } = size;
    if (width > 0 && height > 0 && (view.right !== width / 2 || view.top !== height / 2)) {
      view.left = -width / 2;
      view.right = width / 2;
      view.top = height / 2;
      view.bottom = -height / 2;
      view.zoom = cameraZoom(width, height);
      view.updateProjectionMatrix();
    }
    target.current = followTarget(target.current, position, delta, reducedMotion.current);
    const [x, y, z] = cameraLookAt(target.current);
    view.position.set(x + cameraOffset[0], y + cameraOffset[1], z + cameraOffset[2]);
    view.lookAt(x, y, z);
  });

  return null;
}

function Surface({ region, onClick, showArt = true, active = true, replay = 0 }: {
  region: Region; showArt?: boolean; active?: boolean; replay?: number; onClick: (event: ThreeEvent<MouseEvent>) => void;
}) {
  const { id, x, z, gradeZ, heightAtZ0, requiresBridge } = region;
  const width = x[1] - x[0];
  const depth = z[1] - z[0];
  const centerX = (x[0] + x[1]) / 2;
  const centerZ = (z[0] + z[1]) / 2;
  const middleY = heightAtZ0 + gradeZ * depth / 2;
  const slope = Math.atan(gradeZ);
  const stairs = id === 'main_stairs';
  const columns = requiresBridge ? 6 : Math.ceil(width / 2.15);
  const rows = requiresBridge ? 1 : stairs ? rules.stairRisers : Math.ceil(depth / 1.65);
  const tileX = width / columns;
  const tileZ = depth / rows;
  const stone: Material[] = ['stone', 'stone', 'chalk', 'stone', 'sandstone'];

  const art = <>
    <Part tint={requiresBridge ? 'wood' : 'grout'} at={[centerX, middleY - .11, centerZ]}
      size={[width, .22, depth * Math.hypot(1, gradeZ)]} turn={[-slope, 0, 0]} />
    {requiresBridge && [z[0] - .1, z[1] + .1].map(railZ => <group key={railZ}>
      <Part tint="wood" at={[centerX, middleY + .68, railZ]} size={[width, .12, .14]} />
      <Part tint="wood" at={[centerX, middleY - .24, railZ]} size={[width, .25, .17]} />
      {[x[0] + .14, centerX, x[1] - .14].map(postX => <Part key={postX} tint="wood"
        at={[postX, middleY + .2, railZ]} size={[.18, .96, .16]} />)}
    </group>)}
    {Array.from({ length: columns * rows }, (_, index) => {
      const column = index % columns;
      const row = Math.floor(index / columns);
      const distance = (row + .5) * tileZ;
      const thickness = stairs ? .3 : .09;
      return <Part key={index} tint={requiresBridge ? 'bridge' : stone[(column * 7 + row * 3 + column * row) % stone.length]}
        at={[x[0] + (column + .5) * tileX, heightAtZ0 + gradeZ * distance - thickness / 2 + .012, z[0] + distance]}
        size={[tileX - .012, thickness, tileZ * (stairs ? 1 : Math.hypot(1, gradeZ)) - .012]}
        turn={stairs ? undefined : [-slope, 0, 0]} shadow={false} />;
    })}
    </>;
  return <group name={id}>
    {active && <mesh position={[centerX, middleY, centerZ]} rotation={[-Math.PI / 2 - slope, 0, 0]} onClick={onClick}>
      <planeGeometry args={[width, depth * Math.hypot(1, gradeZ)]} />
      <meshBasicMaterial visible={false} />
    </mesh>}
    {showArt && (requiresBridge ? <FlyingAssembly key={replay} active={active} replay={replay > 0}>{art}</FlyingAssembly> : art)}
  </group>;
}

function Adventurer({ position, tick, reducedMotion }: { position: Vec3; tick: number; reducedMotion: React.RefObject<boolean> }) {
  const body = useRef<Group>(null);
  const previous = useRef(position);
  const previousTick = useRef(tick);
  const left = useRef<Group>(null);
  const right = useRef<Group>(null);

  const pose = useRef({ heading: -2.1, phase: 0, stride: 0 });
  useFrame(() => {
    if (previousTick.current !== tick) {
      pose.current = avatarPose(previous.current, position, pose.current.heading, pose.current.phase, reducedMotion.current);
      previous.current = position;
      previousTick.current = tick;
    }
    if (body.current) body.current.rotation.y = pose.current.heading;
    if (left.current) left.current.rotation.x = pose.current.stride;
    if (right.current) right.current.rotation.x = -pose.current.stride;
  });

  return <group name={rules.playerId} position={position}>
    <group ref={body} rotation={[0, -2.1, 0]}>
      {[-1, 1].map(side => <group key={side} ref={side < 0 ? left : right} position={[side * .13, .29, 0]}>
        <Part shape="post" tint="lining" at={[0, -.095, 0]} size={[.15, .19, .16]} />
        <Part shape="ball" tint="leather" at={[0, -.23, .046]} size={[.2, .145, .3]} />
      </group>)}
      <Part shape="cloak" tint="lining" at={[0, .47, -.018]} size={[.73, .49, .62]} />
      <Part shape="cloak" tint="hood" at={[0, .5, .01]} size={[.67, .49, .57]} />
      <Part shape="ball" tint="hood" at={[0, .754, -.04]} size={[.65, .21, .56]} />
      <Part shape="ball" tint="hood" at={[0, .988, -.025]} size={[.69, .57, .62]} />
      <Part shape="cone" tint="hood" at={[0, .98, -.35]} size={[.48, .55, .52]} turn={[-1.03, 0, 0]} />
      <Part shape="ball" tint="lining" at={[0, .966, .223]} size={[.49, .385, .15]} />
      <Part shape="ball" tint="face" at={[0, .935, .28]} size={[.36, .29, .13]} />
      {[-1, 1].map(side => <group key={side}>
        <Part shape="ball" tint="dark" at={[side * .069, .966, .342]} size={[.036, .045, .018]} />
        <Part shape="ball" tint="hood" at={[side * .279, .529, .036]} size={[.18, .35, .19]} turn={[0, 0, side * .23]} />
        <Part shape="ball" tint="face" at={[side * .32, .406, .074]} size={[.13, .135, .14]} />
      </group>)}
      <Part tint="leatherTrim" at={[.02, .57, -.251]} size={[.066, .34, .045]} turn={[0, 0, -.79]} />
      <Part tint="leather" at={[.155, .465, -.302]} size={[.31, .24, .15]} turn={[0, -.18, .19]} />
      <Part tint="leatherTrim" at={[.146, .548, -.37]} size={[.31, .104, .04]} turn={[0, -.18, .19]} />
      <Part tint="gold" at={[.156, .515, -.398]} size={[.055, .056, .018]} />
      <Part shape="ball" tint="gold" at={[0, .713, .275]} size={[.088, .088, .055]} />
    </group>
  </group>;
}

function ActorPosition({ id, position, reducedMotion, children }: {
  id: EntityId; position: Readonly<Vec3>; reducedMotion: React.RefObject<boolean>; children: ReactNode;
}) {
  const group = useRef<Group>(null);
  const start = useRef(position);
  const target = useRef(new Vector3());
  useFrame((_, dt) => {
    if (group.current) group.current.position.lerp(target.current.set(...position), reducedMotion.current ? 1 : 1 - Math.exp(-4 * dt));
  });
  return <group ref={group} name={id} position={start.current}>{children}</group>;
}

function Dragon({ mood, reducedMotion, bellPosition }: { mood: LocalState['dragon']; reducedMotion: React.RefObject<boolean>; bellPosition?: Vec3 }) {
  const head = useRef<Group>(null);
  const wings = useRef<Group>(null);
  const look = useRef(new Vector3());

  useFrame(({ clock }) => {
    if (!head.current || !wings.current) return;
    const idle = reducedMotion.current ? 0 : Math.sin(clock.elapsedTime * 1.45) * .028;
    head.current.position.y = (mood === 'alert' ? .71 : .48) + idle;
    const target = dragonLookTarget(mood, bellPosition);
    if (target && head.current.parent) {
      const local = head.current.parent.worldToLocal(look.current.set(...target)).sub(head.current.position);
      head.current.rotation.y = Math.atan2(-local.x, -local.z);
    } else head.current.rotation.y = .23;
    head.current.rotation.x = mood === 'alert' ? .18 : 0;
    wings.current.rotation.x = (mood === 'alert' ? .19 : -.03) + idle;
  });

  return <group rotation={[0, .45, 0]}>
    <Part shape="ball" tint="dragon" at={[0, .39, .16]} size={[1.19, .73, 1.39]} />
    <Part shape="ball" tint="dragonShade" at={[0, .255, -.27]} size={[.87, .45, .8]} />
    <Part shape="ball" tint="dragon" at={[.42, .24, .57]} size={[.56, .35, .47]} turn={[0, -.4, -.1]} />
    <Part shape="ball" tint="dragon" at={[.66, .155, .5]} size={[.49, .22, .32]} turn={[0, -.45, 0]} />
    <Part shape="cone" tint="dragonShade" at={[.807, .17, .37]} size={[.22, .38, .19]} turn={[-.86, 0, -.68]} />
    {[-1, 1].map(side => <group key={side}>
      <Part shape="ball" tint="dragon" at={[side * .39, .2, -.48]} size={[.45, .34, .59]} />
      <Part shape="ball" tint="dragonShade" at={[side * .45, .11, -.685]} size={[.34, .2, .39]} />
      <Part shape="ball" tint="dragon" at={[side * .43, .21, .27]} size={[.52, .42, .64]} />
      {[-.09, .045].map(offset => <Part key={offset} shape="cone" tint="horn"
        at={[side * .45 + offset, .11, -.86]} size={[.075, .15, .073]} turn={[-Math.PI / 2, 0, 0]} />)}
    </group>)}
    <group ref={wings}>
      {[-1, 1].map(side => <group key={side} position={[side * .16, .47, -.11]} scale={[side * .81, 1, 1]}>
        <Part shape="wing" tint="membrane" at={[0, 0, 0]} size={[1, 1, 1]} />
        <Part shape="ball" tint="dragon" at={[.28, .41, -.027]} size={[.11, 1.03, .12]} turn={[0, 0, -.59]} />
        <Part shape="ball" tint="dragon" at={[.697, .584, .26]} size={[.087, .83, .1]} turn={[.87, 0, .39]} />
        <Part shape="cone" tint="horn" at={[.56, .832, -.06]} size={[.095, .199, .085]} turn={[0, 0, -.52]} />
      </group>)}
    </group>
    <group ref={head} position={[0, .48, -.59]}>
      <Part shape="ball" tint="dragon" at={[0, .019, -.01]} size={[.64, .53, .65]} />
      <Part shape="ball" tint="dragonShade" at={[0, -.14, -.225]} size={[.52, .18, .47]} />
      <Part shape="ball" tint="dragon" at={[0, -.086, -.31]} size={[.52, .23, .46]} />
      {[-1, 1].map(side => <group key={side}>
        <Part shape="cone" tint="horn" at={[side * .207, .291, .077]} size={[.194, .43, .189]} turn={[.36, 0, -side * .3]} />
        <Part shape="cone" tint="dragonShade" at={[side * .3, .06, .071]} size={[.12, .25, .14]} turn={[.48, 0, -side]} />
        <Part shape="ball" tint="horn" at={[side * .247, .019, -.201]} size={[.155, .115, .104]} />
        <Part shape="ball" tint="dark" at={[side * .282, .017, -.222]} size={[.069, .094, .072]} />
        <Part shape="ball" tint="dark" at={[side * .117, -.02, -.489]} size={[.054, .038, .021]} />
      </group>)}
    </group>
  </group>;
}

function Bell() {
  return <>
    <Part tint="sandstone" at={[0, .11, 0]} size={[.92, .22, .91]} />
    {[-.33, .33].map(x => <group key={x} position={[x, 0, 0]}>
      <Part tint="wood" at={[0, .83, 0]} size={[.144, 1.52, .215]} />
      <Part tint="leather" at={[0, 1.35, 0]} size={[.185, .107, .256]} />
      <Part shape="post" tint="iron" at={[0, 1.351, .136]} size={[.07, .04, .07]} turn={[Math.PI / 2, 0, 0]} />
    </group>)}
    <Part tint="wood" at={[0, 1.54, 0]} size={[.98, .193, .23]} />
    <Part shape="post" tint="iron" at={[0, 1.402, 0]} size={[.078, .25, .078]} />
    <Part shape="bell" tint="gold" at={[0, 1.07, 0]} size={[.8, .82, .8]} />
    <Part shape="ball" tint="goldShade" at={[0, .826, 0]} size={[.12, .16, .12]} />
  </>;
}

function Seal({ owned }: { owned: boolean }) {
  return <>
    <Part tint="chalk" at={[0, .071, 0]} size={[.93, .142, .93]} />
    <Part tint="sandstone" at={[0, .24, 0]} size={[.71, .22, .71]} />
    <Part tint="chalk" at={[0, .384, 0]} size={[.87, .12, .87]} />
    <Part tint="goldShade" at={[.362, .24, 0]} size={[.015, .155, .155]} turn={[Math.PI / 4, 0, 0]} />
    {!owned && <group position={[0, .79, 0]} rotation={[0, .72, 0]}>
      <Part shape="coin" tint="gold" at={[0, 0, 0]} size={[.73, .122, .73]} turn={[Math.PI / 2, 0, 0]} />
      <Part shape="coin" tint="goldShade" at={[0, 0, .065]} size={[.61, .023, .61]} turn={[Math.PI / 2, 0, 0]} />
      <Part tint="gold" at={[0, -.119, .09]} size={[.34, .047, .029]} />
      {[-1, 0, 1].map(side => <Part key={side} shape="cone" tint="gold" at={[side * .116, .02, .09]}
        size={[.15, .247 - Math.abs(side) * .04, .049]} turn={[0, 0, -side * .38]} />)}
      <Part tint="gold" at={[0, -.032, .091]} size={[.31, .118, .031]} />
    </group>}
  </>;
}

function Gate({ open }: { open: boolean }) {
  return <>
    {[-1, 1].map(side => <group key={side} position={[side * 1.5, 0, .48]} rotation={[0, open ? Math.PI : 0, 0]}>
      {Array.from({ length: 5 }, (_, i) => {
        const offset = .14 + i * .28;
        const span = 1.5 - offset;
        const height = 1.06 + Math.sqrt(1.5 ** 2 - span ** 2) * .86;
        return <Part key={i} tint="iron" at={[-side * offset, height / 2, 0]} size={[.081, height, .102]} />;
      })}
      {[.27, .81, 1.35].map(y => <Part key={y} tint="iron" at={[-side * .75, y, -.027]} size={[1.47, .099, .097]} />)}
    </group>)}
    <group position={gateHandlePosition}>
    <Part tint="goldShade" at={[.04, -.05, -.01]} size={[.24, .27, .11]} />
    <Part shape="post" tint="iron" at={[-.01, .14, -.05]} size={[.072, .38, .071]} turn={[0, 0, open ? -.55 : .55]} />
    <Part shape="ball" tint="gold" at={[open ? .1 : -.11, .31, -.05]} size={[.135, .135, .135]} />
    </group>
  </>;
}

export type ScenePresentation = Pick<LocalState, 'runId' | 'tick' | 'player' | 'gateOpen' | 'dragon' | 'sealOwned' | 'bridge'>;
interface ScenarioSceneProps {
  state: ScenePresentation;
  onGroundClick: (point: Vec3) => void;
  onUse: (entityId: EntityId, action: Action) => void;
  snapshot?: WorldSnapshot;
  onLiveUse?: (entityId: string) => void;
  children?: ReactNode;
  buildReplay?: number;
}
function ScenarioContents({ state, onGroundClick, onUse, snapshot, onLiveUse, children, buildReplay = 0 }: ScenarioSceneProps) {
  const art = useSceneArt();
  const reducedMotion = useRef(false);
  const ringingBell = useMemo(() => {
    for (const id of snapshot?.activated_interaction_ids ?? []) {
      const source = snapshot?.entities.find(entity => entity.interactions.some(i =>
        i.interaction_id === id && i.type === 'ring' && i.parameters.target_entity_id === 'dragon_1'));
      if (source) return source.position;
    }
  }, [snapshot?.entities, snapshot?.activated_interaction_ids]);
  useEffect(() => {
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => { reducedMotion.current = preference.matches; };
    update();
    preference.addEventListener('change', update);
    return () => preference.removeEventListener('change', update);
  }, []);

  function pickGround(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onGroundClick(event.point.toArray());
  }

  return <>
    <FollowCamera position={state.player.position} reducedMotion={reducedMotion} />
    <fog attach="fog" args={['#A4BDB0', 28, 72]} />
    <hemisphereLight args={['#E5F1E9', '#647E70', 1.35]} />
    <directionalLight color={palette.warmLight} position={[-4, 14, 8]} intensity={2.55}
      castShadow shadow-mapSize={[2048, 2048]} shadow-camera-left={-21} shadow-camera-right={21}
      shadow-camera-top={19} shadow-camera-bottom={-19} shadow-camera-far={44} shadow-normalBias={.035} />
    <RuinEnvironment player={state.player.position} reducedMotion={reducedMotion} />
    {!snapshot && <group name="arrival-marker" position={[rules.arrivalCell[0] + .5, 2.03, rules.arrivalCell[1] + .5]}>
      <Part tint="goldShade" at={[0, 0, 0]} size={[.9, .025, .9]} shadow={false} />
      <Part tint="gold" at={[0, .018, 0]} size={[.55, .015, .55]} turn={[0, Math.PI / 4, 0]} shadow={false} />
    </group>}
    {(snapshot ? snapshot.navigation.regions.filter(region => region.active).map(region => ({
      id: region.region_id, x: region.x, z: region.z, heightAtZ0: region.height_at_z0, gradeZ: region.grade_z, requiresBridge: region.requires_bridge,
    })) : SCENARIO.regions.filter(region => !region.requiresBridge || state.bridge !== 'absent'))
      .map(region => <Surface key={`${state.runId}:${region.id}`} region={region} onClick={pickGround}
        active={!region.requiresBridge || state.bridge === 'active'} replay={buildReplay} showArt={!snapshot || !region.requiresBridge} />)}
    {(snapshot ? snapshot.entities.filter(entity => entity.status !== 'pending' && entity.status !== 'carried'
      && ['dragon_1', 'bell_1', 'gate_1', 'seal_1'].includes(entity.entity_id)).map(entity => ({ id: entity.entity_id as EntityId, position: entity.position })) : SCENARIO.entities).map(({ id, position }) => {
      const gate = id === 'gate_1';
      const dragon = id === 'dragon_1';
      const seal = id === 'seal_1';
      return <ActorPosition key={id} id={id} position={position} reducedMotion={reducedMotion}>
        {gate ? <Gate open={state.gateOpen} /> : dragon ? <Dragon mood={state.dragon} reducedMotion={reducedMotion}
          bellPosition={ringingBell} />
          : seal ? <Seal owned={state.sealOwned} /> : <Bell />}
        {!(seal && state.sealOwned) && <mesh dispose={null} geometry={art.geometry.hitbox}
          position={gate ? (state.gateOpen ? gateHandlePosition : [0, .83, .48]) : [0, dragon ? .57 : .77, 0]}
          scale={gate ? (state.gateOpen ? [.4, .88, .42] : [3.3, 1.7, .45]) : dragon ? [1.8, 1.17, 1.77] : [1, 1.55, 1]}
          onClick={(event) => { event.stopPropagation(); if (onLiveUse) onLiveUse(id); else onUse(id, primaryAction[id]); }}>
          <meshBasicMaterial visible={false} />
        </mesh>}
      </ActorPosition>;
    })}
    {children}
    <Adventurer key={state.runId} position={state.player.position} tick={state.tick} reducedMotion={reducedMotion} />
  </>;
}

export function ScenarioScene(props: ScenarioSceneProps) {
  return <SceneArtProvider><ScenarioContents {...props} /></SceneArtProvider>;
}
