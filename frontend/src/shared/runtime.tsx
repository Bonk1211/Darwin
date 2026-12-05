import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import fixtureData from '../../../contracts/fixtures/demo.json';
import type { Command, CommandReceipt, EngineEvent, FixtureBundle, GenerationRecord, HealthResponse, WorldSnapshot } from '../../../contracts/types';
import { decodeLocalState, encodeLocalState, LOCAL_STATE_KEY } from '../game/local/persistence';
import { api, ApiError, connectEvents } from './api';
import { createLocalRunId, createLocalRuntime, type LocalRuntime } from './localRuntime';
import { acceptSnapshot, appendEvent, parseViewMode, resolveDataMode, VIEW_MODE_KEY, type DataMode, type ViewMode } from './state';

// JSON tuples are checked by the backend contract tests.
const fixture = fixtureData as unknown as FixtureBundle;
const configuredMode = import.meta.env.VITE_DATA_MODE ?? 'mock';
type Connection = 'mock' | 'local' | 'connecting' | 'connected' | 'reconnecting' | 'offline';

interface Runtime {
  dataMode: DataMode;
  local: LocalRuntime | null;
  snapshot: WorldSnapshot | null;
  generation: GenerationRecord | null;
  events: EngineEvent[];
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
    const controller = new AbortController();
    const { signal } = controller;
    let stream: EventSource | undefined;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let cursor = 0;
    let historyThrough = 0;
    let skipHistoryOnRecovery = false;
    let session = '';
    let refreshing = false;
    let refreshAgain = false;
    let generationRequest = 0;
    const showError = (cause: unknown) => {
      if (!signal.aborted) setError(cause instanceof Error ? cause.message : 'The backend could not be reached.');
    };
    async function loadGeneration(generationId: string) {
      const requestId = ++generationRequest;
      try {
        const next = await api.generation(session, generationId, signal);
        if (!signal.aborted && requestId === generationRequest) setGeneration(next);
      } catch (cause) { showError(cause); }
    }
    async function refresh() {
      if (refreshing) { refreshAgain = true; return; }
      refreshing = true;
      try {
        do {
          refreshAgain = false;
          const next = await api.snapshot(session, signal);
          if (!signal.aborted) setSnapshot((current) => acceptSnapshot(current, next));
        } while (refreshAgain && !signal.aborted);
      } catch (cause) { showError(cause); }
      finally { refreshing = false; }
    }
    function onEvent(event: EngineEvent) {
      if (event.event_id <= cursor) return;
      cursor = event.event_id;
      setEvents((current) => appendEvent(current, event));
      // The initial replay fills the monitor; the loaded snapshot already includes these events.
      if (event.event_id <= historyThrough) return;
      if (event.generation_id) void loadGeneration(event.generation_id);
      if (['world.changed', 'scene.activated', 'objective.completed', 'command.committed', 'job.updated', 'asset.ready', 'generation.superseded'].includes(event.type)) void refresh();
      if (event.type === 'system.error' || event.type === 'command.rejected') setError(event.payload.message);
    }
    function openStream() {
      if (signal.aborted) return;
      let opened = false;
      stream = connectEvents(session, cursor, onEvent, (connected) => {
        if (connected) opened = true;
        if (signal.aborted) return;
        setConnection(connected ? 'connected' : 'reconnecting');
        if (!connected) {
          // A server may no longer retain the requested history.
          skipHistoryOnRecovery = !opened && cursor < historyThrough;
          stream?.close();
          reconnectTimer = setTimeout(recover, 2000);
        }
      }, (message) => setError(message));
    }
    async function recover() {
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
          if (skipHistoryOnRecovery) cursor = next.last_event_id;
          setSnapshot((current) => acceptSnapshot(current, next));
        }
        const latestGeneration = next.generation_summaries.at(-1)?.generation_id ?? next.active_generation_id;
        if (latestGeneration) void loadGeneration(latestGeneration);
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
        const latestGeneration = initial.generation_summaries.at(-1)?.generation_id ?? initial.active_generation_id;
        if (latestGeneration) void loadGeneration(latestGeneration);
        openStream();
      } catch (cause) {
        showError(cause);
        if (!signal.aborted) setConnection('offline');
      }
    }
    void start();
    return () => { controller.abort(); stream?.close(); clearTimeout(reconnectTimer); };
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

  return <RuntimeContext.Provider value={{ dataMode, local, snapshot, generation, events, health, connection, error,
    isMock: dataMode !== 'live' || health?.status === 'mock', viewMode, setViewMode, sendCommand }}>{children}</RuntimeContext.Provider>;
}

export function useRuntime(): Runtime {
  const runtime = useContext(RuntimeContext);
  if (!runtime) throw new Error('useRuntime must be called inside RuntimeProvider.');
  return runtime;
}
