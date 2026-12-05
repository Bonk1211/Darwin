import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import fixtureData from '../../../contracts/fixtures/demo.json';
import type { Command, CommandReceipt, EngineEvent, FixtureBundle, GenerationRecord, HealthResponse, WorldSnapshot } from '../../../contracts/types';
import { api, ApiError, connectEvents } from './api';
import { acceptSnapshot, appendEvent } from './state';

// JSON tuples are checked by the backend contract tests.
const fixture = fixtureData as unknown as FixtureBundle;
type Connection = 'mock' | 'connecting' | 'connected' | 'reconnecting' | 'offline';

interface Runtime {
  snapshot: WorldSnapshot | null;
  generation: GenerationRecord | null;
  events: EngineEvent[];
  health: HealthResponse | null;
  connection: Connection;
  error: string | null;
  isMock: boolean;
  sendCommand: (command: Command) => Promise<CommandReceipt>;
}

const RuntimeContext = createContext<Runtime | null>(null);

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
  const fixtureMode = preview || (!sessionId && import.meta.env.VITE_DATA_MODE !== 'live');
  const [snapshot, setSnapshot] = useState<WorldSnapshot | null>(fixtureMode ? fixture.snapshot : null);
  const [generation, setGeneration] = useState<GenerationRecord | null>(fixtureMode ? fixture.generations.at(-1) ?? null : null);
  const [events, setEvents] = useState<EngineEvent[]>(fixtureMode ? fixture.events : []);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [connection, setConnection] = useState<Connection>(fixtureMode ? 'mock' : 'connecting');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (fixtureMode) return;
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
  }, [fixtureMode, sessionId]);

  async function sendCommand(command: Command): Promise<CommandReceipt> {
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

  return <RuntimeContext.Provider value={{ snapshot, generation, events, health, connection, error,
    isMock: fixtureMode || health?.status === 'mock', sendCommand }}>{children}</RuntimeContext.Provider>;
}

export function useRuntime(): Runtime {
  const runtime = useContext(RuntimeContext);
  if (!runtime) throw new Error('useRuntime must be called inside RuntimeProvider.');
  return runtime;
}
