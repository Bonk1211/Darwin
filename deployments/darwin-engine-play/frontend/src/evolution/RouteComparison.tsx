import { useEffect, useState } from 'react';
import type { GenerationRouteMap, GenerationRecord, WorldSnapshot, EngineEvent } from '../../../contracts/types';
import { api } from '../shared/api';
import { useRuntime } from '../shared/runtime';
import { buildRouteMap, generationTimeline } from './routeMapData';
import { RouteMap } from './RouteMap';
import './routeComparison.css';

export function RouteComparison() {
  const { snapshot, generation, selectedGenerationId, events } = useRuntime();
  if (!snapshot) return null;
  const id = selectedGenerationId ?? snapshot.generation_summaries.at(-1)?.generation_id ?? snapshot.active_generation_id;
  if (!id) return <p className="muted">Waiting for a generation.</p>;
  return <Comparison key={JSON.stringify([snapshot.session_id, snapshot.branch_id, id])} id={id} snapshot={snapshot}
    record={generation} pinned={selectedGenerationId !== null} events={events} />;
}

function Comparison({ id, snapshot, record, pinned, events }: {
  id: string; snapshot: WorldSnapshot; record: GenerationRecord | null; pinned: boolean; events: EngineEvent[];
}) {
  const [activeEvent, setActiveEvent] = useState<number | null>(null);
  const [preview, setPreview] = useState<GenerationRouteMap | null>(null);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const { session_id: session, branch_id: branch } = snapshot;
  const summary = snapshot.generation_summaries.find(g => g.generation_id === id);
  const selected = record?.selection?.selected_candidate_id ?? summary?.selected_candidate_id ?? null;
  useEffect(() => {
    const controller = new AbortController();
    setError(''); setPreview(null);
    api.generationRouteMap(session, id, controller.signal).then(data => {
      if (controller.signal.aborted) return;
      if (data.session_id !== session || data.branch_id !== branch || data.generation_id !== id)
        throw new Error('Generation map did not match this session.');
      setPreview(data);
    }).catch(reason => { if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : 'Could not load generation map.'); });
    return () => controller.abort();
  }, [session, branch, id, selected, retry]);

  const world = pinned ? preview?.checkpoint : { revision: snapshot.revision, player_position: snapshot.player.position,
    entities: snapshot.entities, navigation: snapshot.navigation };
  const timeline = generationTimeline(snapshot, id, events);
  const candidate = record?.candidates.find(c => c.candidate_id === selected);
  const matched = preview != null && preview.candidate_id === selected;
  const path = matched ? preview.path : [];
  const data = world ? buildRouteMap(world, timeline, path, selected) : null;
  return <section className="monitor-step route-comparison" aria-labelledby="route-timeline-title">
    <header className="route-comparison-header"><h3 id="route-timeline-title">Player route vs. expected route</h3>
      <span className="monitor-reference">{pinned ? 'Generation planning checkpoint' : 'Live world'}</span>
    </header>
    <div className="route-comparison-layout">
      <div className="route-map-column">
        {error && <p role="alert">{error} <button type="button" onClick={() => setRetry(n => n + 1)}>Retry</button></p>}
        {data ? <RouteMap data={data} activeEvent={activeEvent} onSelect={setActiveEvent} />
          : !error && <p role="status">{preview ? 'No world checkpoint was recorded for this generation.' : 'Loading generation map…'}</p>}
        <div className="route-plan-caption"><span>Selected plan</span><strong>{candidate?.title ?? selected ?? 'No proposal selected'}</strong></div>
        {candidate && <p>{candidate.objective.description}</p>}
        {selected && !error && <p className="route-map-note">{!preview || !matched ? 'Loading expected route…'
          : !path.length ? 'No verified route available for this proposal.'
          : path.length === 1 ? 'The objective requires no movement.'
          : 'Dashed line shows one playable route from the position where this proposal was selected.'}</p>}
      </div>
      <aside className="route-evidence" aria-labelledby="route-evidence-title">
        <div className="route-evidence-heading"><h4 id="route-evidence-title">Evidence timeline</h4><span>{timeline.length} events</span></div>
        {!timeline.length && <p className="muted">No recorded route events for this generation.</p>}
        <ol className="route-timeline" aria-labelledby="route-evidence-title">
          {timeline.map(event => {
            const player = event.type === 'outcome.committed';
            const mapped = data?.milestones.some(m => m.eventId === event.event_id) || (event.event_id === data?.selectionEventId && path.length > 1);
            const label = event.type === 'outcome.committed' ? event.payload.detail : event.type === 'selection.completed'
              ? 'Selected · ' + (record?.candidates.find(c => c.candidate_id === event.payload.selected_candidate_id)?.title ?? event.payload.selected_candidate_id)
              : 'Proposals published';
            const content = <><small className="monitor-reference">Event #{event.event_id} · {player ? 'Observed' : 'Expected'}</small><span className="route-event-detail">{label}</span></>;
            return <li key={event.event_id} data-event-id={event.event_id} className={'route-entry route-' + (player ? 'player' : 'expected') + (activeEvent === event.event_id ? ' is-selected' : '')}>
              {mapped ? <button type="button" className="route-event-button" aria-pressed={activeEvent === event.event_id} onClick={() => setActiveEvent(event.event_id)}>{content}</button>
                : <div className="route-event-content">{content}</div>}
              {event.type === 'candidates.proposed' && !!record?.candidates.length && <details className="route-proposals">
                <summary>{record.candidates.length} proposed alternatives</summary><ul className="route-options">{record.candidates.map(c =>
                  <li key={c.candidate_id}><details><summary>{c.title}</summary><p>{c.objective.description}</p>
                    <p>Interactions · {[...c.interactions, ...c.entities.flatMap(e => e.interactions)].map(i => i.type + ' ' + i.entity_id).join(', ') || 'None'}</p>
                    <p>Regions activated · {c.navigation_patch.activate_region_ids.join(', ') || 'None'}</p>
                    <p>Barrier changes · {c.navigation_patch.barrier_updates.map(b => b.barrier_id + (b.open ? ' open' : ' closed')).join(', ') || 'None'}</p>
                  </details></li>)}</ul></details>}
            </li>;
          })}
        </ol>
      </aside>
    </div>
  </section>;
}
