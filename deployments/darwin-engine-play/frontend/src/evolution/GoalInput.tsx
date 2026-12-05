import { useState, type FormEvent } from 'react';
import { useRuntime } from '../shared/runtime';

export function GoalInput() {
  const { snapshot, sendCommand, scriptedDirector } = useRuntime();
  const [text, setText] = useState('');
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!snapshot || scriptedDirector || !text.trim() || pending) return;
    setPending(true);
    setMessage('');
    try {
      const receipt = await sendCommand({ command_id: crypto.randomUUID(), expected_revision: snapshot.revision,
        type: 'set_goal', payload: { text: text.trim() } });
      setMessage(receipt.status === 'rejected' ? `Goal declined: ${receipt.rejection?.message ?? 'No changes made.'}` : 'Goal received. Waiting for the next world update.');
    } catch (cause) { setMessage(cause instanceof Error ? cause.message : 'Command failed.'); }
    finally { setPending(false); }
  }
  return <section className="goal-strip" aria-label="Player goal and captions">
    <form onSubmit={submit}>
      <label htmlFor="goal">Your next goal</label>
      <div className="goal-controls">
        <input id="goal" value={text} onChange={(event) => setText(event.target.value)} maxLength={1000}
          placeholder="Get the seal without hurting the dragon." aria-describedby="goal-help" />
        <button type="submit" disabled={scriptedDirector || !snapshot || pending || !text.trim()}>{pending ? 'Sending…' : 'Send goal'}</button>
      </div>
    </form>
    <p id="goal-help" className="muted">{scriptedDirector ? 'Goal entry is disabled during scripted rehearsals.' : 'Optional. Your actions also guide what happens next.'}</p>
    <p className="caption" role="status">{message}</p>
  </section>;
}
