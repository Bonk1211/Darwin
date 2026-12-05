import { Canvas } from '@react-three/fiber';
import { useRuntime } from '../shared/runtime';

export function WorldPreview() {
  const { snapshot } = useRuntime();
  const regions = snapshot?.navigation.regions ?? [];
  // Centre on all authored regions (active or not) so activation never shifts the scene.
  const centerX = regions.length ? (Math.min(...regions.map((r) => r.x[0])) + Math.max(...regions.map((r) => r.x[1]))) / 2 : 0;
  const centerZ = regions.length ? (Math.min(...regions.map((r) => r.z[0])) + Math.max(...regions.map((r) => r.z[1]))) / 2 : 0;
  return <section className="world" aria-labelledby="world-title">
    <div className="panel-heading"><div><span className="eyebrow">Member 1 · game surface</span><h2 id="world-title">Prepared world</h2></div><span className="pill">Read-only preview</span></div>
    <div className="canvas-wrap" role="img" aria-label="Prepared region preview. Blue is the player, red the dragon, and gold the seal. Gameplay is not implemented yet.">
      <Canvas orthographic camera={{ position: [14, 16, 14], zoom: 28, near: 0.1, far: 100 }}
        onCreated={({ camera }) => camera.lookAt(0, 0, 0)}>
        <color attach="background" args={['#172020']} />
        <ambientLight intensity={1.4} /><directionalLight position={[5, 10, 3]} intensity={3} />
        <group position={[-centerX, 0, -centerZ]}>
          {regions.filter((region) => region.active).map((region) => {
            const midZ = (region.z[0] + region.z[1]) / 2;
            const height = region.height_at_z0 + region.grade_z * (midZ - region.z[0]);
            return <mesh key={region.region_id} position={[(region.x[0] + region.x[1]) / 2, height - 0.1, midZ]}
              rotation={[-Math.atan(region.grade_z), 0, 0]}>
              <boxGeometry args={[region.x[1] - region.x[0] - 0.04, 0.16, (region.z[1] - region.z[0]) * Math.hypot(1, region.grade_z) - 0.04]} />
              <meshStandardMaterial color="#465e52" />
            </mesh>;
          })}
          {snapshot?.entities.filter((entity) => entity.status !== 'pending' && entity.status !== 'carried' && ['dragon', 'seal', 'bell'].includes(entity.template)).map((entity) =>
            <mesh key={entity.entity_id} position={[entity.position[0], entity.position[1] + 0.45, entity.position[2]]} rotation={[0, entity.yaw, 0]}>
              <boxGeometry args={entity.template === 'dragon' ? [1.4, 0.9, 0.8] : [0.45, 0.65, 0.45]} />
              <meshStandardMaterial color={entity.template === 'dragon' ? '#be6357' : '#e5c06c'} />
            </mesh>)}
          {snapshot && <mesh position={[snapshot.player.position[0], snapshot.player.position[1] + 0.45, snapshot.player.position[2]]}>
            <capsuleGeometry args={[0.22, 0.45, 4, 8]} /><meshStandardMaterial color="#83b9df" />
          </mesh>}
        </group>
      </Canvas>
    </div>
    <div className="world-footer"><p>{snapshot?.active_objective?.description ?? 'Prepared encounter; no active objective.'}</p>
      <p className="muted">Player [{snapshot?.player.position.join(', ')}] · {snapshot?.player.region_id} · inventory: {snapshot?.player.inventory.join(', ') || 'empty'}</p>
      <p className="muted">Prepared primitives · movement, interactions and GLB loading are Member 1’s next tasks.</p>
    </div>
  </section>;
}
