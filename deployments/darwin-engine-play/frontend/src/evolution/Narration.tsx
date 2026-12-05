import { useEffect, useRef, useState } from 'react';
import { useRuntime } from '../shared/runtime';
import { availableDialogue, availableMusic } from './dialogue';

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
  const [activeMusicId, setActiveMusicId] = useState<string | null>(null);
  const [muted, setMuted] = useState(false);
  const [message, setMessage] = useState('');
  const [tick, setTick] = useState(0);
  const baseline = useRef(0);
  const consumed = useRef(new Set<string>());
  const failedMusic = useRef(new Set<string>());
  const playing = useRef<{ id: string; audio: HTMLAudioElement } | null>(null);
  const background = useRef<{ id: string; audio: HTMLAudioElement } | null>(null);
  const lines = availableDialogue(events, snapshot);
  const music = availableMusic(events, snapshot);
  const playableLines = lines.filter(line => !line.generation_id || line.generation_id === snapshot?.active_generation_id);
  const latest = lines.find(line => line.payload.dialogue_id === activeDialogueId) ?? lines.at(-1);
  const cursor = () => Math.max(snapshot?.last_event_id ?? 0, ...events.map(event => event.event_id));
  useEffect(() => {
    setEnabledFor(null); setActiveDialogueId(null); setActiveMusicId(null); setMessage('');
    consumed.current.clear(); failedMusic.current.clear(); baseline.current = 0;
    playing.current?.audio.pause(); playing.current = null;
    background.current?.audio.pause(); background.current = null;
    return () => {
      playing.current?.audio.pause(); playing.current = null;
      background.current?.audio.pause(); background.current = null;
    };
  }, [snapshot?.session_id, snapshot?.branch_id]);
  useEffect(() => {
    if (playing.current && (!playableLines.some(e => e.payload.dialogue_id === playing.current?.id) || muted || !enabled || connection !== 'connected')) {
      playing.current.audio.pause(); playing.current = null; setActiveDialogueId(null);
    }
    if (connection !== 'connected') { baseline.current = Math.max(baseline.current, cursor()); return; }
    if (!enabled || muted || playing.current) return;
    const next = playableLines.find(e => e.event_id > baseline.current && e.payload.audio_url && !consumed.current.has(e.payload.dialogue_id));
    if (!next?.payload.audio_url) return;
    consumed.current.add(next.payload.dialogue_id);
    const audio = new Audio(next.payload.audio_url);
    playing.current = { id: next.payload.dialogue_id, audio };
    setActiveDialogueId(next.payload.dialogue_id);
    const finish = () => { if (playing.current?.audio === audio) { playing.current = null; setActiveDialogueId(null); setTick(n => n + 1); } };
    audio.onended = finish;
    audio.onerror = () => { if (playing.current?.audio === audio) { setMessage('Speech unavailable. Captions remain available.'); finish(); } };
    void audio.play().catch(() => {
      if (playing.current?.audio !== audio) return;
      setMessage('Audio could not play. Press Start demo audio to enable new dialogue.'); finish(); setEnabledFor(null);
    });
  }, [events, snapshot, enabled, muted, connection, tick]);
  useEffect(() => {
    if (background.current && (background.current.id !== music?.music_id || !enabled || muted || connection !== 'connected')) {
      background.current.audio.pause(); background.current = null; setActiveMusicId(null);
    }
    if (!music || !enabled || muted || connection !== 'connected') return;
    if (background.current) { background.current.audio.volume = activeDialogueId ? .05 : .22; return; }
    if (failedMusic.current.has(music.music_id)) return;
    const audio = new Audio(music.audio_url);
    audio.loop = true;
    audio.volume = activeDialogueId ? .05 : .22;
    background.current = { id: music.music_id, audio };
    const fail = () => {
      if (background.current?.audio !== audio) return;
      audio.pause(); failedMusic.current.add(music.music_id); background.current = null; setActiveMusicId(null);
      setMessage('Background music unavailable. NPC speech and captions remain available.');
    };
    audio.onerror = fail;
    void audio.play().then(() => {
      if (background.current?.audio === audio) setActiveMusicId(music.music_id);
    }).catch(fail);
  }, [music, enabled, muted, connection, activeDialogueId]);
  return <section className="goal-strip" aria-label="Narration and captions">
    <button disabled={enabled || connection !== 'connected'} onClick={() => {
      // Existing/replayed lines stay in caption history, never in the new playback queue.
      baseline.current = cursor(); failedMusic.current.clear(); setEnabledFor(scope); setMessage('Audio enabled for NPC speech and background music.');
    }}>Start demo audio</button>{' '}
    <button aria-pressed={muted} onClick={() => { setMuted(!muted); failedMusic.current.clear(); baseline.current = cursor(); }}>{muted ? 'Unmute' : 'Mute'}</button>
    <p className="caption" aria-live="polite">{latest ? `${latest.payload.speaker_id}: ${latest.payload.text}` : 'Captions appear when approved dialogue arrives.'}</p>
    <p className="muted">AI-generated voices and music. {muted ? 'Audio muted.' : activeMusicId ? 'Background music playing.' : music ? 'Background music ready.' : ''}</p>
    <p role="status">{message}</p><Captions />
  </section>;
}
