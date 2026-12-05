import type { EngineEvent, WorldSnapshot } from '../../../contracts/types';

export type ViewMode = 'play' | 'inspect' | 'demo';
export const VIEW_MODE_KEY = 'darwin.viewMode';
export const viewModes: ViewMode[] = ['play', 'inspect', 'demo'];

export function parseViewMode(value: string | null): ViewMode {
  return viewModes.includes(value as ViewMode) ? value as ViewMode : 'demo';
}

export function acceptSnapshot(current: WorldSnapshot | null, incoming: WorldSnapshot): WorldSnapshot {
  if (current && (incoming.session_id !== current.session_id || incoming.revision < current.revision ||
      (incoming.revision === current.revision && incoming.last_event_id < current.last_event_id))) {
    return current;
  }
  return incoming;
}

export function appendEvent(events: EngineEvent[], incoming: EngineEvent): EngineEvent[] {
  if (events.some((event) => event.event_id === incoming.event_id)) return events;
  // shortcut: keep the latest 100 events in the UI; use server history for a full timeline later.
  return [...events, incoming].sort((a, b) => a.event_id - b.event_id).slice(-100);
}
