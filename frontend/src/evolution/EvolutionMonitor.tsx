import { useSyncExternalStore } from 'react';
import type { LocalRuntime } from '../shared/localRuntime';
import type { FactKey } from '../../../contracts/types';
import { useRuntime } from '../shared/runtime';
import { collectEvolutionEvidence } from './evidence';

const factLabels: Record<FactKey, string> = {
  'dragon.alive': 'Dragon alive',
  'dragon.can_hear': 'Dragon can hear',
  'dragon.distracted': 'Dragon distracted',
  'dragon.alert': 'Dragon alert',
  'gate.open': 'Gate open',
  'seal.owner': 'Seal held by',
  'route.side_entered': 'Side route entered',
  'bridge.active': 'Bridge active',
  'player.region': 'Player region',
};

function formatFact(value: boolean | number | string) {
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') return String(value);
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function LocalMonitor({ runtime }: { runtime: LocalRuntime }) {
  const state = useSyncExternalStore(runtime.subscribe, runtime.getState);
  const observed = state.events.filter(event => event.type !== 'command.rejected');

  return <section className="monitor local-monitor" aria-labelledby="monitor-title">
    <div className="panel-heading"><h2 id="monitor-title">Evolution Monitor</h2></div>
    <p className="muted">No Game Master connected.</p>
    <h3>Current facts</h3>
    <dl className="facts">
      <div><dt>Dragon</dt><dd>{state.dragon}</dd></div>
      <div><dt>Side gate</dt><dd>{state.gateOpen ? 'Open' : 'Closed'}</dd></div>
      <div><dt>Side passage</dt><dd>{state.sideEntered ? 'Explored' : 'Unexplored'}</dd></div>
      <div><dt>Royal seal</dt><dd>{state.sealOwned ? 'Recovered' : 'On its plinth'}</dd></div>
      <div><dt>Bridge</dt><dd>{state.bridge}</dd></div>
    </dl>
    <h3>Observed milestones</h3>
    {observed.length ? <ol className="event-list">{observed.map(event => <li key={event.id}>{event.text}</li>)}</ol>
      : <p className="muted">Explore the ruins to record your first milestone.</p>}
  </section>;
}

export function EvolutionMonitor() {
  const { snapshot, generation: currentGeneration, events, isMock, dataMode, local } = useRuntime();
  if (dataMode === 'local') return local ? <LocalMonitor runtime={local} /> : null;
  const generation = currentGeneration?.branch_id === snapshot?.branch_id ? currentGeneration : null;
  const { observations, statedGoals, commands, consequences } = collectEvolutionEvidence(snapshot, generation, events);
  const selection = generation?.selection;
  const selectedCandidate = generation?.candidates.find((candidate) => candidate.candidate_id === selection?.selected_candidate_id);
  const facts = generation?.inherited_facts ?? snapshot?.facts ?? {};
  const factKeys = Object.keys(facts) as FactKey[];

  return <section className="monitor" aria-labelledby="monitor-title">
    <div className="panel-heading">
      <h1 id="monitor-title">Evolution Monitor</h1>
      {isMock && <span className="pill mock">Mock evidence</span>}
    </div>
    <div className="monitor-flow">
      <section className="monitor-step" aria-labelledby="monitor-action">
        <h3 id="monitor-action">What the player did</h3>
        {observations.length === 0 && commands.length === 0 && <p className="muted">No observed action recorded for this storyline yet.</p>}
        {(observations.length > 0 || commands.length > 0) && <ul className="monitor-evidence">
          {observations.map((item) => <li key={item.evidence_id}>
            <span>{item.text}</span>
            <small className="monitor-reference">Event #{item.source_event_id}{item.superseded ? ' · Superseded' : ''}</small>
          </li>)}
          {commands.map((event) => <li key={event.event_id}>
            <span>Recorded command <code>{event.payload.command_id}</code></span>
            <small className="monitor-reference">Event #{event.event_id} · Action details unavailable</small>
          </li>)}
        </ul>}
        {statedGoals.length > 0 && <div className="monitor-goals">
          <h4>Stated goal</h4>
          <ul className="monitor-evidence">{statedGoals.map((item) => <li key={item.evidence_id}>
            <span>{item.text}</span>
            <small className="monitor-reference">Event #{item.source_event_id}{item.superseded ? ' · Superseded' : ''}</small>
          </li>)}</ul>
        </div>}
      </section>

      <section className="monitor-step" aria-labelledby="monitor-world">
        <h3 id="monitor-world">What changed in the world</h3>
        {consequences.length > 0 ? <ul className="monitor-evidence">{consequences.map((event) => <li key={event.event_id}>
          <span>{event.type === 'world.changed'
            ? `World updated to revision ${event.payload.revision}`
            : `Objective completed: ${event.payload.objective_id}`}</span>
          <small className="monitor-reference">Event #{event.event_id}</small>
        </li>)}</ul> : <p className="muted">No linked world change recorded yet.</p>}
        {factKeys.length > 0 && <>
          <h4>{generation ? `State used for planning · revision ${generation.source_revision}` : `Current state · revision ${snapshot?.revision}`}</h4>
          <dl className="monitor-facts">{factKeys.map((key) => {
            const value = facts[key];
            const current = snapshot?.facts[key];
            const changed = generation && snapshot && snapshot.revision > generation.source_revision &&
              current !== undefined && current !== value;
            return value === undefined ? null : <div key={key}>
              <dt>{factLabels[key]}</dt>
              <dd>{formatFact(value)}
                {changed && <small className="monitor-reference">Now {formatFact(current)} · revision {snapshot.revision}</small>}
              </dd>
            </div>;
          })}</dl>
        </>}
      </section>

      <section className="monitor-step monitor-storyline" aria-labelledby="monitor-storyline">
        <h3 id="monitor-storyline">Why Darwin picked the next storyline</h3>
        {generation && <p className="monitor-reference">
          {generation.generation_id} · {generation.status.replaceAll('_', ' ')}
        </p>}
        {selection ? <>
          <h4>{selectedCandidate?.title ?? selection.selected_candidate_id}</h4>
          {selectedCandidate && <p>{selectedCandidate.objective.description}</p>}
          <p className="selection-reason">{selection.reason}</p>
        </> : <p className="muted">{generation ? 'Darwin has not recorded a selection for this generation.' : 'Waiting for a generation.'}</p>}
      </section>
    </div>

    {generation && generation.candidates.length > 0 && <details>
      <summary>Compare internal proposals ({generation.candidates.length})</summary>
      <div className="candidates">{generation.candidates.map((candidate) => {
        const selected = selection?.selected_candidate_id === candidate.candidate_id;
        const validation = generation.validation.find((item) => item.candidate_id === candidate.candidate_id);
        return <article key={candidate.candidate_id} className={selected ? 'candidate selected' : 'candidate'}>
          <h4>{candidate.title}</h4>
          <p className="monitor-reference">{selected ? 'Selected' : validation?.eligible === false ? 'Ineligible' : 'Alternative'}</p>
          <p>{candidate.objective.description}</p>
          {validation && validation.checks.length > 0 && <ul>{validation.checks.map((check) => <li key={check.code}>
            <strong>{check.passed ? 'Pass' : 'Fail'}</strong> · {check.detail}
          </li>)}</ul>}
        </article>;
      })}</div>
    </details>}
    {events.length > 0 && <details><summary>Event trail ({events.length})</summary>
      <ol className="event-list">{events.map((event) =>
        <li key={event.event_id}><code>#{event.event_id}</code> {event.type}</li>)}</ol>
    </details>}
  </section>;
}
