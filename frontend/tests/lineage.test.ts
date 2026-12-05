import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { FixtureBundle } from '../../contracts/types';
import { lineageGroups, proposalStatus } from '../src/evolution/lineage.ts';

const fixture: FixtureBundle = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8'));
const [initial, continuation] = fixture.snapshot.generation_summaries;

test('lineage follows recorded parent IDs, even when parents are unavailable', () => {
  const complete = lineageGroups([continuation, initial]);
  assert.deepEqual(complete.children.get(null), [initial]);
  assert.deepEqual(complete.children.get(initial.generation_id), [continuation]);
  const partial = lineageGroups([continuation]);
  assert.deepEqual([...partial.missing], [initial.generation_id]);
  assert.equal(partial.children.has(null), false);
  assert.equal(lineageGroups([]).children.size, 0);
});

test('proposal labels distinguish historical selections and missing validation', () => {
  for (const record of fixture.generations) {
    const winner = record.selection!.selected_candidate_id;
    const other = record.candidates.find(c => c.candidate_id !== winner)!.candidate_id;
    assert.equal(proposalStatus(record, winner), record.status === 'superseded' ? 'Previously selected' : 'Selected');
    assert.equal(proposalStatus({...record, validation: []}, other), 'Awaiting validation');
    for (const eligible of [true, false]) {
      const validation = [{candidate_id: other, eligible, checks: []}];
      assert.equal(proposalStatus({...record, validation}, other), eligible ? 'Alternative' : 'Ineligible');
    }
  }
});
