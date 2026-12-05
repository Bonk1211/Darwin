import { useFrame, type ThreeEvent } from '@react-three/fiber';
import { useEffect, useRef } from 'react';
import type { OrthographicCamera } from 'three';
import { cameraOffset, cameraZoom, followTarget } from './camera';
import { primaryAction } from './input';
import { SCENARIO, type Region } from './local/scenario';
import type { Action, EntityId, LocalState, Vec3 } from './local/types';

const { palette, rules } = SCENARIO;
const noRaycast = () => {};

function FollowCamera({ position }: { position: Vec3 }) {
  const target = useRef(position);
  const reducedMotion = useRef(false);

  useEffect(() => {
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => { reducedMotion.current = preference.matches; };
    update();
    preference.addEventListener('change', update);
    return () => preference.removeEventListener('change', update);
  }, []);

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
    const [x, y, z] = target.current;
    view.position.set(x + cameraOffset[0], y + cameraOffset[1], z + cameraOffset[2]);
    view.lookAt(x, y, z);
  });

  return null;
}

function Surface({ region, onClick }: { region: Region; onClick: (event: ThreeEvent<MouseEvent>) => void }) {
  const { id, x, z, gradeZ, heightAtZ0, requiresBridge } = region;
  const width = x[1] - x[0];
  const depth = z[1] - z[0];
  const centerX = (x[0] + x[1]) / 2;
  const centerZ = (z[0] + z[1]) / 2;
  const middleY = heightAtZ0 + gradeZ * depth / 2;
  const stairs = id === 'main_stairs';
  const color = requiresBridge ? palette.bridge : id === 'side_ramp' ? palette.moss : palette.stone;
  const tread = depth / rules.stairRisers;

  return <group name={id}>
    <mesh position={[centerX, middleY, centerZ]} rotation={[-Math.PI / 2 - Math.atan(gradeZ), 0, 0]} onClick={onClick}>
      <planeGeometry args={[width, depth * Math.hypot(1, gradeZ)]} />
      <meshStandardMaterial color={color} visible={!stairs} />
    </mesh>
    {stairs && Array.from({ length: rules.stairRisers }, (_, index) => {
      const top = heightAtZ0 + gradeZ * (index + 0.5) * tread;
      return <mesh key={index} position={[centerX, top / 2 - 0.25, z[0] + (index + 0.5) * tread]} raycast={noRaycast}>
        <boxGeometry args={[width, top + 0.5, tread]} />
        <meshStandardMaterial color={index % 2 ? palette.stone : palette.lightStone} />
      </mesh>;
    })}
  </group>;
}

export function ScenarioScene({ state, onGroundClick, onUse }: {
  state: LocalState;
  onGroundClick: (point: Vec3) => void;
  onUse: (entityId: EntityId, action: Action) => void;
}) {
  const [px, py, pz] = state.player.position;
  const gate = rules.gateEdge;

  function pickGround(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onGroundClick(event.point.toArray());
  }

  return <>
    <FollowCamera position={state.player.position} />
    <color attach="background" args={['#172320']} />
    <ambientLight intensity={1.6} />
    <directionalLight position={[7, 16, 8]} intensity={2.7} />
    {SCENARIO.regions.filter(region => !region.requiresBridge || state.bridge === 'active')
      .map(region => <Surface key={region.id} region={region} onClick={pickGround} />)}
    {!state.gateOpen && <mesh position={[(gate.x[0] + gate.x[1]) / 2, 0.48, gate.z]} raycast={noRaycast}>
      <boxGeometry args={[gate.x[1] - gate.x[0], 0.96, 0.16]} />
      <meshStandardMaterial color={palette.bridge} />
    </mesh>}
    {SCENARIO.entities.filter(entity => entity.id !== 'seal_1' || !state.sealOwned).map(({ id, position: [x, y, z] }) => {
      const dragon = id === 'dragon_1';
      const color = dragon ? (state.dragon === 'distracted' ? palette.moss : palette.dragon)
        : id === 'seal_1' ? palette.seal : palette.bronze;
      return <mesh key={id} name={id} position={[x, y + (dragon && state.dragon === 'alert' ? 0.7 : 0.48), z]}
        onClick={(event) => { event.stopPropagation(); onUse(id, primaryAction[id]); }}>
        {dragon ? <boxGeometry args={[1.7, 0.95, 1.7]} />
          : <cylinderGeometry args={[0.22, 0.36, 0.85, 8]} />}
        <meshStandardMaterial color={color} />
      </mesh>;
    })}
    <mesh name={rules.playerId} position={[px, py + 0.45, pz]} raycast={noRaycast}>
      <capsuleGeometry args={[rules.playerRadius, 0.45, 4, 8]} />
      <meshStandardMaterial color="#8ec5df" />
    </mesh>
  </>;
}
