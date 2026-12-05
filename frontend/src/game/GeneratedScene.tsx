import { useThree, useFrame } from '@react-three/fiber';
import { useEffect, useRef, useState } from 'react';
import type { Group } from 'three';
import type { Entity, SceneErrorCode, SceneRecord } from '../../../contracts/types';
import { compileSceneGeometry, createSceneGeometry, disposeSceneGeometry, ScenePreparationError } from './sceneRecipes';
import { FlyingAssembly } from './FlyingBricks';

export function GeneratedScene({ record, entity, onResult, released = false }: {
  record: SceneRecord;
  entity: Entity;
  released?: boolean;
  onResult: (sceneId: string, status: 'ready' | 'failed', errorCode: SceneErrorCode | null) => void;
}) {
  const { gl, camera, scene } = useThree();
  const [group, setGroup] = useState<Group | null>(null);
  const ready = useRef(false);
  const callback = useRef(onResult); callback.current = onResult;
  const status = useRef(record.status); status.current = record.status;
  const sceneId = record.recipe.scene_id;
  useEffect(() => {
    let owned: Group | undefined;
    ready.current = false;
    try {
      if (gl.getContext().isContextLost()) throw new ScenePreparationError('WEBGL_CONTEXT_LOST', 'Graphics context lost.');
      owned = createSceneGeometry(record.recipe);
      compileSceneGeometry(gl, owned, camera, scene);
      setGroup(owned);
      ready.current = true;
    } catch (error) {
      callback.current(sceneId, 'failed', error instanceof ScenePreparationError ? error.code : 'RENDER_FAILED');
    }
    return () => { ready.current = false; if (owned) disposeSceneGeometry(owned); };
    // A recipe is immutable for its scene ID. Status changes reuse the same owned geometry.
  }, [sceneId, gl, camera, scene]);
  useFrame((_, delta) => {
    if (group && entity.template === 'shackle' && released) {
      group.rotation.z = Math.min(Math.PI / 2, group.rotation.z + delta * 4);
    }
    if (!ready.current || !group) return;
    ready.current = false;
    if (status.current === 'awaiting_client') callback.current(sceneId,
      gl.getContext().isContextLost() ? 'failed' : 'ready', gl.getContext().isContextLost() ? 'WEBGL_CONTEXT_LOST' : null);
  });
  if (!group) return null;
  return <group position={entity.position} rotation={[0, entity.yaw, 0]}>
    <FlyingAssembly key={sceneId} active={record.status === 'active' && entity.status === 'active'}>
      <primitive object={group} dispose={null} />
    </FlyingAssembly>
  </group>;
}
