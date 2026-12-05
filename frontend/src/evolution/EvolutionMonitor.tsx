import { useRuntime } from '../shared/runtime';

export function EvolutionMonitor() {
  const { snapshot, generation, events } = useRuntime();
  return <section className="monitor" aria-labelledby="monitor-title">
    <div className="panel-heading"><div><span className="eyebrow">Member 4 · proof surface</span><h2 id="monitor-title">Evolution Monitor</h2></div></div>
    {!generation ? <p className="muted">Waiting for a generation.</p> : <>
      <p className="lineage">{generation.parent_generation_id ?? 'Prepared world'} <span aria-hidden="true">→</span> {generation.generation_id}</p>
      <p className="muted">{generation.status} · source revision {generation.source_revision}</p>
      <div className="candidates">{generation.candidates.map((candidate) => {
        const selected = generation.selection?.selected_candidate_id === candidate.candidate_id;
        const validation = generation.validation.find((item) => item.candidate_id === candidate.candidate_id);
        return <article key={candidate.candidate_id} className={`candidate ${selected ? 'selected' : ''}`}>
          <span className="eyebrow">{selected ? 'Selected proposal' : 'Alternative proposal'}</span>
          <h3>{candidate.title}</h3><p>{candidate.objective.description}</p>
          <p className="muted">{candidate.mechanic_tags.join(' · ')}</p>
          <details><summary>Validation checks</summary><ul>{validation?.checks.map((check) => <li key={check.code}>
            <strong>{check.passed ? 'Pass' : 'Fail'}:</strong> {check.detail}
          </li>)}</ul></details>
        </article>;
      })}</div>
      {generation.selection && <p className="selection-reason">{generation.selection.reason}</p>}
    </>}
    <h3>Observed / Stated</h3>
    {snapshot?.evidence.map((item) => <p key={item.evidence_id} className={item.superseded ? 'muted' : ''}>
      <span className="evidence-kind">{item.kind}</span> {item.text}{item.superseded ? ' (superseded)' : ''}
    </p>)}
    <details><summary>Inherited facts</summary><dl className="facts">{Object.entries(generation?.inherited_facts ?? {}).map(([key, value]) =>
      <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl></details>
    <details><summary>Event trail ({events.length})</summary><ol className="event-list">{events.map((event) =>
      <li key={event.event_id}><code>#{event.event_id}</code> {event.type}</li>)}</ol></details>
  </section>;
}
