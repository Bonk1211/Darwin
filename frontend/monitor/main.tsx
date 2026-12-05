import { createRoot } from 'react-dom/client';
import { EvolutionMonitor } from '../src/evolution/EvolutionMonitor';
import { RuntimeProvider, useRuntime } from '../src/shared/runtime';
import '../src/styles.css';
import './typography.css';
import type { FixtureBundle } from '../../contracts/types';

const sessionId = new URLSearchParams(window.location.search).get('session')?.trim() || undefined;

const stages = { awaiting_client: 'Bridge awaiting activation', failed: 'Bridge build failed', active: 'Bridge activated' };
const requested = new URLSearchParams(location.search).get('sample');
const stage = requested && Object.hasOwn(stages, requested) ? requested : undefined;
const preview = !!stage || !sessionId;

function sampleUrl(value?: string) {
  const url = new URL(location.href);
  if (value) url.searchParams.set('sample', value);
  else url.searchParams.delete('sample');
  return url.href;
}

function MonitorApp() {
  const { snapshot, error } = useRuntime();

  return <main className="monitor-page">
    <div className="session-line">
      <span>{snapshot?.session_id ?? sessionId}</span>
      <span>{snapshot ? `Revision ${snapshot.revision} · contract v2` : error ? 'Session unavailable' : 'Connecting to session…'}</span>
    </div>
    <div className="sample-switch">{preview ? <>
      <label htmlFor="mock-scenario">Mock scenario</label>
      <select id="mock-scenario" value={stage ?? 'awaiting_client'} onChange={e => location.assign(sampleUrl(e.target.value))}>
        {Object.entries(stages).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select>
      {sessionId && <a href={sampleUrl()}>Return to session</a>}
    </> : <a href={sampleUrl('active')}>Explore mock tree</a>}</div>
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

const root = createRoot(document.getElementById('root')!);
async function start() {
  let sample: FixtureBundle | undefined;
  if (stage && stage !== 'awaiting_client') {
    const {default: frames} = await import('../tests/fixtures/evolution-cycle.json');
    sample = (frames as unknown as FixtureBundle[]).find(frame => frame.generations.at(-1)?.status === stage);
    if (!sample) throw new Error('Missing sample');
  }
  root.render(<RuntimeProvider sessionId={preview ? undefined : sessionId} preview={preview} sample={sample}><MonitorApp /></RuntimeProvider>);
}
start().catch(() => root.render(<p role="alert">Could not load the mock scenario. <a href={sampleUrl('awaiting_client')}>Open the default sample</a></p>));
