import { useThree } from '@react-three/fiber';
import { useEffect, useRef, useState } from 'react';
import type { SceneStatus } from '../../../contracts/types';
import { SceneCache, templateMaterials, type PreparedScene } from './sceneGeometry';
import type { SceneResult } from './sceneRecipes';
import { useSceneArt } from './SceneArt';

export type SceneResultHandler = (sceneId: string, result: SceneResult) => void;

function statusOf(record: unknown): SceneStatus | null {
  const status = (record as { status?: unknown } | null)?.status;
  return status === 'awaiting_client' || status === 'active' || status === 'failed' || status === 'superseded' ? status : null;
}

function sceneIdOf(record: unknown): string | null {
  const sceneId = (record as { recipe?: { scene_id?: unknown } } | null)?.recipe?.scene_id;
  return typeof sceneId === 'string' ? sceneId : null;
}

/**
 * Renders one server scene record through the trusted templates. Pending (`awaiting_client`) content
 * is prepared hidden and non-interactive; after it is mounted and its programs compile with a healthy
 * WebGL context, `onResult` is called exactly once for that scene. Invalid data, unsupported versions,
 * budget violations, render errors and context loss report `failed` with an allowlisted code. `active`
 * content is shown from server state without any acknowledgment. The callback is rendering evidence
 * only: this component never changes navigation, inventory or any other gameplay state.
 *
 * `entity` supplies position/yaw (selected candidate's entity while pending, snapshot entity once
 * active). `undefined` means it is still loading: nothing is prepared or reported meanwhile.
 */
export function GeneratedScene({ record, entity, onResult, cache, sceneId: expectedId }: {
  record: unknown;
  entity: unknown;
  onResult: SceneResultHandler;
  /** Shared per-canvas cache (see GeneratedSceneLayer); a private one is created otherwise. */
  cache?: SceneCache;
  /** Scene ID from the snapshot summary; defaults to the record's own. */
  sceneId?: string;
}) {
  const art = useSceneArt();
  const gl = useThree(state => state.gl);
  const camera = useThree(state => state.camera);
  const root = useThree(state => state.scene);
  const [ownCache] = useState(() => cache ? null : new SceneCache(templateMaterials(art.material)));
  const scenes = cache ?? ownCache!;
  const sceneId = expectedId ?? sceneIdOf(record);
  const status = statusOf(record);
  const reported = useRef<string | null>(null);
  const callback = useRef(onResult);
  callback.current = onResult;

  // Idempotent per scene ID: validation precedes allocation and a repeated render reuses the group.
  const prepared: PreparedScene | null = sceneId && entity !== undefined ? scenes.prepare(sceneId, record, entity) : null;
  if (prepared?.status === 'prepared' && status) scenes.setStatus(prepared.sceneId, status);

  useEffect(() => () => { ownCache?.clear(); }, [ownCache]);

  useEffect(() => {
    if (!prepared || !sceneId || status !== 'awaiting_client' || reported.current === sceneId) return;
    const report = (result: SceneResult) => {
      if (reported.current === sceneId) return;
      reported.current = sceneId;
      callback.current(sceneId, result);
    };
    if (prepared.status === 'failed') {
      report({ status: 'failed', error_code: prepared.code });
      return;
    }
    const context = gl.getContext();
    if (!context || context.isContextLost()) {
      report({ status: 'failed', error_code: 'WEBGL_CONTEXT_LOST' });
      return;
    }
    const group = prepared.geometry.group;
    try {
      if (!group.parent) throw new Error('Generated scene was not mounted.');
      // compile() only walks visible objects: reveal for the synchronous compile, then hide again before any frame.
      group.visible = true;
      gl.compile(group, camera, root);
    } catch {
      report({ status: 'failed', error_code: 'RENDER_FAILED' });
      return;
    } finally {
      group.visible = false; // pending content stays hidden until the server activates it
    }
    report(context.isContextLost() ? { status: 'failed', error_code: 'WEBGL_CONTEXT_LOST' } : { status: 'ready', error_code: null });
  }, [prepared, sceneId, status, gl, camera, root]);

  // Context loss while preparing is a failure for this scene (ready/failed already sent is final).
  useEffect(() => {
    if (!sceneId || status !== 'awaiting_client') return;
    const canvas = gl.domElement;
    const lost = () => {
      if (reported.current === sceneId) return;
      reported.current = sceneId;
      callback.current(sceneId, { status: 'failed', error_code: 'WEBGL_CONTEXT_LOST' });
    };
    canvas.addEventListener('webglcontextlost', lost);
    return () => canvas.removeEventListener('webglcontextlost', lost);
  }, [gl, sceneId, status]);

  if (prepared?.status !== 'prepared') return null;
  return <primitive object={prepared.geometry.group} dispose={null} />;
}

export interface GeneratedSceneEntry {
  readonly sceneId: string;
  readonly record: unknown;
  readonly entity: unknown;
}

/** All current (awaiting/active) generated scenes in one canvas, sharing a prepare-once cache that
 * releases superseded/failed scenes' owned geometry when they leave the list. */
export function GeneratedSceneLayer({ scenes, onResult }: { scenes: readonly GeneratedSceneEntry[]; onResult: SceneResultHandler }) {
  const art = useSceneArt();
  const [cache] = useState(() => new SceneCache(templateMaterials(art.material)));
  const ids = scenes.map(scene => scene.sceneId).join('\n');
  useEffect(() => { cache.retain(ids ? ids.split('\n') : []); }, [cache, ids]);
  useEffect(() => () => cache.clear(), [cache]);
  return <group name="generated-scenes">
    {scenes.map(scene => <GeneratedScene key={scene.sceneId} sceneId={scene.sceneId} record={scene.record}
      entity={scene.entity ?? null} cache={cache} onResult={onResult} />)}
  </group>;
}
