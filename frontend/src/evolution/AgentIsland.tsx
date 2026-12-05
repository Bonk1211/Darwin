import { Canvas } from '@react-three/fiber';
import { Component, useEffect, useRef, useState, type ReactNode } from 'react';
import { IslandScene } from './IslandScene';
import { roleIds, roleInfo, statusInfo, type IslandRole, type IslandState } from './islandState';

class IslandBoundary extends Component<{ children: ReactNode; onFailure: () => void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.onFailure(); }
  render() { return this.state.failed ? null : this.props.children; }
}

export function AgentIsland({ state, active, idleMotion, onActivity }: { state: IslandState; active: boolean; idleMotion: boolean; onActivity: () => void }) {
  const [selected, setSelected] = useState<IslandRole>('director');
  const [reduced, setReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [visible, setVisible] = useState(!document.hidden);
  const [inViewport, setInViewport] = useState(true);
  const [failed, setFailed] = useState(false);
  const surface = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const [labels, setLabels] = useState<{ id: IslandRole; x: number; y: number }[]>([]);
  const role = state.roles.find(r => r.id === selected)!;
  useEffect(() => {
    const query = matchMedia('(prefers-reduced-motion: reduce)');
    const motion = () => setReduced(query.matches);
    const visibility = () => setVisible(!document.hidden);
    query.addEventListener('change', motion);
    document.addEventListener('visibilitychange', visibility);
    const observer = new IntersectionObserver(entries => setInViewport(entries[0]?.isIntersecting ?? false));
    if (surface.current) observer.observe(surface.current);
    return () => { query.removeEventListener('change', motion); document.removeEventListener('visibilitychange', visibility); observer.disconnect(); };
  }, []);
  const render = active && visible && inViewport && !failed;
  function inspect(id: IslandRole) {
    setSelected(id);
    panel.current?.focus({ preventScroll: true });
  }
  return <div className="agent-island">
    <div className="island-intro"><div><span className="eyebrow">Four stations · one shared story</span><h3>Where the next chapter takes shape.</h3></div>
      <p>Inspect a keeper to see the evidence.<br />Figures represent pipeline roles, including deterministic services.</p></div>
    <div className="island-layout">
      <div className="island-map-column">
        <div className="island-surface" ref={surface} aria-label="Isometric island with four connected pipeline stations">
          <span className="island-map-caption">THE CONTINUATION ISLE <span>Recorded stages / {state.live ? 'live' : 'recorded'}</span></span>
          {render && <IslandBoundary onFailure={() => setFailed(true)}>
            <Canvas orthographic shadows dpr={[1, 1.5]} camera={{ position: [11, 14, 17], zoom: 45, near: .1, far: 100 }}
              frameloop={reduced || !(state.live || idleMotion) ? 'demand' : 'always'}
              onCreated={({ gl }) => { gl.domElement.setAttribute('aria-hidden', 'true'); }}
              fallback={<p>WebGL unavailable. Use the role buttons or Activity View.</p>}>
              <IslandScene state={state} selected={selected} reduced={reduced} idleMotion={idleMotion} onSelect={inspect} onLabels={setLabels} onFailure={() => setFailed(true)} />
            </Canvas>
          </IslandBoundary>}
          {!failed && labels.map(label => <span key={label.id} className={`island-map-label ${selected === label.id ? 'is-selected' : ''}`}
            style={{ left: `${label.x}%`, top: `${label.y}%` }}>{roleInfo[label.id].name}</span>)}
          {failed && <div className="island-fallback" role="alert"><p>The 3D island is unavailable. Recorded role details remain accessible below.</p><button onClick={onActivity}>Open Activity View</button></div>}
          <div className="island-map-legend">Map table → Archive → Workshop → Gateway</div>
        </div>
        <div className="island-role-buttons" aria-label="Inspect pipeline roles">
          {roleIds.map((id, index) => {
            const r = state.roles.find(item => item.id === id)!;
            return <button key={id} aria-pressed={selected === id} aria-controls="island-role-details" onClick={() => inspect(id)}>
              <span className="island-role-number">0{index + 1}</span><strong>{roleInfo[id].name}</strong><small>{roleInfo[id].station}</small>
              <span className={`island-status status-${r.status}`}><span aria-hidden="true">{statusInfo[r.status].icon}</span> {statusInfo[r.status].label}</span>
            </button>;
          })}
        </div>
      </div>
      <aside id="island-role-details" className="island-details" tabIndex={-1} ref={panel} aria-labelledby="island-role-name">
        <span className="eyebrow">Keeper / 0{roleIds.indexOf(selected) + 1}</span>
        <h3 id="island-role-name">{roleInfo[selected].name}</h3><p className="island-station">{roleInfo[selected].station}</p>
        <p>{roleInfo[selected].description}</p>
        <div className={`island-stage status-${role.status}`} aria-live="polite">
          <strong>{statusInfo[role.status].icon} {statusInfo[role.status].label}</strong><p>{role.stage}</p>
          {!state.live && role.status === 'working' && <small>Last recorded stage · no live activity shown</small>}
        </div>
        <h4>Recorded results</h4>
        {role.evidence.length ? <ul>{role.evidence.map((item, i) => <li key={i}>{item}</li>)}</ul> : <p className="muted">No recorded results available for this role.</p>}
        {role.errors.length > 0 && <div className="error"><strong>Recorded error</strong>{role.errors.map((error, i) => <p key={i}>{error}</p>)}</div>}
        <p className="island-detail-note">Stages come from retained records. Missing evidence is never treated as progress.</p>
      </aside>
    </div>
    <div className="island-footer"><span>Observation only · the world continues independently</span><span>{reduced ? 'Reduced motion enabled' : idleMotion ? 'Decorative idle motion · work follows recorded events' : 'Static recorded view'}</span></div>
  </div>;
}
