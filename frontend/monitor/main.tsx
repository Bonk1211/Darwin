import { createRoot } from 'react-dom/client';
import { EvolutionMonitor } from '../src/evolution/EvolutionMonitor';
import { RuntimeProvider, useRuntime } from '../src/shared/runtime';
import '../src/styles.css';
import { gamePageUrl } from './gamePageUrl';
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
    {error && <p role="alert" className="error">{error}</p>}
    {error && !snapshot && <section className="session-body"><SessionForm sessionId={sessionId} /></section>}
    {snapshot && <EvolutionMonitor standalone />}
  </>;
}

function DashboardHeader({ connection }: { connection: string }) {
  const gameUrl = gamePageUrl(window.location.href, import.meta.env.VITE_GAME_URL, import.meta.env.DEV);
  return (
    <header className="workspace-bar">
      <h1 className="workspace-brand">
        <img src={dashboardLogo} alt="Darwin Engine" width={2172} height={724} />
      </h1>
      <a className="game-link" href={gameUrl}>Open game</a>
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
