import type { ReactNode } from 'react';
import { useRuntime } from '../shared/runtime';
import { comparePreparedRoute } from './evidence';
import './routeComparison.css';

function TimelineEvent({ id, children }: { id: number; children: ReactNode }) {
  return <li className="route-entry">
    <small className="monitor-reference">Event #{id}</small>
    {children}
  </li>;
}

export function RouteComparison() {
  const { snapshot, generation, historicalGenerations, events } = useRuntime();
  const result = comparePreparedRoute(snapshot, [...historicalGenerations, ...(generation ? [generation] : [])], events);
  if (!result) return null;
  const observed = result.timeline.filter(event => event.type === 'outcome.committed');
  const expected = result.timeline.filter(event => event.type !== 'outcome.committed');

  return <section className="monitor-step route-comparison" aria-labelledby="route-timeline-title">
    <h3 id="route-timeline-title">Player Route vs. Expected Route</h3>
    <div className="route-lanes">
      <section className="route-player" aria-labelledby="player-route-title">
        <h4 id="player-route-title">Player Route</h4>
        <ol className="route-timeline" aria-labelledby="player-route-title">
          {observed.map(event => <TimelineEvent key={event.event_id} id={event.event_id}>
            <p>{event.payload.detail}</p>
          </TimelineEvent>)}
        </ol>
      </section>
      <section className="route-expected" aria-labelledby="expected-route-title">
        <h4 id="expected-route-title">Expected Route</h4>
        {expected.length === 0 ? <p className="muted">Earlier proposals unavailable.</p> :
          <ol className="route-timeline" aria-labelledby="expected-route-title">
            {expected.map(event => <TimelineEvent key={event.event_id} id={event.event_id}>
              {event.type === 'selection.completed'
                ? <p>Selected · <strong>{result.candidates.find(c => c.id === event.payload.selected_candidate_id)?.title ?? event.payload.selected_candidate_id}</strong></p>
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
            </TimelineEvent>)}
          </ol>}
      </section>
    </div>
  </section>;
}
