import { useRef, useState } from 'react';
import { api, ApiError } from '../shared/api';
import { useRuntime } from '../shared/runtime';
import { judgeAction, judgeConflictMessage } from './judge';
import { GenerationPicker } from './MonitorTools';

export function JudgeControls() {
  const { snapshot, generation, health, scriptedDirector, connection, refreshSnapshot, selectedGenerationId } = useRuntime();
  const [value, setValue] = useState('false');
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const [replay, setReplay] = useState<string | null>(null);
  const attempt = useRef<{ signature: string; commandId: string } | null>(null);
  const { replay: requiresReplay, available } = judgeAction(snapshot, generation);
  const inspectedRecordLoaded = !selectedGenerationId || selectedGenerationId === generation?.generation_id;
  const enabled = available && inspectedRecordLoaded && health?.demo_tools_enabled && !scriptedDirector && connection === 'connected';
  async function submit() {
    if (!enabled || !snapshot || !generation || pending) return;
    setPending(true); setMessage(''); setReplay(null);
    try {
      const signature = JSON.stringify([snapshot.session_id, generation.generation_id, requiresReplay, requiresReplay ? null : snapshot.revision, value]);
      if (attempt.current?.signature !== signature) attempt.current = { signature, commandId: crypto.randomUUID() };
      // Preserve idempotency when retrying after a lost response.
      const change = { command_id: attempt.current.commandId, fact_key: 'dragon.can_hear' as const, value: value === 'true' };
      if (requiresReplay) {
        const result = await api.replay(snapshot.session_id, { ...change, generation_id: generation.generation_id });
        const url = new URL(window.location.href);
        url.searchParams.set('session', result.session_id);
        url.searchParams.set('original', snapshot.session_id);
        setReplay(url.href);
        setMessage('Replay created. The original session is unchanged.');
        attempt.current = null;
      } else {
        const result = await api.intervene(snapshot.session_id, { ...change, expected_revision: snapshot.revision });
        setMessage(result.status === 'rejected' ? `Rejected: ${result.rejection?.message ?? 'No change committed.'}` : `Command ${result.status}. Await committed evidence; selection may remain unchanged.`);
        attempt.current = null;
        await refreshSnapshot();
      }
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        setMessage(judgeConflictMessage(cause.code, cause.message));
        try { await refreshSnapshot(); } catch { setMessage('Could not refresh the world. Reconnect before submitting again.'); }
      } else setMessage(cause instanceof Error ? cause.message : 'Judge command failed.');
    } finally { setPending(false); }
  }
  return <details><summary>Judge controls</summary>
    <p>This separate stress test changes a fact. It does not replace the gameplay demonstration.</p>
    <GenerationPicker />
    {generation?.status === 'active' && <p>The active encounter is preserved. Challenge its assumptions in a separate replay.</p>}
    {generation?.status === 'planning' && <p className="muted">Wait for recorded candidates and selection before intervening.</p>}
    {requiresReplay && generation?.pre_selection_revision === null && <p className="muted">This generation has no pre-selection snapshot available for replay.</p>}
    {!enabled && <p className="muted">Requires a connected live session, a loaded generation, and backend-enabled demo tools.</p>}
    <label htmlFor="hearing">Dragon can hear</label>{' '}
    <select id="hearing" value={value} onChange={e => setValue(e.target.value)} disabled={!enabled || pending}>
      <option value="false">No</option><option value="true">Yes</option>
    </select>{' '}
    <button disabled={!enabled || pending} onClick={() => void submit()}>{pending ? 'Submitting…' : requiresReplay ? 'Create pre-selection replay' : 'Apply fact intervention'}</button>
    <p role="status">{message}</p>
    {replay && <a href={replay} target="_blank" rel="noopener">Open labelled replay</a>}
  </details>;
}
