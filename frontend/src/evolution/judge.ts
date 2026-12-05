import type { GenerationRecord, WorldSnapshot } from '../../../contracts/types';

export function judgeAction(snapshot: WorldSnapshot | null, generation: GenerationRecord | null) {
  if (!snapshot || !generation || generation.branch_id !== snapshot.branch_id) {
    return { replay: false, available: false };
  }
  const pending = ['selecting', 'building', 'awaiting_client'].includes(generation.status);
  const historical = generation.generation_id !== snapshot.generation_summaries.at(-1)?.generation_id;
  const replay = historical || (!pending && generation.status !== 'planning');
  return {
    replay,
    available: replay
      ? generation.pre_selection_revision !== null && generation.candidates.length === 2
      : pending && generation.selection !== null,
  };
}

export function judgeConflictMessage(code: string, message: string) {
  if (code === 'STALE_REVISION' || code === 'REVISION_CONFLICT') {
    return 'World revision changed. Review the refreshed facts and submit again.';
  }
  if (code === 'ENCOUNTER_ALREADY_ACTIVE') {
    return 'The encounter is already active. Review the refreshed generation and create a pre-selection replay.';
  }
  return message;
}
