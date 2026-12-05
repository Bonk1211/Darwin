import { useEffect, useState } from 'react';
import { useRuntime } from '../shared/runtime';

export function EntityInspector() {
  const { snapshot } = useRuntime();
  const [id, setId] = useState('');
  const key = snapshot ? `darwin.monitor.entity.${snapshot.session_id}` : null;
  useEffect(() => {
    try { setId(key ? sessionStorage.getItem(key) ?? '' : ''); } catch { setId(''); }
  }, [key]);
  const entity = snapshot?.entities.find(e => e.entity_id === id);
  return <details><summary>Inspect current world entity</summary>
    <p className="muted">Entity details come from the latest world snapshot, even when inspecting a historical generation.</p>
    <label htmlFor="entity-select">Entity</label>{' '}
    <select id="entity-select" value={id} onChange={e => {
      setId(e.target.value);
      try { if (key) sessionStorage.setItem(key, e.target.value); } catch { /* Optional preference. */ }
    }}>
      <option value="">Choose entity</option>
      {id && !entity && <option value={id}>{id} · unavailable</option>}
      {snapshot?.entities.map(e => <option key={e.entity_id} value={e.entity_id}>{e.entity_id}</option>)}
    </select>
    {entity && <dl className="facts">
      <div><dt>Template</dt><dd>{entity.template}</dd></div>
      <div><dt>Status</dt><dd>{entity.status}</dd></div>
      <div><dt>Position (metres)</dt><dd>{entity.position.join(', ')}</dd></div>
      <div><dt>Asset</dt><dd>{entity.asset_id ?? 'Prepared / no asset reference'}</dd></div>
      <div><dt>Interactions</dt><dd>{entity.interactions.map(i => `${i.type} (${i.interaction_id})`).join(', ') || 'None'}</dd></div>
    </dl>}
  </details>;
}
