import { useMemo, useSyncExternalStore } from 'react';
import { createLocalRunId, type LocalRuntime } from './shared/localRuntime';
import { EvolutionMonitor } from './evolution/EvolutionMonitor';
import { Narration } from './evolution/Narration';
import { GoalInput } from './evolution/GoalInput';
import { LiveWorld } from './game/LiveWorld';
import { PlayableWorld, type GameDriver } from './game/PlayableWorld';
import { WorldPreview } from './game/WorldPreview';
import { useRuntime } from './shared/runtime';
import { viewModes } from './shared/state';

function LocalSessionLine({ runtime }: { runtime: LocalRuntime }) {
  const runId = useSyncExternalStore(runtime.subscribe, () => runtime.getState().runId);
  return <div className="session-line"><span>Run {runId}</span><span>local schema 1</span></div>;
}

function useLocalDriver(local: LocalRuntime | null): GameDriver | null {
  return useMemo(() => local && {
    kind: 'local' as const, subscribe: local.subscribe, getState: local.getState, send: local.send,
    reset: () => local.reset(createLocalRunId()),
  }, [local]);
}

export function App() {
  const { snapshot, dataMode, local, live, health, isMock, viewMode, setViewMode, connection, error } = useRuntime();
  const localDriver = useLocalDriver(local);
  const isLocal = dataMode === 'local';
  const isLive = dataMode === 'live';
  const isGame = isLocal || isLive;
  const monitorBase = import.meta.env.VITE_MONITOR_URL || (import.meta.env.DEV ? 'http://127.0.0.1:5174/' : '');
  const monitorUrl = !isLocal && monitorBase ? new URL(monitorBase, window.location.href) : null;
  if (monitorUrl && snapshot && connection !== 'mock') monitorUrl.searchParams.set('session', snapshot.session_id);
  return <main className={isLocal ? "local-app" : undefined}>
    <header className="app-header">
      <div>{!isLocal && <span className="eyebrow">Shared development scaffold</span>}<h1>Darwin Engine<span className="accent">.</span></h1></div>
      <div className="header-actions"><span className={`pill ${isMock && !isLocal ? 'mock' : ''}`}>{isLocal ? 'LOCAL SCENARIO' : isLive ? `LIVE · ${connection}` : 'MOCK'}</span>
        {isLive && health?.status === 'mock' && <span className="pill mock" title="The backend is running a labelled scripted Director, not a model.">SCRIPTED DIRECTOR · MOCK</span>}
        {isGame && <nav aria-label="Display mode">{viewModes.map((mode) => <button key={mode} aria-pressed={viewMode === mode}
          onClick={() => setViewMode(mode)}>{mode[0].toUpperCase() + mode.slice(1)}</button>)}</nav>}
        {monitorUrl && <a href={monitorUrl.href} target="_blank" rel="noopener">Open Evolution Monitor</a>}
      </div>
    </header>
    {isLocal ? (local && <LocalSessionLine runtime={local} />) : <div className="session-line"><span>{snapshot?.session_id ?? 'Connecting to session…'}</span>
      <span>Revision {snapshot?.revision ?? '—'} · contract v{snapshot?.contract_version ?? '—'}</span></div>}
    {error && <p role="alert" className="error">{error}</p>}
    {isLocal && viewMode === 'inspect' && <p className="notice">The local world continues while this tab is visible. Inspect releases movement keys and cancels pending object use.</p>}
    {isLive && viewMode === 'inspect' && <p className="notice">The shared session continues on the server. Inspect stops your movement and pending object use.</p>}
    {isGame ? <div className={`workspace mode-${viewMode}`}>
      <div hidden={viewMode === 'inspect'}>{isLocal
        ? (localDriver ? <PlayableWorld runtime={localDriver} /> : <p>Preparing the ruins…</p>)
        : (live ? <LiveWorld live={live} /> : <p role="status">Connecting to the ruins…</p>)}</div>
      <div hidden={viewMode === 'play'}><EvolutionMonitor /></div>
    </div> : <WorldPreview />}
    <GoalInput />
    {!isLocal && <Narration />}
    {!isLocal && <footer className="app-footer">One shared session · separate game and monitor</footer>}
  </main>;
}
