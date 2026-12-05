import type { Outcome } from '../../../contracts/types';

const activities = {
  gate: 'Using the gate',
  bell: 'Distracting the dragon',
  inspect: 'Inspecting the world',
  collect: 'Collecting the seal',
  release: 'Freeing the guardian',
} as const;
type Activity = keyof typeof activities;
type Choice = { activity: Activity; text: string };

function playerChoice(outcome: Outcome): Choice | undefined {
  switch (outcome.kind) {
    case 'gate_opened': return { activity: 'gate', text: 'Opened the gate' };
    case 'gate_closed': return { activity: 'gate', text: 'Closed the gate' };
    case 'dragon_distracted': return { activity: 'bell', text: 'Rang the bell and distracted the dragon' };
    case 'seal_collected': return { activity: 'collect', text: 'Collected the royal seal' };
    case 'entity_inspected': return { activity: 'inspect', text: 'Inspected the ' + outcome.entity_id.replace(/_\d+$/, '').replaceAll('_', ' ') };
    case 'guardian_inspected_with_seal': return { activity: 'inspect', text: 'Returned to inspect the dragon with the seal' };
    case 'guardian_freed': return { activity: 'release', text: 'Used the seal to free the guardian' };
  }
}

export interface PlayerBehavior {
  counts: Partial<Record<Activity, number>>;
  recent: { eventId: number; text: string }[];
}

export function emptyBehavior(): PlayerBehavior {
  return { counts: {}, recent: [] };
}

export function recordOutcome(current: PlayerBehavior, eventId: number, outcome: Outcome): PlayerBehavior {
  const choice = playerChoice(outcome);
  if (!choice) return current;
  return {
    counts: { ...current.counts, [choice.activity]: (current.counts[choice.activity] ?? 0) + 1 },
    recent: [{ eventId, text: choice.text }, ...current.recent.slice(0, 5)],
  };
}

export function summarizeBehavior({ counts }: PlayerBehavior) {
  const rows = (Object.keys(activities) as Activity[])
    .map(key => ({ label: activities[key], count: counts[key] ?? 0 }))
    .filter(row => row.count > 0)
    .sort((a, b) => b.count - a.count);
  const total = rows.reduce((sum, row) => sum + row.count, 0);
  const top = rows[0]?.count ?? 0;
  const leaders = rows.filter(row => row.count === top).map(row => row.label);
  let headline = 'Waiting for the first interaction';
  if (total === 1) headline = 'First interaction recorded';
  else if (top === 1) headline = `Tried ${total} different activities once each`;
  else if (leaders.length === 1) headline = `${leaders[0]} was the most frequent activity`;
  else if (leaders.length > 1) headline = `${leaders.length} activities tied at ${top} times each`;
  return { rows, total, headline };
}
