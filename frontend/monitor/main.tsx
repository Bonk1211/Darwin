import { createRoot } from 'react-dom/client';
import { EvolutionMonitor } from '../src/evolution/EvolutionMonitor';
import { RuntimeProvider, useRuntime } from '../src/shared/runtime';
import '../src/styles.css';

const sessionId = new URLSearchParams(window.location.search).get('session')?.trim() || undefined;

function MonitorApp() {
  const { snapshot, error } = useRuntime();

  return <main className="monitor-page">
    <div className="session-line">
      <span>{snapshot?.session_id ?? sessionId}</span>
      <span>{snapshot ? `Revision ${snapshot.revision} · contract v3` : error ? 'Session unavailable' : 'Connecting to session…'}</span>
    </div>
    {error && <p role="alert" className="error">{error}</p>}
    <EvolutionMonitor />
    <form className="goal-strip" method="get">
      <label htmlFor="monitor-session">Game session ID</label>
      <div className="goal-controls">
        <input id="monitor-session" name="session" defaultValue={sessionId} required />
        <button type="submit">Open session</button>
      </div>
    </form>
  </main>;
}

createRoot(document.getElementById('root')!).render(
  <RuntimeProvider sessionId={sessionId} preview={!sessionId}><MonitorApp /></RuntimeProvider>,
);
