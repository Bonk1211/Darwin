import type { IslandStatus } from './islandState.ts';

export type IslandPresence = 'connected' | 'connecting' | 'disconnected' | 'local' | 'recorded';
export type KeeperMood = 'idle' | 'working' | 'success' | 'failed' | 'paused' | 'connecting' | 'disconnected' | 'recorded' | 'still';

export function islandPresence(connection: string, historical: boolean, local: boolean): IslandPresence {
  if (historical) return 'recorded';
  if (local) return 'local';
  if (connection === 'connected') return 'connected';
  if (connection === 'connecting' || connection === 'reconnecting') return 'connecting';
  return 'disconnected';
}

export const presenceInfo: Record<IslandPresence, { label: string; detail: string }> = {
  connected: { label: 'Connected', detail: 'Work follows recorded events.' },
  connecting: { label: 'Connecting', detail: 'Waiting for the Game Master. Work is paused.' },
  disconnected: { label: 'Disconnected', detail: 'No live updates. Showing the last recorded results.' },
  local: { label: 'No Game Master connected', detail: 'Local preview. No agent work is running.' },
  recorded: { label: 'Historical record', detail: 'Static poses for the selected generation.' },
};

export function keeperMood(presence: IslandPresence, status: IslandStatus, live: boolean): KeeperMood {
  if (presence === 'recorded') return 'recorded';
  if (presence === 'connecting') return 'connecting';
  if (presence === 'disconnected' || presence === 'local') return 'disconnected';
  if (status === 'failed') return 'failed';
  if (status === 'completed') return 'success';
  if (status === 'working') return live ? 'working' : 'paused';
  if (['cancelled', 'superseded', 'skipped'].includes(status)) return 'paused';
  return 'idle';
}

export const moodColors: Record<KeeperMood, string> = {
  idle: '#a7cf92', working: '#f4d793', success: '#b8df99', failed: '#e9a18c',
  paused: '#a5afa7', connecting: '#d4b67b', disconnected: '#83968c', recorded: '#a5afa7', still: '#a5afa7',
};
