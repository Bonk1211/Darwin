import { useSyncExternalStore } from 'react';
import type { LocalRuntime } from './shared/localRuntime';
import { EvolutionMonitor } from './evolution/EvolutionMonitor';
import { Narration } from './evolution/Narration';
import { GoalInput } from './evolution/GoalInput';
import { PlayableWorld } from './game/PlayableWorld';
import { LivePlayableWorld } from './game/LivePlayableWorld';
import { JudgeControls } from './evolution/JudgeControls';
import { ReplayNotice } from './evolution/MonitorTools';
import { WorldPreview } from './game/WorldPreview';
import { useRuntime } from './shared/runtime';
import { viewModes } from './shared/state';

function LocalSessionLine({ runtime }: { runtime: LocalRuntime }) {
  const runId = useSyncExternalStore(runtime.subscribe, () => runtime.getState().runId);
  return <div className="session-line"><span>Run {runId}</span><span>local schema 1</span></div>;
}

export function App() {
  const { snapshot, dataMode, local, isMock, viewMode, setViewMode, connection, error } = useRuntime();
  const isLocal = dataMode === 'local';
  const monitorBase = import.meta.env.VITE_MONITOR_URL || (import.meta.env.DEV ? 'http://127.0.0.1:5174/' : '');
  const monitorUrl = !isLocal && monitorBase ? new URL(monitorBase, window.location.href) : null;
  if (monitorUrl && snapshot && connection !== 'mock') {
    monitorUrl.searchParams.set('session', snapshot.session_id);
    const original = new URLSearchParams(window.location.search).get('original');
    if (original) monitorUrl.searchParams.set('original', original);
  }
  return <main className={dataMode === 'mock' ? 'game-page' : 'game-page local-app'}>
    <header className="app-header">
      <div>{!isLocal && <span className="eyebrow">Server-authoritative world</span>}<h1>Darwin Engine<span className="accent">.</span></h1></div>
      <div className="header-actions"><span className={`pill ${isMock && !isLocal ? 'mock' : ''}`}>{isLocal ? 'LOCAL SCENARIO' : isMock ? 'MOCK' : connection}</span>
        {isLocal && <nav aria-label="Display mode">{viewModes.map((mode) => <button key={mode} aria-pressed={viewMode === mode}
          onClick={() => setViewMode(mode)}>{mode[0].toUpperCase() + mode.slice(1)}</button>)}</nav>}
      </div>
    </header>
    {isLocal ? (local && <LocalSessionLine runtime={local} />) : <div className="session-line">
      {monitorUrl && snapshot
        ? <a href={monitorUrl.href} target="_blank" rel="noopener" title="Open Evolution Monitor">{snapshot.session_id}</a>
        : <span>{snapshot?.session_id ?? 'Connecting to session…'}</span>}
      <span>Revision {snapshot?.revision ?? '—'} · contract v{snapshot?.contract_version ?? '—'}</span></div>}
    {dataMode === 'live' && <ReplayNotice />}
    {error && <p role="alert" className="error">{error}</p>}
    {isLocal && viewMode === 'inspect' && <p className="notice">The local world continues while this tab is visible. Inspect releases movement keys and cancels pending object use.</p>}
    {isLocal ? <div className={`workspace mode-${viewMode}`}>
      <div className="game-viewport" hidden={viewMode === 'inspect'}>{local ? <PlayableWorld runtime={local} /> : <p>Preparing the ruins…</p>}</div>
      <div className="game-sidebar" hidden={viewMode === 'play'}><EvolutionMonitor /></div>
    </div> : <div className="workspace game-with-sidebar">
      <div className="game-viewport">
        {dataMode === 'live' ? <LivePlayableWorld key={`world-${snapshot?.session_id ?? 'connecting'}`} /> : <WorldPreview />}
      </div>
      <aside className="game-sidebar" aria-label="Session controls">
        <GoalInput />
        {dataMode === 'live' && <JudgeControls key={`judge-${snapshot?.session_id}`} />}
        <Narration />
        <footer className="app-footer">One shared session · separate game and monitor</footer>
      </aside>
    </div>}
  </main>;
}
