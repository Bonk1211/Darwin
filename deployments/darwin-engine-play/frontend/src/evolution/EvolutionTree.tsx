import { useEffect, useState, type CSSProperties } from 'react';
import type { GenerationRecord } from '../../../contracts/types';
import { useRuntime } from '../shared/runtime';
import { buildLineage, positionLineage, type TreeItem } from './treeLayout';
import './lineage.css';

interface Props { inspectProposal: (generationId: string, candidateId: string) => void }
const column = 258, rowHeight = 108;
const x = (depth: number) => 24 + depth * column;
const y = (row: number) => 72 + row * rowHeight;

function NodeLabel({ item }: { item: TreeItem }) {
  const isId = item.kind === 'Generation' || item.kind === 'History';
  return <>
    <span aria-hidden="true" className={`lineage-mark mark-${item.mark}`} />
    <span className="lineage-label"><small>{item.kind}</small><strong className={isId ? 'lineage-id' : undefined} title={isId ? item.title : undefined}>{item.title}</strong></span>
    <span className="lineage-caption">{item.caption}</span>
  </>;
}

export function EvolutionTree({ inspectProposal }: Props) {
  const { snapshot, generation, latestGeneration, historicalGenerations, selectedGenerationId, selectGeneration } = useRuntime();
  const [narrow, setNarrow] = useState(() => matchMedia('(max-width: 620px)').matches);
  const [preferredList, setPreferredList] = useState<boolean | null>(null);
  const list = preferredList ?? narrow;
  useEffect(() => {
    const query = matchMedia('(max-width: 620px)');
    const update = () => setNarrow(query.matches);
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  if (!snapshot) return null;
  const records = new Map<string, GenerationRecord>();
  for (const record of [...historicalGenerations, latestGeneration, generation]) {
    if (record?.branch_id === snapshot.branch_id) records.set(record.generation_id, record);
  }
  const summaries = snapshot.generation_summaries;
  const { points, edges, rows, maxDepth } = positionLineage(buildLineage(summaries, records, snapshot.active_generation_id));
  const inspecting = selectedGenerationId ?? summaries.at(-1)?.generation_id;
  return <section className="lineage" aria-labelledby="lineage-title">
    <header><h2 id="lineage-title">Evolution tree</h2><div className="lineage-actions">
      <button aria-pressed={list} onClick={() => setPreferredList(!list)}>List view</button>
    </div></header>
    <div className={'lineage-viewport' + (list ? ' lineage-list' : '')} tabIndex={0} role="region" aria-label="Storyline lineage">
      <div className="lineage-plot" style={{ width: x(maxDepth) + 228, height: y(rows - 1) + 46 }}>
        {!list && <svg aria-hidden="true" className="lineage-wires" width="100%" height="100%">
          {edges.map(({from, to}, i) => {
            const ax = x(from.depth), bx = x(to.depth), ay = y(from.row), by = y(to.row);
            const bend = (ax + bx) / 2;
            return <path key={i} className={to.item.kind === 'Proposal' && to.item.mark !== 'chosen' ? 'proposal-wire' : ''}
              d={`M ${ax} ${ay} C ${bend} ${ay}, ${bend} ${by}, ${bx} ${by}`} />;
          })}
        </svg>}
        {points.map(({item, depth, row}) => {
          const style = { left: x(depth) - 12, top: y(row) - 58, '--depth': depth } as CSSProperties;
          const id = item.generationId;
          const candidate = item.candidateId;
          const label = [item.kind, item.title, item.caption].join(' · ');
          return id ? <button key={JSON.stringify([id,candidate])} className="lineage-item" style={style} aria-label={label} title={label}
            aria-pressed={candidate ? undefined : inspecting === id}
            onClick={() => candidate ? inspectProposal(id, candidate) : selectGeneration(id)}><NodeLabel item={item}/></button>
            : <div key={item.kind + item.title} className="lineage-item" style={style}><NodeLabel item={item}/></div>;
        })}
      </div>
    </div>
    <footer>{summaries.length ? <><span><i/>Selected story path</span><span><i className="dashed"/>Alternative / rejected proposal</span></> : 'Waiting for a generation'}</footer>
  </section>;
}
