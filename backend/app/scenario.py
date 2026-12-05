"""Authored `ruin_v1` scenario, mirroring Member 1's local scenario plan exactly.

Pure data plus validation; no I/O. SCENARIO is frozen at the top level; `initial_state` always
returns deep copies so callers can never mutate the authored data through a session.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app import navigation as nav_lib
from app.contracts import (
    Barrier, Entity, FACT_TYPES, Facts, Navigation, Objective, Region, SolidFootprint, Vec3, validate_fact,
)
from app.state import STATE_VERSION, WorldState

SCENARIO_ID = 'ruin_v1'

# Stable authored IDs.
PLAYER_ID = 'player_1'
DRAGON_ID = 'dragon_1'
BELL_ID = 'bell_1'
SHACKLE_ID = 'guardian_shackle'
RELEASE_ID = 'release_guardian'
SHACKLE_POSITION = (8.5, 2.0, 12.5)
INSPECT_WITH_SEAL = 'ms_guardian_inspected_with_seal'
GATE_ID = 'gate_1'
SEAL_ID = 'seal_1'
BRIDGE_ID = 'bridge_1'  # reserved socket; becomes an entity only when a bridge continuation activates

COURTYARD = 'courtyard'
MAIN_STAIRS = 'main_stairs'
SIDE_RAMP = 'side_ramp'
SIDE_LANDING = 'side_landing'
SEAL_TERRACE = 'seal_terrace'
BRIDGE_DECK = 'bridge_deck'
FAR_LANDING = 'far_landing'

BELL_BASE = 'bell_base'
SEAL_PLINTH = 'seal_plinth'
DRAGON_BODY = 'dragon_body'

GATE_BARRIER = 'gate_edge'
GUARD_BARRIER = 'guard_edge'

# Interaction IDs follow `{type}_{entity_id}`.
RING_BELL = 'ring_bell_1'
TOGGLE_GATE = 'toggle_gate_1'
PICKUP_SEAL = 'pickup_seal_1'
INSPECT_BELL = 'inspect_bell_1'
INSPECT_GATE = 'inspect_gate_1'
INSPECT_SEAL = 'inspect_seal_1'
INSPECT_DRAGON = 'inspect_dragon_1'

RETRIEVE_SEAL_OBJECTIVE = 'retrieve_seal'


class Frozen(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, allow_inf_nan=False)


class Rules(Frozen):
    """Movement, interaction and guard constants (proposed defaults from Member 1's plan)."""
    speed_mps: float = 2.5
    player_radius_m: float = nav_lib.PLAYER_RADIUS_M
    max_grade: float = nav_lib.MAX_GRADE
    sweep_step_m: float = nav_lib.SWEEP_STEP_M
    tick_hz: int = 60
    input_expiry_s: float = 0.25  # 15 ticks at 60 Hz without a refreshed move_input
    interaction_reach_m: float = nav_lib.INTERACTION_REACH_M
    interaction_max_dy_m: float = nav_lib.INTERACTION_MAX_DY_M
    guard_notice_m: float = 2.0  # player on the stair side within this distance of the guard edge -> alert
    guard_reset_m: float = 3.0  # alert clears once the player is farther than this from the guard edge
    max_route_waypoints: int = 256


class GuardRule(Frozen):
    """The dragon blocks `barrier_id` until distracted; it notices players in `watch_region_id`."""
    entity_id: str = DRAGON_ID
    barrier_id: str = GUARD_BARRIER
    watch_region_id: str = MAIN_STAIRS
    distraction_is_persistent: bool = True  # ringing the bell distracts until reset; no hidden countdown


class SideRouteRule(Frozen):
    """Route discovery: first entry into `region_id` through the open gate emits route_side_entered once."""
    gate_entity_id: str = GATE_ID
    barrier_id: str = GATE_BARRIER
    region_id: str = SIDE_RAMP


class BridgeSocket(Frozen):
    """Reserved placement for a generated bridge. Anchors are world-space; span runs along +X."""
    socket_id: str = BRIDGE_ID
    entity_id: str = BRIDGE_ID
    kind: Literal['bridge'] = 'bridge'
    position: Vec3 = (14.5, 2.0, 12.5)
    entry: Vec3 = (13.0, 2.0, 12.5)
    exit: Vec3 = (16.0, 2.0, 12.5)
    span_axis: Literal['x'] = 'x'
    span_m: float = 3.0
    deck_width_m: float = 3.0
    deck_region_id: str = BRIDGE_DECK
    landing_region_id: str = FAR_LANDING
    activates_region_ids: tuple[str, ...] = (BRIDGE_DECK, FAR_LANDING)
    arrival_cell: tuple[int, int] = (18, 12)


class Palette(Frozen):
    """Initial art choices (Member 1), not measured colour matches."""
    stone: str = '#9A9C83'
    moss: str = '#526B48'
    foliage: str = '#355B50'
    cloak: str = '#648EB5'
    dragon: str = '#B86549'
    gold: str = '#D9AF53'
    warm_light: str = '#FFE1AA'


class Scenario(Frozen):
    scenario_id: str
    navigation: Navigation
    entities: tuple[Entity, ...]
    player_id: str
    spawn: Vec3
    initial_facts: Facts
    initial_objective: Objective
    rules: Rules
    guard: GuardRule
    side_route: SideRouteRule
    sockets: tuple[BridgeSocket, ...]
    palette: Palette


def _region(region_id: str, x: tuple[float, float], z: tuple[float, float], h0: float, grade: float = 0.0, *, bridge: bool = False) -> Region:
    return Region(region_id=region_id, x=x, z=z, height_at_z0=h0, grade_z=grade, requires_bridge=bridge, active=not bridge)


def _entity(entity_id: str, template: str, position: Vec3, interactions: list[dict], yaw: float = 0.0) -> Entity:
    return Entity(entity_id=entity_id, template=template, position=position, yaw=yaw, status='prepared',
                  interactions=[{'entity_id': entity_id, **item} for item in interactions])


def _inspect(entity_id: str) -> dict:
    return {'interaction_id': f'inspect_{entity_id}', 'type': 'inspect', 'parameters': {}}


SCENARIO = Scenario(
    scenario_id=SCENARIO_ID,
    navigation=Navigation(
        regions=[
            _region(COURTYARD, (0, 9), (0, 6), 0.0),
            _region(MAIN_STAIRS, (5, 8), (6, 10), 0.0, 0.5),
            _region(SIDE_RAMP, (0, 3), (6, 10), 0.0, 0.5),
            _region(SIDE_LANDING, (0, 4), (10, 13), 2.0),
            _region(SEAL_TERRACE, (4, 13), (10, 15), 2.0),
            _region(BRIDGE_DECK, (13, 16), (11, 14), 2.0, bridge=True),
            _region(FAR_LANDING, (16, 20), (10, 15), 2.0, bridge=True),
        ],
        solid_footprints=[
            SolidFootprint(footprint_id=BELL_BASE, entity_id=BELL_ID, x=(7, 8), z=(4, 5)),
            SolidFootprint(footprint_id=SEAL_PLINTH, entity_id=SEAL_ID, x=(10, 11), z=(12, 13)),
            SolidFootprint(footprint_id=DRAGON_BODY, entity_id=DRAGON_ID, x=(8, 10), z=(10, 12)),
        ],
        barriers=[
            Barrier(barrier_id=GATE_BARRIER, kind='gate', entity_id=GATE_ID, segment=((0, 6), (3, 6)), open=False),
            Barrier(barrier_id=GUARD_BARRIER, kind='guard', entity_id=DRAGON_ID, segment=((5, 10), (8, 10)), open=False),
        ],
    ),
    entities=(
        # Dragon faces down the stairs (-Z). Yaw is presentation-only; rules use the guard edge.
        _entity(DRAGON_ID, 'dragon', (9.0, 2.0, 11.0), [_inspect(DRAGON_ID)], yaw=math.pi),
        _entity(BELL_ID, 'bell', (7.5, 0.0, 4.5), [
            {'interaction_id': RING_BELL, 'type': 'ring', 'parameters': {'target_entity_id': DRAGON_ID}}, _inspect(BELL_ID)]),
        _entity(GATE_ID, 'gate', (1.5, 0.0, 5.5), [
            {'interaction_id': TOGGLE_GATE, 'type': 'toggle', 'parameters': {'target_entity_id': GATE_ID}}, _inspect(GATE_ID)]),
        _entity(SEAL_ID, 'seal', (10.5, 2.0, 12.5), [
            {'interaction_id': PICKUP_SEAL, 'type': 'pickup', 'parameters': {'item_id': SEAL_ID}}, _inspect(SEAL_ID)]),
    ),
    player_id=PLAYER_ID,
    spawn=(4.5, 0.0, 2.5),
    initial_facts={
        'dragon.freed': False, 'dragon.alive': True, 'dragon.can_hear': True, 'dragon.distracted': False, 'dragon.alert': False,
        'gate.open': False, 'seal.owner': SEAL_PLINTH, 'route.side_entered': False, 'bridge.active': False,
        'player.region': COURTYARD,
    },
    initial_objective=Objective(
        objective_id=RETRIEVE_SEAL_OBJECTIVE, description='Retrieve the royal seal',
        all_of=[{'type': 'owns_item', 'parameters': {'owner_id': PLAYER_ID, 'item_id': SEAL_ID}}],
    ),
    rules=Rules(),
    guard=GuardRule(),
    side_route=SideRouteRule(),
    sockets=(BridgeSocket(),),
    palette=Palette(),
)


def initial_state(session_id: str, branch_id: str, now: datetime) -> WorldState:
    """Fresh authoritative state at spawn: revision 0, no motion, empty history. Raises on invalid IDs/time."""
    s = SCENARIO
    return WorldState(
        state_version=STATE_VERSION, scenario_id=s.scenario_id, session_id=session_id, branch_id=branch_id,
        revision=0, movement_seq=0, last_input_seq=0, simulated_at=now,
        player_id=s.player_id, player_position=s.spawn, inventory=[], movement=None,
        entities=[entity.model_copy(deep=True) for entity in s.entities],
        facts=dict(s.initial_facts), evidence=[], navigation=s.navigation.model_copy(deep=True),
        active_objective=s.initial_objective.model_copy(deep=True), active_generation_id=None,
        completed_objective_ids=[], activated_interaction_ids=[], recorded_milestone_ids=[],
    )


def _close(a: float, b: float, tol: float = 1e-6) -> bool:
    return abs(a - b) <= tol


def _shared_edges(a: Region, b: Region) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Shared boundary segments between two non-overlapping rectangles."""
    edges = []
    for ax, bx in ((a.x[1], b.x[0]), (b.x[1], a.x[0])):
        if ax == bx:
            lo, hi = max(a.z[0], b.z[0]), min(a.z[1], b.z[1])
            if lo < hi:
                edges.append(((ax, lo), (ax, hi)))
    for az, bz in ((a.z[1], b.z[0]), (b.z[1], a.z[0])):
        if az == bz:
            lo, hi = max(a.x[0], b.x[0]), min(a.x[1], b.x[1])
            if lo < hi:
                edges.append(((lo, az), (hi, az)))
    return edges


def validate_scenario(s: Scenario = SCENARIO) -> list[str]:
    """Return every problem found in the authored scenario; an empty list means valid."""
    problems: list[str] = []
    nav = s.navigation
    rules = s.rules
    regions = {region.region_id: region for region in nav.regions}
    entities = {entity.entity_id: entity for entity in s.entities}
    full_nav = nav_lib.set_regions_active(nav, [r.region_id for r in nav.regions if r.requires_bridge])
    open_nav = full_nav.model_copy(update={'barriers': [b.model_copy(update={'open': True}) for b in full_nav.barriers]})

    # Rules.
    for name in ('speed_mps', 'player_radius_m', 'max_grade', 'sweep_step_m', 'input_expiry_s', 'interaction_reach_m',
                 'interaction_max_dy_m', 'guard_notice_m', 'guard_reset_m'):
        value = getattr(rules, name)
        if not (math.isfinite(value) and value > 0):
            problems.append(f'rules.{name} must be finite and positive.')
    if rules.guard_reset_m <= rules.guard_notice_m:
        problems.append('Guard reset distance must exceed notice distance (hysteresis).')
    if rules.sweep_step_m > 0.05 or rules.sweep_step_m >= rules.player_radius_m:
        problems.append('Sweep substeps must be <= 0.05 m and smaller than the player radius.')
    if (rules.player_radius_m, rules.max_grade, rules.sweep_step_m) != (nav_lib.PLAYER_RADIUS_M, nav_lib.MAX_GRADE, nav_lib.SWEEP_STEP_M):
        problems.append('Scenario rules disagree with navigation constants.')

    # Regions: grade limit and continuous heights across every shared edge.
    for region in nav.regions:
        if abs(region.grade_z) > rules.max_grade:
            problems.append(f'Region {region.region_id} grade exceeds max_grade.')
    for index, a in enumerate(nav.regions):
        for b in nav.regions[index + 1:]:
            for (x0, z0), (x1, z1) in _shared_edges(a, b):
                for t in (0.0, 0.5, 1.0):
                    z = z0 + (z1 - z0) * t
                    if not _close(nav_lib.region_height(a, z), nav_lib.region_height(b, z)):
                        problems.append(f'Height discontinuity between {a.region_id} and {b.region_id} at z={z}.')
                        break

    # Footprints and barriers.
    for footprint in nav.solid_footprints:
        if footprint.entity_id is not None and footprint.entity_id not in entities:
            problems.append(f'Footprint {footprint.footprint_id} references unknown entity {footprint.entity_id}.')
        for cx in range(int(footprint.x[0]), int(footprint.x[1])):
            for cz in range(int(footprint.z[0]), int(footprint.z[1])):
                if nav_lib.region_at(cx + 0.5, cz + 0.5, nav) is None:
                    problems.append(f'Footprint {footprint.footprint_id} is not on an active region at cell {cx},{cz}.')
    expected_templates = {'gate': 'gate', 'guard': 'dragon'}
    for barrier in nav.barriers:
        entity = entities.get(barrier.entity_id)
        if entity is None or entity.template != expected_templates[barrier.kind]:
            problems.append(f'Barrier {barrier.barrier_id} must be controlled by a {expected_templates[barrier.kind]} entity.')
        (ax, az), (bx, bz) = barrier.segment
        if not all(float(v).is_integer() for v in (ax, az, bx, bz)):
            problems.append(f'Barrier {barrier.barrier_id} must lie on grid lines.')

    # Entities and interactions.
    interaction_ids: list[str] = []
    if s.player_id in entities:
        problems.append('The player is not listed among world entities.')
    for entity in s.entities:
        height = nav_lib.surface_height(entity.position[0], entity.position[2], nav)
        if height is None or not _close(height, entity.position[1]):
            problems.append(f'Entity {entity.entity_id} is not supported by an active surface.')
        for interaction in entity.interactions:
            interaction_ids.append(interaction.interaction_id)
            if interaction.entity_id != entity.entity_id:
                problems.append(f'Interaction {interaction.interaction_id} must belong to {entity.entity_id}.')
            if interaction.interaction_id != f'{interaction.type}_{entity.entity_id}':
                problems.append(f'Interaction {interaction.interaction_id} must be named {interaction.type}_{entity.entity_id}.')
            if interaction.type == 'pickup' and (interaction.parameters.item_id != entity.entity_id or entity.template != 'seal'):
                problems.append(f'Pickup {interaction.interaction_id} must pick up its own seal entity.')
            if interaction.type == 'ring' and (entity.template != 'bell' or getattr(entities.get(interaction.parameters.target_entity_id), 'template', None) != 'dragon'):
                problems.append(f'Ring {interaction.interaction_id} must be a bell targeting the dragon.')
            if interaction.type == 'toggle' and (entity.template != 'gate' or interaction.parameters.target_entity_id != entity.entity_id):
                problems.append(f'Toggle {interaction.interaction_id} must be a gate toggling itself.')
            if interaction.type == 'place':
                problems.append(f'Interaction {interaction.interaction_id}: place is not authored in ruin_v1.')
    if len(interaction_ids) != len(set(interaction_ids)):
        problems.append('Interaction IDs must be unique.')

    # Spawn and initial facts/objective.
    spawn_height = nav_lib.surface_height(s.spawn[0], s.spawn[2], nav)
    if spawn_height is None or not _close(spawn_height, s.spawn[1]) or not nav_lib.is_standable(s.spawn[0], s.spawn[2], nav):
        problems.append('Spawn must be standable and on its surface height.')
    if set(s.initial_facts) != set(FACT_TYPES):
        problems.append('Initial facts must define every allowlisted fact.')
    for key, value in s.initial_facts.items():
        try:
            validate_fact(key, value)
        except ValueError as error:
            problems.append(str(error))
    spawn_region = nav_lib.region_at(s.spawn[0], s.spawn[2], nav)
    if spawn_region is None or s.initial_facts.get('player.region') != spawn_region.region_id:
        problems.append('player.region must name the spawn region.')
    if s.initial_facts.get('seal.owner') not in {f.footprint_id for f in nav.solid_footprints if f.entity_id == SEAL_ID}:
        problems.append('seal.owner must start as the seal plinth.')
    if s.initial_facts.get('gate.open') != _barrier_open(nav, GATE_BARRIER):
        problems.append('gate.open must match the gate barrier.')
    if _barrier_open(nav, GUARD_BARRIER) != bool(s.initial_facts.get('dragon.distracted')):
        problems.append('The guard barrier is open exactly when the dragon is distracted.')
    if s.initial_facts.get('bridge.active') != any(r.active for r in nav.regions if r.requires_bridge):
        problems.append('bridge.active must match reserved region activation.')
    for predicate in s.initial_objective.all_of:
        if predicate.type == 'owns_item' and (predicate.parameters.owner_id != s.player_id or predicate.parameters.item_id not in entities):
            problems.append('Initial objective must reference the player and an authored item.')

    # Rule references.
    if s.guard.entity_id not in entities or s.guard.barrier_id not in {b.barrier_id for b in nav.barriers} or s.guard.watch_region_id not in regions:
        problems.append('Guard rule references unknown IDs.')
    if s.side_route.gate_entity_id not in entities or s.side_route.region_id not in regions:
        problems.append('Side route rule references unknown IDs.')

    # Sockets: anchors on the activated surface, X span, reserved regions, arrival cell.
    for socket in s.sockets:
        for region_id in socket.activates_region_ids:
            if region_id not in regions or not regions[region_id].requires_bridge:
                problems.append(f'Socket {socket.socket_id} must activate reserved region {region_id}.')
        for name, point in (('entry', socket.entry), ('exit', socket.exit), ('position', socket.position)):
            height = nav_lib.surface_height(point[0], point[2], full_nav)
            if height is None or not _close(height, point[1]):
                problems.append(f'Socket {socket.socket_id} {name} is not on the activated surface.')
        if not (_close(socket.exit[0] - socket.entry[0], socket.span_m) and _close(socket.exit[1], socket.entry[1]) and _close(socket.exit[2], socket.entry[2])):
            problems.append(f'Socket {socket.socket_id} must span {socket.span_m} m along +X.')
        if nav_lib.region_at(socket.entry[0] - 0.5, socket.entry[2], nav) is None:
            problems.append(f'Socket {socket.socket_id} entry must adjoin an always-active region.')
        landing = regions.get(socket.landing_region_id)
        ax, az = socket.arrival_cell
        if landing is None or not (landing.x[0] <= ax < landing.x[1] and landing.z[0] <= az < landing.z[1]):
            problems.append(f'Socket {socket.socket_id} arrival cell must lie in its landing region.')

    # Connectivity: with every barrier open and every reserved region active, all regions connect to spawn.
    if not problems:
        for region in nav.regions:
            for cx in range(int(region.x[0]), int(region.x[1])):
                for cz in range(int(region.z[0]), int(region.z[1])):
                    center = (cx + 0.5, 0.0, cz + 0.5)
                    if nav_lib.is_standable(center[0], center[2], open_nav):
                        if not nav_lib.reachable(s.spawn, center, open_nav):
                            problems.append(f'Region {region.region_id} is disconnected from spawn at cell {cx},{cz}.')
                        break
                else:
                    continue
                break
    return problems


def _barrier_open(nav: Navigation, barrier_id: str) -> bool | None:
    return next((barrier.open for barrier in nav.barriers if barrier.barrier_id == barrier_id), None)
