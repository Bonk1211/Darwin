import { summarizeBehavior } from '../shared/playerBehavior';
import { useRuntime } from '../shared/runtime';

export function PlayerBehavior() {
  const { playerBehavior, snapshot, connection, historyUnavailable, events } = useRuntime();
  const { rows, total, headline } = summarizeBehavior(playerBehavior);
  const catchingUp = !snapshot || (events.at(-1)?.event_id ?? 0) < snapshot.last_event_id;
  return <section className="behavior-panel monitor-step" aria-labelledby="behavior-heading">
    <h2 id="behavior-heading">Player behavior</h2>
    <p className="muted">Successful player interactions in this session. Walking and Darwin’s proposals are excluded.</p>
    {historyUnavailable || connection === 'offline' || connection === 'reconnecting'
      ? <p role="status">Session history is unavailable. Counts reflect the events received so far.</p>
      : catchingUp && <p role="status">Loading session history…</p>}
    {(total > 0 || (!catchingUp && connection === 'connected')) && <h3>{headline}</h3>}
    {total > 0 && <div className="behavior-columns">
      <section aria-label="Activity counts">
        <h4>Activity counts</h4><p className="muted">{total} recorded {total === 1 ? 'interaction' : 'interactions'}</p>
        <ul className="behavior-counts">{rows.map(row => <li key={row.label}>
          <span>{row.label}</span><strong>{row.count}</strong>
          <div className="behavior-track" aria-hidden="true"><div style={{ width: `${100 * row.count / total}%` }} /></div>
        </li>)}</ul>
      </section>
      <section aria-label="Recent choices">
        <h4>Recent choices</h4><p className="muted">Most recent first</p>
        <ol className="behavior-choices">{playerBehavior.recent.map(item =>
          <li key={item.eventId}><span>{item.text}</span><small>Event #{item.eventId}</small></li>)}</ol>
      </section>
    </div>}
  </section>;
}
