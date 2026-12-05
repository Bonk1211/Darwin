import { useEffect, useState } from 'react';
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

function FullscreenControl() {
  const [active, setActive] = useState(() => Boolean(document.fullscreenElement));
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const update = () => { setActive(Boolean(document.fullscreenElement)); setFailed(false); };
    document.addEventListener('fullscreenchange', update);
    return () => document.removeEventListener('fullscreenchange', update);
  }, []);
  if (!document.fullscreenEnabled) return null;
  const label = active ? 'Exit fullscreen' : 'Enter fullscreen';
  async function toggle() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.documentElement.requestFullscreen();
    } catch { setFailed(true); }
  }
  return <>
    <button type="button" className="fullscreen-toggle" onClick={toggle} aria-label={label} title={label}>
      <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2">
        <path d={active ? 'M3 8h5V3m8 0v5h5M3 16h5v5m8 0v-5h5' : 'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5'} />
      </svg>
    </button>
    {failed && <small role="status">Fullscreen unavailable.</small>}
  </>;
}

function DashboardHeader({ connection }: { connection: string }) {
  const gameUrl = gamePageUrl(window.location.href, import.meta.env.VITE_GAME_URL, import.meta.env.DEV);
  return (
    <header className="workspace-bar">
      <h1 className="workspace-brand">
        <img src={dashboardLogo} alt="Darwin Engine" width={2172} height={724} />
      </h1>
      <div className="dashboard-actions">
        <FullscreenControl />
        <a className="game-link" href={gameUrl}>Open game</a>
      </div>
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
