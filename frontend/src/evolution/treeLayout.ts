import { lineageGroups, proposalStatus } from './lineage.ts';
import type { GenerationRecord, GenerationSummary } from '../../../contracts/types';

export type Mark = 'origin' | 'generation' | 'chosen' | 'alternative' | 'pending' | 'blocked';
export interface TreeItem {
  title: string;
  caption: string;
  mark: Mark;
  kind: 'World' | 'History' | 'Generation' | 'Proposal';
  generationId?: string;
  candidateId?: string;
  children: TreeItem[];
}

export function buildLineage(summaries: GenerationSummary[], records: Map<string, GenerationRecord>, active: string | null) {
  const { children, missing } = lineageGroups(summaries);
  function generations(parent: string | null): TreeItem[] {
    return (children.get(parent) ?? []).map(summary => {
      const id = summary.generation_id;
      const record = records.get(id);
      const proposals: TreeItem[] = (record?.candidates ?? []).map(candidate => {
        const status = proposalStatus(record!, candidate.candidate_id);
        return { title: candidate.title, caption: status, generationId: id, candidateId: candidate.candidate_id,
          kind: 'Proposal', children: [], mark: status === 'Alternative' ? 'alternative' : status === 'Ineligible' ? 'blocked'
            : status === 'Awaiting validation' ? 'pending' : 'chosen' };
      });
      const continuation = generations(id);
      const chosen = proposals.find(item => item.candidateId === record?.selection?.selected_candidate_id);
      if (chosen) chosen.children = continuation;
      return { kind: 'Generation', title: id, generationId: id, mark: 'generation',
        caption: summary.status.replaceAll('_', ' ') + (id === active ? ' · Active scene' : '') +
          (!record ? ' · Loading proposals' : ''),
        children: chosen ? proposals : [...proposals, ...continuation] };
    });
  }
  const roots: TreeItem[] = [{ kind: 'World', title: 'Prepared world', caption: 'Starting state', mark: 'origin', children: generations(null) }];
  for (const id of missing) roots.push({ kind: 'History', title: id, caption: 'Missing history', mark: 'origin', children: generations(id) });
  return roots;
}

export function positionLineage(forest: TreeItem[]) {
  type Point = { item: TreeItem; depth: number; row: number };
  const points: Point[] = [];
  const edges: { from: Point; to: Point }[] = [];
  let rows = 0, maxDepth = 0;
  function place(item: TreeItem, depth: number): Point {
    const point = { item, depth, row: 0 };
    points.push(point);
    maxDepth = Math.max(depth, maxDepth);
    const descendants = item.children.map(child => place(child, depth + 1));
    point.row = descendants.length ? (descendants[0].row + descendants[descendants.length - 1].row) / 2 : rows++;
    for (const to of descendants) edges.push({ from: point, to });
    return point;
  }
  forest.forEach(root => place(root, 0));
  return { points, edges, rows, maxDepth };
}
