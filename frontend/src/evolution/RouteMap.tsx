import { useId } from 'react';
import { SCENARIO } from '../game/local/scenario';
import type { buildRouteMap, MapPoint } from './routeMapData';

type RouteMapData = ReturnType<typeof buildRouteMap>;
const project = ([x, z]: MapPoint): MapPoint => [62 + x * 29, 515 - z * 29];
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
  side_ramp: { name: 'SIDE RAMP', at: [1.5, 7] },
  side_landing: { name: 'SIDE LANDING', at: [1.7, 12.5] },
  seal_terrace: { name: 'SEAL TERRACE', at: [8.5, 14.2] },
  bridge_1: { name: 'EASTERN GAP', at: [14.5, 9.2] },
  far_landing: { name: 'FAR LANDING', at: [18, 14.2] },
};

export function RouteMap({ data, activeEvent, onSelect }: {
  data: RouteMapData; activeEvent: number | null; onSelect: (id: number) => void;
}) {
  const id = useId().replaceAll(':', '');
  const activeMilestone = data.milestones.find(item => item.eventId === activeEvent);
  return <figure className="route-map">
    <div className="route-map-heading"><span className="eyebrow">The ruins / top view</span><span>Recorded route comparison</span></div>
    <svg viewBox="0 0 710 565" role="group" aria-labelledby={`${id}-title ${id}-description`}>
      <title id={`${id}-title`}>Player route and expected route on the ruin map</title>
      <desc id={`${id}-description`}>Sage arrows connect recorded player milestones through the side gate and ramp. Dashed gold arrows illustrate the selected proposal when its route is known. Event markers can be selected to highlight their evidence.</desc>
      <defs>
        <pattern id={`${id}-tiles`} width="29" height="29" patternUnits="userSpaceOnUse" x="62" y="80">
          <rect width="29" height="29" fill="#405244" /><path d="M29 0H0V29" fill="none" stroke="#71816b" strokeOpacity=".12" />
        </pattern>
        <pattern id={`${id}-water`} width="36" height="36" patternUnits="userSpaceOnUse">
          <path d="M4 24q7-4 14 0t14 0" stroke="#618d80" strokeOpacity=".07" fill="none" />
        </pattern>
      </defs>
      <rect x="0" y="0" width="710" height="565" rx="12" fill="#192f2c" />
      <rect width="710" height="565" fill={`url(#${id}-water)`} />
      <g role="group" aria-label="Route color legend" transform="translate(452 464)">
        <rect width="240" height="80" rx="8" fill="#14261f" stroke="#49634d" />
        <path d="M14 22h24" stroke="#b6dfaa" strokeWidth="3" strokeLinecap="round" />
        <text x="49" y="26" fill="#c6e9b9" fontSize="12" fontWeight="600">Green · Player route</text>
        <path d="M14 44h24" stroke="#f2cb78" strokeWidth="3" strokeDasharray="5 5" strokeLinecap="round" />
        <text x="49" y="48" fill="#f2d698" fontSize="12" fontWeight="600">Yellow · Expected route</text>
        <text x="14" y="67" fill="#a6b9a8" fontSize="10">Numbers = timeline events</text>
      </g>
      <g aria-hidden="true">
        {SCENARIO.regions.filter(region => !region.requiresBridge).map(region => {
          const [x, y] = project([region.x[0], region.z[1]]);
          return <rect key={region.id} x={x - 8} y={y + 2} width={(region.x[1] - region.x[0]) * 29 + 16}
            height={(region.z[1] - region.z[0]) * 29 + 16} rx="6" fill="#30463a" stroke="#61755b" strokeWidth="2" />;
        })}
        {SCENARIO.regions.map(region => {
          const [x, y] = project([region.x[0], region.z[1]]);
          return <rect key={region.id} data-region={region.id} x={x} y={y} width={(region.x[1] - region.x[0]) * 29}
            height={(region.z[1] - region.z[0]) * 29} rx="2"
            fill={region.requiresBridge ? '#213d36' : `url(#${id}-tiles)`}
            stroke={region.requiresBridge ? '#708572' : '#8b987d'} strokeWidth="1.5" strokeDasharray={region.requiresBridge ? '5 6' : undefined} />;
        })}
        {Array.from({ length: 8 }, (_, index) => {
          const [x, y] = project([5, 6 + index * .5]);
          return <path key={index} d={`M${x} ${y}h87`} stroke="#a9b294" strokeOpacity=".45" strokeWidth="3" />;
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
          <path d="M-29-11v22M29-11v22M-29-8H29" stroke="#d4cfb1" strokeWidth="5" />
          <text x="-12" y="35" textAnchor="middle" className="route-map-object">Side gate</text>
        </g>
        <g transform={`translate(${project([7.5, 4.5]).join(' ')})`}>
          <path d="M-9 5q4-4 4-12a5 5 0 0 1 10 0q0 8 4 12ZM-3 9h6" fill="#c7a353" stroke="#f0d48a" strokeWidth="2" />
          <text x="24" y="5" className="route-map-object">Bell</text>
        </g>
        <g transform={`translate(${project([9, 11]).join(' ')})`}>
          <path d="M-6 2-27-14-20 6-10 13M5 2 25-12 20 9 10 14" fill="#a65e47" />
          <ellipse rx="11" ry="16" fill="#c07c57" /><path d="M-5-12-9-22 0-17 9-22 6-10" fill="#dfb882" />
          <text y="36" textAnchor="middle" className="route-map-object">Dragon</text>
        </g>
        <g transform={`translate(${project([10.5, 12.5]).join(' ')})`}>
          <circle r="19" fill="#887341" stroke="#dfc17c" /><path d="m0-10 9 10-9 10-9-10Z" fill="#e5c679" />
          <text x="28" y="-12" className="route-map-object">Royal seal</text>
        </g>
      </g>
      <RouteStroke kind="expected" route={data.expected} selected={activeEvent === data.selectionEventId} />
      <RouteStroke kind="player" route={data.milestones.map(item => item.point)} />
      <g aria-hidden="true" className="route-map-callouts">
        {data.milestones.some(item => item.point[0] < 3 && item.point[1] >= 8) && <g>
          <path d="M117 260h17" stroke="#b6dfaa" strokeOpacity=".6" />
          <text x="142" y="258" fill="#c6e9b9">Player</text><text x="142" y="274" fill="#c6e9b9">route</text>
        </g>}
        {data.expected.length > 0 && <>
          <path d="M266 329h46" stroke="#f2cb78" strokeOpacity=".6" />
          <text x="322" y="333" fill="#f2d698">Expected route</text>
          <text x="322" y="350" className="route-map-callout-note">Bell + main stairs</text>
          <circle cx={project(data.expected[0])[0]} cy={project(data.expected[0])[1]} r="4" fill="#192f2c" stroke="#f2cb78" strokeWidth="2" />
          <text x={project(data.expected[0])[0]} y={project(data.expected[0])[1] + 23} textAnchor="middle" className="route-map-callout-note">Start</text>
        </>}
      </g>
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
