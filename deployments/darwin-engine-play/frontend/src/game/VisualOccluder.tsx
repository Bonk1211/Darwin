import { useFrame } from '@react-three/fiber';
import { useLayoutEffect, useRef, type ReactNode, type RefObject } from 'react';
import { Box3, type Group, type Material, type Mesh } from 'three';
import type { Vec3 } from './local/types';
import { blocksPlayer, nextOpacity, type Bounds3 } from './occlusion';

export function VisualOccluder({ player, reducedMotion, children }: {
  player: Vec3; reducedMotion: RefObject<boolean>; children: ReactNode;
}) {
  const group = useRef<Group>(null);
  const bounds = useRef<Bounds3 | null>(null);
  const opacity = useRef(1);
  const materials = useRef(new Map<Material, Material>());

  useLayoutEffect(() => {
    const root = group.current!;
    const originals = new Map<Mesh, Material | Material[]>();
    const clones = new Map<Material, Material>();
    const clone = (source: Material) => {
      if (!clones.has(source)) clones.set(source, source.clone());
      return clones.get(source)!;
    };
    root.updateWorldMatrix(true, true);
    const box = new Box3().setFromObject(root);
    bounds.current = { min: box.min.toArray(), max: box.max.toArray() };
    root.traverse(object => {
      const mesh = object as Mesh;
      if (!mesh.isMesh) return;
      originals.set(mesh, mesh.material);
      mesh.material = Array.isArray(mesh.material) ? mesh.material.map(clone) : clone(mesh.material);
    });
    materials.current = clones;
    return () => {
      originals.forEach((source, mesh) => { mesh.material = source; });
      clones.forEach(material => material.dispose());
      materials.current = new Map();
    };
  }, []);

  useFrame(({ camera }, dt) => {
    if (!bounds.current) return;
    const blocked = blocksPlayer(camera.position.toArray(), player, bounds.current);
    opacity.current = nextOpacity(opacity.current, blocked, dt, reducedMotion.current);
    const fading = opacity.current < .999;
    materials.current.forEach((material, source) => {
      const transparent = fading || source.transparent;
      if (material.transparent !== transparent) {
        material.transparent = transparent;
        material.needsUpdate = true;
      }
      material.opacity = source.opacity * (fading ? opacity.current : 1);
      material.depthWrite = fading ? false : source.depthWrite;
    });
  });

  return <group ref={group} name="visual-occluder" dispose={null}>{children}</group>;
}
