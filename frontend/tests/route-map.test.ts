import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import type { FixtureBundle } from '../../contracts/types';
import { buildRouteMap, generationTimeline, projectRoutePoint, routeMapTileSize } from '../src/evolution/routeMapData.ts';
import { keyDirection } from '../src/game/input.ts';

const fixture = JSON.parse(readFileSync(new URL('../../contracts/fixtures/demo.json', import.meta.url), 'utf8')) as FixtureBundle;
test('the overhead map uses the playable camera directions', () => {
  const [originX, originY] = projectRoutePoint([0, 0]);
  const step = (code: string) => {
    const [x, y] = projectRoutePoint(keyDirection(new Set([code])));
    return [Math.round(x - originX) || 0, Math.round(y - originY) || 0];
  };
  assert.deepEqual(step('KeyW'), [0, -routeMapTileSize]);
  assert.deepEqual(step('KeyD'), [routeMapTileSize, 0]);
  assert.deepEqual(step('KeyS'), [0, routeMapTileSize]);
  assert.deepEqual(step('KeyA'), [-routeMapTileSize, 0]);
});

const { snapshot, events } = fixture;
const world = { ...snapshot, player_position: snapshot.player.position };
const timeline = generationTimeline(snapshot, 'gen_initial', [...events].reverse());

test('each generation sees only its own selection and recorded outcomes', () => {
  assert.deepEqual(timeline.map(e => e.event_id), [2, 3, 6, 9, 12, 14, 17, 18]);
  assert.deepEqual(generationTimeline(snapshot, 'gen_continuation', events).map(e => e.event_id), [25, 26]);
  assert.deepEqual(generationTimeline(snapshot, 'gen_initial', events.map(e => ({ ...e, branch_id: 'other' }))), []);
  assert.deepEqual(generationTimeline(snapshot, 'gen_initial', events.filter(e => e.event_id >= 9)), []);
  assert.deepEqual(generationTimeline({ ...snapshot, last_event_id: 3 }, 'gen_initial', events).map(e => e.event_id), [2, 3]);
});

test('event pins resolve entity and region locations against the supplied world', () => {
  const changed = structuredClone(world);
  changed.entities.find(e => e.entity_id === 'gate_1')!.position = [42, 0, 8];
  const ramp = changed.navigation.regions.find(r => r.region_id === 'side_ramp')!;
  ramp.x = [24, 28];
  const map = buildRouteMap(changed, timeline, [[1, 0, 5], [7, 2, 9]], 'cand_bell');
  assert.deepEqual(map.milestones.find(m => m.eventId === 6)?.point, [42, 8]);
  assert.equal(map.milestones.find(m => m.eventId === 9)?.point[0], 26);
  assert.deepEqual(map.expected, [[1, 5], [7, 9]]);
  assert.equal(map.selectionEventId, 3);
  changed.navigation.regions = [];
  assert.ok(!buildRouteMap(changed, timeline, [], null).milestones.some(m => m.eventId === 9));
});

test('unavailable routes do not invent waypoints and an old selection cannot highlight a replacement', () => {
  const map = buildRouteMap(world, timeline, [], 'different_candidate');
  assert.deepEqual(map.expected, []);
  assert.equal(map.selectionEventId, undefined);
  assert.equal(map.milestones.length, 5);
});
