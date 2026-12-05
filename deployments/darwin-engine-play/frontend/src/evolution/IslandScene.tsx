import { useFrame, useThree } from '@react-three/fiber';
import { useEffect, useLayoutEffect, useRef } from 'react';
import { Group, OrthographicCamera, Vector3 } from 'three';
import { Part, SceneArtProvider, type Material } from '../game/SceneArt';
import { newHandoffs, roleIds, agentRoleIds, roleInfo, type IslandRole, type IslandState } from './islandState';
import { advanceKeeper, createKeeperMotion, home, keeperTask, stations, type Delivery, type KeeperTask } from './islandMotion';
import { keeperMood, moodColors, type IslandPresence, type KeeperMood } from './islandPresence';

const cloaks: Record<IslandRole, Material> = { router: 'gold', director: 'canopy', validator: 'hood', builder: 'dragon', narrative: 'chalk', gateway: 'chalk' };
export type KeeperLabel = { id: IslandRole; x: number; y: number };

function Keeper({ id, selected, task, mood, reduced, idleMotion, journey, figures, onSelect, onHover }: {
  id: IslandRole; selected: boolean; task: KeeperTask; mood: KeeperMood; reduced: boolean; idleMotion: boolean;
  journey: React.RefObject<Partial<Record<IslandRole, Delivery>>>;
  figures: React.RefObject<Partial<Record<IslandRole, Group>>>; onSelect: (id: IslandRole) => void;
  onHover: (id: IslandRole | null) => void;
}) {
  const figure = useRef<Group>(null);
  const body = useRef<Group>(null);
  const arm = useRef<Group>(null);
  const head = useRef<Group>(null);
  const leftArm = useRef<Group>(null);
  const leftFoot = useRef<Group>(null);
  const rightFoot = useRef<Group>(null);
  const motion = useRef(createKeeperMotion(id, mood));
  useLayoutEffect(() => {
    if (figure.current) figures.current[id] = figure.current;
    return () => { delete figures.current[id]; };
  }, [figures, id]);
  useFrame((_, delta) => {
    if (!figure.current || !body.current || !arm.current) return;
    const m = motion.current;
    advanceKeeper(m, task, journey.current[id], !reduced && (idleMotion || !!task), delta, mood);
    figure.current.position.set(...m.position);
    figure.current.rotation.y = m.yaw;
    figure.current.userData.action = m.action;
    figure.current.userData.mood = mood;
    figure.current.userData.moodTime = m.moodTime;
    const strolling = m.action === 'stroll';
    const walking = m.action === 'walk' || strolling;
    const working = !['rest', 'walk', 'look', 'stretch', 'stroll'].includes(m.action);
    const moving = walking || working;
    // Cosmetic resting poses are independent of pipeline progress. Offset each
    // keeper's rhythm so the island feels inhabited rather than synchronized.
    const resting = !reduced && idleMotion && !moving;
    const phase = m.elapsed + roleIds.indexOf(id) * 1.7;
    const breath = Math.sin(phase * 1.5);
    const gait = Math.sin(m.elapsed * (m.delivering ? 13 : strolling ? 5 : 9));
    body.current.position.y = walking ? Math.abs(gait) * (strolling ? .025 : .07) : resting ? (breath + 1) * .006 : 0;
    body.current.scale.y = resting ? 1 + breath * .012 : 1;
    body.current.rotation.z = walking ? gait * .045 : resting ? Math.sin(phase * .8) * .025 : 0;
    body.current.rotation.x = walking ? .08 : m.action === 'collect' ? .28 : m.action === 'map' ? .16 : 0;
    if (leftFoot.current) leftFoot.current.rotation.x = walking ? gait * (strolling ? .25 : .65) : 0;
    if (rightFoot.current) rightFoot.current.rotation.x = walking ? -gait * (strolling ? .25 : .65) : 0;
    if (head.current) {
      head.current.rotation.y = m.action === 'route' ? Math.sin(m.actionTime * 1.1) * .3 : m.action === 'map' ? Math.sin(m.actionTime) * .16 : resting ? Math.sin(phase * .55) * (m.action === 'look' ? .32 : .18) : 0;
      head.current.rotation.x = ['read', 'write'].includes(m.action) ? .2 : m.action === 'map' ? .13 : resting ? Math.sin(phase * .9) * .025 : 0;
    }
    const beat = m.actionTime;
    arm.current.rotation.x = walking ? -gait * .4 : m.action === 'hammer' ? -.4 - (Math.sin(beat * 8) + 1) * .65
      : m.action === 'write' ? -.7 + Math.sin(beat * 7) * .08 : m.action === 'read' ? -.65 + Math.sin(beat * 2) * .1 : m.action === 'collect' ? -.65
      : m.action === 'map' ? -.55 + Math.sin(beat * 2) * .18 : m.action === 'deliver' ? -.85
      : m.action === 'route' ? -.25 + Math.sin(beat) * .12 : -.15 + (resting ? breath * .035 : 0);
    arm.current.rotation.z = ['map', 'write', 'route'].includes(m.action) ? Math.sin(beat * 1.7) * .25 : 0;
    if (leftArm.current) leftArm.current.rotation.x = walking ? gait * .5 : m.action === 'read' ? -.7 : -.12;
    if (m.action === 'stretch') {
      const stretch = Math.sin(Math.min(1, m.actionTime / 2) * Math.PI);
      arm.current.rotation.z = -.55 * stretch;
      if (leftArm.current) leftArm.current.rotation.z = .55 * stretch;
      body.current.rotation.x = -.08 * stretch;
    } else if (leftArm.current) leftArm.current.rotation.z = 0;

    // Connection and failure poses take precedence over recorded work. The
    // short nod is a reaction to a transition, never a looping celebration.
    const reaction = reduced ? 0 : Math.max(0, 1 - m.moodTime / 2);
    if (mood === 'disconnected' || mood === 'failed') {
      body.current.rotation.x = mood === 'failed' ? .18 : .12;
      body.current.rotation.z = 0;
      arm.current.rotation.x = .25;
      if (leftArm.current) leftArm.current.rotation.x = .2;
      if (head.current) {
        head.current.rotation.x = .3;
        head.current.rotation.y = mood === 'failed' ? Math.sin(m.moodTime * 7) * .2 * reaction : 0;
      }
    } else if (mood === 'connecting') {
      const gateway = stations.gateway;
      const toward = Math.atan2(gateway[0] - m.position[0], gateway[2] - m.position[2]);
      figure.current.rotation.y = toward;
      arm.current.rotation.x = .05;
      if (head.current) {
        head.current.rotation.x = -.08;
        head.current.rotation.y = reduced ? 0 : Math.sin(phase * .7) * .22;
      }
    } else if (!working && (mood === 'success' || m.greeting)) {
      if (!walking && m.action !== 'stretch') arm.current.rotation.x = -.25 - Math.sin(m.moodTime * Math.PI / 2) * .8 * reaction;
      if (head.current) head.current.rotation.x = -.06 + Math.sin(m.moodTime * 5) * .18 * reaction;
    }
  });
  return <group ref={figure} name={`keeper-${id}`} position={motion.current.position}>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, .025, 0]}>
      <ringGeometry args={[.48, .53, 32]} /><meshBasicMaterial color={selected ? '#f1d797' : moodColors[mood]} />
    </mesh>
    <group ref={body}>
      <Part shape="cloak" tint={cloaks[id]} at={[0, .59, 0]} size={[.85, .9, .85]} />
      <group ref={head} position={[0, 1.17, 0]}>
        <Part shape="ball" tint={cloaks[id]} at={[0, 0, 0]} size={[.65, .68, .65]} />
        <Part shape="ball" tint="dark" at={[0, -.01, .25]} size={[.4, .36, .13]} />
        {[-.09, .09].map(x => <Part key={x} shape="ball" tint="horn" at={[x, .01, .315]} size={[.045, .045, .025]} />)}
      </group>
      <Part tint="gold" at={[0, .92, .28]} size={[.13, .13, .06]} />
      <group ref={leftFoot} position={[-.16, .28, 0]}><Part tint="leather" at={[0, -.15, .1]} size={[.2, .17, .31]} /></group>
      <group ref={rightFoot} position={[.16, .28, 0]}><Part tint="leather" at={[0, -.15, .1]} size={[.2, .17, .31]} /></group>
      <group ref={leftArm} position={[-.32, .76, .05]}><Part shape="post" tint={cloaks[id]} at={[0, -.1, .1]} size={[.2, .42, .2]} turn={[-.6, 0, 0]} /></group>
      <group ref={arm} position={[.32, .76, .05]}>
        <Part shape="post" tint={cloaks[id]} at={[0, -.1, .1]} size={[.2, .42, .2]} turn={[-.6, 0, 0]} />
        {id === 'director' && <><Part tint="chalk" at={[.03, -.12, .32]} size={[.32, .06, .4]} /><Part tint="gold" at={[.03, -.07, .32]} size={[.08, .025, .15]} /></>}
        {(id === 'validator' || id === 'narrative') && <><Part tint="leather" at={[.02, -.12, .32]} size={[.33, .12, .4]} /><Part tint="chalk" at={[.02, -.04, .32]} size={[.28, .03, .35]} /></>}
        {id === 'builder' && <><Part shape="post" tint="wood" at={[.03, .05, .32]} size={[.08, .5, .08]} /><Part tint="iron" at={[.03, .3, .32]} size={[.36, .18, .18]} /></>}
        {id === 'router' && <><Part shape="post" tint="wood" at={[.03, -.03, .32]} size={[.07, 1.3, .07]} /><Part shape="ball" tint="gold" at={[.03, .67, .32]} size={[.24, .32, .24]} /></>}
      </group>
    </group>
    <mesh position={[0, .8, 0]} onClick={e => { e.stopPropagation(); onSelect(id); }}
      onPointerOver={e => { e.stopPropagation(); onHover(id); document.body.style.cursor = 'pointer'; }} onPointerOut={() => { onHover(null); document.body.style.cursor = ''; }}>
      <boxGeometry args={[1.1, 1.7, 1.1]} /><meshBasicMaterial transparent opacity={0} depthWrite={false} />
    </mesh>
  </group>;
}

function Station({ id, selected, onSelect, onHover }: { id: IslandRole; selected: boolean; onSelect: (id: IslandRole) => void; onHover: (id: IslandRole | null) => void }) {
  return <group position={stations[id]}>
    <Part shape="post" tint="stone" at={[0, -.02, 0]} size={[2.5, .22, 2.5]} />
    {id === 'director' && <>
      <Part tint="wood" at={[0, .6, -.1]} size={[1.5, .16, 1]} />
      {[-.5, .5].map(x => <Part key={x} tint="wood" at={[x, .3, -.1]} size={[.15, .55, .65]} />)}
      <Part tint="chalk" at={[0, .7, -.1]} size={[1.15, .025, .7]} />
      <Part tint="water" at={[-.1, .73, -.1]} size={[.08, .02, .6]} turn={[0, .5, 0]} />
      <Part shape="cone" tint="gold" at={[.3, .83, -.3]} size={[.17, .2, .17]} />
      <Part tint="sandstone" at={[-1.45, .32, .85]} size={[.6, .6, .6]} />
      <Part tint="chalk" at={[-1.45, .65, .85]} size={[.55, .06, .45]} />
    </>}
    {id === 'validator' && <>
      <Part tint="sandstone" at={[0, .55, -.2]} size={[1.65, 1, .6]} />
      {[0, 1, 2, 3, 4].map(i => <Part key={i} tint={i % 2 ? 'leather' : 'hood'} at={[-.6 + i * .3, 1.2, -.2]} size={[.19, .45 + i % 2 * .12, .4]} />)}
      <Part tint="chalk" at={[0, 1.05, -.2]} size={[1.85, .1, .8]} />
      <Part shape="ring" tint="gold" at={[0, .64, .13]} size={[.7, .7, .7]} />
    </>}
    {id === 'builder' && <>
      <Part tint="wood" at={[0, .6, -.25]} size={[1.6, .2, 1]} />
      {[-.6, .6].map(x => <Part key={x} tint="wood" at={[x, .3, -.25]} size={[.15, .6, .7]} />)}
      <Part tint="iron" at={[.2, .84, -.2]} size={[.55, .33, .4]} />
      <Part tint="iron" at={[.2, 1, -.2]} size={[.85, .12, .45]} />
      {[0, 1, 2].map(i => <Part key={i} tint="bridge" at={[.9, .15 + i * .13, .4]} size={[.5, .1, .8]} />)}
    </>}
    {id === 'router' && <>
      <Part tint="sandstone" at={[0, .45, -.1]} size={[1.4, .8, 1]} />
      <Part shape="ring" tint="gold" at={[0, .94, -.1]} size={[1.1, 1.1, 1.1]} turn={[-Math.PI / 2, 0, 0]} />
      <Part tint="iron" at={[0, 1, -.1]} size={[.08, .08, .95]} turn={[0, .6, 0]} />
      {[-.45, .45].map(x => <Part key={x} shape="ball" tint="water" at={[x, .95, -.1]} size={[.18, .18, .18]} />)}
    </>}
    {id === 'narrative' && <>
      <Part tint="wood" at={[0, .62, -.1]} size={[1.6, .16, 1]} />
      {[-.6, .6].map(x => <Part key={x} tint="wood" at={[x, .3, -.1]} size={[.15, .6, .7]} />)}
      <Part tint="chalk" at={[0, .73, .05]} size={[.8, .05, .55]} />
      <Part tint="leather" at={[-.5, .8, -.25]} size={[.3, .2, .4]} />
      <Part shape="post" tint="iron" at={[.5, .81, -.15]} size={[.16, .18, .16]} />
      <Part shape="cone" tint="chalk" at={[.5, 1.1, -.15]} size={[.1, .6, .1]} turn={[0, 0, -.3]} />
    </>}
    {id === 'gateway' && <>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, .13, 0]}>
        <ringGeometry args={[1.2, 1.27, 48]} /><meshBasicMaterial color={selected ? '#f1d797' : '#789d84'} />
      </mesh>
      <mesh position={[0, 1, -.3]} onClick={e => { e.stopPropagation(); onSelect('gateway'); }}
        onPointerOver={e => { e.stopPropagation(); onHover('gateway'); document.body.style.cursor = 'pointer'; }} onPointerOut={() => { onHover(null); document.body.style.cursor = ''; }}>
        <boxGeometry args={[2, 2.4, 1]} /><meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>
      {[-.7, .7].map(x => <group key={x}><Part tint="sandstone" at={[x, .85, -.3]} size={[.4, 1.7, .5]} /><Part tint="moss" at={[x, 1.7, -.3]} size={[.55, .15, .65]} /></group>)}
      <Part tint="chalk" at={[0, 1.92, -.3]} size={[1.9, .35, .6]} />
      <Part tint="gold" at={[0, 1.92, .02]} size={[.23, .23, .06]} turn={[0, 0, Math.PI / 4]} />
      <mesh position={[0, .95, -.3]}><planeGeometry args={[1, 1.6]} /><meshStandardMaterial color="#67ada0" emissive="#286a60" transparent opacity={.42} /></mesh>
    </>}
  </group>;
}

function Terrain() {
  return <>
    <Part shape="post" tint="cliff" at={[0, -.9, 0]} size={[13, 1.6, 13]} />
    <Part shape="post" tint="shale" at={[0, -.25, 0]} size={[13.2, .45, 13.2]} />
    <Part shape="post" tint="moss" at={[0, -.06, 0]} size={[13, .2, 13]} />
    <Part shape="post" tint="sandstone" at={[0, .04, 0]} size={[2.1, .15, 2.1]} />
    <Part shape="ring" tint="gold" at={[0, .13, 0]} size={[1.5, 1.5, 1.5]} turn={[-Math.PI / 2, 0, 0]} />
    {[0, 1, 2, 3].map(i => <Part key={i} shape="cone" tint="chalk" at={[Math.sin(i * Math.PI / 2) * .45, .17, Math.cos(i * Math.PI / 2) * .45]} size={[.17, .23, .17]} />)}
    {roleIds.flatMap(id => [1, 2, 3, 4].map(i => <Part key={`${id}-${i}`} tint={i % 2 ? 'stone' : 'sandstone'}
      at={[home(id)[0] * i / 5, .08, home(id)[2] * i / 5]} size={[.58, .08, .5]} turn={[0, i * .2, 0]} />))}
    {Array.from({ length: 15 }, (_, i) => {
      const angle = i * Math.PI * 2 / 15;
      return <group key={i} position={[Math.cos(angle) * 6, 0, Math.sin(angle) * 6]}>
        <Part shape="rock" tint={i % 2 ? 'sandstone' : 'shale'} at={[0, -.1, 0]} size={[.9, .65, .9]} />
        <Part shape="rock" tint="leaf" at={[.12, .2, 0]} size={[.5, .5, .6]} />
        {i % 3 === 0 && <>
          <Part shape="post" tint="bark" at={[0, .55, 0]} size={[.18, 1.2, .18]} />
          <Part shape="cone" tint="canopy" at={[0, 1.2, 0]} size={[1.1, 1.65, 1.1]} />
          <Part shape="cone" tint="canopyLight" at={[0, 1.8, 0]} size={[.75, 1.1, .75]} />
        </>}
      </group>;
    })}
    {[-1, 1].map(x => <group key={x} position={[x * 4.2, 0, 2]}>
      <Part shape="post" tint="sandstone" at={[0, .35, 0]} size={[.35, .7, .35]} />
      <Part shape="ball" tint="gold" at={[0, .8, 0]} size={[.3, .4, .3]} />
      <pointLight position={[0, 1, 0]} color="#ffd298" intensity={3} distance={4} />
    </group>)}
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.85, 0]} receiveShadow><planeGeometry args={[200, 200]} /><meshStandardMaterial color="#487d78" roughness={.85} /></mesh>
    <Part shape="ring" tint="ripple" at={[0, -1.82, 0]} size={[15, 15, 1]} turn={[-Math.PI / 2, 0, 0]} />
  </>;
}

export function IslandScene({ state, presence, selected, reduced, idleMotion, onSelect, onHover, onLabels, onFailure }: {
  state: IslandState; presence: IslandPresence; selected: IslandRole; reduced: boolean; idleMotion: boolean; onSelect: (id: IslandRole) => void;
  onLabels: (labels: KeeperLabel[]) => void; onFailure: () => void;
  onHover: (id: IslandRole | null) => void;
}) {
  const { camera, size, gl, scene, invalidate } = useThree();
  const previous = useRef<IslandState | null>(null);
  const journeys = useRef<Partial<Record<IslandRole, Delivery>>>({});
  const figures = useRef<Partial<Record<IslandRole, Group>>>({});
  const labelClock = useRef(0);
  const labelPoint = useRef(new Vector3());
  useEffect(() => {
    let mounted = true;
    // Demand rendering needs a final frame after asynchronous shader compilation.
    // Otherwise a reduced-motion or historical view can stop at an empty frame.
    void gl.compileAsync(scene, camera).then(() => {
      if (mounted) invalidate();
    }).catch(() => { if (mounted) onFailure(); });
    return () => { mounted = false; };
  }, [gl, scene, camera, invalidate, onFailure]);
  useFrame((_, delta) => {
    if (reduced || !(state.live || idleMotion)) return;
    labelClock.current += delta;
    if (labelClock.current < .1) return;
    labelClock.current = 0;
    const labels = roleIds.map(id => {
      const figure = figures.current[id];
      const point = labelPoint.current;
      if (figure) point.copy(figure.position); else point.set(...(id === 'gateway' ? stations[id] : home(id)));
      point.y = id === 'gateway' ? 2.6 : 2.1; point.project(camera);
      return { id, x: (point.x + 1) * 50, y: (1 - point.y) * 50 };
    });
    // Keep names readable while a courier stands next to another keeper.
    const width = (label: KeeperLabel) => roleInfo[label.id].name.length * 7.5 + 18;
    for (let i = 1; i < labels.length; i++) {
      for (let attempt = 0; attempt < i; attempt++) {
        const overlap = labels.slice(0, i).find(other =>
          Math.abs(other.x - labels[i].x) * size.width / 100 < (width(other) + width(labels[i])) / 2 + 4 &&
          Math.abs(other.y - labels[i].y) * size.height / 100 < 32);
        if (!overlap) break;
        labels[i].y = overlap.y - 34 / size.height * 100;
      }
    }
    onLabels(labels);
  });
  useEffect(() => {
    if (reduced || !state.live || previous.current?.scope !== state.scope) journeys.current = {};
    if (!reduced) for (const h of newHandoffs(previous.current, state)) journeys.current[h.from] = { to: h.to, id: h.id };
    previous.current = state;
    invalidate();
  }, [state, reduced, invalidate]);
  useLayoutEffect(() => {
    const cam = camera as OrthographicCamera;
    cam.zoom = Math.min(size.width / 17.5, size.height / 14);
    cam.lookAt(0, 0, 0);
    cam.updateProjectionMatrix(); cam.updateMatrixWorld();
    onLabels(roleIds.map(id => {
      const point = new Vector3(...(id === 'gateway' ? stations[id] : home(id))); point.y = id === 'gateway' ? 2.6 : 2.1; point.project(cam);
      return { id, x: (point.x + 1) * 50, y: (1 - point.y) * 50 };
    }));
    invalidate();
  }, [camera, size.width, size.height, onLabels, invalidate, reduced, idleMotion, state.scope, presence]);
  useEffect(() => {
    const lost = (event: Event) => { event.preventDefault(); onFailure(); };
    gl.domElement.addEventListener('webglcontextlost', lost);
    return () => { gl.domElement.removeEventListener('webglcontextlost', lost); onHover(null); document.body.style.cursor = ''; };
  }, [gl, onFailure, onHover]);
  return <>
    <color attach="background" args={['#487d78']} />
    <ambientLight intensity={1.35} color="#c8e0cf" />
    <hemisphereLight args={['#e5efd6', '#335d58', 1.3]} />
    <directionalLight position={[-4, 12, 5]} intensity={3.2} color="#ffe2af" castShadow shadow-mapSize={[1024, 1024]}
      shadow-camera-left={-9} shadow-camera-right={9} shadow-camera-top={9} shadow-camera-bottom={-9} shadow-normalBias={.04} />
    <SceneArtProvider><Terrain />{roleIds.map(id => <Station key={id} id={id} selected={id === selected} onSelect={onSelect} onHover={onHover} />)}
      {agentRoleIds.map(id => <Keeper key={`${state.scope}/${id}`} id={id} selected={id === selected}
        task={keeperTask(state, id)} mood={keeperMood(presence, state.roles.find(r => r.id === id)!.status, state.live)} reduced={reduced} idleMotion={idleMotion}
        journey={journeys} figures={figures} onSelect={onSelect} onHover={onHover} />)}
    </SceneArtProvider>
  </>;
}
