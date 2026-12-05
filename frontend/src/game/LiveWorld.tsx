import { useSyncExternalStore } from 'react';
import type { LiveSession } from '../shared/liveSession';
import { GeneratedSceneLayer } from './GeneratedScene';
import { PlayableWorld } from './PlayableWorld';

/** The playable ruins driven by the live backend session; generated scenes come from server recipes. */
export function LiveWorld({ live }: { live: LiveSession }) {
  const ready = useSyncExternalStore(live.subscribe, () => live.hasState());
  const scenes = useSyncExternalStore(live.subscribe, live.getScenes);
  if (!ready) return <p role="status">Connecting to the ruins…</p>;
  return <PlayableWorld runtime={live} bridgeArt="generated"
    sceneLayer={<GeneratedSceneLayer scenes={scenes} onResult={live.reportSceneResult} />} />;
}
