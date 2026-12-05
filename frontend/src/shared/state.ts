import type { EngineEvent, WorldSnapshot } from '../../../contracts/types';

export type DataMode = 'local' | 'live';

export function resolveDataMode(configured = 'live', sessionId?: string): DataMode | null {
  if (sessionId || configured === 'mock') return 'live';
  return configured === 'local' || configured === 'live' ? configured : null;
}

export type ViewMode = 'play' | 'inspect' | 'demo';
export const VIEW_MODE_KEY = 'darwin.viewMode';
export const viewModes: ViewMode[] = ['play', 'inspect', 'demo'];

export function parseViewMode(value: string | null): ViewMode {
  return viewModes.includes(value as ViewMode) ? value as ViewMode : 'demo';
}

export function acceptSnapshot(current: WorldSnapshot | null, incoming: WorldSnapshot): WorldSnapshot {
  if (current && (incoming.session_id !== current.session_id || incoming.revision < current.revision ||
      incoming.movement_seq < current.movement_seq || incoming.last_input_seq < current.last_input_seq ||
      (incoming.revision === current.revision && (incoming.last_event_id < current.last_event_id ||
        incoming.movement_seq === current.movement_seq && Date.parse(incoming.simulated_at) < Date.parse(current.simulated_at))))) {
    return current;
  }
  return incoming;
}

export function appendEvent(events: EngineEvent[], incoming: EngineEvent): EngineEvent[] {
  if (events.some((event) => event.event_id === incoming.event_id)) return events;
  // shortcut: keep the latest 100 events in the UI; use server history for a full timeline later.
  return [...events, incoming].sort((a, b) => a.event_id - b.event_id).slice(-100);
}
