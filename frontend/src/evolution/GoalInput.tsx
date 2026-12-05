import { useState, type FormEvent } from 'react';
import { useRuntime } from '../shared/runtime';

export function GoalInput() {
  const { snapshot, sendCommand, isMock, dataMode } = useRuntime();
  const [text, setText] = useState('');
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!snapshot || !text.trim() || pending) return;
    setPending(true);
    setMessage('');
    try {
      const receipt = await sendCommand({ command_id: crypto.randomUUID(), expected_revision: snapshot.revision,
        type: 'set_goal', payload: { text: text.trim() } });
      setMessage(`Command ${receipt.status}. Waiting for committed server events.`);
    } catch (cause) { setMessage(cause instanceof Error ? cause.message : 'Command failed.'); }
    finally { setPending(false); }
  }
  if (dataMode === 'local') return <section className="goal-strip local-goal" aria-label="Goal generation">
    <p id="local-goal-help">Goal generation is unavailable in local simulation. Explore using movement and interactions.</p>
    <button type="button" disabled aria-describedby="local-goal-help">Send goal</button>
  </section>;

  return <section className="goal-strip" aria-label="Player goal and captions">
    <form onSubmit={submit}>
      <label htmlFor="goal">Your next goal</label>
      <div className="goal-controls">
        <input id="goal" value={text} onChange={(event) => setText(event.target.value)} maxLength={1000}
          placeholder="Get the seal without hurting the dragon." aria-describedby="goal-help" />
        <button type="submit" disabled={isMock || !snapshot || pending || !text.trim()}>{pending ? 'Sending…' : 'Send goal'}</button>
      </div>
    </form>
    <p id="goal-help" className="muted">{isMock ? 'MOCK preview · commands are disabled. Connect a live backend to play.' : 'The backend validates goals and commits outcomes.'}</p>
    <p className="caption" role="status">{message || 'Captions will appear here when the server publishes dialogue.'}</p>
  </section>;
}
