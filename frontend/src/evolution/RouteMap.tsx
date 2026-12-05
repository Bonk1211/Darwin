import { useId } from 'react';
import type { Entity, Range } from '../../../contracts/types';
import { projectRoutePoint as project, routeMapRotation, routeMapTileSize, type buildRouteMap, type MapPoint } from './routeMapData';

type MapData = ReturnType<typeof buildRouteMap>;
type Bounds = { x: Range; z: Range };

const nameOf = (id: string) => id.replaceAll('_', ' ');
const center = ({ x, z }: Bounds): MapPoint => [(x[0] + x[1]) / 2, (z[0] + z[1]) / 2];
const corners = ({ x, z }: Bounds): MapPoint[] => [[x[0], z[0]], [x[0], z[1]], [x[1], z[0]], [x[1], z[1]]];
function rectangle({ x, z }: Bounds) {
  return {
    width: (x[1] - x[0]) * routeMapTileSize, height: (z[1] - z[0]) * routeMapTileSize,
    transform: `translate(${project([x[0], z[0]]).join(' ')}) rotate(${routeMapRotation})`,
  };
}

type Label = { id: string; text: string; at: MapPoint; region?: boolean };
type Box = { x: number; y: number; w: number; h: number };
function placeLabels(labels: Label[], markers: MapPoint[], frame: Box) {
  const occupied: Box[] = markers.map(([x, y]) => ({ x: x - 13, y: y - 13, w: 26, h: 26 }));
  return labels.map(label => {
    const [ax, ay] = label.at;
    const w = label.text.length * 8.5 + 8, h = 18;
    // Try the nearest available space first. Generated objects can share a tile
    // with a milestone or sit on the edge of an adjacent region.
    for (const gap of [15, 28, 45, 64, 86]) {
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, -1], [0, 1], [1, -1], [-1, -1], [1, 1], [-1, 1]]) {
        const x = ax + dx * gap - (dx === -1 ? w : dx === 0 ? w / 2 : 0);
        const y = ay + dy * gap - (dy === -1 ? h : dy === 0 ? h / 2 : 0);
        if (x < frame.x || y < frame.y || x + w > frame.x + frame.w || y + h > frame.y + frame.h ||
            occupied.some(b => x < b.x + b.w && b.x < x + w && y < b.y + b.h && b.y < y + h)) continue;
        occupied.push({ x, y, w, h });
        return { ...label, x: x + w / 2, y: y + h / 2, lead: gap > 15 };
      }
    }
    return null; // The exact name is still available on the feature's SVG title.
  });
}

function EntitySymbol({ template }: { template: Entity['template'] }) {
  switch (template) {
    case 'gate': return <path d="M-9-5v10M9-5v10M-9 0H9" stroke="#ddd6ba" strokeWidth="3" />;
    case 'bell': return <path d="M-7 4q3-3 3-8a4 4 0 0 1 8 0q0 5 3 8ZM-2 7h4" fill="#c7a353" stroke="#f0d48a" />;
    case 'dragon': return <path d="M0-7l4 4 9-4-3 9-6 2-4 4-4-4-6-2-3-9 9 4Z" fill="#c7805c" stroke="#e2b08c" />;
    case 'seal': return <path d="m0-8 7 8-7 8-7-8Z" fill="#e5c679" stroke="#f3deab" />;
    case 'bridge': return <path d="M-9-5v10M-4-5v10M1-5v10M6-5v10M-10-3H9M-10 3H9" stroke="#daba8c" strokeWidth="2" />;
    default: return <circle r="5" fill="#aac5b4" stroke="#e1efdf" />;
  }
}

function RouteStroke({ kind, route, selected }: { kind: 'player' | 'expected'; route: readonly MapPoint[]; selected?: boolean }) {
  if (route.length < 2) return null;
  const points = route.map(project);
  const path = points.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' ');
  const color = kind === 'player' ? '#b6dfaa' : '#f2cb78';
  return <g aria-hidden="true" fill="none" strokeLinejoin="round" strokeLinecap="round">
    <path d={path} stroke="#233e31" strokeWidth="6" />
    <path data-route={kind} d={path} stroke={color} strokeWidth="3" strokeDasharray={kind === 'expected' ? '7 5' : undefined}
      className={selected ? 'route-map-line is-selected' : 'route-map-line'} />
  </g>;
}

export function RouteMap({ data, activeEvent, onSelect }: {
  data: MapData; activeEvent: number | null; onSelect: (id: number) => void;
}) {
  const id = useId();
  const { world, expected, milestones } = data;
  const { navigation } = world;
  const regions = navigation.regions.filter(region => region.active);
  const entities = world.entities.filter(entity => entity.status !== 'pending' && entity.status !== 'carried');
  const player: MapPoint = [world.player_position[0], world.player_position[2]];
  const [px, py] = project(player);
  const points = [
    player, ...expected, ...milestones.map(item => item.point), ...regions.flatMap(corners),
    ...navigation.solid_footprints.flatMap(corners), ...navigation.barriers.flatMap(barrier => barrier.segment),
    ...entities.map(entity => [entity.position[0], entity.position[2]] as MapPoint),
  ].map(project);
  // Include the route even when it crosses territory opened only by the proposal.
  const extent = points.reduce((b, [x, y]) => ({
    left: Math.min(b.left, x), top: Math.min(b.top, y), right: Math.max(b.right, x), bottom: Math.max(b.bottom, y),
  }), { left: px, top: py, right: px, bottom: py });
  const width = Math.max(320, extent.right - extent.left + 160);
  const left = (extent.left + extent.right - width) / 2;
  const top = extent.top - 42, legendY = extent.bottom + 40;
  const height = legendY + 89 - top;
  const labels = placeLabels([
    ...entities.map(e => ({ id: 'entity-' + e.entity_id, text: e.template, at: project([e.position[0], e.position[2]]) })),
    ...regions.map(r => ({ id: 'region-' + r.region_id, text: nameOf(r.region_id), at: project(center(r)), region: true })),
  ], [[px, py], ...entities.map(e => project([e.position[0], e.position[2]])), ...milestones.map(m => project(m.point))],
  { x: left + 8, y: top + 8, w: width - 16, h: legendY - top - 16 });
  const active = milestones.find(item => item.eventId === activeEvent);
  return <figure className="route-map">
    <div className="route-map-heading"><span className="eyebrow">World map</span><span>Revision {world.revision}</span></div>
    <svg viewBox={`${left} ${top} ${width} ${height}`} role="group" aria-labelledby={`${id}-title ${id}-desc`}>
      <title id={`${id}-title`}>Player milestones and selected proposal route</title>
      <desc id={`${id}-desc`}>Camera-aligned overhead view. Solid red barriers are closed. Dashed barriers are open. Numbered markers link to recorded events.</desc>
      <defs><pattern id={`${id}-tiles`} width={routeMapTileSize} height={routeMapTileSize} patternUnits="userSpaceOnUse">
        <rect width={routeMapTileSize} height={routeMapTileSize} fill="#405244" />
        <path d={`M${routeMapTileSize} 0H0V${routeMapTileSize}`} stroke="#71816b" strokeOpacity=".2" fill="none" />
      </pattern></defs>
      <rect x={left} y={top} width={width} height={height} rx="12" fill="#192f2c" />
      {regions.map(region => <rect key={region.region_id} data-region={region.region_id} {...rectangle(region)}
        fill={region.requires_bridge ? '#65553e' : `url(#${id}-tiles)`} stroke="#81937a" strokeWidth="1.5">
        <title>{nameOf(region.region_id)}</title></rect>)}
      {navigation.solid_footprints.map(solid => <rect key={solid.footprint_id} data-footprint={solid.footprint_id}
        {...rectangle(solid)} fill="#26382e" stroke="#637563"><title>{nameOf(solid.footprint_id)} · obstacle</title></rect>)}
      {navigation.barriers.map(barrier => {
        const [[x1, y1], [x2, y2]] = barrier.segment.map(project);
        return <line key={barrier.barrier_id} data-barrier={barrier.barrier_id} data-open={barrier.open}
          x1={x1} y1={y1} x2={x2} y2={y2} stroke={barrier.open ? '#abbcab' : '#edaa8b'} strokeWidth="4" strokeDasharray={barrier.open ? '3 5' : undefined}>
          <title>{nameOf(barrier.barrier_id)} · {barrier.open ? 'open' : 'closed'}</title></line>;
      })}
      <RouteStroke kind="player" route={milestones.map(item => item.point)} />
      <RouteStroke kind="expected" route={expected} selected={data.selectionEventId != null && data.selectionEventId === activeEvent} />
      {entities.map(entity => {
        const [x, y] = project([entity.position[0], entity.position[2]]);
        return <g key={entity.entity_id} data-entity={entity.entity_id} transform={`translate(${x} ${y})`}>
          <title>{nameOf(entity.entity_id)} · {entity.template}</title><EntitySymbol template={entity.template} />

        </g>;
      })}
      <g data-player="true" transform={`translate(${px} ${py})`}>
        <title>Player position</title><circle r="14" fill="none" stroke="#9cd9ed" strokeWidth="2" />
        <circle r="5" fill="#b8ebf9" stroke="#213d3b" />
      </g>
      {labels.map(label => label && <g key={label.id} aria-hidden="true" pointerEvents="none">
        {label.lead && <line x1={label.at[0]} y1={label.at[1]} x2={label.x} y2={label.y} stroke="#a6b89a" strokeOpacity=".48" />}
        <text x={label.x} y={label.y} textAnchor="middle" dominantBaseline="central" style={{ fontSize: 14 }}
          className={label.region ? 'route-map-region' : 'route-map-object'}>{label.text}</text>
      </g>)}
      {milestones.map(item => <g key={item.eventId} role="button" tabIndex={0} aria-label={`Event #${item.eventId}: ${item.detail}`} aria-pressed={activeEvent === item.eventId}
        className="route-map-pin" transform={`translate(${project(item.point).join(' ')})`} onClick={() => onSelect(item.eventId)}
        onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(item.eventId); } }}>
        <title>{item.detail}</title><circle className="route-map-pin-halo" r="18" /><circle r="11" fill="#b6dfaa" stroke="#213d2d" strokeWidth="2" />
        <text textAnchor="middle" dy="4" fill="#15281e" fontSize="11" fontWeight="700">{item.eventId}</text>
      </g>)}
      <g role="group" aria-label="Route color legend" transform={`translate(${left + 18} ${legendY})`}>
        <rect width="240" height="76" rx="8" fill="#14261f" stroke="#49634d" />
        <path d="M14 22h24" stroke="#b6dfaa" strokeWidth="3" /><text x="48" y="26" fill="#c6e9b9" fontSize="12">Green · Player milestones</text>
        <path d="M14 43h24" stroke="#f2cb78" strokeWidth="3" strokeDasharray="6 4" /><text x="48" y="47" fill="#f2d698" fontSize="12">Yellow · Expected route</text>
        <circle cx="26" cy="62" r="5" fill="#b8ebf9" /><text x="48" y="66" fill="#b8ebf9" fontSize="12">Player position</text>
      </g>
    </svg>
    {active && <figcaption>Event #{active.eventId} · {active.detail}</figcaption>}
  </figure>;
}
