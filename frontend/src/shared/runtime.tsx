import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import fixtureData from '../../../contracts/fixtures/demo.json';
import type { Command, CommandReceipt, EngineEvent, FixtureBundle, GenerationRecord, HealthResponse, WorldSnapshot } from '../../../contracts/types';
import { decodeLocalState, encodeLocalState, LOCAL_STATE_KEY } from '../game/local/persistence';
import { api, ApiError, connectEvents } from './api';
import { browserLiveEnvironment, LiveSession } from './liveSession';
import { createLocalRunId, createLocalRuntime, type LocalRuntime } from './localRuntime';
import { acceptSnapshot, appendEvent, parseViewMode, resolveDataMode, VIEW_MODE_KEY, type DataMode, type ViewMode } from './state';

// JSON tuples are checked by the backend contract tests.
const fixture = fixtureData as unknown as FixtureBundle;
const configuredMode = import.meta.env.VITE_DATA_MODE ?? 'mock';
type Connection = 'mock' | 'local' | 'connecting' | 'connected' | 'reconnecting' | 'offline';

interface Runtime {
  dataMode: DataMode;
  local: LocalRuntime | null;
  /** Live mode: the one input/scene client for the backend session (null until connected). */
  live: LiveSession | null;
  snapshot: WorldSnapshot | null;
  generation: GenerationRecord | null;
  events: EngineEvent[];
  selectedGenerationId: string | null;
  selectGeneration: (id: string | null) => void;
  refreshSnapshot: () => Promise<void>;
  historyUnavailable: boolean;
  historicalGenerations: GenerationRecord[];
  health: HealthResponse | null;
  connection: Connection;
  error: string | null;
  isMock: boolean;
  viewMode: ViewMode;
  setViewMode: (mode: ViewMode) => void;
  sendCommand: (command: Command) => Promise<CommandReceipt>;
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

export function RuntimeProvider({ children, sessionId, preview = false }: {
  children: ReactNode;
  sessionId?: string;
  preview?: boolean;
}) {
  const dataMode = resolveDataMode(configuredMode, sessionId, preview);
  if (!dataMode) {
    return <p role="alert" className="error">Invalid VITE_DATA_MODE. Choose mock, local, or live.</p>;
  }
  return <ConfiguredRuntimeProvider key={`${dataMode}:${sessionId ?? ''}`} dataMode={dataMode} sessionId={sessionId}>
    {children}
  </ConfiguredRuntimeProvider>;
}

const storageWarning = 'Local progress could not be saved to this tab. You can keep playing.';

function ConfiguredRuntimeProvider({ children, dataMode, sessionId }: {
  children: ReactNode; dataMode: DataMode; sessionId?: string;
}) {
  const fixtureMode = dataMode === 'mock';
  const [local, setLocal] = useState<LocalRuntime | null>(null);
  const [live, setLive] = useState<LiveSession | null>(null);
  const [snapshot, setSnapshot] = useState<WorldSnapshot | null>(fixtureMode ? fixture.snapshot : null);
  const [generation, setGeneration] = useState<GenerationRecord | null>(fixtureMode ? fixture.generations.at(-1) ?? null : null);
  const [events, setEvents] = useState<EngineEvent[]>(fixtureMode ? fixture.events : []);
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
  const [inspected, setInspected] = useState<GenerationRecord | null>(null);
  const [inspectionError, setInspectionError] = useState<string | null>(null);
  const [historicalGenerations, setHistoricalGenerations] = useState<GenerationRecord[]>(fixtureMode ? fixture.generations : []);
  const retiredIds = snapshot?.generation_summaries.filter(item => item.status === 'superseded').map(item => item.generation_id).join(',') ?? '';
  useEffect(() => {
    if (fixtureMode) { setHistoricalGenerations(fixture.generations); return; }
    setHistoricalGenerations([]);
    if (!snapshot || !retiredIds) return;
    const controller = new AbortController();
    void Promise.allSettled(retiredIds.split(',').map(id => api.generation(snapshot.session_id, id, controller.signal))).then(results => {
      if (controller.signal.aborted) return;
      setHistoricalGenerations(results.flatMap(result => result.status === 'fulfilled' && result.value.branch_id === snapshot.branch_id ? [result.value] : []));
    });
    return () => controller.abort();
  }, [snapshot?.session_id, snapshot?.branch_id, retiredIds, fixtureMode]);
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
    if (!snapshot || fixtureMode) return;
    const next = await api.snapshot(snapshot.session_id);
    setSnapshot(current => acceptSnapshot(current, next));
  }
  useEffect(() => {
    setInspected(null); setInspectionError(null);
    if (!snapshot || !selectedGenerationId) return;
    if (fixtureMode) { setInspected(fixture.generations.find(record => record.generation_id === selectedGenerationId) ?? null); return; }
    const controller = new AbortController();
    void api.generation(snapshot.session_id, selectedGenerationId, controller.signal).then(record => {
      if (!controller.signal.aborted && record.branch_id === snapshot.branch_id) setInspected(record);
    }).catch(cause => { if (!controller.signal.aborted) setInspectionError(String(cause)); });
    return () => controller.abort();
  }, [snapshot?.session_id, snapshot?.branch_id, snapshot?.last_event_id, selectedGenerationId, fixtureMode]);

  const latestGenerationId = snapshot?.generation_summaries.at(-1)?.generation_id ?? snapshot?.active_generation_id;
  useEffect(() => {
    if (dataMode !== 'live') return;
    if (!snapshot || !latestGenerationId) { setGeneration(null); return; }
    const controller = new AbortController();
    // Manual conflict recovery and SSE updates use the same authoritative cursor.
    // Aborting the previous request prevents a late response restoring an older record.
    void api.generation(snapshot.session_id, latestGenerationId, controller.signal).then(record => {
      if (!controller.signal.aborted && record.branch_id === snapshot.branch_id) setGeneration(record);
    }).catch(cause => {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : 'Could not load the latest generation.');
    });
    return () => controller.abort();
  }, [dataMode, snapshot?.session_id, snapshot?.branch_id, snapshot?.last_event_id, latestGenerationId]);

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
    const controller = new AbortController();
    const { signal } = controller;
    let stream: EventSource | undefined;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let cursor = 0;
    let historyThrough = 0;
    let session = '';
    let liveSession: LiveSession | undefined;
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
            liveSession?.applySnapshot(next);
          }
        } while (refreshAgain && !signal.aborted);
      } catch (cause) { showError(cause); }
      finally { refreshing = false; }
    }
    function onEvent(event: EngineEvent) {
      if (event.event_id <= cursor) return;
      cursor = event.event_id;
      setEvents((current) => appendEvent(current, event));
      liveSession?.applyEvent(event);
      // The initial replay fills the monitor; the loaded snapshot already includes these events.
      if (event.event_id <= historyThrough) return;
      // Latest identity comes from the snapshot, not a late historical event.
      if (event.generation_id || ['world.changed', 'scene.activated', 'objective.completed', 'command.committed', 'scene.prepared', 'scene.failed', 'generation.superseded', 'outcome.committed', 'milestone.recorded'].includes(event.type)) void refresh();
      // Command rejections are gameplay feedback shown by the game HUD, not connection errors.
      if (event.type === 'system.error') setError(event.payload.message);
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
        if (next.last_event_id < cursor) {
          cursor = 0;
          historyThrough = next.last_event_id;
          setEvents([]);
          setSnapshot(next);
        } else {
          setSnapshot((current) => acceptSnapshot(current, next));
        }
        liveSession?.applySnapshot(next);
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
        const initial = sessionId
          ? await api.snapshot(sessionId, signal)
          : await api.createSession({ command_id: sessionCommandId(), seed: 'dragon_demo' }, signal);
        if (signal.aborted) return;
        session = initial.session_id;
        historyThrough = initial.last_event_id;
        if (!sessionId) cursor = historyThrough;
        setSnapshot(initial);
        // One live client per session: inputs, receipts, motion presentation, scene records and readiness.
        liveSession = new LiveSession(session, browserLiveEnvironment(api, () => { void refresh(); }));
        liveSession.applySnapshot(initial);
        setLive(liveSession);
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
      liveSession?.dispose();
      setLive(null);
      window.removeEventListener('offline', onOffline);
    };
  }, [dataMode, sessionId]);

  async function sendCommand(command: Command): Promise<CommandReceipt> {
    if (dataMode === 'local') throw new ApiError(503, 'LOCAL_ONLY', 'Local play uses the local simulation controls.');
    if (fixtureMode) throw new ApiError(503, 'MOCK_READ_ONLY', 'Fixture preview is read-only. Connect the backend to send commands.');
    if (!snapshot) throw new ApiError(503, 'NO_SESSION', 'Wait for the session to connect.');
    try { return await api.command(snapshot.session_id, command); }
    catch (cause) {
      if (cause instanceof ApiError && cause.status === 409) {
        const next = await api.snapshot(snapshot.session_id);
        setSnapshot((current) => acceptSnapshot(current, next));
      }
      throw cause;
    }
  }

  const expectedGenerationId = selectedGenerationId ?? snapshot?.generation_summaries.at(-1)?.generation_id ?? snapshot?.active_generation_id;
  const candidateRecord = selectedGenerationId ? inspected : generation;
  const visibleGeneration = candidateRecord?.generation_id === expectedGenerationId && candidateRecord?.branch_id === snapshot?.branch_id ? candidateRecord : null;
  return <RuntimeContext.Provider value={{ dataMode, local, live, viewMode, setViewMode, snapshot, generation: visibleGeneration, events, health, connection, error: inspectionError ?? error,
    selectedGenerationId, selectGeneration, refreshSnapshot, historyUnavailable, historicalGenerations,
    isMock: dataMode !== 'live' || health?.status === 'mock', sendCommand }}>{children}</RuntimeContext.Provider>;
}

export function useRuntime(): Runtime {
  const runtime = useContext(RuntimeContext);
  if (!runtime) throw new Error('useRuntime must be called inside RuntimeProvider.');
  return runtime;
}
