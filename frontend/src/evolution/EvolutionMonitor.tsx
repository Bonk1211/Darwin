import { EvolutionTree } from './EvolutionTree';
import { useState, useEffect, useSyncExternalStore } from 'react';
import type { LocalRuntime } from '../shared/localRuntime';
import { useDisclosurePreferences } from './preferences';
import { MonitorTools, RetiredGenerations } from './MonitorTools';
import type { FactKey } from '../../../contracts/types';
import { useRuntime } from '../shared/runtime';
import { collectEvolutionEvidence, generationFailure } from './evidence';
import { RouteComparison } from './RouteComparison';
import { MonitorPresentation } from './MonitorPresentation';
import { MonitorSceneProvider } from './monitorScenes';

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
    <div className="panel-heading"><h2 id="monitor-title">Activity View</h2></div>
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

export function EvolutionMonitor({ standalone = false }: { standalone?: boolean }) {
  return <MonitorSceneProvider><MonitorPresentation><ActivityView standalone={standalone} /></MonitorPresentation></MonitorSceneProvider>;
}

function ActivityView({ standalone }: { standalone: boolean }) {
  const [view, setView] = useState<'Overview' | 'Evidence' | 'Build tools'>('Overview');
  const { snapshot, generation: currentGeneration, events, isMock, selectedGenerationId, selectGeneration, connection, dataMode, local } = useRuntime();
  const root = useDisclosurePreferences(snapshot?.session_id);
  const [target, setTarget] = useState<{ generation: string; candidate: string; session: string; branch: string } | null>(null);
  useEffect(() => {
    if (!target || target.generation !== selectedGenerationId || target.generation !== currentGeneration?.generation_id ||
        target.session !== snapshot?.session_id || target.branch !== snapshot.branch_id) return;
    const card = root.current?.querySelector<HTMLElement>(`[data-candidate-id="${CSS.escape(target.candidate)}"]`);
    const panel = card?.closest('details');
    if (panel && card) { panel.open = true; card.focus(); setTarget(null); }
  }, [target, selectedGenerationId, currentGeneration, root, snapshot?.session_id, snapshot?.branch_id]);
  if (dataMode === 'local') return local ? <LocalMonitor runtime={local} /> : null;
  const generation = currentGeneration?.branch_id === snapshot?.branch_id ? currentGeneration : null;
  const { observations, statedGoals, commands, consequences } = collectEvolutionEvidence(snapshot, generation, events);
  const failure = generationFailure(snapshot, generation, events);
  const selection = generation?.selection;
  const selectedCandidate = generation?.candidates.find((candidate) => candidate.candidate_id === selection?.selected_candidate_id);
  const facts = generation?.inherited_facts ?? snapshot?.facts ?? {};
  const factKeys = [...new Set([...Object.keys(facts), ...Object.keys(snapshot?.facts ?? {})])] as FactKey[];

  const storyline = <section className="monitor-step monitor-storyline" aria-labelledby="monitor-storyline">
        <h3 id="monitor-storyline">What Darwin generated next</h3>
        {generation && <p className="monitor-reference">
          {generation.generation_id} · {generation.status.replaceAll('_', ' ')}
        </p>}
        {generation?.status === 'superseded' && <p className="notice">This generation is obsolete. Its selected plan is historical and must not activate.</p>}
        {failure && <p className="error" role="alert">{failure.message}{failure.eventId !== null && <small className="monitor-reference">Recorded event #{failure.eventId}</small>}</p>}
        {selection ? <>
          <h4>{selectedCandidate?.title ?? selection.selected_candidate_id}</h4>
          {selectedCandidate && <p>{selectedCandidate.objective.description}</p>}
          <p className="selection-reason">{selection.reason}</p>
        </> : <p className="muted">{generation ? 'Darwin has not recorded a selection for this generation.' : 'Waiting for a generation.'}</p>}
      </section>;

  return <section ref={root} className="monitor" aria-labelledby="monitor-title">
    <div className="panel-heading">
      <div><h1 id="monitor-title">Activity View</h1>
        {standalone && <p className="workspace-intro">Follow the choices that shape this game session.</p>}
      </div>
      {standalone && snapshot && <dl className="workspace-counts">
        <div><dt>Generations</dt><dd>{snapshot.generation_summaries.length}</dd></div>
        <div><dt>Recent events</dt><dd>{events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id).length}</dd></div>
      </dl>}
      {!standalone && isMock && <span className="pill mock">Mock evidence</span>}
    </div>
    {standalone && <div className="view-bar">
      <div className="workspace-views" role="group" aria-label="Dashboard views">
        {(['Overview', 'Evidence', 'Build tools'] as const).map(name =>
          <button key={name} aria-pressed={view === name} onClick={() => setView(name)}>{name}</button>)}
      </div>
      <span className="workspace-mode" data-mock={isMock}>{isMock ? 'Mock evidence' : connection}</span>
    </div>}
    {selectedGenerationId && <p className="notice">Inspecting pinned generation {selectedGenerationId}. The world continues independently. {standalone && view !== 'Overview' ? <button onClick={() => selectGeneration(null)}>Follow latest</button> : 'Use Follow latest to return to the newest record.'}</p>}
    <div hidden={standalone && view !== 'Overview'}>
    <EvolutionTree inspectProposal={(id, candidate) => {
      if (!snapshot) return;
      if (standalone) setView('Evidence');
      selectGeneration(id);
      setTarget({ generation: id, candidate, session: snapshot.session_id, branch: snapshot.branch_id });
    }} />
    {standalone && storyline}
    </div>
    <div hidden={standalone && view !== 'Evidence'}>
    <div className="monitor-flow">
      <RouteComparison />
      <section className="monitor-step monitor-world-events" aria-labelledby="monitor-world">
        <h3 id="monitor-world">World event</h3>
        {consequences.length > 0 ? <ul className="monitor-evidence">{consequences.map((event) => <li key={event.event_id}>
          <span>{event.type === 'world.changed'
            ? `World updated to revision ${event.payload.revision}`
            : event.type === 'outcome.committed' ? event.payload.detail : `Objective completed: ${event.payload.objective_id}`}</span>
          <small className="monitor-reference">Event #{event.event_id}</small>
        </li>)}</ul> : <p className="muted">No linked world change recorded yet.</p>}
        {factKeys.length > 0 && <>
          <h4>{generation ? `State used for planning · revision ${generation.source_revision}` : `Current state · revision ${snapshot?.revision}`}</h4>
          <dl className="monitor-facts">{factKeys.map((key) => {
            const value = facts[key];
            const current = snapshot?.facts[key];
            const changed = generation && snapshot && snapshot.revision >= generation.source_revision &&
              current !== undefined && current !== value;
            return <div key={key}>
              <dt>{factLabels[key]}</dt>
              <dd>{value === undefined ? 'Not recorded in planning facts' : formatFact(value)}
                {changed && <small className="monitor-reference">Now {formatFact(current)} · revision {snapshot.revision}</small>}
              </dd>
            </div>;
          })}</dl>
        </>}
      </section>

      <section className="monitor-step" aria-labelledby="monitor-action">
        <h3 id="monitor-action">Player action</h3>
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

      <RetiredGenerations />
      {!standalone && storyline}
    </div>

    </div>
    <div hidden={standalone && view !== 'Build tools'}><MonitorTools /></div>
    <div hidden={standalone && view !== 'Evidence'}>
    {generation && generation.candidates.length > 0 && <details data-disclosure-key="proposals">
      <summary>Compare internal proposals ({generation.candidates.length})</summary>
      <div className="candidates">{generation.candidates.map((candidate) => {
        const selected = selection?.selected_candidate_id === candidate.candidate_id;
        const validation = generation.validation.find((item) => item.candidate_id === candidate.candidate_id);
        return <article key={candidate.candidate_id} data-candidate-id={candidate.candidate_id} tabIndex={-1} className={selected ? 'candidate selected' : 'candidate'}>
          <h4>{candidate.title}</h4>
          <p className="monitor-reference">{selected ? 'Selected' : validation?.eligible === false ? 'Ineligible' : 'Alternative'}</p>
          <p>{candidate.objective.description}</p>
          <p className="muted">Mechanisms: {candidate.mechanic_tags.join(", ")}</p>
          {selection?.ranking.filter(r => r.candidate_id === candidate.candidate_id).map(r => <p key={r.candidate_id}>Recorded factors: goal {r.goal_match}, preference {r.preference_match}, preparation units {r.preparation_units} (estimate, not measured time)</p>)}
          <p className="muted">Proposed content. Selection alone does not activate these changes.</p>
          <details data-disclosure-key={`candidate-${candidate.candidate_id}`}>
            <summary>Proposed gameplay changes</summary>
            <p>Regions activated: {candidate.navigation_patch.activate_region_ids.join(', ') || 'None'}</p>
            <p>Barrier updates: {candidate.navigation_patch.barrier_updates.map(barrier => barrier.barrier_id + ': ' + (barrier.open ? 'open' : 'closed')).join('; ') || 'None'}</p>
            <p>Interactions: {candidate.interactions.map(item => `${item.type} · ${item.entity_id} (${item.interaction_id})`).join('; ') || 'None'}</p>
            <p>Proposed entities: {candidate.entities.map(entity => `${entity.entity_id} · ${entity.template}`).join('; ') || 'None'}</p>
          </details>
          {validation && validation.checks.length > 0 && <ul>{validation.checks.map((check) => <li key={check.code}>
            <strong>{check.passed ? 'Pass' : 'Fail'}</strong> · {check.detail}
          </li>)}</ul>}
        </article>;
      })}</div>
    </details>}
    {events.length > 0 && <details data-disclosure-key="events"><summary>Event trail ({events.length})</summary>
      <ol className="event-list">{events.map((event) =>
        <li key={event.event_id}><code>#{event.event_id}</code> {event.type}</li>)}</ol>
    </details>}
    </div>
  </section>;
}
