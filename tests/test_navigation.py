import math
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app import navigation as nav_lib
from app.contracts import NavigationPatch, Objective, WorldSnapshot
from app.destinations import reachable_destinations
from app.navigation import (
    can_traverse, find_path, is_standable, reachable, region_at, set_barrier, set_regions_active, surface_height,
    sweep_move, within_reach,
)
from app.scenario import (
    BRIDGE_DECK, FAR_LANDING, GATE_BARRIER, GUARD_BARRIER, SCENARIO, SEAL_PLINTH, initial_state, validate_scenario,
)
from app.state import WorldState, to_snapshot

NAV = SCENARIO.navigation
SPAWN = SCENARIO.spawn
SEAL_SIDE = (11.5, 2.0, 12.5)  # use position beside the seal plinth
FAR = (18.5, 2.0, 12.5)
NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
GATE_OPEN = set_barrier(NAV, GATE_BARRIER, True)
GUARD_OPEN = set_barrier(NAV, GUARD_BARRIER, True)
BRIDGE = set_regions_active(NAV, [BRIDGE_DECK, FAR_LANDING])


def test_authored_scenario_is_valid():
    assert validate_scenario() == []


def test_validator_reports_broken_scenarios():
    bad_spawn = SCENARIO.model_copy(update={'spawn': (7.5, 0.0, 4.5)})  # inside the bell base
    assert any('Spawn' in problem for problem in validate_scenario(bad_spawn))
    regions = [r.model_copy(update={'height_at_z0': 1.0}) if r.region_id == 'side_landing' else r for r in NAV.regions]
    cliff = SCENARIO.model_copy(update={'navigation': NAV.model_copy(update={'regions': regions})})
    assert any('discontinuity' in problem for problem in validate_scenario(cliff))


@pytest.mark.parametrize(('x', 'z', 'height'), [
    (6.5, 8, 1.0), (6.5, 10, 2.0), (6.5, 6, 0.0), (6.5, 9.5, 1.75), (1.5, 8, 1.0), (4.5, 2.5, 0.0), (2.5, 11, 2.0),
    (3.5, 8, None), (9.5, 3, None), (8.5, 8, None), (14.5, 12.5, None), (18.5, 12.5, None), (20, 12, None),
    (float('nan'), 1, None), (float('inf'), 1, None),
])
def test_surface_heights_follow_ramps_and_regions(x, z, height):
    assert surface_height(x, z, NAV) == height


def test_reserved_regions_only_support_movement_when_active():
    assert surface_height(14.5, 12.5, NAV) is None and surface_height(18.5, 12.5, NAV) is None
    assert surface_height(14.5, 12.5, BRIDGE) == 2.0 and surface_height(18.5, 12.5, BRIDGE) == 2.0
    open_all = set_barrier(GATE_OPEN, GUARD_BARRIER, True)
    assert not reachable(SEAL_SIDE, FAR, open_all)
    assert reachable(SEAL_SIDE, FAR, set_regions_active(open_all, [BRIDGE_DECK, FAR_LANDING]))
    assert find_path(SEAL_SIDE, FAR, NAV) is None


@pytest.mark.parametrize(('a', 'b', 'barrier'), [
    ((1.5, 0.0, 5.5), (1.5, 0.5, 7.0), GATE_BARRIER),
    ((6.5, 1.75, 9.5), (6.5, 2.0, 10.5), GUARD_BARRIER),
])
def test_closed_barriers_block_both_directions(a, b, barrier):
    assert not can_traverse(a, b, NAV) and not can_traverse(b, a, NAV)
    opened = set_barrier(NAV, barrier, True)
    assert can_traverse(a, b, opened) and can_traverse(b, a, opened)
    # Swept motion from either side stops short of the barrier.
    edge_z = 6.0 if barrier == GATE_BARRIER else 10.0
    assert sweep_move(a, 0, 3, NAV)[2] <= edge_z - nav_lib.PLAYER_RADIUS_M + 1e-9
    assert sweep_move(b, 0, -3, NAV)[2] >= edge_z + nav_lib.PLAYER_RADIUS_M - 1e-9
    assert sweep_move(a, 0, 3, opened)[2] > edge_z and sweep_move(b, 0, -3, opened)[2] < edge_z


def test_player_disc_cannot_overlap_a_closed_barrier():
    assert not is_standable(1.5, 5.9, NAV) and is_standable(1.5, 5.9, GATE_OPEN)
    assert not is_standable(6.5, 10.1, NAV) and is_standable(6.5, 10.1, GUARD_OPEN)


def test_seal_requires_gate_or_distraction():
    assert find_path(SPAWN, SEAL_SIDE, NAV) is None
    assert not reachable(SPAWN, SEAL_SIDE, NAV)
    via_gate = find_path(SPAWN, SEAL_SIDE, GATE_OPEN)
    assert via_gate is not None
    regions = {region_at(x, z, GATE_OPEN).region_id for x, _, z in via_gate}
    assert {'side_ramp', 'side_landing'} <= regions and 'main_stairs' not in regions
    assert reachable(SPAWN, SEAL_SIDE, GUARD_OPEN)
    via_stairs = find_path(SPAWN, SEAL_SIDE, GUARD_OPEN)
    assert 'main_stairs' in {region_at(x, z, GUARD_OPEN).region_id for x, _, z in via_stairs}


@pytest.mark.parametrize('nav', [GATE_OPEN, GUARD_OPEN])
def test_paths_are_valid_four_neighbour_routes(nav):
    path = find_path(SPAWN, SEAL_SIDE, nav)
    assert path[0] == SPAWN and path[-1] == SEAL_SIDE
    assert all(y == surface_height(x, z, nav) for x, y, z in path)
    assert all(can_traverse(a, b, nav) for a, b in zip(path, path[1:]))
    for a, b in zip(path[1:-2], path[2:-1]):  # interior legs join adjacent cell centres
        assert abs(a[0] - b[0]) + abs(a[2] - b[2]) == pytest.approx(1.0)
    assert find_path(SPAWN, SEAL_SIDE, nav) == path  # deterministic


def test_director_destinations_respect_barriers_footprints_and_bridge_activation():
    state = initial_state('s1', 'b1', NOW)
    closed = reachable_destinations(state)
    assert 'seal_terrace' not in closed and FAR_LANDING not in closed

    state.player_position = (9.5, 2.0, 12.5)
    state.navigation = GATE_OPEN
    destinations = reachable_destinations(state)
    assert 'seal_terrace' in destinations
    assert (10, 12) not in {d.cell for d in destinations.values()}  # seal plinth
    socket = SCENARIO.sockets[0]
    assert destinations[FAR_LANDING].cell == socket.arrival_cell
    assert destinations[FAR_LANDING].requires_bridge_socket == socket.socket_id
    assert not reachable(state.player_position, FAR, state.navigation)
    bridge_nav = set_regions_active(state.navigation, socket.activates_region_ids)
    for dest in destinations.values():
        nav = bridge_nav if dest.requires_bridge_socket else state.navigation
        x, z = nav_lib.cell_center(dest.cell)
        assert region_at(x, z, nav).region_id == dest.region_id
        assert find_path(state.player_position, (x, surface_height(x, z, nav), z), nav)

    state.navigation = bridge_nav
    assert reachable_destinations(state)[FAR_LANDING].requires_bridge_socket is None
    state.player_position = FAR
    assert FAR_LANDING not in reachable_destinations(state)


def test_director_retains_only_reachable_unfinished_objective_targets():
    state = initial_state('s1', 'b1', NOW)
    state.player_position = SEAL_SIDE
    state.active_objective = Objective(
        objective_id='old_goal', description='Go to a spot on the terrace.',
        all_of=[{'type': 'at_cell', 'parameters': {'entity_id': state.player_id, 'cell': [9, 12]}}])
    assert reachable_destinations(state)['current_objective_0'].cell == (9, 12)

    state.completed_objective_ids = ['old_goal']
    assert 'current_objective_0' not in reachable_destinations(state)
    state.completed_objective_ids = []
    state.player_position = (9.5, 2.0, 12.5)
    assert 'current_objective_0' not in reachable_destinations(state)
    state.player_position = SPAWN  # the saved terrace target is behind the closed barriers
    assert 'current_objective_0' not in reachable_destinations(state)


def test_bfs_tie_break_prefers_positive_x_first():
    assert find_path(SPAWN, (5.5, 0.0, 3.5), NAV) == [SPAWN, (5.5, 0.0, 2.5), (5.5, 0.0, 3.5)]


def test_diagonal_corner_shortcuts_are_refused():
    # Ramp top (cell 2,9) to side landing (cell 3,10): the straight diagonal clips the void corner at (3, 10).
    a, b = (2.5, 1.75, 9.5), (3.5, 2.0, 10.5)
    assert not can_traverse(a, b, NAV)
    assert find_path(a, b, NAV) == [a, (2.5, 2.0, 10.5), b]
    # Swept diagonal input slides around the corner but never leaves valid support.
    p = a
    for _ in range(60):
        p = sweep_move(p, 0.03, 0.03, NAV)
        assert is_standable(p[0], p[2], NAV)
        if p[2] < 10:  # still on the ramp: the disc stays clear of the void at x >= 3
            assert p[0] <= 3 - nav_lib.PLAYER_RADIUS_M + 1e-9
    assert p[0] > 3 and p[2] > 10  # it reached the landing by sliding, not by cutting the corner


def test_member_one_navigation_cases():
    assert can_traverse((2.8, 1, 8), (3.2, 1, 8), NAV) is False
    assert sweep_move((1.5, 0, 5.5), 0, 2, NAV)[2] < 6
    end = sweep_move((2.7, 1.95, 9.9), 0.4, 0, NAV)
    assert is_standable(end[0], end[2], NAV) and end[0] <= 3 - nav_lib.PLAYER_RADIUS_M + 1e-9
    for destination in ((float('nan'), 0, 2.5), (3.5, 0, 8.0), (25, 0, 2), (7.5, 0, 4.5)):
        assert find_path(SPAWN, destination, NAV) is None


@pytest.mark.parametrize(('start', 'direction'), [
    ((4.5, 0.0, 2.5), (0, 1)), ((4.5, 0.0, 2.5), (1, 1)), ((7.5, 0.0, 3.5), (0, 1)), ((6.5, 0.0, 4.5), (1, 0)),
    ((6.5, 0.0, 5.5), (-1, 1)), ((2.5, 1.0, 8.0), (1, 0)), ((7.5, 1.0, 8.0), (1, 0.3)), ((11.5, 2.0, 12.5), (-1, 0)),
    ((11.5, 2.0, 11.0), (-1, 0)), ((12.5, 2.0, 12.5), (1, 0)), ((5.5, 2.0, 14.5), (0, 1)), ((0.5, 0.0, 0.5), (-1, -1)),
])
def test_sweep_never_crosses_walls_footprints_or_barriers(start, direction):
    p = start
    assert is_standable(p[0], p[2], NAV)
    length = math.hypot(*direction)
    for _ in range(120):
        q = sweep_move(p, direction[0] / length * 0.04, direction[1] / length * 0.04, NAV)
        assert is_standable(q[0], q[2], NAV)
        assert q[1] == surface_height(q[0], q[2], NAV)
        assert math.hypot(q[0] - p[0], q[2] - p[2]) <= 0.04 + 1e-9
        p = q
    for footprint in NAV.solid_footprints:
        assert nav_lib._point_rect_distance(p[0], p[2], *footprint.x, *footprint.z) >= nav_lib.PLAYER_RADIUS_M - 1e-9


def test_sweep_rejects_invalid_input():
    assert sweep_move((3.5, 0.0, 8.0), 1, 0, NAV) == (3.5, 0.0, 8.0)
    assert sweep_move(SPAWN, float('nan'), 0, NAV) == SPAWN
    assert sweep_move(SPAWN, 0, 0, NAV) == SPAWN


def test_interaction_reach_requires_clear_segment():
    seal = (10.5, 2.0, 12.5)
    assert not within_reach(SEAL_SIDE, seal, NAV)  # its own plinth is in the way unless ignored
    assert within_reach(SEAL_SIDE, seal, NAV, ignore_footprint_ids=[SEAL_PLINTH])
    assert not within_reach((12.5, 2.0, 12.5), seal, NAV, ignore_footprint_ids=[SEAL_PLINTH])  # 2 m away
    behind_gate = (1.5, 0.25, 6.5)
    assert not within_reach((1.5, 0.0, 5.7), behind_gate, NAV)
    assert within_reach((1.5, 0.0, 5.7), behind_gate, GATE_OPEN)
    assert within_reach((1.5, 0.0, 5.7), behind_gate, NAV, ignore_barrier_ids=[GATE_BARRIER])
    assert not within_reach((6.5, 0.0, 5.5), (6.5, 0.6, 5.9), NAV)  # height difference > 0.5 m
    assert within_reach((1.5, 0.0, 4.5), (1.5, 0.0, 5.5), NAV)  # gate mechanism from the courtyard


def test_patches_only_activate_reserved_regions():
    with pytest.raises(ValueError):
        nav_lib.apply_patch(NAV, NavigationPatch(activate_region_ids=['courtyard'], barrier_updates=[]))
    with pytest.raises(ValueError):
        nav_lib.apply_patch(NAV, NavigationPatch(activate_region_ids=[], barrier_updates=[{'barrier_id': 'missing', 'open': True}]))
    assert not any(r.active for r in NAV.regions if r.requires_bridge)  # authored data untouched


def test_initial_state_matches_authored_scenario():
    state = initial_state('session_1', 'branch_1', NOW)
    assert state.player_position == (4.5, 0.0, 2.5) and state.inventory == [] and state.movement is None
    assert state.revision == state.movement_seq == state.last_input_seq == 0
    assert state.facts == {
        'dragon.freed': False,
        'dragon.alive': True, 'dragon.can_hear': True, 'dragon.distracted': False, 'dragon.alert': False,
        'gate.open': False, 'seal.owner': SEAL_PLINTH, 'route.side_entered': False, 'bridge.active': False,
        'player.region': 'courtyard',
    }
    assert state.active_objective.description == 'Retrieve the royal seal'
    assert state.active_objective.all_of[0].parameters.model_dump() == {'owner_id': 'player_1', 'item_id': 'seal_1'}
    assert {e.entity_id for e in state.entities} == {'dragon_1', 'bell_1', 'gate_1', 'seal_1'}
    assert WorldState.model_validate_json(state.model_dump_json()) == state
    state.entities[0].position = (0.0, 0.0, 0.0)
    state.navigation.barriers[0].open = True
    assert SCENARIO.entities[0].position != (0.0, 0.0, 0.0) and not SCENARIO.navigation.barriers[0].open
    for bad in (('', 'b', NOW), ('s', 'b', datetime(2026, 12, 5))):
        with pytest.raises(ValidationError):
            initial_state(*bad)


def test_snapshot_projection():
    state = initial_state('session_1', 'branch_1', NOW)
    snapshot = to_snapshot(state, last_event_id=0, scene_summaries=[], generation_summaries=[])
    assert isinstance(snapshot, WorldSnapshot) and snapshot.contract_version == 3
    assert snapshot.player.cell == (4, 2) and snapshot.player.region_id == 'courtyard'
    assert snapshot.simulated_at == NOW and snapshot.scenario_id == 'ruin_v1'
    WorldSnapshot.model_validate_json(snapshot.model_dump_json())
    moved = state.model_copy(update={'player_position': (11.5, 2.0, 12.5)})
    assert to_snapshot(moved, last_event_id=3, scene_summaries=[], generation_summaries=[]).player.region_id == 'seal_terrace'
    with pytest.raises(ValueError):
        to_snapshot(state.model_copy(update={'player_position': (3.5, 0.0, 8.0)}), last_event_id=0, scene_summaries=[], generation_summaries=[])
