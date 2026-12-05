import { EvolutionMonitor } from './evolution/EvolutionMonitor';
import { GoalInput } from './evolution/GoalInput';
import { WorldPreview } from './game/WorldPreview';
import { useRuntime } from './shared/runtime';
import { viewModes } from './shared/state';

export function App() {
  const { snapshot, isMock, viewMode, setViewMode, connection, error } = useRuntime();
  return <main>
    <header className="app-header">
      <div><span className="eyebrow">Shared development scaffold</span><h1>Darwin Engine<span className="accent">.</span></h1></div>
      <div className="header-actions"><span className={`pill ${isMock ? 'mock' : ''}`}>{isMock ? 'MOCK' : connection}</span>
        <nav aria-label="Display mode">{viewModes.map((mode) => <button key={mode} aria-pressed={viewMode === mode}
          onClick={() => setViewMode(mode)}>{mode[0].toUpperCase() + mode.slice(1)}</button>)}</nav>
      </div>
    </header>
    <div className="session-line"><span>{snapshot?.session_id ?? 'Connecting to session…'}</span>
      <span>Revision {snapshot?.revision ?? '—'} · contract v1</span></div>
    {error && <p role="alert" className="error">{error}</p>}
    {viewMode === 'inspect' && <p className="notice">World continues live. Inspect changes the layout; it does not pause the session.</p>}
    <div className={`workspace mode-${viewMode}`}>
      <div hidden={viewMode === 'inspect'}><WorldPreview /></div>
      <div hidden={viewMode === 'play'}><EvolutionMonitor /></div>
    </div>
    <GoalInput />
    <footer className="app-footer">One shared session · one event stream · two build surfaces</footer>
  </main>;
}
