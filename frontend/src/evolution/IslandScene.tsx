import { useFrame, useThree } from '@react-three/fiber';
import { useEffect, useLayoutEffect, useRef } from 'react';
import { Group, OrthographicCamera, Vector3 } from 'three';
import { Part, SceneArtProvider, type Material } from '../game/SceneArt';
import { newHandoffs, roleIds, type IslandRole, type IslandState } from './islandState';

type Point = [number, number, number];
const stations: Record<IslandRole, Point> = { director: [-3.2, 0, -.8], darwin: [-.3, 0, -3.3], builder: [3, 0, -.1], gateway: [.1, 0, 3.2] };
const cloaks: Record<IslandRole, Material> = { director: 'canopy', darwin: 'hood', builder: 'dragon', gateway: 'chalk' };
const home = (id: IslandRole): Point => [stations[id][0] - .45, .15, stations[id][2] + .8];
type Journey = { from: IslandRole; elapsed: number };

function Keeper({ id, selected, working, reduced, idleMotion, journey, onSelect }: {
  id: IslandRole; selected: boolean; working: boolean; reduced: boolean; idleMotion: boolean;
  journey: React.RefObject<Partial<Record<IslandRole, Journey>>>; onSelect: (id: IslandRole) => void;
}) {
  const figure = useRef<Group>(null);
  const body = useRef<Group>(null);
  const arm = useRef<Group>(null);
  const head = useRef<Group>(null);
  const time = useRef(0);
  useFrame((_, delta) => {
    if (!figure.current || !body.current || !arm.current) return;
    time.current += Math.min(delta, .05);
    const trip = journey.current[id];
    let walking = false;
    const destination = home(id);
    if (trip && !reduced) {
      trip.elapsed += Math.min(delta, .05);
      const t = Math.min(1, trip.elapsed / 2.5);
      const from = t < .5 ? home(trip.from) : [0, .15, 0];
      const to = t < .5 ? [0, .15, 0] : destination;
      const u = t < .5 ? t * 2 : (t - .5) * 2;
      figure.current.position.set(from[0] + (to[0] - from[0]) * u, .15, from[2] + (to[2] - from[2]) * u);
      figure.current.rotation.y = Math.atan2(to[0] - from[0], to[2] - from[2]);
      walking = t < 1;
      if (t === 1) delete journey.current[id];
    } else {
      figure.current.position.set(...destination);
      figure.current.rotation.y = .35;
    }
    const moving = !reduced && (walking || working);
    // Cosmetic resting poses are independent of pipeline progress. Offset each
    // keeper's rhythm so the island feels inhabited rather than synchronized.
    const resting = !reduced && idleMotion && !moving;
    const phase = time.current + roleIds.indexOf(id) * 1.7;
    const breath = Math.sin(phase * 1.5);
    body.current.position.y = moving ? Math.abs(Math.sin(time.current * (walking ? 12 : 3))) * (walking ? .09 : .025) : resting ? (breath + 1) * .006 : 0;
    body.current.scale.y = resting ? 1 + breath * .012 : 1;
    body.current.rotation.z = moving ? Math.sin(time.current * 5) * .035 : resting ? Math.sin(phase * .8) * .025 : 0;
    if (head.current) {
      head.current.rotation.y = resting ? Math.sin(phase * .55) * .13 : 0;
      head.current.rotation.x = resting ? Math.sin(phase * .9) * .025 : 0;
    }
    const frequency = id === 'builder' ? 9 : id === 'darwin' ? 3 : 2;
    arm.current.rotation.x = moving ? Math.sin(time.current * (walking ? 12 : frequency)) * (id === 'builder' ? .65 : .25) : -.15 + (resting ? breath * .035 : 0);
  });
  return <group ref={figure} position={home(id)}>
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, .025, 0]}>
      <ringGeometry args={[.48, .53, 32]} /><meshBasicMaterial color={selected ? '#f1d797' : '#789d84'} />
    </mesh>
    <group ref={body}>
      <Part shape="cloak" tint={cloaks[id]} at={[0, .59, 0]} size={[.85, .9, .85]} />
      <group ref={head} position={[0, 1.17, 0]}>
        <Part shape="ball" tint={cloaks[id]} at={[0, 0, 0]} size={[.65, .68, .65]} />
        <Part shape="ball" tint="dark" at={[0, -.01, .25]} size={[.4, .36, .13]} />
        {[-.09, .09].map(x => <Part key={x} shape="ball" tint="horn" at={[x, .01, .315]} size={[.045, .045, .025]} />)}
      </group>
      <Part tint="gold" at={[0, .92, .28]} size={[.13, .13, .06]} />
      <Part tint="leather" at={[-.16, .13, .1]} size={[.2, .17, .31]} />
      <Part tint="leather" at={[.16, .13, .1]} size={[.2, .17, .31]} />
      <group ref={arm} position={[.32, .76, .05]}>
        <Part shape="post" tint={cloaks[id]} at={[0, -.1, .1]} size={[.2, .42, .2]} turn={[-.6, 0, 0]} />
        {id === 'director' && <><Part tint="chalk" at={[.03, -.12, .32]} size={[.32, .06, .4]} /><Part tint="gold" at={[.03, -.07, .32]} size={[.08, .025, .15]} /></>}
        {id === 'darwin' && <><Part tint="leather" at={[.02, -.12, .32]} size={[.33, .12, .4]} /><Part tint="chalk" at={[.02, -.04, .32]} size={[.28, .03, .35]} /></>}
        {id === 'builder' && <><Part shape="post" tint="wood" at={[.03, .05, .32]} size={[.08, .5, .08]} /><Part tint="iron" at={[.03, .3, .32]} size={[.36, .18, .18]} /></>}
        {id === 'gateway' && <><Part shape="post" tint="wood" at={[.03, -.03, .32]} size={[.07, 1.3, .07]} /><Part shape="ball" tint="gold" at={[.03, .67, .32]} size={[.24, .32, .24]} /></>}
      </group>
    </group>
    <mesh position={[0, .8, 0]} onClick={e => { e.stopPropagation(); onSelect(id); }}
      onPointerOver={e => { e.stopPropagation(); document.body.style.cursor = 'pointer'; }} onPointerOut={() => { document.body.style.cursor = ''; }}>
      <boxGeometry args={[1.1, 1.7, 1.1]} /><meshBasicMaterial transparent opacity={0} depthWrite={false} />
    </mesh>
  </group>;
}

function Station({ id }: { id: IslandRole }) {
  return <group position={stations[id]}>
    <Part shape="post" tint="stone" at={[0, -.02, 0]} size={[2.5, .22, 2.5]} />
    {id === 'director' && <>
      <Part tint="wood" at={[0, .6, -.1]} size={[1.5, .16, 1]} />
      {[-.5, .5].map(x => <Part key={x} tint="wood" at={[x, .3, -.1]} size={[.15, .55, .65]} />)}
      <Part tint="chalk" at={[0, .7, -.1]} size={[1.15, .025, .7]} />
      <Part tint="water" at={[-.1, .73, -.1]} size={[.08, .02, .6]} turn={[0, .5, 0]} />
      <Part shape="cone" tint="gold" at={[.3, .83, -.3]} size={[.17, .2, .17]} />
    </>}
    {id === 'darwin' && <>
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
    {id === 'gateway' && <>
      {[-.7, .7].map(x => <group key={x}><Part tint="sandstone" at={[x, .85, -.3]} size={[.4, 1.7, .5]} /><Part tint="moss" at={[x, 1.7, -.3]} size={[.55, .15, .65]} /></group>)}
      <Part tint="chalk" at={[0, 1.92, -.3]} size={[1.9, .35, .6]} />
      <Part tint="gold" at={[0, 1.92, .02]} size={[.23, .23, .06]} turn={[0, 0, Math.PI / 4]} />
      <mesh position={[0, .95, -.3]}><planeGeometry args={[1, 1.6]} /><meshStandardMaterial color="#67ada0" emissive="#286a60" transparent opacity={.42} /></mesh>
    </>}
  </group>;
}

function Terrain() {
  return <>
    <Part shape="post" tint="cliff" at={[0, -.9, 0]} size={[11.8, 1.6, 10.8]} />
    <Part shape="post" tint="shale" at={[0, -.25, 0]} size={[12, .45, 11]} />
    <Part shape="post" tint="moss" at={[0, -.06, 0]} size={[11.8, .2, 10.8]} />
    <Part shape="post" tint="sandstone" at={[0, .04, 0]} size={[2.1, .15, 2.1]} />
    <Part shape="ring" tint="gold" at={[0, .13, 0]} size={[1.5, 1.5, 1.5]} turn={[-Math.PI / 2, 0, 0]} />
    {[0, 1, 2, 3].map(i => <Part key={i} shape="cone" tint="chalk" at={[Math.sin(i * Math.PI / 2) * .45, .17, Math.cos(i * Math.PI / 2) * .45]} size={[.17, .23, .17]} />)}
    {roleIds.flatMap(id => [1, 2, 3, 4].map(i => <Part key={`${id}-${i}`} tint={i % 2 ? 'stone' : 'sandstone'}
      at={[home(id)[0] * i / 5, .08, home(id)[2] * i / 5]} size={[.58, .08, .5]} turn={[0, i * .2, 0]} />))}
    {Array.from({ length: 15 }, (_, i) => {
      const angle = i * Math.PI * 2 / 15;
      return <group key={i} position={[Math.cos(angle) * 5.15, 0, Math.sin(angle) * 4.7]}>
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
    <Part shape="ring" tint="ripple" at={[0, -1.82, 0]} size={[14, 12, 1]} turn={[-Math.PI / 2, 0, 0]} />
  </>;
}

export function IslandScene({ state, selected, reduced, idleMotion, onSelect, onLabels, onFailure }: {
  state: IslandState; selected: IslandRole; reduced: boolean; idleMotion: boolean; onSelect: (id: IslandRole) => void;
  onLabels: (labels: { id: IslandRole; x: number; y: number }[]) => void; onFailure: () => void;
}) {
  const { camera, size, gl, invalidate } = useThree();
  const previous = useRef<IslandState | null>(null);
  const journeys = useRef<Partial<Record<IslandRole, Journey>>>({});
  useEffect(() => {
    if (reduced || !state.live || previous.current?.scope !== state.scope) journeys.current = {};
    if (!reduced) for (const h of newHandoffs(previous.current, state)) journeys.current[h.to] = { from: h.from, elapsed: 0 };
    previous.current = state;
    invalidate();
  }, [state, reduced, invalidate]);
  useLayoutEffect(() => {
    const cam = camera as OrthographicCamera;
    cam.zoom = Math.min(size.width / 14.8, size.height / 12.5);
    cam.lookAt(0, 0, 0);
    cam.updateProjectionMatrix(); cam.updateMatrixWorld();
    onLabels(roleIds.map(id => {
      const point = new Vector3(...home(id)); point.y = 2.1; point.project(cam);
      return { id, x: (point.x + 1) * 50, y: (1 - point.y) * 50 };
    }));
    invalidate();
  }, [camera, size.width, size.height, onLabels, invalidate]);
  useEffect(() => {
    const lost = (event: Event) => { event.preventDefault(); onFailure(); };
    gl.domElement.addEventListener('webglcontextlost', lost);
    return () => { gl.domElement.removeEventListener('webglcontextlost', lost); document.body.style.cursor = ''; };
  }, [gl, onFailure]);
  return <>
    <color attach="background" args={['#487d78']} />
    <ambientLight intensity={1.35} color="#c8e0cf" />
    <hemisphereLight args={['#e5efd6', '#335d58', 1.3]} />
    <directionalLight position={[-4, 12, 5]} intensity={3.2} color="#ffe2af" castShadow shadow-mapSize={[1024, 1024]}
      shadow-camera-left={-9} shadow-camera-right={9} shadow-camera-top={9} shadow-camera-bottom={-9} shadow-normalBias={.04} />
    <SceneArtProvider><Terrain />{roleIds.map(id => <Station key={id} id={id} />)}
      {roleIds.map(id => <Keeper key={`${state.scope}/${id}`} id={id} selected={id === selected}
        working={state.live && state.roles.find(r => r.id === id)?.status === 'working'} reduced={reduced} idleMotion={idleMotion}
        journey={journeys} onSelect={onSelect} />)}
    </SceneArtProvider>
  </>;
}
