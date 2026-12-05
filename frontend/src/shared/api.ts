import type {
  Command, CommandReceipt, CreateSessionRequest, EngineEvent,
  GenerationRecord, HealthResponse, InterventionRequest, ReplayRequest,
  ReplayResponse, SceneClientResult, SceneRecord, WorldSnapshot,
} from '../../../contracts/types';

/** Contract v3 (scene recipes). Older payloads are rejected, never reinterpreted. */
export const CONTRACT_VERSION = 3;

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const prefix = '/api/v1';
const id = encodeURIComponent;

async function request<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${prefix}${path}`, {
    method: body === undefined ? 'GET' : 'POST',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body), signal,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new ApiError(response.status, data.error?.code ?? 'HTTP_ERROR', data.error?.message ?? `Request failed (${response.status}).`);
  }
  if ('contract_version' in data && data.contract_version !== CONTRACT_VERSION) {
    throw new ApiError(response.status, 'CONTRACT_VERSION', 'Unsupported API contract version.');
  }
  return data as T;
}

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>('/health', undefined, signal),
  createSession: (body: CreateSessionRequest, signal?: AbortSignal) => request<WorldSnapshot>('/sessions', body, signal),
  snapshot: (session: string, signal?: AbortSignal) => request<WorldSnapshot>(`/sessions/${id(session)}`, undefined, signal),
  command: (session: string, body: Command) => request<CommandReceipt>(`/sessions/${id(session)}/commands`, body),
  generation: (session: string, generation: string, signal?: AbortSignal) => request<GenerationRecord>(`/sessions/${id(session)}/generations/${id(generation)}`, undefined, signal),
  scene: (session: string, scene: string, signal?: AbortSignal) => request<SceneRecord>(`/sessions/${id(session)}/scenes/${id(scene)}`, undefined, signal),
  sceneClientResult: (session: string, scene: string, body: SceneClientResult) => request<CommandReceipt>(`/sessions/${id(session)}/scenes/${id(scene)}/client-result`, body),
  intervene: (session: string, body: InterventionRequest) => request<CommandReceipt>(`/sessions/${id(session)}/interventions`, body),
  replay: (session: string, body: ReplayRequest) => request<ReplayResponse>(`/sessions/${id(session)}/replays`, body),
};

const eventTypes = new Set([
  'command.committed', 'command.rejected', 'generation.started', 'candidates.proposed',
  'selection.completed', 'generation.rejected', 'scene.prepared', 'scene.failed',
  'scene.activated', 'objective.completed', 'generation.superseded', 'dialogue.ready',
  'dialogue.cancelled', 'world.changed', 'system.error', 'outcome.committed', 'milestone.recorded',
]);

export function parseEngineEvent(data: string, session: string): EngineEvent {
  const event = JSON.parse(data);
  if (!event || event.contract_version !== CONTRACT_VERSION || event.session_id !== session ||
      !Number.isSafeInteger(event.event_id) || event.event_id < 1 ||
      !Number.isSafeInteger(event.revision) || event.revision < 0 ||
      typeof event.branch_id !== 'string' || typeof event.timestamp !== 'string' ||
      !eventTypes.has(event.type) || !event.payload || typeof event.payload !== 'object' || Array.isArray(event.payload) ||
      (event.generation_id !== null && typeof event.generation_id !== 'string') ||
      (event.scene_id !== null && typeof event.scene_id !== 'string') ||
      (['system.error', 'command.rejected'].includes(event.type) && typeof event.payload.message !== 'string')) {
    throw new Error('The server sent an invalid event envelope.');
  }
  return event as EngineEvent;
}

export function connectEvents(session: string, after: number, onEvent: (event: EngineEvent) => void,
  onConnection: (connected: boolean) => void, onError: (message: string) => void): EventSource {
  const stream = new EventSource(`${prefix}/sessions/${id(session)}/events?after=${after}`);
  stream.onopen = () => onConnection(true);
  stream.onerror = () => onConnection(false);
  stream.addEventListener('engine_event', (message: MessageEvent<string>) => {
    try { onEvent(parseEngineEvent(message.data, session)); }
    catch (error) { onError(error instanceof Error ? error.message : 'Invalid server event.'); }
  });
  return stream;
}
