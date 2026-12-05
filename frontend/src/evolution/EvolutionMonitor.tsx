import { AgentTeam } from './AgentTeam';
import { EvolutionTree } from './EvolutionTree';
import { useState, useEffect, useRef, useSyncExternalStore } from 'react';
import type { LocalRuntime } from '../shared/localRuntime';
import { MonitorTools, RetiredGenerations } from './MonitorTools';
import type { FactKey } from '../../../contracts/types';
import { useRuntime } from '../shared/runtime';
import { collectEvolutionEvidence, generationFailure } from './evidence';
import { SessionEventLog } from './SessionEventLog';
import { RouteComparison } from './RouteComparison';
import { MonitorPresentation, type MonitorView } from './MonitorPresentation';
import { MonitorSceneProvider } from './monitorScenes';
import bridge from './portraits/bridge.webp';
import dragon from './portraits/dragon.webp';
import closedGate from './portraits/gate-closed.webp';
import openGate from './portraits/gate-open.webp';
import player from './portraits/player.webp';
import seal from './portraits/seal.webp';
import sideRoute from './portraits/side-route.webp';
import { MonitorAgentProvider } from './monitorAgents';

const factCards: Record<FactKey, { label: string; portrait: string }> = {
  'dragon.freed': { label: 'Guardian freed', portrait: dragon },
  'dragon.alive': { label: 'Dragon alive', portrait: dragon },
  'dragon.can_hear': { label: 'Dragon can hear', portrait: dragon },
  'dragon.distracted': { label: 'Dragon distracted', portrait: dragon },
  'dragon.alert': { label: 'Dragon alert', portrait: dragon },
  'gate.open': { label: 'Gate open', portrait: closedGate },
  'seal.owner': { label: 'Seal held by', portrait: seal },
  'route.side_entered': { label: 'Side route entered', portrait: sideRoute },
  'bridge.active': { label: 'Bridge active', portrait: bridge },
  'player.region': { label: 'Player region', portrait: player },
};

function formatFact(value: boolean | number | string) {
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') return String(value);
  return (value.charAt(0).toUpperCase() + value.slice(1)).replaceAll('_', ' ');
}

function LocalMonitor({ runtime }: { runtime: LocalRuntime }) {
  const state = useSyncExternalStore(runtime.subscribe, runtime.getState);
  const observed = state.events.filter(event => event.type !== 'command.rejected');

  return <section className="monitor local-monitor" aria-label="Overview">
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
  return <MonitorAgentProvider><MonitorSceneProvider><MonitorPresentation standalone={standalone}>{(view, setView) =>
    <SessionDetails standalone={standalone} view={view} setView={setView} />
  }</MonitorPresentation></MonitorSceneProvider></MonitorAgentProvider>;
}

function SessionDetails({ standalone, view, setView }: { standalone: boolean; view: MonitorView; setView: (view: MonitorView) => void }) {
  const { snapshot, generation: currentGeneration, events, scriptedDirector, selectedGenerationId, selectGeneration, dataMode, local } = useRuntime();
  const root = useRef<HTMLElement>(null);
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
        {generation?.status === 'superseded' && <p className="notice">Superseded plan. Activation is disabled.</p>}
        {failure && <p className="error" role="alert">{failure.message}{failure.eventId !== null && <small className="monitor-reference">Recorded event #{failure.eventId}</small>}</p>}
        {selection ? <>
          <h4>{selectedCandidate?.title ?? selection.selected_candidate_id}</h4>
          {selectedCandidate && <p>{selectedCandidate.objective.description}</p>}
          <p className="selection-reason">{selection.reason}</p>
        </> : <p className="muted">{generation ? 'No proposal selected yet.' : 'Waiting for a generation.'}</p>}
      </section>;

  return <section ref={root} className="monitor" aria-label="Session details">
    <div className="panel-heading">
      {standalone && snapshot && <dl className="workspace-counts">
        <div><dt>Generations</dt><dd>{snapshot.generation_summaries.length}</dd></div>
        <div><dt>Recent events</dt><dd>{events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id).length}</dd></div>
      </dl>}
    </div>
    <div hidden={standalone && view !== 'Overview'}>
    <EvolutionTree inspectProposal={(id, candidate) => {
      if (!snapshot) return;
      if (standalone) setView('Evidence');
      selectGeneration(id);
      setTarget({ generation: id, candidate, session: snapshot.session_id, branch: snapshot.branch_id });
    }} />
    {standalone && storyline}
    {!scriptedDirector && generation && snapshot && <AgentTeam sessionId={snapshot.session_id} generation={generation} />}
    </div>
    <div hidden={standalone && view !== 'Evidence'}>
    <div className="monitor-flow">
      {(!standalone || view === 'Evidence') && <RouteComparison />}
      <section className="monitor-step monitor-world-events" aria-labelledby="monitor-world">
        <h3 id="monitor-world">World event</h3>
        {consequences.length > 0 ? <SessionEventLog events={consequences} label="World event log" /> : <p className="muted">No linked world event.</p>}
        {factKeys.length > 0 && <>
          {!generation && <h4>Current state · revision {snapshot?.revision}</h4>}
          <dl className="planning-facts">{factKeys.map((key) => {
            const value = facts[key];
            const current = snapshot?.facts[key];
            const changed = generation && snapshot && snapshot.revision >= generation.source_revision &&
              current !== undefined && current !== value;
            const { label, portrait } = factCards[key];
            return <div key={key}>
              <dt><img src={key === 'gate.open' && value === true ? openGate : portrait} alt="" width="120" height="78" />{label}</dt>
              <dd>{value === undefined ? 'Not recorded in planning facts' : formatFact(value)}
                {changed && <small className="monitor-reference">Now {formatFact(current)} · revision {snapshot.revision}</small>}
              </dd>
            </div>;
          })}</dl>
        </>}
      </section>

      <section className="monitor-step" aria-labelledby="monitor-action">
        <h3 id="monitor-action">Player action</h3>
        {observations.length === 0 && commands.length === 0 && <p className="muted">No player action recorded.</p>}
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
          {selection?.ranking.filter(r => r.candidate_id === candidate.candidate_id).map(r => <p key={r.candidate_id}>Goal match {r.goal_match} · Preference match {r.preference_match} · Estimated preparation units {r.preparation_units}</p>)}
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
    </div>
  </section>;
}
