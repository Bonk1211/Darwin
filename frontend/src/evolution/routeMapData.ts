import { cameraOffset } from '../game/camera.ts';
import type { EngineEvent, GenerationMapWorld, WorldSnapshot, Vec3 } from '../../../contracts/types';

export type MapPoint = readonly [number, number];
export interface RouteMilestone { eventId: number; point: MapPoint; detail: string }
type RouteEvent = Extract<EngineEvent, {type: 'selection.completed' | 'candidates.proposed' | 'outcome.committed'}>;
const heading = Math.atan2(cameraOffset[0], cameraOffset[2]);
export const routeMapRotation = heading * 180 / Math.PI;
export const routeMapTileSize = 21;
export function projectRoutePoint([x, z]: MapPoint): MapPoint {
  return [(Math.cos(heading) * x - Math.sin(heading) * z) * routeMapTileSize,
    (Math.sin(heading) * x + Math.cos(heading) * z) * routeMapTileSize];
}
const ground = ([x, , z]: Vec3): MapPoint => [x, z];

export function generationTimeline(snapshot: WorldSnapshot, id: string, events: EngineEvent[]): RouteEvent[] {
  const scoped = events.filter(e => e.session_id === snapshot.session_id && e.branch_id === snapshot.branch_id
    && e.event_id <= snapshot.last_event_id && e.revision <= snapshot.revision).sort((a, b) => a.event_id - b.event_id);
  // Gameplay outcomes can be untagged. Attribute them only after this generation's
  // recorded activation, until retirement or the next generation begins.
  let active = false;
  return scoped.filter((e): e is RouteEvent => {
    if (e.type === 'generation.started' || e.type === 'scene.activated') active = e.type === 'scene.activated' && e.generation_id === id;
    if (e.generation_id === id && (e.type === 'generation.superseded' || e.type === 'generation.rejected')) active = false;
    if (e.type === 'selection.completed' || e.type === 'candidates.proposed') return e.generation_id === id;
    return e.type === 'outcome.committed' && (e.generation_id === id || (e.generation_id === null && active));
  });
}

export function buildRouteMap(world: GenerationMapWorld, timeline: RouteEvent[], path: Vec3[], candidateId: string | null) {
  const milestones: RouteMilestone[] = [];
  for (const event of timeline) {
    if (event.type !== 'outcome.committed') continue;
    const { entity_id, region_id, kind, detail } = event.payload;
    const region = world.navigation.regions.find(r => r.region_id === region_id);
    const entity = world.entities.find(e => e.entity_id === entity_id);
    const point: MapPoint | undefined = (kind === 'route_side_entered' || kind === 'region_entered') && region
      ? [(region.x[0] + region.x[1]) / 2, (region.z[0] + region.z[1]) / 2]
      : entity ? ground(entity.position) : undefined;
    if (point) milestones.push({eventId: event.event_id, point, detail});
  }
  const selection = timeline.filter(e => e.type === 'selection.completed' && e.payload.selected_candidate_id === candidateId).at(-1);
  return {world, expected: path.map(ground), milestones, selectionEventId: selection?.event_id};
}
