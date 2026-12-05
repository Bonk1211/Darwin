import type { EngineEvent } from '../../../contracts/types';
import './sessionEventLog.css';

function message(event: EngineEvent): string {
  switch (event.type) {
    case 'world.changed': return `World updated to revision ${event.payload.revision}`;
    case 'outcome.committed': return event.payload.detail;
    case 'objective.completed': return `Completed ${event.payload.objective_id}`;
    case 'command.rejected':
    case 'system.error': return `${event.payload.code} · ${event.payload.message}`;
    case 'command.committed': return event.payload.command_id;
    case 'generation.started':
    case 'candidates.proposed': return event.payload.generation_id;
    case 'selection.completed': return event.payload.selected_candidate_id;
    case 'generation.rejected':
    case 'generation.superseded': return event.payload.reason;
    case 'scene.prepared': return event.payload.scene_id;
    case 'scene.activated': return event.payload.scene_id ?? 'Reused prepared scene';
    case 'scene.failed': return `${event.payload.scene_id} · ${event.payload.code}`;
    case 'dialogue.ready': return `${event.payload.speaker_id} · ${event.payload.text}`;
    case 'dialogue.cancelled': return event.payload.dialogue_id;
    case 'music.ready': return `Background score ready · ${event.payload.music_id}`;
    case 'milestone.recorded': return event.payload.milestone_id;
  }
}

const clock = new Intl.DateTimeFormat(undefined, { timeZone: 'UTC', hourCycle: 'h23',
  hour: '2-digit', minute: '2-digit', second: '2-digit' });

export function SessionEventLog({ events, label }: { events: readonly EngineEvent[]; label: string }) {
  return <ol className="session-event-log" aria-label={label} tabIndex={0}>
    {events.map(event => {
      const timestamp = Date.parse(event.timestamp);
      return <li key={event.event_id}>
        <time dateTime={event.timestamp} title={event.timestamp}>
          {Number.isFinite(timestamp) ? clock.format(timestamp) + 'Z' : '—'}
        </time>
        <code className="log-id">#{event.event_id}</code>
        <code className="log-type" data-failure={['command.rejected', 'generation.rejected', 'scene.failed', 'system.error'].includes(event.type)}>
          {event.type}
        </code>
        <span className="log-message">{message(event)}</span>
      </li>;
    })}
  </ol>;
}
