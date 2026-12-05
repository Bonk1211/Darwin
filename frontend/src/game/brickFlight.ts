import { Box3, Euler, Mesh, Quaternion, Vector3, type Group } from 'three';

export function createBrickFlight(root: Group, initiallyActive: boolean, replay = false) {
  root.updateWorldMatrix(true, true);
  const bounds = new Box3().setFromObject(root);
  const center = bounds.getCenter(new Vector3());
  const radius = Math.min(3.2, Math.max(1.8, bounds.getSize(new Vector3()).x * .55));
  const pieces: {
    mesh: Mesh; home: Vector3; rotation: Quaternion; scale: Vector3; center: Vector3; brickScale: Vector3;
  }[] = [];
  root.traverse(object => {
    if (!(object instanceof Mesh)) return;
    object.geometry.computeBoundingBox();
    const size = object.geometry.boundingBox!.getSize(new Vector3());
    pieces.push({ mesh: object, home: object.position.clone(), rotation: object.quaternion.clone(),
      scale: object.scale.clone(), center: object.parent!.worldToLocal(center.clone()),
      brickScale: new Vector3(.68 / Math.max(size.x, .01), .32 / Math.max(size.y, .01), .42 / Math.max(size.z, .01)) });
  });
  let time = 0, landing = 0;
  let finished = initiallyActive && !replay;
  const spin = new Quaternion(), angles = new Euler();
  function restore() {
    for (const { mesh, home, rotation, scale } of pieces) {
      mesh.position.copy(home); mesh.quaternion.copy(rotation); mesh.scale.copy(scale);
    }
  }
  return {
    restore,
    update(delta: number, active: boolean, reduced: boolean, paused = false) {
      if (paused) return;
      root.visible = !reduced || active;
      if (reduced || finished) {
        restore();
        if (active) finished = true;
        return;
      }
      const step = Math.max(0, Math.min(Number.isFinite(delta) ? delta : 0, .05));
      time += step;
      if (active && (!replay || time >= .9)) landing += step;
      pieces.forEach(({ mesh, home, rotation, scale, center: origin, brickScale }, index) => {
        // Keep the load-bearing base visible as soon as the server opens the route.
        const progress = active && index === 0 ? 1 : Math.max(0, Math.min(1, (landing - index * .045) / 1.35));
        const ease = progress * progress * (3 - 2 * progress);
        const phase = time * 1.8 - index * .62;
        mesh.position.set(origin.x + Math.cos(phase) * radius + Math.sin(phase * 1.7) * .35,
          origin.y + 1.45 + Math.sin(phase * 1.8) * .55 + index % 3 * .22,
          origin.z + Math.sin(phase) * radius * .72).lerp(home, ease);
        spin.setFromEuler(angles.set(time * .8 + index, phase, Math.sin(phase) * .65));
        mesh.quaternion.copy(spin).slerp(rotation, ease);
        mesh.scale.copy(brickScale).lerp(scale, ease);
      });
      if (active && landing >= 1.35 + pieces.length * .045) { restore(); finished = true; }
    },
  };
}
