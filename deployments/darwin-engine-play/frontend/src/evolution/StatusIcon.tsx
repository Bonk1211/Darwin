import type { IslandStatus } from './islandState';

const paths: Record<IslandStatus, string> = {
  waiting: 'M12 7v5l3 2',
  working: 'm8 9-3 3 3 3m8-6 3 3-3 3m-3-8-2 10',
  completed: 'm7 12 3 3 7-7',
  failed: 'M12 7v6m0 3v1',
  superseded: 'M7 9a6 6 0 1 1-1 6M7 5v4h4',
  unavailable: 'M7 12h10',
  skipped: 'm8 8 6 4-6 4V8m8 0v8',
  cancelled: 'm8 8 8 8m0-8-8 8',
};

export function StatusIcon({ status }: { status: IslandStatus }) {
  return <svg className="status-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {status !== 'working' && status !== 'superseded' && <circle cx="12" cy="12" r="9" />}
    <path d={paths[status]} />
  </svg>;
}
