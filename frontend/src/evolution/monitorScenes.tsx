import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import type { SceneRecord } from '../../../contracts/types';
import { api } from '../shared/api';
import { useRuntime } from '../shared/runtime';

type SceneDetails = { record?: SceneRecord; error?: string };
const SceneContext = createContext<Record<string, SceneDetails>>({});
export const useMonitorScenes = () => useContext(SceneContext);

// One read owner above both presentations; toggling never opens another request.
export function MonitorSceneProvider({ children }: { children: ReactNode }) {
  const { snapshot, generation, dataMode, mockScenes, connection } = useRuntime();
  const validGeneration = generation?.branch_id === snapshot?.branch_id ? generation : null;
  const summaries = snapshot?.scene_summaries.filter(scene => scene.generation_id === validGeneration?.generation_id) ?? [];
  const sceneIds = [...new Set([...summaries.map(scene => scene.scene_id), ...(validGeneration?.scene_id ? [validGeneration.scene_id] : [])])];
  const key = JSON.stringify([snapshot?.session_id, snapshot?.branch_id, validGeneration?.generation_id, sceneIds]);
  const [loaded, setLoaded] = useState<{ key: string; details: Record<string, SceneDetails> }>({ key: '', details: {} });
  const details = loaded.key === key ? loaded.details : {};

  useEffect(() => {
    if (dataMode !== 'mock' && connection !== 'connected') return;
    setLoaded({ key, details: {} });
    if (!snapshot || !validGeneration || !sceneIds.length) return;
    const controller = new AbortController();
    void Promise.all(sceneIds.map(async id => {
      try {
        const record = dataMode === 'mock'
          ? mockScenes?.find(scene => scene.recipe.scene_id === id)
          : await api.scene(snapshot.session_id, id, controller.signal);
        if (!record || record.recipe.scene_id !== id || record.recipe.branch_id !== snapshot.branch_id ||
            record.recipe.generation_id !== validGeneration.generation_id) {
          throw new Error('Scene record does not match this session branch and generation.');
        }
        return [id, { record }] as const;
      } catch (cause) {
        return [id, { error: cause instanceof Error ? cause.message : 'Could not load the scene record.' }] as const;
      }
    })).then(entries => {
      if (!controller.signal.aborted) setLoaded({ key, details: Object.fromEntries(entries) });
    });
    return () => controller.abort();
  }, [key, snapshot?.last_event_id, dataMode, mockScenes, connection]);

  return <SceneContext.Provider value={details}>{children}</SceneContext.Provider>;
}
