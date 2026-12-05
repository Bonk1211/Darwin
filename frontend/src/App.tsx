import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import type { LocalRuntime } from './shared/localRuntime';
import { EvolutionMonitor } from './evolution/EvolutionMonitor';
import { Narration } from './evolution/Narration';
import { GoalInput } from './evolution/GoalInput';
import { PlayableWorld } from './game/PlayableWorld';
import { LivePlayableWorld } from './game/LivePlayableWorld';
import { JudgeControls } from './evolution/JudgeControls';
import { ReplayNotice } from './evolution/MonitorTools';
import { useRuntime } from './shared/runtime';
import { viewModes } from './shared/state';

function LocalSessionLine({ runtime }: { runtime: LocalRuntime }) {
  const runId = useSyncExternalStore(runtime.subscribe, () => runtime.getState().runId);
  return <details className="game-session-details"><summary>Run details</summary><div className="session-line"><span>Run {runId}</span><span>Local schema 1</span></div></details>;
}

export function App() {
  const page = useRef<HTMLElement>(null);
  const [controlsOpen, setControlsOpen] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [fullscreenError, setFullscreenError] = useState('');
  useEffect(() => {
    const update = () => setFullscreen(document.fullscreenElement === page.current);
    document.addEventListener('fullscreenchange', update);
    return () => document.removeEventListener('fullscreenchange', update);
  }, []);
  async function toggleFullscreen() {
    setFullscreenError('');
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await page.current?.requestFullscreen();
    } catch { setFullscreenError('Full screen is unavailable. You can still play in this window.'); }
  }
  const { snapshot, dataMode, local, scriptedDirector, viewMode, setViewMode, connection, error } = useRuntime();
  const isLocal = dataMode === 'local';
  const monitorBase = import.meta.env.VITE_MONITOR_URL || (import.meta.env.DEV ? 'http://127.0.0.1:5174/' : '');
  const monitorUrl = !isLocal && monitorBase ? new URL(monitorBase, window.location.href) : null;
  if (monitorUrl && snapshot) {
    monitorUrl.searchParams.set('session', snapshot.session_id);
    const original = new URLSearchParams(window.location.search).get('original');
    if (original) monitorUrl.searchParams.set('original', original);
  }
  return <main ref={page} className="game-page local-app">
    <header className="app-header">
      <div><h1>Darwin Engine<span className="accent">.</span></h1></div>
      <div className="header-actions">
        {!isLocal && <button aria-expanded={controlsOpen} aria-controls="game-session-controls"
          onClick={() => setControlsOpen(open => !open)}>{controlsOpen ? 'Hide controls' : 'Session controls'}</button>}
        {document.fullscreenEnabled && <button onClick={toggleFullscreen}>{fullscreen ? 'Exit full screen' : 'Full screen'}</button>}
        <span className="pill">{isLocal ? 'Local scenario' : scriptedDirector ? 'Scripted director' : connection}</span>
        {isLocal && <nav aria-label="Display mode">{viewModes.map((mode) => <button key={mode} aria-pressed={viewMode === mode}
          onClick={() => setViewMode(mode)}>{mode[0].toUpperCase() + mode.slice(1)}</button>)}</nav>}
      </div>
    </header>
    {isLocal ? (local && <LocalSessionLine runtime={local} />) : <div className="session-line">
      {monitorUrl && snapshot
        ? <a href={monitorUrl.href} target="_blank" rel="noopener" title={snapshot.session_id}>Open Darwin Engine dashboard</a>
        : <span>{snapshot?.session_id ?? 'Connecting to session…'}</span>}
      <span>Revision {snapshot?.revision ?? '—'}</span></div>}
    {dataMode === 'live' && <ReplayNotice />}
    {fullscreenError && <p role="status" className="notice">{fullscreenError}</p>}
    {error && <p role="alert" className="error">{error}</p>}
    {isLocal && viewMode === 'inspect' && <p className="notice">Inspecting the world. Switch to Play to move your character.</p>}
    {isLocal ? <div className={`workspace mode-${viewMode}`}>
      <div className="game-viewport" hidden={viewMode === 'inspect'}>{local ? <PlayableWorld runtime={local} /> : <p>Preparing the ruins…</p>}</div>
      <div className="game-sidebar" hidden={viewMode === 'play'}><EvolutionMonitor /></div>
    </div> : <div className={`workspace${controlsOpen ? ' game-with-sidebar' : ''}`}>
      <div className="game-viewport">
        <LivePlayableWorld key={`world-${snapshot?.session_id ?? 'connecting'}`} />
      </div>
      <aside id="game-session-controls" className="game-sidebar" aria-label="Session controls" hidden={!controlsOpen}>
        <GoalInput />
        <JudgeControls key={`judge-${snapshot?.session_id}`} />
        <Narration />
        <footer className="app-footer">One shared session · separate game and monitor</footer>
      </aside>
    </div>}
  </main>;
}
