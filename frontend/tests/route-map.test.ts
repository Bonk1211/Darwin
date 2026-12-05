import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { FixtureBundle } from '../../contracts/types';
import { comparePreparedRoute } from '../src/evolution/evidence.ts';
import { buildRouteMap, projectRoutePoint, routeMapTileSize } from '../src/evolution/routeMapData.ts';
import { keyDirection } from '../src/game/input.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
const comparison = (events = fixture.events, records = fixture.generations) => comparePreparedRoute(fixture.snapshot, records, events)!;

test('the overhead map uses the playable camera directions', () => {
  const [originX, originY] = projectRoutePoint([0, 0]);
  const step = (code: string) => {
    const [x, y] = projectRoutePoint(keyDirection(new Set([code])));
    return [Math.round(x - originX), Math.round(y - originY)];
  };
  assert.deepEqual(step('KeyW'), [0, -routeMapTileSize]);
  assert.deepEqual(step('KeyD'), [routeMapTileSize, 0]);
  assert.deepEqual(step('KeyS'), [0, routeMapTileSize]);
  assert.deepEqual(step('KeyA'), [-routeMapTileSize, 0]);
});

test('map uses the earlier selected bell plan and locates committed milestones on the ruin', () => {
  const map = buildRouteMap(comparison());
  assert.equal(map.selected?.candidate_id, 'cand_bell');
  assert.equal(map.selectionEventId, 3);
  assert.ok(map.expected.length > 1);
  assert.deepEqual(map.milestones.map(item => [item.eventId, item.point]), [
    [6, [1.5, 5.5]], [9, [1.5, 8]], [12, [2, 11.5]], [14, [8.5, 12.5]], [17, [10.5, 12.5]],
  ]);
  // Completion has no position; it remains in the timeline without inventing a new map location.
  assert.ok(comparison().timeline.some(event => event.event_id === 18));
});

test('missing history cannot fabricate a selection or unobserved player milestones', () => {
  const truncated = buildRouteMap(comparison(fixture.events.filter(event => event.event_id >= 9)));
  assert.deepEqual(truncated.expected, []);
  assert.deepEqual(truncated.milestones.map(item => item.eventId), [9, 12, 14, 17]);
  const noRecord = buildRouteMap(comparison(fixture.events, []));
  assert.deepEqual(noRecord.expected, []);
  assert.equal(noRecord.milestones.length, 5);
  const early = buildRouteMap(comparison(fixture.events.filter(event => event.event_id <= 9)));
  assert.deepEqual(early.milestones.map(item => item.eventId), [6, 9]);
});

test('unknown or bridge proposals are not falsely drawn as bell routes', () => {
  const events = fixture.events.map(event => event.type === 'selection.completed' && event.event_id === 3
    ? { ...event, payload: { selected_candidate_id: 'cand_bridge_seal' } } : event);
  assert.deepEqual(buildRouteMap(comparison(events)).expected, []);
  const records = structuredClone(fixture.generations);
  records[0].candidates[0].interactions = [];
  // The unchanged title still says ring the bell, but only structured evidence determines the overlay.
  assert.deepEqual(buildRouteMap(comparison(fixture.events, records)).expected, []);
});

test('unknown regions are left in the timeline without a made-up map pin', () => {
  const events = fixture.events.map(event => event.type === 'outcome.committed' && event.event_id === 12
    ? { ...event, payload: { ...event.payload, region_id: 'unknown_region' } } : event);
  const result = comparison(events);
  assert.ok(result.timeline.some(event => event.event_id === 12));
  assert.ok(!buildRouteMap(result).milestones.some(item => item.eventId === 12));
});
