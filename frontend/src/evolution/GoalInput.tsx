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
      setMessage(receipt.status === 'rejected' ? `Rejected: ${receipt.rejection?.message ?? 'No change committed.'}` : `Command ${receipt.status}. Waiting for committed server events.`);
    } catch (cause) { setMessage(cause instanceof Error ? cause.message : 'Command failed.'); }
    finally { setPending(false); }
  }
  if (dataMode === 'local') return null;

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
    <p className="caption" role="status">{message || 'Goal entry is optional; gameplay can drive the next continuation.'}</p>
  </section>;
}
