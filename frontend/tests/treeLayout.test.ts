import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import type { FixtureBundle } from '../../contracts/types';
import { buildLineage, positionLineage } from '../src/evolution/treeLayout.ts';

const demo: FixtureBundle = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8'));
const summaries = demo.snapshot.generation_summaries;
const records = new Map(demo.generations.map(g => [g.generation_id, g]));

test('generation and proposal edges use real parents and each leaf has its own row', () => {
  const {points, edges, rows} = positionLineage(buildLineage([...summaries].reverse(), records, null));
  const leaves = points.filter(p => !p.item.children.length);
  assert.equal(rows, 4);
  assert.equal(new Set(leaves.map(p => p.row)).size, leaves.length);
  for (const {from,to} of edges) {
    assert.equal(to.depth, from.depth + 1);
    if (to.item.kind === 'Proposal') assert.equal(to.item.generationId, from.item.generationId);
    if (to.item.kind === 'Generation') {
      const summary = summaries.find(s => s.generation_id === to.item.generationId)!;
      assert.equal(summary.parent_generation_id, from.item.generationId ?? null);
    }
  }
  for (const point of points.filter(p => p.item.children.length)) {
    const childRows = edges.filter(edge => edge.from === point).map(edge => edge.to.row);
    assert.equal(point.row, (Math.min(...childRows) + Math.max(...childRows)) / 2);
  }
});

test('an unavailable parent starts a separate tree and empty history keeps the world origin', () => {
  const graph = positionLineage(buildLineage([summaries[1]], new Map(), null));
  assert.equal(graph.points.filter(p => p.depth === 0).length, 2);
  assert.equal(graph.edges.length, 1);
  assert.equal(graph.edges[0].from.item.kind, 'History');
  assert.equal(graph.edges[0].from.item.title, summaries[1].parent_generation_id);
  const empty = positionLineage(buildLineage([], new Map(), null));
  assert.equal(empty.points[0].item.title, 'Prepared world');
  assert.equal(empty.edges.length, 0);
});
