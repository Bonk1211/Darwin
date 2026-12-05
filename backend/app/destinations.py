"""Named Director destinations grounded in the live movement graph."""

from app import navigation
from app.contracts import Contract, Navigation, Region
from app.scenario import SCENARIO, Scenario
from app.state import WorldState


class ReachableDestination(Contract):
    region_id: str
    cell: tuple[int, int]
    requires_bridge_socket: str | None = None


def _region_landmark(region: Region, nav: Navigation) -> tuple[int, int] | None:
    """Choose a standable cell near the middle of the region, avoiding scenery footprints."""
    mid_x = sum(region.x) / 2
    mid_z = sum(region.z) / 2
    cells = ((x, z) for x in range(int(region.x[0]), int(region.x[1]))
             for z in range(int(region.z[0]), int(region.z[1]))
             if navigation.is_standable(x + .5, z + .5, nav))
    return min(cells, key=lambda c: (c[0] + .5 - mid_x) ** 2 + (c[1] + .5 - mid_z) ** 2, default=None)


def _destination(start: navigation.Vec3, cell: tuple[int, int], nav: Navigation,
                 socket_id: str | None = None) -> ReachableDestination | None:
    if cell == navigation.cell_of(start[0], start[2]):
        return None
    x, z = navigation.cell_center(cell)
    region = navigation.region_at(x, z, nav)
    if region and navigation.reachable(start, (x, navigation.region_height(region, z), z), nav):
        return ReachableDestination(region_id=region.region_id, cell=cell, requires_bridge_socket=socket_id)
    return None


def reachable_destinations(state: WorldState, scenario: Scenario = SCENARIO) -> dict[str, ReachableDestination]:
    """Offer verified region landmarks, socket arrivals and any unfinished movement objective."""
    destinations = {}
    start = state.player_position
    landings = {socket.landing_region_id: socket for socket in scenario.sockets}
    for region in state.navigation.regions:
        nav = state.navigation
        socket = landings.get(region.region_id)
        required_socket = None
        if not region.active:
            if socket is None or any(entity.entity_id == socket.entity_id for entity in state.entities):
                continue
            nav = navigation.set_regions_active(nav, socket.activates_region_ids)
            required_socket = socket.socket_id
        cell = socket.arrival_cell if socket else _region_landmark(region, nav)
        if cell is not None and (target := _destination(start, cell, nav, required_socket)):
            destinations[target.region_id] = target

    objective = state.active_objective
    if objective and objective.objective_id not in state.completed_objective_ids:
        for i, predicate in enumerate(objective.all_of):
            if predicate.type != 'at_cell' or predicate.parameters.entity_id != state.player_id:
                continue
            cell = tuple(predicate.parameters.cell)
            if any(target.cell == cell for target in destinations.values()):
                continue
            if target := _destination(start, cell, state.navigation):
                destinations[f'current_objective_{i}'] = target
    return destinations
