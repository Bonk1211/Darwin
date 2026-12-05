import { useId } from 'react';
import { SCENARIO } from '../game/local/scenario';
import { projectRoutePoint as project, routeMapRotation, routeMapTileSize, type buildRouteMap, type MapPoint } from './routeMapData';

type RouteMapData = ReturnType<typeof buildRouteMap>;
const mapWidth = 560;
const mapHeight = 610;

function RegionTiles({ pattern }: { pattern: string }) {
  const tiles = SCENARIO.regions.map(region => {
    const [x, y] = project([region.x[0], region.z[0]]);
    const width = (region.x[1] - region.x[0]) * routeMapTileSize;
    const height = (region.z[1] - region.z[0]) * routeMapTileSize;
    return { id: region.id, requiresBridge: region.requiresBridge, x, y, width, height };
  });
  return <>
    {tiles.filter(tile => !tile.requiresBridge).map(tile => <rect key={tile.id} x="-5" y="-5"
      width={tile.width + 10} height={tile.height + 10} rx="6" fill="#30463a" stroke="#61755b" strokeWidth="2"
      transform={`translate(${tile.x} ${tile.y + 8}) rotate(${routeMapRotation})`} />)}
    {tiles.map(tile => <rect key={tile.id} data-region={tile.id} width={tile.width} height={tile.height} rx="2"
      fill={tile.requiresBridge ? '#213d36' : pattern} stroke={tile.requiresBridge ? '#708572' : '#8b987d'}
      strokeWidth="1.5" strokeDasharray={tile.requiresBridge ? '5 6' : undefined}
      transform={`translate(${tile.x} ${tile.y}) rotate(${routeMapRotation})`} />)}
  </>;
}
// Round each bend locally, without the overshoot of a free spline. Milestone
// positions remain fixed; arrowheads sit on long straight runs, away from pins.
function routeShape(route: readonly MapPoint[]) {
  const points = route.map(project).filter((point, index, all) => !index || Math.hypot(point[0] - all[index - 1][0], point[1] - all[index - 1][1]) > .1);
  if (!points.length) return { path: '', arrows: [] };
  const bends = points.map((point, index) => {
    const before = points[index - 1];
    const after = points[index + 1];
    if (!before || !after) return { entry: point, exit: point };
    const incoming = Math.hypot(point[0] - before[0], point[1] - before[1]);
    const outgoing = Math.hypot(after[0] - point[0], after[1] - point[1]);
    const radius = Math.min(20, incoming / 3, outgoing / 3);
    return {
      entry: [point[0] + (before[0] - point[0]) * radius / incoming, point[1] + (before[1] - point[1]) * radius / incoming] as MapPoint,
      exit: [point[0] + (after[0] - point[0]) * radius / outgoing, point[1] + (after[1] - point[1]) * radius / outgoing] as MapPoint,
    };
  });
  const path = `M${points[0].join(',')} ` + points.slice(1).map((point, offset) => {
    const index = offset + 1;
    return index === points.length - 1 ? `L${point.join(',')}`
      : `L${bends[index].entry.join(',')} Q${point.join(',')} ${bends[index].exit.join(',')}`;
  }).join(' ');
  const arrows = bends.slice(1).map((bend, index) => {
    const [ax, ay] = bends[index].exit;
    const [bx, by] = bend.entry;
    return { x: (ax + bx) / 2, y: (ay + by) / 2, angle: Math.atan2(by - ay, bx - ax) * 180 / Math.PI, length: Math.hypot(bx - ax, by - ay) };
  }).filter(segment => segment.length > 48).sort((a, b) => b.length - a.length).slice(0, 2);
  return { path, arrows };
}

function RouteStroke({ kind, route, selected = false }: { kind: 'player' | 'expected'; route: readonly MapPoint[]; selected?: boolean }) {
  if (route.length < 2) return null;
  const { path, arrows } = routeShape(route);
  const color = kind === 'player' ? '#b6dfaa' : '#f2cb78';
  return <g aria-hidden="true">
    <path d={path} fill="none" stroke="#233e31" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" />
    <path data-route={kind} d={path} fill="none" stroke={color} strokeWidth="3.5" strokeDasharray={kind === 'expected' ? '7 7' : undefined}
      strokeLinecap="round" strokeLinejoin="round" className={selected ? 'route-map-line is-selected' : 'route-map-line'} />
    {arrows.map((arrow, index) => <path key={index} data-route-arrow={kind} d="M-5-4 1 0-5 4" fill="none" stroke={color} strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"
      transform={`translate(${arrow.x} ${arrow.y}) rotate(${arrow.angle})`} />)}
  </g>;
}
const labels: Record<string, { name: string; at: MapPoint }> = {
  courtyard: { name: 'COURTYARD', at: [4.5, 1] },
  main_stairs: { name: 'MAIN STAIRS', at: [9.2, 7.9] },
  side_ramp: { name: 'SIDE RAMP', at: [-1, 10.5] },
  side_landing: { name: 'SIDE LANDING', at: [1, 14] },
  seal_terrace: { name: 'SEAL TERRACE', at: [5.9, 15] },
  bridge_1: { name: 'EASTERN GAP', at: [14.5, 12.5] },
  far_landing: { name: 'FAR LANDING', at: [18, 14.2] },
};

export function RouteMap({ data, activeEvent, onSelect }: {
  data: RouteMapData; activeEvent: number | null; onSelect: (id: number) => void;
}) {
  const id = useId().replaceAll(':', '');
  const activeMilestone = data.milestones.find(item => item.eventId === activeEvent);
  const expectedStart = data.expected.length > 0 ? project(data.expected[0]) : null;
  const expectedFirstTurn = data.expected.length > 1 ? project(data.expected[1]) : null;
  return <figure className="route-map">
    <div className="route-map-heading"><span className="eyebrow">The ruins / top view</span><span>Aligned with the game camera</span></div>
    <svg viewBox={`0 0 ${mapWidth} ${mapHeight}`} role="group" aria-labelledby={`${id}-title ${id}-description`}>
      <title id={`${id}-title`}>Player route and expected route on the ruin map</title>
      <desc id={`${id}-description`}>The overhead map uses the same forward and right directions as the game camera. Green arrows connect recorded player milestones. Dashed gold arrows show the selected proposal when its route is known. Select an event marker to highlight its evidence.</desc>
      <defs>
        <pattern id={`${id}-tiles`} width={routeMapTileSize} height={routeMapTileSize} patternUnits="userSpaceOnUse">
          <rect width={routeMapTileSize} height={routeMapTileSize} fill="#405244" />
          <path d={`M${routeMapTileSize} 0H0V${routeMapTileSize}`} fill="none" stroke="#71816b" strokeOpacity=".12" />
        </pattern>
        <pattern id={`${id}-water`} width="36" height="36" patternUnits="userSpaceOnUse">
          <path d="M4 24q7-4 14 0t14 0" stroke="#618d80" strokeOpacity=".07" fill="none" />
        </pattern>
      </defs>
      <rect width={mapWidth} height={mapHeight} rx="12" fill="#192f2c" />
      <rect width={mapWidth} height={mapHeight} fill={`url(#${id}-water)`} />
      <g role="group" aria-label="Route color legend" transform="translate(18 510)">
        <rect width="240" height="80" rx="8" fill="#14261f" stroke="#49634d" />
        <path d="M14 22h24" stroke="#b6dfaa" strokeWidth="3" strokeLinecap="round" />
        <text x="49" y="26" fill="#c6e9b9" fontSize="12" fontWeight="600">Green · Player route</text>
        <path d="M14 44h24" stroke="#f2cb78" strokeWidth="3" strokeDasharray="5 5" strokeLinecap="round" />
        <text x="49" y="48" fill="#f2d698" fontSize="12" fontWeight="600">Yellow · Expected route</text>
        <text x="14" y="67" fill="#a6b9a8" fontSize="10">Numbers = timeline events</text>
      </g>
      <g aria-hidden="true">
        <RegionTiles pattern={`url(#${id}-tiles)`} />
        {Array.from({ length: SCENARIO.rules.stairRisers }, (_, index) => {
          const z = 6 + index * 4 / SCENARIO.rules.stairRisers;
          const [x1, y1] = project([5, z]);
          const [x2, y2] = project([8, z]);
          return <line key={index} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#a9b294" strokeOpacity=".45" strokeWidth="3" />;
        })}
        {/* Small top-view vegetation keeps the map in the game's material palette. */}
        {([[.3, 14.5], [3.6, 14], [12.3, 14.3], [19.3, 10.7], [17, 11.2], [-.8, 2], [9.9, 3]] as const).map((point, index) => {
          const [x, y] = project(point);
          return <g key={index} transform={`translate(${x} ${y})`}><circle r="14" fill="#263f32" /><path d="M-12 3-7-11 7-14 15 0 5 12-9 11Z" fill="#5c7752" /><path d="M-7-11 7-14 3 1-12 3Z" fill="#7c925f" /></g>;
        })}
        {Object.values(labels).map(label => {
          const [x, y] = project(label.at);
          return <text key={label.name} x={x} y={y} className="route-map-region" textAnchor="middle">{label.name}</text>;
        })}
        <g transform={`translate(${project([1.5, 5.5]).join(' ')})`}>
          <path d="M-29-11v22M29-11v22M-29-8H29" stroke="#d4cfb1" strokeWidth="5" transform={`rotate(${routeMapRotation})`} />
          <text x="-21" y="-20" textAnchor="end" className="route-map-object">Side gate</text>
        </g>
        <g transform={`translate(${project([7.5, 4.5]).join(' ')})`}>
          <path d="M-9 5q4-4 4-12a5 5 0 0 1 10 0q0 8 4 12ZM-3 9h6" fill="#c7a353" stroke="#f0d48a" strokeWidth="2" />
          <text x="24" y="5" className="route-map-object">Bell</text>
        </g>
        <g transform={`translate(${project([9, 11]).join(' ')})`}>
          <path d="M-6 2-27-14-20 6-10 13M5 2 25-12 20 9 10 14" fill="#a65e47" />
          <ellipse rx="11" ry="16" fill="#c07c57" /><path d="M-5-12-9-22 0-17 9-22 6-10" fill="#dfb882" />
          <text x="28" y="6" className="route-map-object">Dragon</text>
        </g>
        <g transform={`translate(${project([10.5, 12.5]).join(' ')})`}>
          <circle r="19" fill="#887341" stroke="#dfc17c" /><path d="m0-10 9 10-9 10-9-10Z" fill="#e5c679" />
          <text x="28" y="6" className="route-map-object">Royal seal</text>
        </g>
      </g>
      <RouteStroke kind="expected" route={data.expected} selected={activeEvent === data.selectionEventId} />
      <RouteStroke kind="player" route={data.milestones.map(item => item.point)} />
      {expectedStart && <g aria-hidden="true" transform={`translate(${expectedStart.join(' ')})`}>
        <circle r="4" fill="#192f2c" stroke="#f2cb78" strokeWidth="2" />
        <text x="10" y="-7" className="route-map-note-label">Start</text>
      </g>}
      {expectedStart && expectedFirstTurn && <g aria-hidden="true"
        transform={`translate(${(expectedStart[0] + expectedFirstTurn[0]) / 2} ${(expectedStart[1] + expectedFirstTurn[1]) / 2})`}>
        <path d="M7 0h11" stroke="#f2cb78" strokeOpacity=".65" />
        <text x="23" y="4" className="route-map-note-label route-map-expected-label">Expected route</text>
      </g>}
      {data.milestones.map(item => {
        const [x, y] = project(item.point);
        return <g key={item.eventId} role="button" tabIndex={0} aria-label={`Event #${item.eventId}: ${item.detail}`} aria-pressed={activeEvent === item.eventId}
          className="route-map-pin" transform={`translate(${x} ${y})`} onClick={() => onSelect(item.eventId)}
          onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(item.eventId); } }}>
          <title>{item.detail}</title><circle className="route-map-pin-halo" r="20" /><circle r="12" fill="#b6dfaa" stroke="#213d2d" strokeWidth="2" />
          <text textAnchor="middle" dy="4" fill="#15281e" fontSize="11" fontWeight="700">{item.eventId}</text>
        </g>;
      })}
    </svg>
    <figcaption>{activeMilestone ? `Event #${activeMilestone.eventId} · ${activeMilestone.detail}` : 'Follow the arrows to the royal seal. Select a number to see its evidence.'}</figcaption>
  </figure>;
}
