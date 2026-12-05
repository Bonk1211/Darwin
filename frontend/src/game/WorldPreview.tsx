import { Canvas } from '@react-three/fiber';
import { useRuntime } from '../shared/runtime';

export function WorldPreview() {
  const { snapshot } = useRuntime();
  const cells = snapshot?.navigation.walkable_cells ?? [];
  const centerX = cells.length ? cells.reduce((sum, cell) => sum + cell[0] + 0.5, 0) / cells.length : 0;
  const centerZ = cells.length ? cells.reduce((sum, cell) => sum + cell[1] + 0.5, 0) / cells.length : 0;
  return <section className="world" aria-labelledby="world-title">
    <div className="panel-heading"><div><span className="eyebrow">Member 1 · game surface</span><h2 id="world-title">Prepared world</h2></div><span className="pill">Read-only preview</span></div>
    <div className="canvas-wrap" role="img" aria-label="Prepared grid preview. Blue is the player, red the dragon, and gold the seal. Gameplay is not implemented yet.">
      <Canvas orthographic camera={{ position: [14, 16, 14], zoom: 34, near: 0.1, far: 100 }}
        onCreated={({ camera }) => camera.lookAt(0, 0, 0)}>
        <color attach="background" args={['#172020']} />
        <ambientLight intensity={1.4} /><directionalLight position={[5, 10, 3]} intensity={3} />
        <group position={[-centerX, 0, -centerZ]}>
          {cells.map(([x, z]) => <mesh key={`${x},${z}`} position={[x + 0.5, -0.1, z + 0.5]}>
            <boxGeometry args={[0.96, 0.16, 0.96]} /><meshStandardMaterial color="#465e52" />
          </mesh>)}
          {snapshot?.entities.filter((entity) => entity.status !== 'pending' && ['dragon', 'seal', 'bell'].includes(entity.template)).map((entity) =>
            <mesh key={entity.entity_id} position={[entity.position[0], entity.position[1] + 0.45, entity.position[2]]} rotation={[0, entity.yaw, 0]}>
              <boxGeometry args={entity.template === 'dragon' ? [1.4, 0.9, 0.8] : [0.45, 0.65, 0.45]} />
              <meshStandardMaterial color={entity.template === 'dragon' ? '#be6357' : '#e5c06c'} />
            </mesh>)}
          {snapshot && <mesh position={[snapshot.player.cell[0] + 0.5, 0.45, snapshot.player.cell[1] + 0.5]}>
            <capsuleGeometry args={[0.22, 0.45, 4, 8]} /><meshStandardMaterial color="#83b9df" />
          </mesh>}
        </group>
      </Canvas>
    </div>
    <div className="world-footer"><p>{snapshot?.active_objective?.description ?? 'Prepared encounter; no active objective.'}</p>
      <p className="muted">Player [{snapshot?.player.cell.join(', ')}] · inventory: {snapshot?.player.inventory.join(', ') || 'empty'}</p>
      <p className="muted">Prepared primitives · movement, interactions and GLB loading are Member 1’s next tasks.</p>
    </div>
  </section>;
}
