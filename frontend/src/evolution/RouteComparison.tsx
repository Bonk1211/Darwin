import { useRuntime } from '../shared/runtime';
import { comparePreparedRoute } from './evidence';
import './routeComparison.css';

export function RouteComparison() {
  const { snapshot, generation, historicalGenerations, events } = useRuntime();
  const result = comparePreparedRoute(snapshot, [...historicalGenerations, ...(generation ? [generation] : [])], events);
  if (!result) return null;
  return <section className="monitor-step route-comparison" aria-labelledby="route-timeline-title">
    <h3 id="route-timeline-title">Player Route vs. Expected Route</h3>
    <div className="route-lanes" aria-hidden="true"><span>Player Route</span><span>Expected Route</span></div>
    {!result.proposed && <p className="muted">Earlier proposals unavailable.</p>}
    <ol className="route-timeline" aria-label="Route events in recorded order">
      {result.timeline.map(event => {
        const player = event.type === 'outcome.committed';
        return <li key={event.event_id} className={player ? 'route-player' : 'route-expected'}>
          <div className="route-entry">
            <small className="monitor-reference"><span className="route-lane-name">{player ? 'Player Route' : 'Expected Route'} · </span>Event #{event.event_id}</small>
            {event.type === 'outcome.committed' ? <p>{event.payload.detail}</p>
              : event.type === 'selection.completed' ? <p>Selected · <strong>{result.candidates.find(c => c.id === event.payload.selected_candidate_id)?.title ?? event.payload.selected_candidate_id}</strong></p>
              : <>
                <p><strong>Proposals published</strong></p>
                {result.candidates.length ? <ul className="route-options">{result.candidates.map(candidate =>
                  <li key={candidate.id}><details data-disclosure-key={'route-' + result.record?.generation_id + '-' + candidate.id}>
                    <summary>{candidate.title}</summary>
                    <dl className="monitor-facts">
                      <div><dt>Gate interactions</dt><dd>{candidate.gateInteractions.join(', ') || 'None declared'}</dd></div>
                      <div><dt>Side-ramp activation</dt><dd>{candidate.activatesSideRamp ? 'Declared' : 'None declared'}</dd></div>
                      <div><dt>Gate barrier change</dt><dd>{candidate.gateBarrier ? candidate.gateBarrier.open ? 'Open' : 'Close' : 'None declared'}</dd></div>
                    </dl>
                  </details></li>)}</ul> : <p className="muted">{result.record ? 'No proposals listed.' : 'Proposal details unavailable.'}</p>}
              </>}
          </div>
        </li>;
      })}
    </ol>
  </section>;
}
