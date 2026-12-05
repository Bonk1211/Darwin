import { useEffect, useState } from 'react';
import type { FixtureBundle, SceneRecord } from '../../../contracts/types';
import fixtureData from '../../../contracts/fixtures/demo.json';
import { api } from '../shared/api';
import { useRuntime } from '../shared/runtime';

const fixture = fixtureData as unknown as FixtureBundle;
type SceneDetails = { record?: SceneRecord; error?: string };

export function SceneStatusPanel() {
  const { snapshot, generation, events, dataMode, connection } = useRuntime();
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
          ? fixture.scenes.find(scene => scene.recipe.scene_id === id)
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
  }, [key, snapshot?.last_event_id, dataMode, connection]);

  const selected = validGeneration?.candidates.find(candidate => candidate.candidate_id === validGeneration.selection?.selected_candidate_id);
  const reuse = selected?.scene_spec === null && validGeneration?.scene_id === null;
  const sceneEvents = events.filter(event => event.session_id === snapshot?.session_id && event.branch_id === snapshot?.branch_id &&
    event.generation_id === validGeneration?.generation_id &&
    (event.type === 'scene.prepared' || event.type === 'scene.failed' || event.type === 'scene.activated'));

  return <section aria-label="Scene preparation and activation">
    <h3>Scene preparation and activation</h3>
    {validGeneration && <p>{validGeneration.parent_generation_id ?? 'Prepared world'} → {validGeneration.generation_id} · {validGeneration.status}</p>}
    <p>{validGeneration && snapshot?.active_generation_id === validGeneration.generation_id ? 'This generation is the active scene.' : 'The inspected generation is not the active scene.'}</p>
    {!sceneIds.length && <p className="muted">{reuse
      ? 'No scene recipe: the selected continuation reuses the prepared world.' : 'No scene recipe recorded for this generation.'}</p>}
    {sceneIds.map(id => {
      const { record, error } = details[id] ?? {};
      const summary = summaries.find(scene => scene.scene_id === id);
      const status = summary?.status ?? record?.status;
      return <article className="candidate" key={id}>
        <h4>Scene {id} · {status ?? 'Loading persisted status'}</h4>
        {status === 'awaiting_client' && <p>Recipe prepared; awaiting browser readiness and backend activation. Not yet playable.</p>}
        {status === 'active' && <p>Activated by the backend after the browser reported ready.</p>}
        {status === 'superseded' && <p>Obsolete recipe; it can never activate.</p>}
        {status === 'failed' && <p className="error">Preparation failed{record?.status === 'failed' ? `: ${record.error_code}` : '; loading the recorded reason'}. The scene was not activated.</p>}
        {error && <p role="alert" className="error">Scene details unavailable: {error}</p>}
        {!record && !error && <p className="muted">Loading persisted recipe details…</p>}
        {record && <details data-disclosure-key={`scene-${id}`}>
          <summary>Persisted scene recipe</summary>
          <p>Template: {record.recipe.spec.template} · version {record.recipe.spec.template_version}</p>
          <p>Dimensions: {record.recipe.spec.dimensions_m.join(' × ')} metres · detail {record.recipe.spec.detail}</p>
          <p>Entity: {record.recipe.entity_id} · candidate {record.recipe.candidate_id}</p>
          <p>Planning revision: {record.recipe.source_revision} · branch {record.recipe.branch_id}</p>
        </details>}
        {sceneEvents.filter(event => event.scene_id === id).map(event => <p key={event.event_id} className={event.type === 'scene.failed' ? 'error' : undefined}>
          Event #{event.event_id}: {event.type}{event.type === 'scene.failed' ? ` (${event.payload.code})` : ''}</p>)}
      </article>;
    })}
  </section>;
}
