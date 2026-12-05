import { useEffect, useRef, useState } from 'react';
import { useRuntime } from '../shared/runtime';
import { availableDialogue } from './dialogue';

export function Captions() {
  const { events, snapshot } = useRuntime();
  const lines = availableDialogue(events, snapshot);
  return <details><summary>Caption history</summary>
    {!lines.length && <p className="muted">No approved dialogue available.</p>}
    {lines.map(e => <p key={e.payload.dialogue_id}><strong>{e.payload.speaker_id}:</strong> {e.payload.text}</p>)}
  </details>;
}

// Only the game mounts playback. The standalone monitor renders silent history.
export function Narration() {
  const { events, snapshot, connection } = useRuntime();
  const scope = JSON.stringify([snapshot?.session_id, snapshot?.branch_id]);
  const [enabledFor, setEnabledFor] = useState<string | null>(null);
  const enabled = enabledFor === scope;
  const [activeDialogueId, setActiveDialogueId] = useState<string | null>(null);
  const [muted, setMuted] = useState(false);
  const [message, setMessage] = useState('');
  const [tick, setTick] = useState(0);
  const baseline = useRef(0);
  const consumed = useRef(new Set<string>());
  const playing = useRef<{ id: string; audio: HTMLAudioElement } | null>(null);
  const lines = availableDialogue(events, snapshot);
  const latest = lines.find(line => line.payload.dialogue_id === activeDialogueId) ?? lines.at(-1);
  useEffect(() => {
    setEnabledFor(null); setActiveDialogueId(null); consumed.current.clear(); baseline.current = 0;
    playing.current?.audio.pause(); playing.current = null;
    return () => { playing.current?.audio.pause(); playing.current = null; };
  }, [snapshot?.session_id, snapshot?.branch_id]);
  useEffect(() => {
    if (playing.current && (!lines.some(e => e.payload.dialogue_id === playing.current?.id) || muted || connection !== 'connected')) {
      playing.current.audio.pause(); playing.current = null; setActiveDialogueId(null);
    }
    if (connection !== 'connected') { baseline.current = Math.max(baseline.current, snapshot?.last_event_id ?? 0, ...events.map(event => event.event_id)); return; }
    if (!enabled || muted || playing.current) return;
    const next = lines.find(e => e.event_id > baseline.current && !consumed.current.has(e.payload.dialogue_id));
    if (!next) return;
    consumed.current.add(next.payload.dialogue_id);
    if (!next.payload.audio_url) { setTick(n => n + 1); return; }
    const audio = new Audio(next.payload.audio_url);
    playing.current = { id: next.payload.dialogue_id, audio };
    setActiveDialogueId(next.payload.dialogue_id);
    const finish = () => { if (playing.current?.audio === audio) { playing.current = null; setActiveDialogueId(null); setTick(n => n + 1); } };
    audio.onended = finish;
    audio.onerror = () => { setMessage('Audio unavailable. Captions remain available.'); finish(); };
    void audio.play().catch(() => { setMessage('Audio could not play. Captions remain available.'); finish(); });
  }, [events, snapshot, enabled, muted, connection, tick]);
  return <section className="goal-strip" aria-label="Narration and captions">
    <button disabled={enabled || connection !== 'connected'} onClick={() => {
      // Existing/replayed lines stay in caption history, never in the new playback queue.
      baseline.current = Math.max(snapshot?.last_event_id ?? 0, ...events.map(event => event.event_id)); setEnabledFor(scope); setMessage('Narration enabled for new dialogue.');
    }}>Start demo audio</button>{' '}
    <button aria-pressed={muted} onClick={() => { setMuted(!muted); baseline.current = Math.max(snapshot?.last_event_id ?? 0, ...events.map(event => event.event_id)); }}>{muted ? 'Unmute' : 'Mute'}</button>
    <p className="caption" aria-live="polite">{latest ? `${latest.payload.speaker_id}: ${latest.payload.text}` : 'Captions appear when approved dialogue arrives.'}</p>
    <p role="status">{message}</p><Captions />
  </section>;
}
