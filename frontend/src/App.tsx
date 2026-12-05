import { Narration } from './evolution/Narration';
import { GoalInput } from './evolution/GoalInput';
import { WorldPreview } from './game/WorldPreview';
import { useRuntime } from './shared/runtime';

export function App() {
  const { snapshot, isMock, connection, error } = useRuntime();
  const monitorBase = import.meta.env.VITE_MONITOR_URL || (import.meta.env.DEV ? 'http://127.0.0.1:5174/' : '');
  const monitorUrl = monitorBase ? new URL(monitorBase, window.location.href) : null;
  if (monitorUrl && snapshot && connection !== 'mock') {
    monitorUrl.searchParams.set('session', snapshot.session_id);
  }

  return <main>
    <header className="app-header">
      <h1>Darwin Engine<span className="accent">.</span></h1>
      <div className="header-actions">
        <span className={`pill ${isMock ? 'mock' : ''}`}>{isMock ? 'MOCK' : connection}</span>
        {monitorUrl && <a href={monitorUrl.href} target="_blank" rel="noopener">Open Evolution Monitor</a>}
      </div>
    </header>
    <div className="session-line"><span>{snapshot?.session_id ?? 'Connecting to session…'}</span>
      <span>Revision {snapshot?.revision ?? '—'} · contract v2</span></div>
    {error && <p role="alert" className="error">{error}</p>}
    <WorldPreview />
    <GoalInput />
    <Narration />
  </main>;
}
