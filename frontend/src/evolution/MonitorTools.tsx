import { EntityInspector } from './EntityInspector';
import { useRuntime } from '../shared/runtime';
import { Captions } from './Narration';

export function GenerationPicker() {
  const { selectedGenerationId, selectGeneration, snapshot } = useRuntime();
  return <>
    <label htmlFor="generation-select">Inspect generation</label>{' '}
    <select id="generation-select" value={selectedGenerationId ?? ''} onChange={e => selectGeneration(e.target.value || null)}>
      <option value="">Follow latest</option>
      {snapshot?.generation_summaries.map(g => <option key={g.generation_id} value={g.generation_id}>{g.generation_id} · {g.status}</option>)}
    </select>
  </>;
}

export function ReplayNotice() {
  const original = new URLSearchParams(window.location.search).get('original');
  const originalUrl = new URL(window.location.href);
  originalUrl.searchParams.delete('original');
  if (original) originalUrl.searchParams.set('session', original);
  return original && <p className="notice">Replay session · <a href={originalUrl.href}>Return to original session</a></p>;
}

export function MonitorTools() {
  const { snapshot, generation, events, connection, historyUnavailable } = useRuntime();
  const scoped = events.filter(e => e.session_id === snapshot?.session_id && e.branch_id === snapshot.branch_id);
  const scenes = snapshot?.scene_summaries.filter(s => s.generation_id === generation?.generation_id) ?? [];
  const sceneEvents = scoped.filter(e => e.type === 'scene.prepared' || e.type === 'scene.failed' || e.type === 'scene.activated');
  return <section className="monitor-tools" aria-label="Generation history and scene status">
    <p role="status">Connection: {connection}. {connection !== 'connected' && connection !== 'mock' ? 'Displayed records may be stale.' : 'The world continues independently of this dashboard.'}</p>
    <ReplayNotice />
    <GenerationPicker />
    <h3>Scene preparation and activation</h3>
    {generation && <p>{generation.parent_generation_id ?? 'Prepared world'} → {generation.generation_id} · {generation.status}</p>}
    <p>{generation && snapshot?.active_generation_id === generation.generation_id ? 'This generation is the active scene.' : 'The inspected generation is not the active scene.'}</p>
    {!scenes.length && <p className="muted">{generation?.selection && generation.candidates.some(candidate => candidate.candidate_id === generation.selection?.selected_candidate_id && candidate.scene_spec === null)
      ? 'No scene recipe: the selected continuation reuses the prepared world.' : 'No scene recipe recorded for this generation.'}</p>}
    {scenes.map(scene => <article className="candidate" key={scene.scene_id}>
      <h4>Scene {scene.scene_id} · {scene.status}</h4>
      {scene.status === 'awaiting_client' && <p>Recipe prepared; awaiting browser readiness and backend activation. Not yet playable.</p>}
      {scene.status === 'active' && <p>Activated by the backend after the browser reported ready.</p>}
      {scene.status === 'failed' && <p className="error">Scene preparation failed. The existing world is retained.</p>}
      {scene.status === 'superseded' && <p>Obsolete recipe; it can never activate.</p>}
      {sceneEvents.filter(e => e.scene_id === scene.scene_id).map(e => <p key={e.event_id} className={e.type === 'scene.failed' ? 'error' : undefined}>
        Event #{e.event_id}: {e.type}{e.type === 'scene.failed' ? ` (${e.payload.code}); the world was not changed.` : ''}</p>)}
    </article>)}
    <details><summary>Source and outcome references</summary>
      <p>Trigger: {generation?.trigger.kind ?? 'Not recorded'} · milestones: {generation?.trigger.milestone_ids.join(', ') || 'None'}</p>
      <p>Pre-selection revision: {generation?.pre_selection_revision ?? 'Unavailable'}</p>
      <p>Source: {generation?.source_event_ids.map(id => `#${id}`).join(', ') || 'None recorded'}</p>
      <p>Outcomes: {generation?.outcome_event_ids.map(id => `#${id}`).join(', ') || 'None recorded'}</p>
      <p>The event window contains at most 100 recent events. {historyUnavailable ? 'Earlier history could not be replayed.' : 'Missing events do not prove an action never happened.'}</p>
    </details>
    <details><summary>Committed generation outcomes</summary>
      {generation?.outcome_event_ids.length ? generation.outcome_event_ids.map(id => {
        const event = scoped.find(e => e.event_id === id);
        return <p key={id}>Event #{id}: {event?.type === 'objective.completed' ? 'Completed ' + event.payload.objective_id : event?.type === 'outcome.committed' ? event.payload.detail : event?.type ?? 'Details unavailable in retained history'}</p>;
      }) : <p>No outcome references recorded.</p>}
    </details>
    <EntityInspector />
    <Captions />
  </section>;
}

export function RetiredGenerations() {
  const { snapshot, events, selectGeneration, historicalGenerations } = useRuntime();
  const scoped = events.filter(e => e.session_id === snapshot?.session_id && e.branch_id === snapshot.branch_id);
  return <section className="monitor-step" aria-label="Retired generations">
    <h3>What became obsolete</h3>
    {!snapshot?.generation_summaries.some(g => g.status === 'superseded') && <p className="muted">No superseded generation recorded in this snapshot.</p>}
    {snapshot?.generation_summaries.filter(g => g.status === 'superseded').map(g => {
      const event = scoped.find(e => e.type === 'generation.superseded' && e.payload.generation_id === g.generation_id);
      return <p key={g.generation_id}><button onClick={() => selectGeneration(g.generation_id)}>{g.generation_id}</button>{' '}
        {historicalGenerations.find(record => record.generation_id === g.generation_id)?.superseded_reason ?? (event?.type === 'generation.superseded' ? `${event.payload.reason} · event #${event.event_id}` : 'Superseded. Persisted reason is loading or unavailable.')}</p>;
    })}
  </section>;
}
