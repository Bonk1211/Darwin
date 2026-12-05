import { useId, useRef, useState, type ReactNode } from 'react';
import { useRuntime } from '../shared/runtime';
import { GenerationPicker } from './MonitorTools';
import { SessionEventLog } from './SessionEventLog';
import { useDisclosurePreferences } from './preferences';
import { PlayerBehavior } from './PlayerBehavior';
import { AgentIsland } from './AgentIsland';
import { deriveIslandState } from './islandState';
import { islandPresence } from './islandPresence';
import { useMonitorScenes } from './monitorScenes';
import { useMonitorAgents } from './monitorAgents';
import './island.css';

const viewKey = 'darwin.monitor.presentation';
const views = ['Overview', 'Agent Island', 'Player behavior', 'Evidence'] as const;
export type MonitorView = typeof views[number];
function readView(options: readonly MonitorView[]): MonitorView {
  try {
    const saved = sessionStorage.getItem(viewKey);
    if (saved === 'activity') return 'Overview';
    return options.find(view => view === saved) ?? 'Agent Island';
  } catch { return 'Agent Island'; }
}

export function MonitorPresentation({ standalone, children }: { standalone: boolean;
  children: (view: MonitorView, changeView: (view: MonitorView) => void) => ReactNode }) {
  const runtime = useRuntime();
  const { snapshot, selectedGenerationId, selectGeneration, connection, scriptedDirector, dataMode, viewMode } = runtime;
  const options = standalone ? views : views.slice(0, 2);
  const [view, setView] = useState(() => readView(options));
  const panel = useId();
  const controls = useRef<HTMLDivElement>(null);
  const root = useDisclosurePreferences(snapshot?.session_id);
  const scenes = useMonitorScenes();
  const agents = useMonitorAgents();
  const state = deriveIslandState({ ...runtime, local: dataMode === 'local',
    agentRun: agents.run, agentLoading: agents.loading, agentError: agents.error,
    sceneRecords: Object.values(scenes).flatMap(detail => detail.record ? [detail.record] : []) });
  function changeView(next: MonitorView) {
    setView(next);
    try { sessionStorage.setItem(viewKey, next); } catch { /* Optional tab preference. */ }
  }
  return <section ref={root} className="monitor-presentation" aria-label="Darwin Engine views">
    {!standalone && <h2>Darwin Engine</h2>}
    <div className="view-bar"><div className="workspace-views" role="tablist" aria-label="Dashboard views">
      {options.map((name, i) => <button key={name} role="tab" id={panel + i} aria-controls={panel}
        aria-selected={view === name} tabIndex={view === name ? 0 : -1} onClick={() => changeView(name)}
        onKeyDown={event => {
          const n = options.length;
          const index = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[event.key];
          if (index === undefined) return;
          event.preventDefault();
          changeView(options[index]);
          document.getElementById(panel + index)?.focus();
        }}>{name}</button>)}
    </div>
      {dataMode !== 'local' && view !== 'Player behavior' && <div className="island-generation" ref={controls}>
        {snapshot && <span className="session-identifiers">Session {snapshot.session_id} · branch {snapshot.branch_id}</span>}
        {selectedGenerationId && <div className="generation-pin">
          <span>Pinned generation <code>{selectedGenerationId}</code></span>
          <button type="button" onClick={() => {
            selectGeneration(null);
            controls.current?.querySelector('select')?.focus();
          }}>Follow latest</button>
        </div>}
        <div className="generation-picker"><GenerationPicker compact /></div>
      </div>}
    </div>
    {(!standalone || scriptedDirector) && <div className="island-context">
      {!standalone && <span role="status">{dataMode === 'local' ? 'No Game Master connected.' : connection}</span>}
      {scriptedDirector && <span className="pill">Scripted director</span>}
      {!standalone && !snapshot && <span>{dataMode === 'local' ? 'Local scenario' : 'Session unavailable'}</span>}
    </div>}
    <div role="tabpanel" id={panel} aria-labelledby={panel + options.indexOf(view)}>
    <div hidden={view !== 'Agent Island'}>
      <AgentIsland state={state} active={view === 'Agent Island' && !(dataMode === 'local' && viewMode === 'play')}
        presence={islandPresence(connection, !!selectedGenerationId, dataMode === 'local')}
        idleMotion={!selectedGenerationId}
        onActivity={() => changeView('Overview')} />
      {dataMode === 'live' && <details data-disclosure-key="events">
        <summary>Event trail ({runtime.events.length})</summary>
        {runtime.events.length > 0 ? <SessionEventLog events={runtime.events} label="Session event trail" />
          : <p className="muted">No session events yet.</p>}
      </details>}
    </div>
    {/* Keep disclosures and existing scene reads mounted across presentation changes. */}
    {view === 'Player behavior' && <PlayerBehavior />}
    <div hidden={view === 'Agent Island' || view === 'Player behavior'}>{children(view, changeView)}</div>
    </div>
  </section>;
}
