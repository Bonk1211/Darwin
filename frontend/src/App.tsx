import { EvolutionMonitor } from './evolution/EvolutionMonitor';
import { GoalInput } from './evolution/GoalInput';
import { PlayableWorld } from './game/PlayableWorld';
import { WorldPreview } from './game/WorldPreview';
import { useRuntime } from './shared/runtime';
import { viewModes } from './shared/state';

export function App() {
  const { snapshot, dataMode, local, isMock, viewMode, setViewMode, connection, error } = useRuntime();
  const isLocal = dataMode === 'local';
  return <main>
    <header className="app-header">
      <div><span className="eyebrow">Shared development scaffold</span><h1>Darwin Engine<span className="accent">.</span></h1></div>
      <div className="header-actions"><span className={`pill ${isMock && !isLocal ? 'mock' : ''}`}>{isLocal ? 'LOCAL' : isMock ? 'MOCK' : connection}</span>
        <nav aria-label="Display mode">{viewModes.map((mode) => <button key={mode} aria-pressed={viewMode === mode}
          onClick={() => setViewMode(mode)}>{mode[0].toUpperCase() + mode.slice(1)}</button>)}</nav>
      </div>
    </header>
    {!isLocal && <div className="session-line"><span>{snapshot?.session_id ?? 'Connecting to session…'}</span>
      <span>Revision {snapshot?.revision ?? '—'} · contract v1</span></div>}
    {error && <p role="alert" className="error">{error}</p>}
    {viewMode === 'inspect' && <p className="notice">{isLocal ? 'Inspect releases movement keys and cancels pending object use.' : 'World continues live. Inspect changes the layout; it does not pause the session.'}</p>}
    <div className={`workspace mode-${viewMode}`}>
      <div hidden={viewMode === 'inspect'}>{isLocal
        ? local ? <PlayableWorld runtime={local} /> : <p>Preparing the ruins…</p>
        : <WorldPreview />}</div>
      <div hidden={viewMode === 'play'}><EvolutionMonitor /></div>
    </div>
    <GoalInput />
    <footer className="app-footer">One shared session · one event stream · two build surfaces</footer>
  </main>;
}
