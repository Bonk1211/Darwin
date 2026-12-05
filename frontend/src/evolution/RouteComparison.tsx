import { useRuntime } from '../shared/runtime';
import { comparePreparedRoute } from './evidence';

export function RouteComparison() {
  const { snapshot, generation, historicalGenerations, events } = useRuntime();
  const result = comparePreparedRoute(snapshot, [...historicalGenerations, ...(generation ? [generation] : [])], events);
  if (!result) return null;
  return <div className="monitor-goals">
    <h4>Prepared route and prior proposals</h4>
    <p>{result.route.payload.detail} <small className="monitor-reference">Committed event #{result.route.event_id}</small></p>
    <p className="muted">The side passage is part of the authored ruin. Using it is separate from generating the next continuation.</p>
    {result.record && result.proposed ? <>
      <p className="monitor-reference">{result.record.generation_id} · proposals published at event #{result.proposed.event_id}, before this action.</p>
      <ul className="monitor-evidence">{result.candidates.map(candidate => <li key={candidate.id}>
        <div><strong>{candidate.title}</strong></div>
        <div>Gate interactions: {candidate.gateInteractions.join(', ') || 'None declared'}.</div>
        <div>Side-ramp activation: {candidate.activatesSideRamp ? 'Declared' : 'None declared'}. Gate barrier change: {candidate.gateBarrier ? candidate.gateBarrier.open ? 'Open' : 'Close' : 'None declared'}.</div>
      </li>)}</ul>
      <p className="muted">This comparison shows declared proposal fields. Prepared routes remain available to the player; missing fields do not prove what the model anticipated.</p>
    </> : <p className="muted">The prior proposal record or its publication event is unavailable in retained history. No comparison is inferred.</p>}
  </div>;
}
