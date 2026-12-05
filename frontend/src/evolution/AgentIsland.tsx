import { Canvas } from '@react-three/fiber';
import { Component, useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { IslandScene, type KeeperLabel } from './IslandScene';
import { roleIds, roleInfo, statusInfo, type IslandRole, type IslandState } from './islandState';
import { StatusIcon } from './StatusIcon';
import { presenceInfo, type IslandPresence } from './islandPresence';

class IslandBoundary extends Component<{ children: ReactNode; onFailure: () => void }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch() { this.props.onFailure(); }
  render() { return this.state.failed ? null : this.props.children; }
}

export function AgentIsland({ state, presence, active, idleMotion, onActivity }: { state: IslandState; presence: IslandPresence; active: boolean; idleMotion: boolean; onActivity: () => void }) {
  const [selected, setSelected] = useState<IslandRole>('director');
  const [hovered, setHovered] = useState<IslandRole | null>(null);
  const [reduced, setReduced] = useState(() => matchMedia('(prefers-reduced-motion: reduce)').matches);
  const [visible, setVisible] = useState(!document.hidden);
  const [inViewport, setInViewport] = useState(true);
  const [failed, setFailed] = useState(false);
  const fail = useCallback(() => setFailed(true), []);
  const surface = useRef<HTMLDivElement>(null);
  const panel = useRef<HTMLElement>(null);
  const [labels, setLabels] = useState<KeeperLabel[]>([]);
  const role = state.roles.find(r => r.id === selected)!;
  useEffect(() => {
    const query = matchMedia('(prefers-reduced-motion: reduce)');
    const motion = () => setReduced(query.matches);
    const visibility = () => setVisible(!document.hidden);
    query.addEventListener('change', motion);
    document.addEventListener('visibilitychange', visibility);
    const observer = new IntersectionObserver(entries => setInViewport(entries.at(-1)?.isIntersecting ?? false));
    if (surface.current) observer.observe(surface.current);
    return () => { query.removeEventListener('change', motion); document.removeEventListener('visibilitychange', visibility); observer.disconnect(); };
  }, []);
  const render = active && visible && inViewport && !failed;
  function inspect(id: IslandRole) {
    setSelected(id);
    panel.current?.focus({ preventScroll: true });
  }
  return <div className="agent-island" data-presence={presence}>
    <div className="island-intro"><h3>Agent Island</h3>
      <p>Five agents · one activation destination</p></div>
    <div className="island-presence" role="status"><strong>{presenceInfo[presence].label}</strong><span>{presenceInfo[presence].detail}</span></div>
    <div className="island-layout">
      <div className="island-map-column">
        <div className="island-surface" ref={surface} onPointerLeave={() => setHovered(null)} aria-label="Isometric island with five agent stations and the Gateway activation destination">
          <span className="island-map-caption">{presence === 'connected' ? state.live ? 'Following live activity' : 'Recorded stages · connected' : presenceInfo[presence].label}</span>
          {render && <IslandBoundary onFailure={fail}>
            <Canvas orthographic shadows dpr={[1, 1.5]} camera={{ position: [11, 14, 17], zoom: 45, near: .1, far: 100 }}
              frameloop={reduced || !(state.live || idleMotion) ? 'demand' : 'always'}
              onCreated={({ gl }) => { gl.domElement.setAttribute('aria-hidden', 'true'); }}
              fallback={<p>WebGL unavailable. Use the role buttons or Overview.</p>}>
              <IslandScene state={state} presence={presence} selected={selected} reduced={reduced} idleMotion={idleMotion} onSelect={inspect} onHover={setHovered} onLabels={setLabels} onFailure={fail} />
            </Canvas>
          </IslandBoundary>}
          {!failed && labels.filter(label => label.id === 'gateway' && (label.id === selected || label.id === hovered)).map(label => <span key={label.id} className="island-map-label"
            style={{ left: `${label.x}%`, top: `${label.y}%` }}>{roleInfo[label.id].name}</span>)}
          {failed && <div className="island-fallback" role="alert"><p>The 3D island is unavailable. Recorded role details remain accessible below.</p><button onClick={onActivity}>Open Overview</button></div>}
          <div className="island-map-legend">Router → Director → World Builder → Validator → Gateway<br />Narrator writes guidance in parallel</div>
        </div>
          <div className="island-bubbles" aria-label="Agent output bubbles">
            {state.roles.filter(label => label.id !== 'gateway').map(label => {
              const agent = state.roles.find(item => item.id === label.id)!;
              return <button key={label.id} type="button" className={`island-bubble status-${agent.status}`}
                data-agent-bubble={label.id} aria-label={`Inspect ${roleInfo[label.id].name} output`}
                aria-pressed={selected === label.id} onClick={() => inspect(label.id)}
                >
                <strong>{roleInfo[label.id].name} <StatusIcon status={agent.status} /></strong>
                <small>{state.live ? statusInfo[agent.status].label : 'Recorded · ' + statusInfo[agent.status].label}</small>
                <span>{agent.errors.at(-1) ?? (agent.evidence.join('\n') || agent.stage)}</span>
              </button>;
            })}
          </div>
        <div className="island-role-buttons" aria-label="Inspect pipeline roles">
          {roleIds.map(id => {
            const r = state.roles.find(item => item.id === id)!;
            return <button key={id} data-island-role={id} className={id === 'gateway' ? 'island-destination' : undefined} aria-pressed={selected === id} aria-controls="island-role-details" onClick={() => inspect(id)}>
              <strong>{roleInfo[id].name}</strong><small>{roleInfo[id].station}</small>
              <span className={`island-status status-${r.status}`}><StatusIcon status={r.status} /> {statusInfo[r.status].label}</span>
            </button>;
          })}
        </div>
      </div>
      <aside id="island-role-details" className="island-details" tabIndex={-1} ref={panel} aria-labelledby="island-role-name">
        <h3 id="island-role-name">{roleInfo[selected].name}</h3><p className="island-station">{roleInfo[selected].station}</p>
        <p>{roleInfo[selected].description}</p>
        <div className={`island-stage status-${role.status}`} aria-live="polite">
          <strong><StatusIcon status={role.status} /> {statusInfo[role.status].label}</strong><p>{role.stage}</p>
          {role.tasks.at(-1) && <p className="island-model">Model: {role.tasks.at(-1)!.actual_model ?? role.tasks.at(-1)!.requested_model}</p>}
          {!state.live && role.status === 'working' && <small>Last recorded stage · no live activity shown</small>}
        </div>
        {role.tasks.length > 0 && <div className="island-tasks"><h4>Recorded tasks</h4>{role.tasks.map(task => <details key={task.task_id} data-disclosure-key={`island-task-${task.task_id}`}>
          <summary>Attempt {task.attempt} · {task.status}</summary>
          <p>Model: {task.actual_model ?? task.requested_model}</p>
          <p>{task.duration_ms == null ? 'Duration not reported' : `${(task.duration_ms / 1000).toFixed(2)} s`} · Task {task.task_id}</p>
          {task.started_at && <p>Started: <time dateTime={task.started_at}>{new Date(task.started_at).toLocaleString()}</time></p>}
          <pre>{JSON.stringify(task.output_artifact, null, 2)}</pre>
        </details>)}</div>}
        <h4>Recorded results</h4>
        {role.evidence.length ? <ul>{role.evidence.map((item, i) => <li key={i}>{item}</li>)}</ul> : <p className="muted">No recorded results available for this role.</p>}
        {role.errors.length > 0 && <div className="error"><strong>Recorded error</strong>{role.errors.map((error, i) => <p key={i}>{error}</p>)}</div>}
      </aside>
    </div>
    <div className="island-footer">{reduced ? 'Reduced motion enabled' : idleMotion ? 'Work follows recorded evidence' : 'Static recorded view'}</div>
  </div>;
}
