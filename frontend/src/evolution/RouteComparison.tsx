import { useRuntime } from '../shared/runtime';
import { comparePreparedRoute } from './evidence';
import './routeComparison.css';

export function RouteComparison() {
  const { snapshot, generation, historicalGenerations, events } = useRuntime();
  const result = comparePreparedRoute(snapshot, [...historicalGenerations, ...(generation ? [generation] : [])], events);
  if (!result) return null;
  return <section className="monitor-step route-comparison" aria-label="Player Route vs. Expected Route">
    <div className="route-columns">
      <section aria-label="Player Route">
        <h3>Player Route</h3>
        <small className="monitor-reference">Observed · Event #{result.route.event_id}</small>
        <p><strong>{result.route.payload.detail}</strong></p>
        <p className="muted">The side passage was already part of the ruin.</p>
      </section>
      <section aria-label="Expected Route">
        <h3>Expected Route</h3>
        {result.record && result.proposed ? <>
          <small className="monitor-reference">Proposed before the move · Event #{result.proposed.event_id}</small>
          {result.candidates.length ? <ul className="route-options">{result.candidates.map(candidate =>
            <li key={candidate.id}><strong>{candidate.title}</strong>
              <details data-disclosure-key={'route-' + result.record!.generation_id + '-' + candidate.id}>
                <summary>Route details</summary>
                <dl className="monitor-facts">
                  <div><dt>Gate interactions</dt><dd>{candidate.gateInteractions.join(', ') || 'None declared'}</dd></div>
                  <div><dt>Side-ramp activation</dt><dd>{candidate.activatesSideRamp ? 'Declared' : 'None declared'}</dd></div>
                  <div><dt>Gate barrier change</dt><dd>{candidate.gateBarrier ? candidate.gateBarrier.open ? 'Open' : 'Close' : 'None declared'}</dd></div>
                </dl>
              </details>
            </li>)}</ul> : <p>No proposals were listed in this record.</p>}
          <small className="monitor-reference">{result.record.generation_id}</small>
        </> : <p className="muted">Earlier proposals are unavailable in the retained history.</p>}
      </section>
    </div>
  </section>;
}
