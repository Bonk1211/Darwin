import { useState, type ReactNode } from 'react';
import { useRuntime } from '../shared/runtime';
import { GenerationPicker } from './MonitorTools';
import { AgentIsland } from './AgentIsland';
import { deriveIslandState } from './islandState';
import { useMonitorScenes } from './monitorScenes';
import './island.css';

const viewKey = 'darwin.monitor.presentation';
type Presentation = 'island' | 'activity';
function readView(): Presentation {
  try { return sessionStorage.getItem(viewKey) === 'activity' ? 'activity' : 'island'; }
  catch { return 'island'; }
}

export function MonitorPresentation({ children }: { children: ReactNode }) {
  const runtime = useRuntime();
  const { snapshot, selectedGenerationId, connection, isMock, dataMode, viewMode } = runtime;
  const [view, setView] = useState(readView);
  const scenes = useMonitorScenes();
  const state = deriveIslandState({ ...runtime, local: dataMode === 'local',
    sceneRecords: Object.values(scenes).flatMap(detail => detail.record ? [detail.record] : []) });
  function changeView(next: Presentation) {
    setView(next);
    try { sessionStorage.setItem(viewKey, next); } catch { /* Optional tab preference. */ }
  }
  return <section className="monitor-presentation" aria-label="Evolution Monitor presentations">
    <header className="island-header">
      <div><span className="eyebrow">Darwin Engine / observation deck</span><h2>Evolution Monitor</h2></div>
      <nav aria-label="Monitor view">
        <button aria-pressed={view === 'island'} onClick={() => changeView('island')}>Agent Island</button>
        <button aria-pressed={view === 'activity'} onClick={() => changeView('activity')}>Activity View</button>
      </nav>
    </header>
    <div className="island-context">
      <span className="island-connection" role="status">Connection: {connection}. {dataMode === 'local' ? 'No Game Master connected.'
        : connection !== 'connected' && connection !== 'mock' ? 'Displayed records may be stale.' : ''}</span>
      {isMock && dataMode !== 'local' && <span className="pill mock">Mock evidence</span>}
      <span>{snapshot ? `Session ${snapshot.session_id} · branch ${snapshot.branch_id}` : dataMode === 'local' ? 'Local scenario' : 'Session unavailable'}</span>
    </div>
    {dataMode !== 'local' && <div className="island-generation"><div><GenerationPicker /></div>
      <span>{selectedGenerationId ? 'Historical selection · static recorded state' : isMock ? 'Fixture data · recorded state' : 'Following latest generation'}</span>
    </div>}
    <div hidden={view !== 'island'}>
      <AgentIsland state={state} active={view === 'island' && !(dataMode === 'local' && viewMode === 'play')}
        idleMotion={!selectedGenerationId && (dataMode === 'local' || isMock || connection === 'connected')}
        onActivity={() => changeView('activity')} />
    </div>
    {/* Keep disclosures and existing scene reads mounted across presentation changes. */}
    <div hidden={view !== 'activity'}>{children}</div>
  </section>;
}
