import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import type { Command, CommandReceipt, EngineEvent, GenerationRecord, HealthResponse, SceneClientResult, SceneErrorCode, WorldSnapshot } from '../../../contracts/types';
import { decodeLocalState, encodeLocalState, LOCAL_STATE_KEY } from '../game/local/persistence';
import { api, ApiError, connectEvents } from './api';
import { createInputQueue, createInputSequencer, sceneResultCommand, type InputIntent } from './liveCommands';
import { createLocalRunId, createLocalRuntime, type LocalRuntime } from './localRuntime';
import { acceptSnapshot, appendEvent, parseViewMode, resolveDataMode, VIEW_MODE_KEY, type DataMode, type ViewMode } from './state';

import { emptyBehavior, recordOutcome, type PlayerBehavior } from './playerBehavior';

type Connection = 'local' | 'connecting' | 'connected' | 'reconnecting' | 'offline';

interface Runtime {
  dataMode: DataMode;
  local: LocalRuntime | null;
  snapshot: WorldSnapshot | null;
  generation: GenerationRecord | null;
  latestGeneration: GenerationRecord | null;
  events: EngineEvent[];
  playerBehavior: PlayerBehavior;
  selectedGenerationId: string | null;
  selectGeneration: (id: string | null) => void;
  refreshSnapshot: () => Promise<void>;
  historyUnavailable: boolean;
  historicalGenerations: GenerationRecord[];
  health: HealthResponse | null;
  connection: Connection;
  error: string | null;
  scriptedDirector: boolean;
  viewMode: ViewMode;
  setViewMode: (mode: ViewMode) => void;
  sendCommand: (command: Command) => Promise<CommandReceipt>;
  sendInput: (intent: InputIntent) => Promise<CommandReceipt | null>;
  reportScene: (sceneId: string, generationId: string, status: 'ready' | 'failed', errorCode: SceneErrorCode | null) => Promise<CommandReceipt>;
}

const RuntimeContext = createContext<Runtime | null>(null);

function readPreference(): ViewMode {
  try { return parseViewMode(sessionStorage.getItem(VIEW_MODE_KEY)); }
  catch { return 'demo'; }
}

function sessionCommandId(): string {
  const key = 'darwin.sessionCommand';
  try {
    const existing = sessionStorage.getItem(key);
    if (existing) return existing;
    const command = crypto.randomUUID();
    sessionStorage.setItem(key, command);
    return command;
  } catch { return crypto.randomUUID(); }
}

export function RuntimeProvider({ children, sessionId }: {
  children: ReactNode;
  sessionId?: string;
}) {
  const dataMode = resolveDataMode(import.meta.env.VITE_DATA_MODE, sessionId);
  if (!dataMode) {
    return <p role="alert" className="error">Invalid VITE_DATA_MODE. Choose local or live.</p>;
  }
  return <ConfiguredRuntimeProvider key={`${dataMode}:${sessionId ?? ''}`} dataMode={dataMode} sessionId={sessionId}>
    {children}
  </ConfiguredRuntimeProvider>;
}

const storageWarning = 'Local progress could not be saved to this tab. You can keep playing.';

function ConfiguredRuntimeProvider({ children, dataMode, sessionId }: {
  children: ReactNode; dataMode: DataMode; sessionId?: string;
}) {
  const sequence = useRef(createInputSequencer());
  const inputQueue = useRef(createInputQueue());
  const serverInputSeq = useRef(0);
  const sceneResults = useRef(new Map<string, SceneClientResult>());
  const [local, setLocal] = useState<LocalRuntime | null>(null);
  const [snapshot, setSnapshot] = useState<WorldSnapshot | null>(null);
  if (snapshot) serverInputSeq.current = Math.max(serverInputSeq.current, snapshot.last_input_seq);
  const [generation, setGeneration] = useState<GenerationRecord | null>(null);
  const [events, setEvents] = useState<EngineEvent[]>([]);
  const [playerBehavior, setPlayerBehavior] = useState(emptyBehavior);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [connection, setConnection] = useState<Connection>(dataMode === 'live' ? 'connecting' : dataMode);
  const [error, setError] = useState<string | null>(null);
  const [viewMode, updateViewMode] = useState<ViewMode>(readPreference);

  function setViewMode(mode: ViewMode) {
    updateViewMode(mode);
    try { sessionStorage.setItem(VIEW_MODE_KEY, mode); } catch { /* Preference is optional. */ }
  }

  const [selectedGenerationId, setSelectedGenerationId] = useState<string | null>(null);
  const [historyUnavailable, setHistoryUnavailable] = useState(false);
  const [recoveryCount, setRecoveryCount] = useState(0);
  const [inspected, setInspected] = useState<GenerationRecord | null>(null);
  const [inspectionError, setInspectionError] = useState<string | null>(null);
  const [historicalGenerations, setHistoricalGenerations] = useState<GenerationRecord[]>([]);
  const historyKey = JSON.stringify(snapshot?.generation_summaries.map(item =>
    [item.generation_id, item.status, item.selected_candidate_id]) ?? []);
  useEffect(() => {
    if (!snapshot || dataMode !== 'live') return;
    const controller = new AbortController();
    const ids = snapshot.generation_summaries.map(item => item.generation_id);
    // Retain loaded branches while refreshed records arrive; the database owns history.
    void Promise.allSettled(ids.map(id => api.generation(snapshot.session_id, id, controller.signal))).then(results => {
      if (controller.signal.aborted) return;
      setHistoricalGenerations(previous => {
        const records = new Map(previous.filter(record => record.branch_id === snapshot.branch_id && ids.includes(record.generation_id))
          .map(record => [record.generation_id, record]));
        for (const result of results) {
          if (result.status === 'fulfilled' && result.value.branch_id === snapshot.branch_id)
            records.set(result.value.generation_id, result.value);
        }
        return [...records.values()];
      });
      if (results.some(result => result.status === 'rejected')) setError('Some decision history could not be loaded. Reconnect to retry.');
    });
    return () => controller.abort();
  }, [dataMode, snapshot?.session_id, snapshot?.branch_id, historyKey, recoveryCount, connection]);
  const selectionKey = snapshot ? 'darwin.monitor.generation.' + snapshot.session_id : null;
  useEffect(() => {
    try { setSelectedGenerationId(selectionKey ? sessionStorage.getItem(selectionKey) : null); }
    catch { setSelectedGenerationId(null); }
  }, [selectionKey]);
  function selectGeneration(id: string | null) {
    setSelectedGenerationId(id);
    try { if (selectionKey) { if (id) sessionStorage.setItem(selectionKey, id); else sessionStorage.removeItem(selectionKey); } } catch { /* Optional preference. */ }
  }
  async function refreshSnapshot() {
    if (!snapshot) return;
    const next = await api.snapshot(snapshot.session_id);
    setSnapshot(current => acceptSnapshot(current, next));
  }
  useEffect(() => {
    setInspected(null); setInspectionError(null);
    if (!snapshot || !selectedGenerationId) return;
    const controller = new AbortController();
    void api.generation(snapshot.session_id, selectedGenerationId, controller.signal).then(record => {
      if (!controller.signal.aborted && record.branch_id === snapshot.branch_id) setInspected(record);
    }).catch(cause => { if (!controller.signal.aborted) setInspectionError(String(cause)); });
    return () => controller.abort();
  }, [snapshot?.session_id, snapshot?.branch_id, snapshot?.last_event_id, selectedGenerationId, recoveryCount]);

  const latestGenerationId = snapshot?.generation_summaries.at(-1)?.generation_id ?? snapshot?.active_generation_id;
  useEffect(() => {
    if (dataMode !== 'live') return;
    if (!snapshot || !latestGenerationId) { setGeneration(null); return; }
    const controller = new AbortController();
    // Manual conflict recovery and SSE updates use the same authoritative cursor.
    // Aborting the previous request prevents a late response restoring an older record.
    void api.generation(snapshot.session_id, latestGenerationId, controller.signal).then(record => {
      if (!controller.signal.aborted && record.branch_id === snapshot.branch_id) {
        setGeneration(record);
        setHistoricalGenerations(previous => [...previous.filter(item => item.branch_id === record.branch_id && item.generation_id !== record.generation_id), record]);
      }
    }).catch(cause => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not load the latest generation.');
    });
    return () => controller.abort();
  }, [dataMode, snapshot?.session_id, snapshot?.branch_id, snapshot?.last_event_id, latestGenerationId, recoveryCount]);

  useEffect(() => {
    if (dataMode !== 'local') return;
    let restored;
    let storageFailed = false;
    try {
      const saved = sessionStorage.getItem(LOCAL_STATE_KEY);
      if (saved !== null) {
        restored = decodeLocalState(saved);
        if (!restored) setError('The saved local run was invalid. A fresh run has started.');
      }
    } catch {
      storageFailed = true;
      setError(storageWarning);
    }

    const runId = restored?.runId ?? createLocalRunId();
    const runtime = createLocalRuntime(runId, restored ?? undefined);
    setLocal(runtime);

    let frame: number | undefined;
    let lastFrame: number | undefined;
    let lastAttempt = -Infinity;
    let savedState: ReturnType<LocalRuntime['getState']> | undefined;
    function save(force: boolean) {
      const state = runtime.getState();
      const now = performance.now();
      if (state === savedState || (!force && now - lastAttempt < 250)) return;
      lastAttempt = now;
      try {
        sessionStorage.setItem(LOCAL_STATE_KEY, encodeLocalState(state));
        savedState = state;
        if (storageFailed) {
          storageFailed = false;
          setError(current => current === storageWarning ? null : current);
        }
      } catch {
        if (!storageFailed) setError(storageWarning);
        storageFailed = true;
      }
    }
    function animate(timestamp: number) {
      frame = undefined;
      if (document.hidden) return;
      if (lastFrame !== undefined) runtime.elapse(timestamp - lastFrame);
      lastFrame = timestamp;
      save(false);
      frame = requestAnimationFrame(animate);
    }
    function onVisibility() {
      if (frame !== undefined) cancelAnimationFrame(frame);
      frame = undefined;
      // Local simulation suspends in hidden tabs. Inspect still uses the visible tab's clock.
      lastFrame = undefined;
      if (document.hidden) {
        runtime.send({ type: 'suspend-input' });
      } else {
        frame = requestAnimationFrame(animate);
      }
    }
    const onPageHide = () => save(true);
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('pagehide', onPageHide);
    onVisibility();
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('pagehide', onPageHide);
      if (frame !== undefined) cancelAnimationFrame(frame);
      runtime.dispose();
    };
  }, [dataMode]);

  useEffect(() => {
    if (dataMode !== 'live') return;
    setSnapshot(null); setGeneration(null); setEvents([]); setHealth(null); setError(null);
    setConnection('connecting'); setHistoryUnavailable(false);
    setPlayerBehavior(emptyBehavior());
    const controller = new AbortController();
    const { signal } = controller;
    let stream: EventSource | undefined;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let cursor = 0;
    let historyThrough = 0;
    let session = '';
    let branch = '';
    let refreshing = false;
    let refreshAgain = false;
    const showError = (cause: unknown) => {
      if (!signal.aborted) setError(cause instanceof Error ? cause.message : 'The backend could not be reached.');
    };
    async function refresh() {
      if (refreshing) { refreshAgain = true; return; }
      refreshing = true;
      try {
        do {
          refreshAgain = false;
          const next = await api.snapshot(session, signal);
          if (!signal.aborted) {
            setSnapshot((current) => acceptSnapshot(current, next));
          }
        } while (refreshAgain && !signal.aborted);
      } catch (cause) { showError(cause); }
      finally { refreshing = false; }
    }
    function onEvent(event: EngineEvent) {
      if (signal.aborted || event.session_id !== session || event.event_id <= cursor) return;
      cursor = event.event_id;
      setEvents((current) => appendEvent(current, event));
      if (sessionId && event.branch_id === branch && event.type === 'outcome.committed') {
        setPlayerBehavior(current => recordOutcome(current, event.event_id, event.payload));
      }
      // The initial replay fills the monitor; the loaded snapshot already includes these events.
      if (event.event_id <= historyThrough) return;
      // Latest identity comes from the snapshot, not a late historical event.
      if (event.generation_id || ['world.changed', 'scene.activated', 'objective.completed', 'command.committed', 'scene.prepared', 'scene.failed', 'generation.superseded', 'outcome.committed', 'milestone.recorded'].includes(event.type)) void refresh();
      // The initiating game shows stale-input receipts inline. Keep them in history
      // without pinning an old movement rejection on every connected screen.
      if (event.type === 'system.error' || event.type === 'command.rejected' && event.payload.code !== 'STALE_INPUT') setError(event.payload.message);
    }
    function onOffline() {
      if (signal.aborted) return;
      stream?.close();
      stream = undefined;
      clearTimeout(reconnectTimer);
      setConnection('offline');
      // Keep the committed snapshot and cursor. A browser may announce offline
      // before the existing SSE socket fails, so don't keep claiming it is live.
      if (session) reconnectTimer = setTimeout(recover, 2000);
    }
    function openStream() {
      if (signal.aborted) return;
      if (!navigator.onLine) { onOffline(); return; }
      stream?.close();
      let opened = false;
      stream = connectEvents(session, cursor, onEvent, (connected) => {
        if (connected) { opened = true; setHistoryUnavailable(false); }
        if (signal.aborted) return;
        setConnection(connected ? 'connected' : 'reconnecting');
        if (!connected) {
          // A server may no longer retain the requested history.
          if (!opened && cursor < historyThrough) setHistoryUnavailable(true);
          stream?.close();
          reconnectTimer = setTimeout(recover, 2000);
        }
      }, (message) => setError(message));
    }
    async function recover() {
      if (signal.aborted) return;
      if (!navigator.onLine) { onOffline(); return; }
      try {
        const next = await api.snapshot(session, signal);
        if (signal.aborted) return;
        // A reset backend may have a shorter event history; ordinary reconnects replay from our cursor.
        if (next.last_event_id < cursor || next.branch_id !== branch) {
          branch = next.branch_id;
          setPlayerBehavior(emptyBehavior());
          cursor = 0;
          historyThrough = next.last_event_id;
          setEvents([]);
          setSnapshot(next);
        } else {
          setSnapshot((current) => acceptSnapshot(current, next));
        }
        // Generation reads can fail even when the recovered snapshot has the same cursor.
        setRecoveryCount(count => count + 1);
        setError(null);
        openStream();
      } catch (cause) {
        showError(cause);
        if (!signal.aborted) reconnectTimer = setTimeout(recover, 2000);
      }
    }
    async function start() {
      try {
        const currentHealth = await api.health(signal);
        if (!signal.aborted) setHealth(currentHealth);
        let savedSession: string | null = null;
        try { savedSession = sessionStorage.getItem('darwin.live-session'); } catch { /* Session creation remains idempotent without storage. */ }
        const resumeSession = sessionId ?? savedSession;
        const initial = resumeSession
          ? await api.snapshot(resumeSession, signal)
          : await api.createSession({ command_id: sessionCommandId(), seed: 'dragon_demo' }, signal);
        if (signal.aborted) return;
        session = initial.session_id;
        branch = initial.branch_id;
        if (!sessionId) { try { sessionStorage.setItem('darwin.live-session', session); } catch { /* Optional recovery metadata. */ } }
        historyThrough = initial.last_event_id;
        if (!sessionId) cursor = historyThrough;
        setSnapshot(initial);
        openStream();
      } catch (cause) {
        showError(cause);
        if (!signal.aborted) setConnection('offline');
      }
    }
    window.addEventListener('offline', onOffline);
    void start();
    return () => {
      controller.abort(); stream?.close(); clearTimeout(reconnectTimer);
      window.removeEventListener('offline', onOffline);
    };
  }, [dataMode, sessionId]);

  useEffect(() => {
    if (dataMode !== 'live' || !snapshot?.movement) return;
    const controller = new AbortController();
    let busy = false;
    const timer = setInterval(() => {
      if (busy || document.hidden) return;
      busy = true;
      void api.snapshot(snapshot.session_id, controller.signal).then(next => {
        if (!controller.signal.aborted) setSnapshot(current => acceptSnapshot(current, next));
      }).catch(() => { /* SSE recovery owns connection errors. */ }).finally(() => { busy = false; });
    }, 100);
    return () => { controller.abort(); clearInterval(timer); };
  }, [dataMode, snapshot?.session_id, !!snapshot?.movement]);

  async function sendCommand(command: Command): Promise<CommandReceipt> {
    if (dataMode === 'local') throw new ApiError(503, 'LOCAL_ONLY', 'Local play uses the local simulation controls.');
    if (!snapshot) throw new ApiError(503, 'NO_SESSION', 'Wait for the session to connect.');
    try {
      const receipt = await api.command(snapshot.session_id, command);
      // Receipt acknowledgement is not a full world state; fetch server truth after every action.
      try {
        const next = await api.snapshot(snapshot.session_id);
        serverInputSeq.current = Math.max(serverInputSeq.current, next.last_input_seq);
        setSnapshot(current => acceptSnapshot(current, next));
      } catch {
        setError('The action was acknowledged, but the latest world state could not be refreshed. Reconnecting…');
        // Retain confirmed movement so polling can recover without issuing the gameplay command again.
        setSnapshot(current => current && receipt.movement_seq >= current.movement_seq
          ? { ...current, movement: receipt.movement, movement_seq: receipt.movement_seq } : current);
      }
      return receipt;
    }
    catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        const next = await api.snapshot(snapshot.session_id);
        setSnapshot((current) => acceptSnapshot(current, next));
      }
      throw cause;
    }
  }

  async function sendInput(intent: InputIntent) {
    if (!snapshot || dataMode !== 'live') throw new ApiError(503, 'NO_SESSION', 'Live session is unavailable.');
    return inputQueue.current(intent, () => sendCommand(sequence.current(intent, serverInputSeq.current)));
  }

  async function reportScene(sceneId: string, generationId: string, status: 'ready' | 'failed', errorCode: SceneErrorCode | null) {
    if (!snapshot || dataMode !== 'live') throw new ApiError(503, 'NO_SESSION', 'Live session is unavailable.');
    let result = sceneResults.current.get(sceneId);
    if (!result) {
      try { result = sceneResultCommand(sessionStorage, snapshot.session_id, sceneId, generationId, status, errorCode); }
      catch { result = { command_id: crypto.randomUUID(), client_id: crypto.randomUUID(), generation_id: generationId, status, error_code: errorCode }; }
      sceneResults.current.set(sceneId, result);
    }
    const receipt = await api.clientResult(snapshot.session_id, sceneId, result);
    await refreshSnapshot();
    return receipt;
  }

  const expectedGenerationId = selectedGenerationId ?? snapshot?.generation_summaries.at(-1)?.generation_id ?? snapshot?.active_generation_id;
  const candidateRecord = selectedGenerationId ? inspected : generation;
  const visibleGeneration = candidateRecord?.generation_id === expectedGenerationId && candidateRecord?.branch_id === snapshot?.branch_id ? candidateRecord : null;
  return <RuntimeContext.Provider value={{ dataMode, local, viewMode, setViewMode, snapshot, generation: visibleGeneration, latestGeneration: generation, events, playerBehavior, health, connection, error: inspectionError ?? error,
    selectedGenerationId, selectGeneration, refreshSnapshot, historyUnavailable, historicalGenerations,
    scriptedDirector: health?.status === 'mock', sendCommand, sendInput, reportScene }}>{children}</RuntimeContext.Provider>;
}

export function useRuntime(): Runtime {
  const runtime = useContext(RuntimeContext);
  if (!runtime) throw new Error('useRuntime must be called inside RuntimeProvider.');
  return runtime;
}
