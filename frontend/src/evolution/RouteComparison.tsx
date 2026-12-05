import { useState } from 'react';
import { useRuntime } from '../shared/runtime';
import { comparePreparedRoute } from './evidence';
import { buildRouteMap, type RouteComparisonResult } from './routeMapData';
import { RouteMap } from './RouteMap';
import './routeComparison.css';

export function RouteComparison() {
  const { snapshot, generation, latestGeneration, historicalGenerations, events } = useRuntime();
  const records = [latestGeneration, generation, ...historicalGenerations].filter(record => record !== null);
  const result = comparePreparedRoute(snapshot, records, events);
  if (!result) return null;
  return <RouteComparisonView key={`${snapshot?.session_id}:${snapshot?.branch_id}:${result.route.event_id}`} result={result} />;
}

function RouteComparisonView({ result }: { result: RouteComparisonResult }) {
  const [activeEvent, setActiveEvent] = useState<number | null>(null);
  const data = buildRouteMap(result);

  return <section className="monitor-step route-comparison" aria-labelledby="route-timeline-title">
    <header className="route-comparison-header">
      <h3 id="route-timeline-title">Player route vs. expected route</h3>
      <div className="route-legend" aria-label="Map legend"><span><i className="route-key-player" />Player route</span><span><i className="route-key-expected" />Expected route</span></div>
    </header>
    <div className="route-comparison-layout">
      <div className="route-map-column">
        <RouteMap data={data} activeEvent={activeEvent} onSelect={setActiveEvent} />
        <div className="route-plan-caption"><span>Selected plan</span><strong>{data.expectedNote}</strong></div>
        <p className="route-map-note">Player arrows connect recorded milestones, not every footstep. The expected route illustrates the earlier selected proposal on the authored map.</p>
      </div>
      <aside className="route-evidence" aria-labelledby="route-evidence-title">
        <div className="route-evidence-heading"><h4 id="route-evidence-title">Evidence timeline</h4><span>{result.timeline.length} events</span></div>
        <ol className="route-timeline" aria-labelledby="route-evidence-title">
          {result.timeline.map(event => {
            const isPlayer = event.type === 'outcome.committed';
            const mapped = data.milestones.some(item => item.eventId === event.event_id) || (event.event_id === data.selectionEventId && data.expected.length > 0);
            const label = event.type === 'outcome.committed' ? event.payload.detail
              : event.type === 'selection.completed' ? `Selected · ${result.candidates.find(c => c.id === event.payload.selected_candidate_id)?.title ?? event.payload.selected_candidate_id}`
                : 'Proposals published';
            const content = <><small className="monitor-reference">Event #{event.event_id} · {isPlayer ? 'Player' : 'Expected'}</small><span className="route-event-detail">{label}</span></>;
            return <li key={event.event_id} data-event-id={event.event_id} className={`route-entry ${isPlayer ? 'route-player' : 'route-expected'}${activeEvent === event.event_id ? ' is-selected' : ''}`}>
              {mapped ? <button type="button" className="route-event-button" aria-pressed={activeEvent === event.event_id} onClick={() => setActiveEvent(event.event_id)}>{content}</button>
                : <div className="route-event-content">{content}</div>}
              {event.type === 'candidates.proposed' && (result.candidates.length ? <details className="route-proposals" data-disclosure-key={'route-proposals-' + result.record?.generation_id}>
                <summary>{result.candidates.length} proposed alternatives</summary>
                <ul className="route-options">{result.candidates.map(candidate => <li key={candidate.id}>
                  <details data-disclosure-key={'route-' + result.record?.generation_id + '-' + candidate.id}>
                    <summary>{candidate.title}</summary>
                    <dl className="monitor-facts">
                      <div><dt>Gate interactions</dt><dd>{candidate.gateInteractions.join(', ') || 'None declared'}</dd></div>
                      <div><dt>Side-ramp activation</dt><dd>{candidate.activatesSideRamp ? 'Declared' : 'None declared'}</dd></div>
                      <div><dt>Gate barrier change</dt><dd>{candidate.gateBarrier ? candidate.gateBarrier.open ? 'Open' : 'Close' : 'None declared'}</dd></div>
                    </dl>
                  </details>
                </li>)}</ul>
              </details> : <p className="muted">Proposal details unavailable.</p>)}
            </li>;
          })}
        </ol>
      </aside>
    </div>
  </section>;
}
