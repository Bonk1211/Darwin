import { createRoot } from 'react-dom/client';
import { EvolutionMonitor } from '../src/evolution/EvolutionMonitor';
import { RuntimeProvider, useRuntime } from '../src/shared/runtime';
import '../src/styles.css';
import dashboardLogo from '../../slides materials/01-logo-branching-gateway.png';
import './typography.css';
import './workspace.css';

const sessionId = new URLSearchParams(window.location.search).get('session')?.trim() || undefined;

function SessionForm({ sessionId }: { sessionId?: string }) {
  return <form className="goal-strip" method="get">
    <label htmlFor="monitor-session">Game session ID</label>
    <div className="goal-controls">
      <input id="monitor-session" name="session" defaultValue={sessionId} required />
      <button type="submit">Open session</button>
    </div>
  </form>;
}

function SessionMonitor({ sessionId }: { sessionId: string }) {
  const { snapshot, error, connection } = useRuntime();
  return <>
    <DashboardHeader connection={connection} />
    <details className="session-settings" open={snapshot ? undefined : true}>
      <summary>Session settings</summary>
      <div className="session-body">
        <p className="session-line">
          <span>{snapshot?.session_id ?? sessionId}</span>
          <span>{snapshot ? `Revision ${snapshot.revision} · contract v${snapshot.contract_version}` : error ? 'Session unavailable' : 'Connecting to session…'}</span>
        </p>
        <SessionForm sessionId={sessionId} />
      </div>
    </details>
    {error && <p role="alert" className="error">{error}</p>}
    {snapshot && <EvolutionMonitor standalone />}
  </>;
}

function DashboardHeader({ connection }: { connection: string }) {
  return (
    <header className="workspace-bar">
      <h1 className="workspace-brand">
        <img src={dashboardLogo} alt="Darwin Engine" width={2172} height={724} />
      </h1>
      <span className="connection-badge" role="status" data-state={connection} aria-label={`Connection: ${connection}`}>{connection}</span>
    </header>
  );
}

function MonitorApp() {
  return <main className="monitor-page">

    {sessionId ? <RuntimeProvider sessionId={sessionId}><SessionMonitor sessionId={sessionId} /></RuntimeProvider>
      : <><DashboardHeader connection="No session" /><section className="session-body" aria-labelledby="monitor-session-title">
        <h2 id="monitor-session-title">Open a session</h2>
        <SessionForm />
      </section></>}
  </main>;
}

createRoot(document.getElementById('root')!).render(<MonitorApp />);
