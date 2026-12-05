import type { GenerationRecord, GenerationSummary } from '../../../contracts/types';

export function lineageGroups(summaries: GenerationSummary[]) {
  const ids = new Set(summaries.map(item => item.generation_id));
  const children = new Map<string | null, GenerationSummary[]>();
  const missing = new Set<string>();
  for (const item of summaries) {
    const parent = item.parent_generation_id;
    if (parent !== null && !ids.has(parent)) missing.add(parent);
    const siblings = children.get(parent) ?? [];
    siblings.push(item);
    children.set(parent, siblings);
  }
  return { children, missing };
}

export function proposalStatus(record: GenerationRecord, candidateId: string) {
  if (record.selection?.selected_candidate_id === candidateId) {
    return record.status === 'superseded' ? 'Previously selected' : 'Selected';
  }
  const check = record.validation.find(item => item.candidate_id === candidateId);
  if (!check) return 'Awaiting validation';
  return check.eligible ? 'Alternative' : 'Ineligible';
}
