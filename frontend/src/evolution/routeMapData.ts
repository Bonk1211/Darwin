import { cameraOffset } from '../game/camera.ts';
import { SCENARIO } from '../game/local/scenario.ts';
import type { comparePreparedRoute } from './evidence.ts';

export type RouteComparisonResult = NonNullable<ReturnType<typeof comparePreparedRoute>>;
export type MapPoint = readonly [number, number];
export interface RouteMilestone { eventId: number; point: MapPoint; detail: string }

const heading = Math.atan2(cameraOffset[0], cameraOffset[2]);
const sin = Math.sin(heading);
const cos = Math.cos(heading);
export const routeMapTileSize = 21;
export const routeMapRotation = heading * 180 / Math.PI;

/** Overhead projection with the gameplay camera's horizontal heading. SVG y increases down. */
export function projectRoutePoint([x, z]: MapPoint): MapPoint {
  return [300 + (cos * x - sin * z) * routeMapTileSize, 35 + (sin * x + cos * z) * routeMapTileSize];
}

const landmark = (id: string): MapPoint | undefined => {
  const entity = SCENARIO.entities.find(item => item.id === id);
  return entity ? [entity.position[0], entity.position[2]] : undefined;
};

/** Milestone locations on the authored ruin, never inferred movement telemetry. */
export function buildRouteMap(result: RouteComparisonResult) {
  const milestones: RouteMilestone[] = [];
  for (const event of result.timeline) {
    if (event.type !== 'outcome.committed') continue;
    const { kind, entity_id, region_id, detail } = event.payload;
    let point: MapPoint | undefined;
    if (kind === 'gate_opened' || kind === 'gate_closed' || kind === 'seal_collected') point = landmark(entity_id);
    if (kind === 'route_side_entered' || kind === 'region_entered') {
      const region = SCENARIO.regions.find(item => item.id === region_id);
      if (region) point = [(region.x[0] + region.x[1]) / 2, (region.z[0] + region.z[1]) / 2];
    }
    if (point) milestones.push({ eventId: event.event_id, point, detail });
  }

  // Only the selection recorded BEFORE discovery can supply the expected route.
  const selection = result.timeline.filter(event => event.type === 'selection.completed').at(-1);
  const selected = selection?.type === 'selection.completed'
    ? result.record?.candidates.find(candidate => candidate.candidate_id === selection.payload.selected_candidate_id)
    : undefined;
  const interactions = selected ? [...selected.interactions, ...selected.entities.flatMap(entity => entity.interactions)] : [];
  const ringsAuthoredBell = interactions.some(interaction => interaction.type === 'ring' && interaction.entity_id === 'bell_1');
  const retrievesSeal = selected?.objective.all_of.some(predicate => predicate.type === 'owns_item' && predicate.parameters.item_id === 'seal_1');
  // Authored schematic for the bell-and-stairs plan. Unknown or generated routes
  // stay unplotted: a title, bridge tag or latest world position isn't a path.
  const expected: MapPoint[] = ringsAuthoredBell && retrievesSeal
    ? [[SCENARIO.spawn[0], SCENARIO.spawn[2]], [6.5, 2.5], [6.5, 8], [6.5, 11.5], [7.5, 12.1], [10.5, 12.1], [10.5, 12.5]]
    : [];
  return { milestones, expected, selected, selectionEventId: selection?.event_id,
    expectedNote: expected.length ? 'Bell → main stairs → royal seal'
      : selected ? 'No mapped route for this proposal. See its recorded details.'
        : 'Earlier selection details unavailable.' };
}
