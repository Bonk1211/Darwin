"""Pure elevation-aware navigation for authored region surfaces (ruin_v1 rules).

No I/O. Positions are metres, Y-up; only X/Z of inputs are used and returned Y values are
authoritative surface heights. Geometry model (mirrors Member 1's local scenario plan):

* Walkable support is the union of active regions; each region is a half-open [min, max) rectangle
  on the one-metre grid with height `height_at_z0 + grade_z * (z - z_min)`.
* The player is a disc of radius PLAYER_RADIUS_M. A position is *standable* when its centre lies on
  an active region and the disc overlaps no non-walkable grid cell, no solid footprint and no
  closed barrier segment (touching at exactly the radius is allowed).
* Motion is swept in substeps of at most SWEEP_STEP_M; every substep must be standable, must not
  climb more than MAX_GRADE per horizontal metre, and must not cross a closed barrier.
* Click paths use 4-neighbour BFS over grid cells (neighbour order +x, +z, -x, -z) between cell
  centres, so they never cut diagonal corners; the exact start and destination are kept.
"""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable

from app.contracts import Barrier, Navigation, NavigationPatch, Region, SolidFootprint

Vec3 = tuple[float, float, float]
CellXZ = tuple[int, int]

PLAYER_RADIUS_M = 0.22
MAX_GRADE = 0.5
SWEEP_STEP_M = 0.05
INTERACTION_REACH_M = 1.25
INTERACTION_MAX_DY_M = 0.5
_EPS = 1e-9
_GRADE_EPS = 1e-6
NEIGHBOUR_ORDER: tuple[CellXZ, ...] = ((1, 0), (0, 1), (-1, 0), (0, -1))


def _finite(*values: float) -> bool:
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values)


def cell_of(x: float, z: float) -> CellXZ:
    """Grid cell [floor(x), floor(z)] containing a point."""
    return math.floor(x), math.floor(z)


def cell_center(cell: CellXZ) -> tuple[float, float]:
    return cell[0] + 0.5, cell[1] + 0.5


def region_height(region: Region, z: float) -> float:
    return region.height_at_z0 + region.grade_z * (z - region.z[0])


def region_at(x: float, z: float, nav: Navigation) -> Region | None:
    """The active region whose half-open bounds contain (x, z), or None."""
    if not _finite(x, z):
        return None
    for region in nav.regions:
        if region.active and region.x[0] <= x < region.x[1] and region.z[0] <= z < region.z[1]:
            return region
    return None


def surface_height(x: float, z: float, nav: Navigation) -> float | None:
    """Walking height at (x, z), or None where there is no active walkable surface."""
    region = region_at(x, z, nav)
    return None if region is None else region_height(region, z)


def _point_rect_distance(x: float, z: float, x0: float, x1: float, z0: float, z1: float) -> float:
    dx = max(x0 - x, 0.0, x - x1)
    dz = max(z0 - z, 0.0, z - z1)
    return math.hypot(dx, dz)


def _point_segment_distance(x: float, z: float, a: tuple[float, float], b: tuple[float, float]) -> float:
    ax, az = a
    bx, bz = b
    vx, vz = bx - ax, bz - az
    length2 = vx * vx + vz * vz
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((x - ax) * vx + (z - az) * vz) / length2))
    return math.hypot(x - (ax + t * vx), z - (az + t * vz))


def _orientation(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _on_segment(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> bool:
    return min(p[0], r[0]) - _EPS <= q[0] <= max(p[0], r[0]) + _EPS and min(p[1], r[1]) - _EPS <= q[1] <= max(p[1], r[1]) + _EPS


def segments_intersect(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> bool:
    """True if closed segments ab and cd share any point (touching counts)."""
    o1, o2 = _orientation(a, b, c), _orientation(a, b, d)
    o3, o4 = _orientation(c, d, a), _orientation(c, d, b)
    if ((o1 > _EPS and o2 < -_EPS) or (o1 < -_EPS and o2 > _EPS)) and ((o3 > _EPS and o4 < -_EPS) or (o3 < -_EPS and o4 > _EPS)):
        return True
    return ((abs(o1) <= _EPS and _on_segment(a, c, b)) or (abs(o2) <= _EPS and _on_segment(a, d, b))
            or (abs(o3) <= _EPS and _on_segment(c, a, d)) or (abs(o4) <= _EPS and _on_segment(c, b, d)))


def _segment_crosses_rect_interior(a: tuple[float, float], b: tuple[float, float], rect: SolidFootprint) -> bool:
    """Liang-Barsky clip: does segment ab pass through the open interior of the rectangle?"""
    t0, t1 = 0.0, 1.0
    dx, dz = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - rect.x[0]), (dx, rect.x[1] - a[0]), (-dz, a[1] - rect.z[0]), (dz, rect.z[1] - a[1])):
        if abs(p) < _EPS:
            if q <= _EPS:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1 - _EPS:
            return False
    return True


def closed_barriers(nav: Navigation, ignore_ids: Iterable[str] = ()) -> list[Barrier]:
    ignored = set(ignore_ids)
    return [barrier for barrier in nav.barriers if not barrier.open and barrier.barrier_id not in ignored]


def _cell_walkable(cx: int, cz: int, nav: Navigation) -> bool:
    return region_at(cx + 0.5, cz + 0.5, nav) is not None


def is_standable(x: float, z: float, nav: Navigation, radius: float = PLAYER_RADIUS_M) -> bool:
    """Can the player disc rest at (x, z)? See module docstring for the clearance rules."""
    if not _finite(x, z) or region_at(x, z, nav) is None:
        return False
    limit = radius - _EPS
    for cx in range(math.floor(x - radius), math.floor(x + radius) + 1):
        for cz in range(math.floor(z - radius), math.floor(z + radius) + 1):
            if not _cell_walkable(cx, cz, nav) and _point_rect_distance(x, z, cx, cx + 1, cz, cz + 1) < limit:
                return False
    for footprint in nav.solid_footprints:
        if _point_rect_distance(x, z, footprint.x[0], footprint.x[1], footprint.z[0], footprint.z[1]) < limit:
            return False
    for barrier in closed_barriers(nav):
        if _point_segment_distance(x, z, barrier.segment[0], barrier.segment[1]) < limit:
            return False
    return True


def _crosses_closed_barrier(a: tuple[float, float], b: tuple[float, float], nav: Navigation, ignore_ids: Iterable[str] = ()) -> bool:
    return any(segments_intersect(a, b, barrier.segment[0], barrier.segment[1]) for barrier in closed_barriers(nav, ignore_ids))


def _step_ok(x0: float, z0: float, x1: float, z1: float, nav: Navigation) -> bool:
    """One short substep (<= SWEEP_STEP_M): target standable, gentle grade, no closed barrier crossed."""
    if not is_standable(x1, z1, nav):
        return False
    h0, h1 = surface_height(x0, z0, nav), surface_height(x1, z1, nav)
    if h0 is None or h1 is None:
        return False
    if abs(h1 - h0) > MAX_GRADE * math.hypot(x1 - x0, z1 - z0) + _GRADE_EPS:
        return False
    return not _crosses_closed_barrier((x0, z0), (x1, z1), nav)


def can_traverse(a: Vec3, b: Vec3, nav: Navigation) -> bool:
    """Can the player walk the straight X/Z segment a -> b? Both directions are symmetric."""
    if not _finite(a[0], a[2], b[0], b[2]) or not is_standable(a[0], a[2], nav) or not is_standable(b[0], b[2], nav):
        return False
    if _crosses_closed_barrier((a[0], a[2]), (b[0], b[2]), nav):
        return False
    distance = math.hypot(b[0] - a[0], b[2] - a[2])
    steps = max(1, math.ceil(distance / SWEEP_STEP_M - _EPS))
    px, pz = a[0], a[2]
    for index in range(1, steps + 1):
        t = index / steps
        nx, nz = a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t
        if not _step_ok(px, pz, nx, nz, nav):
            return False
        px, pz = nx, nz
    return True


def _with_height(x: float, z: float, nav: Navigation) -> Vec3:
    height = surface_height(x, z, nav)
    if height is None:
        raise ValueError(f'No surface at ({x}, {z}).')
    return (x, height, z)


def _graph_nodes(nav: Navigation) -> set[CellXZ]:
    nodes: set[CellXZ] = set()
    for region in nav.regions:
        if not region.active:
            continue
        for cx in range(int(region.x[0]), int(region.x[1])):
            for cz in range(int(region.z[0]), int(region.z[1])):
                center = cell_center((cx, cz))
                if is_standable(center[0], center[1], nav):
                    nodes.add((cx, cz))
    return nodes


def _bfs_cells(start: CellXZ, goal: CellXZ, nav: Navigation) -> list[CellXZ] | None:
    nodes = _graph_nodes(nav)
    if start not in nodes or goal not in nodes:
        return None
    parents: dict[CellXZ, CellXZ | None] = {start: None}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell == goal:
            path = [cell]
            while parents[path[-1]] is not None:
                path.append(parents[path[-1]])
            return path[::-1]
        a = cell_center(cell)
        for dx, dz in NEIGHBOUR_ORDER:
            nxt = (cell[0] + dx, cell[1] + dz)
            if nxt in parents or nxt not in nodes:
                continue
            b = cell_center(nxt)
            if can_traverse((a[0], 0.0, a[1]), (b[0], 0.0, b[1]), nav):
                parents[nxt] = cell
                queue.append(nxt)
    return None


def find_path(a: Vec3, b: Vec3, nav: Navigation) -> list[Vec3] | None:
    """Waypoints [start, ...cell centres..., destination] with surface heights, or None.

    Uses 4-neighbour BFS over cell centres (order +x, +z, -x, -z). The first/last cell centre is
    dropped when the direct leg is traversable; interior centres are always kept, so routes never
    cut a diagonal corner. Every returned leg satisfies `can_traverse`.
    """
    if not _finite(a[0], a[2], b[0], b[2]) or not is_standable(a[0], a[2], nav) or not is_standable(b[0], b[2], nav):
        return None
    start, goal = (a[0], a[2]), (b[0], b[2])
    cells = _bfs_cells(cell_of(*start), cell_of(*goal), nav)
    if cells is None:
        return None
    points = [start] + [cell_center(cell) for cell in cells] + [goal]
    # Remove consecutive duplicates (start or goal exactly at a cell centre).
    deduped = [points[0]]
    for point in points[1:]:
        if point != deduped[-1]:
            deduped.append(point)
    points = deduped

    def leg(p: tuple[float, float], q: tuple[float, float]) -> bool:
        return can_traverse((p[0], 0.0, p[1]), (q[0], 0.0, q[1]), nav)

    first_center = cell_center(cells[0])
    if len(points) >= 3 and points[1] == first_center and points[1] != goal and leg(points[0], points[2]):
        points.pop(1)
    last_center = cell_center(cells[-1])
    if len(points) >= 3 and points[-2] == last_center and points[-2] != start and leg(points[-3], points[-1]):
        points.pop(-2)
    if len(points) == 1:
        points.append(points[0])
    if not all(leg(p, q) for p, q in zip(points, points[1:])):
        return None
    return [_with_height(x, z, nav) for x, z in points]


def reachable(a: Vec3, b: Vec3, nav: Navigation) -> bool:
    """Is there a walkable route from a to b under the current navigation?"""
    return find_path(a, b, nav) is not None


def sweep_move(p: Vec3, dx: float, dz: float, nav: Navigation) -> Vec3:
    """Move the player by displacement (dx, dz) metres in substeps <= SWEEP_STEP_M.

    Each substep tries the full step, then X only, then Z only (sliding along blockers); motion stops
    at the first substep where none is valid. An invalid start or nonfinite input returns `p` unchanged.
    """
    if not _finite(p[0], p[2], dx, dz) or not is_standable(p[0], p[2], nav):
        return p
    distance = math.hypot(dx, dz)
    x, z = p[0], p[2]
    if distance > 0:
        steps = math.ceil(distance / SWEEP_STEP_M - _EPS)
        sx, sz = dx / steps, dz / steps
        for _ in range(steps):
            for tx, tz in ((x + sx, z + sz), (x + sx, z), (x, z + sz)):
                if (tx, tz) != (x, z) and _step_ok(x, z, tx, tz, nav):
                    x, z = tx, tz
                    break
            else:
                break
    return _with_height(x, z, nav)


def segment_clear(a: Vec3, b: Vec3, nav: Navigation, *, ignore_footprint_ids: Iterable[str] = (), ignore_barrier_ids: Iterable[str] = ()) -> bool:
    """Is the X/Z reach segment a -> b unobstructed? It must stay over active walkable surface,
    cross no closed barrier and pass through no solid footprint (except ignored ones, e.g. the
    target's own footprint)."""
    if not _finite(a[0], a[2], b[0], b[2]):
        return False
    a2, b2 = (a[0], a[2]), (b[0], b[2])
    if _crosses_closed_barrier(a2, b2, nav, ignore_barrier_ids):
        return False
    ignored = set(ignore_footprint_ids)
    if any(_segment_crosses_rect_interior(a2, b2, fp) for fp in nav.solid_footprints if fp.footprint_id not in ignored):
        return False
    steps = max(1, math.ceil(math.hypot(b2[0] - a2[0], b2[1] - a2[1]) / SWEEP_STEP_M - _EPS))
    return all(region_at(a2[0] + (b2[0] - a2[0]) * i / steps, a2[1] + (b2[1] - a2[1]) * i / steps, nav) is not None
               for i in range(steps + 1))


def within_reach(player: Vec3, target: Vec3, nav: Navigation, *, ignore_footprint_ids: Iterable[str] = (),
                 ignore_barrier_ids: Iterable[str] = (), reach: float = INTERACTION_REACH_M,
                 max_dy: float = INTERACTION_MAX_DY_M) -> bool:
    """Interaction reach: 3D distance <= reach, |dy| <= max_dy and a clear reach segment."""
    if not _finite(*player, *target):
        return False
    if math.dist(player, target) > reach + _EPS or abs(player[1] - target[1]) > max_dy + _EPS:
        return False
    return segment_clear(player, target, nav, ignore_footprint_ids=ignore_footprint_ids, ignore_barrier_ids=ignore_barrier_ids)


def apply_patch(nav: Navigation, patch: NavigationPatch) -> Navigation:
    """Return a new Navigation with the patch applied. Raises ValueError for unknown or non-reserved IDs."""
    regions = {region.region_id: region for region in nav.regions}
    barriers = {barrier.barrier_id: barrier for barrier in nav.barriers}
    for region_id in patch.activate_region_ids:
        region = regions.get(region_id)
        if region is None or not region.requires_bridge:
            raise ValueError(f'Patch cannot activate region {region_id}.')
    for update in patch.barrier_updates:
        if update.barrier_id not in barriers:
            raise ValueError(f'Patch references unknown barrier {update.barrier_id}.')
    updates = {update.barrier_id: update.open for update in patch.barrier_updates}
    return Navigation(
        regions=[r.model_copy(update={'active': True}) if r.region_id in patch.activate_region_ids else r.model_copy() for r in nav.regions],
        solid_footprints=[f.model_copy() for f in nav.solid_footprints],
        barriers=[b.model_copy(update={'open': updates[b.barrier_id]}) if b.barrier_id in updates else b.model_copy() for b in nav.barriers],
    )


def set_barrier(nav: Navigation, barrier_id: str, open_: bool) -> Navigation:
    """Return a new Navigation with one barrier opened or closed."""
    return apply_patch(nav, NavigationPatch(activate_region_ids=[], barrier_updates=[{'barrier_id': barrier_id, 'open': open_}]))


def set_regions_active(nav: Navigation, region_ids: Iterable[str]) -> Navigation:
    """Return a new Navigation with reserved regions activated."""
    return apply_patch(nav, NavigationPatch(activate_region_ids=list(region_ids), barrier_updates=[]))
