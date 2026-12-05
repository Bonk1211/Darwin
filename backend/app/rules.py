"""Pure rules engine for `ruin_v1` (Phase 2A).

No I/O, no FastAPI/SQLite. Every public function takes a WorldState, never mutates it, and returns
a RuleResult carrying a new, validated state plus the outcomes/milestones the store must persist.

Time model (deterministic, authoritative):

* Motion integrates in fixed 1/60 s ticks anchored at the active movement's `started_at`. Tick k
  happens at `started_at + ceil(k * 1e6 / 60)` microseconds; the number of ticks elapsed by time t
  is `floor(elapsed_us * 60 / 1e6)`. Pure integer arithmetic, so results never depend on how often
  `advance` is called.
* Route motion is a closed function of the tick index (distance = speed * k / 60 along the path's
  X/Z polyline, height from the surface). Direction motion applies `sweep_move` once per tick.
* Catch-up policy: unlike the client (which drops time after six ticks on a stalled frame), the
  server never drops authoritative time; `advance` integrates every tick up to `now`. The work is
  bounded by the movement itself, not by the gap: a route stops at arrival (at most 256 waypoints)
  and keyboard motion stops 15 ticks after the latest `move_input`, so a long idle gap costs nothing.
* A new movement that replaces an ongoing one starts on the old movement's last integrated tick
  boundary, so repeated `move_input` (10 Hz) never loses partial ticks. A movement started from rest
  starts at `simulated_at`.
* `now` earlier than `simulated_at` is a no-op (commands then apply at `simulated_at`).

Commit granularity: one RuleResult is one commit and bumps `revision` by exactly 1 when world truth
(facts, entities, inventory, navigation, objective, private bookkeeping) changed. Motion alone bumps
only `movement_seq`. `next_settle_at` returns the earliest tick at which `advance` would change
anything (a region crossing, guard alert/calm, objective completion) or motion ends, so a scheduler
that advances exactly at those times commits each consequence separately.

Policies chosen here (documented for Phases 3/4):

* Objective succession: completing `retrieve_seal` leaves `active_objective = None` (as in the MOCK
  fixture). "Seal recovered — explore the ruins" is presentation text (EXPLORE_OBJECTIVE_TEXT); the
  contract's `Objective.all_of` needs >= 1 predicate, and an exploration objective has none that is
  honest. A continuation sets the next objective; completed objectives are never reissued.
* An immediately applied interaction stops current motion (a use replaces the movement plan, so a
  route can never run through a gate that was just closed). `inspect` never bumps `revision`, so it
  is not recorded in `activated_interaction_ids`.
* Every milestone is one-shot per session; its `dedupe_key` is a contract-valid ID (milestone_id).
* Rejections: STALE_INPUT returns the input state untouched (not even advanced). Other rejections
  return the state advanced to `now` (time passing is not caused by the command) without any effect
  of the command and without updating `last_input_seq`; outcomes of that advance are included.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Union

from app import navigation as nav_lib
from app.contracts import (
    CandidatePlan, CommandRejection, DirectionMovement, Entity, InteractCommand, InteractionRef, MoveInputCommand,
    MoveToCommand, Outcome, RouteMovement, StopCommand,
)
from app.scenario import DRAGON_ID, INSPECT_WITH_SEAL, RELEASE_ID, SCENARIO, SEAL_ID, SHACKLE_ID
from app.state import WorldState

InputCommand = Union[MoveToCommand, MoveInputCommand, StopCommand, InteractCommand]
Vec3 = tuple[float, float, float]

RULES = SCENARIO.rules
TICK_HZ = RULES.tick_hz
_US_PER_S = 1_000_000
INPUT_EXPIRY = timedelta(seconds=RULES.input_expiry_s)  # 0.25 s = exactly 15 ticks
EXPLORE_OBJECTIVE_TEXT = 'Seal recovered — explore the ruins'
_EPS = 1e-9

# Milestone dedupe keys (also valid contract milestone IDs; all one-shot per session).
MS_GATE_OPENED = 'ms_gate_opened'
MS_DRAGON_DISTRACTED = 'ms_dragon_distracted'
MS_DRAGON_ALERTED = 'ms_dragon_alerted'
MS_SEAL_COLLECTED = 'ms_seal_collected'
MS_ROUTE_SIDE_ENTERED = 'ms_route_side_entered'
MS_BRIDGE_ACTIVATED = 'ms_bridge_activated'


def seal_bypassed_guard(state: WorldState) -> bool:
    """Use the route and dragon state at pickup, even if the player rang the bell later."""
    milestones = state.recorded_milestone_ids
    if MS_SEAL_COLLECTED not in milestones:
        return False
    before_pickup = milestones[:milestones.index(MS_SEAL_COLLECTED)]
    return MS_ROUTE_SIDE_ENTERED in before_pickup and MS_DRAGON_DISTRACTED not in before_pickup


def ms_region_entered(region_id: str) -> str:
    """Only first entry into a reserved (bridge-activated) region is a milestone."""
    return _bounded_id(f'ms_region_{region_id}')


def ms_objective_completed(objective_id: str) -> str:
    return _bounded_id(f'ms_objective_{objective_id}')


def _bounded_id(value: str) -> str:
    if len(value) <= 100:
        return value
    return value[:80] + '_' + hashlib.sha256(value.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class MilestoneDraft:
    """A milestone detected by the rules. Phase 3/4 persists the outcome first, then records
    Milestone(milestone_id=dedupe_key, kind, source_event_ids=[event of outcomes[outcome_index], ...])."""
    kind: str
    entity_id: str
    dedupe_key: str
    outcome_index: int  # index into the same RuleResult.outcomes


@dataclass(frozen=True)
class ArrivalRejection:
    """An approach-before-use that failed its recheck on arrival (no target swap). The store should
    emit `command.rejected` for `command_id` (the original interact command)."""
    command_id: str
    entity_id: str
    interaction_id: str
    rejection: CommandRejection


@dataclass(frozen=True)
class RuleResult:
    state: WorldState
    accepted: bool
    rejection: CommandRejection | None
    outcomes: list[Outcome]
    milestones: list[MilestoneDraft]
    world_changed: bool  # True iff revision advanced
    movement_changed: bool  # True iff movement_seq advanced
    completed_objective_ids: list[str] = field(default_factory=list)  # emit `objective.completed` for each
    arrival_rejections: list[ArrivalRejection] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # human-readable effects with no outcome kind (e.g. deaf bell)


# ---------------------------------------------------------------- time helpers

def _ticks(start: datetime, t: datetime) -> int:
    """Whole ticks elapsed from `start` to `t` (0 if `t` precedes `start`)."""
    elapsed_us = (t - start) // timedelta(microseconds=1)
    return max(0, elapsed_us * TICK_HZ // _US_PER_S)


def _tick_time(start: datetime, k: int) -> datetime:
    return start + timedelta(microseconds=-(-k * _US_PER_S // TICK_HZ))


def _movement_end(m: RouteMovement | DirectionMovement) -> datetime:
    return m.arrives_at if m.mode == 'route' else m.expires_at


# ---------------------------------------------------------------- geometry helpers

def _xz_dist_to_segment(x: float, z: float, segment) -> float:
    (ax, az), (bx, bz) = segment
    vx, vz = bx - ax, bz - az
    length2 = vx * vx + vz * vz
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((x - ax) * vx + (z - az) * vz) / length2))
    return math.hypot(x - (ax + t * vx), z - (az + t * vz))


def _legs(path: list[Vec3]) -> list[float]:
    return [math.hypot(b[0] - a[0], b[2] - a[2]) for a, b in zip(path, path[1:])]


def _route_point(m: RouteMovement, k: int, last_k: int, nav) -> Vec3:
    path = m.path
    if k >= last_k:
        x, z = path[-1][0], path[-1][2]
    else:
        remaining = m.speed_mps * k / TICK_HZ
        x, z = path[-1][0], path[-1][2]
        for a, b, length in zip(path, path[1:], _legs(path)):
            if remaining <= length:
                t = 0.0 if length == 0 else remaining / length
                x, z = a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t
                break
            remaining -= length
    height = nav_lib.surface_height(x, z, nav)
    return (float(x), float(height if height is not None else path[-1][1]), float(z))


def _remaining_route(m: RouteMovement, pos: Vec3, k: int) -> list[Vec3]:
    travelled = m.speed_mps * k / TICK_HZ
    for index, length in enumerate(_legs(m.path)):
        if travelled <= length:
            return [pos] + list(m.path[index + 1:])
        travelled -= length
    return [pos]


def _rejection(code: str, message: str) -> CommandRejection:
    return CommandRejection(code=code, message=message)


# ---------------------------------------------------------------- working context

class _Work:
    """Mutable scratch copy of a state plus everything a single commit produces."""

    def __init__(self, state: WorldState):
        self.s = state.model_copy(deep=True)
        self.rev0 = state.revision
        self.mseq0 = state.movement_seq
        self.changes = 0
        self.outcomes: list[Outcome] = []
        self.milestones: list[MilestoneDraft] = []
        self.completed: list[str] = []
        self.arrivals: list[ArrivalRejection] = []
        self.notes: list[str] = []

    def changed(self) -> None:
        self.changes += 1

    def fact(self, key: str, value) -> None:
        if self.s.facts.get(key) != value or type(self.s.facts.get(key)) is not type(value):
            self.s.facts[key] = value
            self.changed()

    def emit(self, kind: str, entity_id: str, detail: str, *, region_id: str | None = None, milestone: str | None = None) -> None:
        self.outcomes.append(Outcome(kind=kind, entity_id=entity_id, region_id=region_id, detail=detail))
        if milestone is not None and milestone not in self.s.recorded_milestone_ids:
            self.s.recorded_milestone_ids.append(milestone)
            self.changed()
            self.milestones.append(MilestoneDraft(kind=kind, entity_id=entity_id, dedupe_key=milestone, outcome_index=len(self.outcomes) - 1))

    def set_movement(self, movement: RouteMovement | DirectionMovement | None) -> None:
        self.s.movement = movement
        self.s.movement_seq += 1

    def settle(self) -> None:
        if self.s.movement is not None:
            self.set_movement(None)

    def result(self, accepted: bool = True, rejection: CommandRejection | None = None) -> RuleResult:
        if self.changes:
            self.s.revision = self.rev0 + 1
        state = WorldState.model_validate(self.s.model_dump())
        return RuleResult(
            state=state, accepted=accepted, rejection=rejection, outcomes=list(self.outcomes),
            milestones=list(self.milestones), world_changed=state.revision != self.rev0,
            movement_changed=state.movement_seq != self.mseq0, completed_objective_ids=list(self.completed),
            arrival_rejections=list(self.arrivals), notes=list(self.notes),
        )


# ---------------------------------------------------------------- integration

def _run(w: _Work, until: datetime, *, stop_on_change: bool = False) -> datetime | None:
    """Integrate motion up to `until`. With `stop_on_change`, stop after the first tick that changes
    world truth or ends the movement and return that tick's time."""
    s = w.s
    while s.movement is not None:
        m = s.movement
        last_k = _ticks(m.started_at, _movement_end(m))
        k0 = _ticks(m.started_at, s.simulated_at)
        if k0 >= last_k:  # defensive: an already-finished plan settles where it stands
            pending = m.pending_interaction if m.mode == 'route' else None
            w.settle()
            if pending is not None:  # resolve it like a normal arrival instead of silently dropping it
                _resolve_arrival(w, m.command_id, pending)
            _check_objective(w)
            continue
        k1 = min(_ticks(m.started_at, until), last_k)
        if k1 <= k0:
            break
        for k in range(k0 + 1, k1 + 1):
            before = w.changes
            _tick(w, m, k, last_k)
            s.simulated_at = _tick_time(m.started_at, k)
            if stop_on_change and (w.changes != before or s.movement is not m):
                return s.simulated_at
            if s.movement is not m:
                break
        if s.movement is m:
            break
    if until > s.simulated_at:
        s.simulated_at = until
    return None


def _tick(w: _Work, m: RouteMovement | DirectionMovement, k: int, last_k: int) -> None:
    s = w.s
    nav = s.navigation
    prev = s.player_position
    if m.mode == 'route':
        pos = _route_point(m, k, last_k, nav)
    else:
        step = m.speed_mps / TICK_HZ
        pos = nav_lib.sweep_move(prev, m.direction[0] * step, m.direction[1] * step, nav)
    s.player_position = (float(pos[0]), float(pos[1]), float(pos[2]))
    _observe(w, prev, s.player_position)
    if k >= last_k:
        pending = m.pending_interaction if m.mode == 'route' else None
        w.settle()
        if pending is not None:
            _resolve_arrival(w, m.command_id, pending)
    _check_objective(w)


def _observe(w: _Work, prev: Vec3, pos: Vec3) -> None:
    """Region tracking, side-route discovery and the dragon guard, for one position change."""
    s = w.s
    nav = s.navigation
    region = nav_lib.region_at(pos[0], pos[2], nav)
    if region is not None and region.region_id != s.facts['player.region']:
        w.fact('player.region', region.region_id)
        side = SCENARIO.side_route
        gate = next((b for b in nav.barriers if b.barrier_id == side.barrier_id), None)
        crossed_gate = (region.region_id == side.region_id and gate is not None
                        and nav_lib.segments_intersect((prev[0], prev[2]), (pos[0], pos[2]), gate.segment[0], gate.segment[1]))
        if crossed_gate and not s.facts['route.side_entered']:
            w.fact('route.side_entered', True)
            w.emit('route_side_entered', s.player_id, f'{s.player_id} crossed the open gate onto the {region.region_id}.',
                   region_id=region.region_id, milestone=MS_ROUTE_SIDE_ENTERED)
        else:
            w.emit('region_entered', s.player_id, f'{s.player_id} entered {region.region_id}.', region_id=region.region_id,
                   milestone=ms_region_entered(region.region_id) if region.requires_bridge else None)
    _update_guard(w, region.region_id if region is not None else None)


def _update_guard(w: _Work, region_id: str | None) -> None:
    s = w.s
    guard = SCENARIO.guard
    if s.facts.get('dragon.freed') or s.facts['dragon.distracted'] or not s.facts['dragon.alive']:
        return
    barrier = next((b for b in s.navigation.barriers if b.barrier_id == guard.barrier_id), None)
    if barrier is None:
        return
    x, _, z = s.player_position
    distance = _xz_dist_to_segment(x, z, barrier.segment)
    if not s.facts['dragon.alert'] and region_id == guard.watch_region_id and distance <= RULES.guard_notice_m + _EPS:
        w.fact('dragon.alert', True)
        w.emit('dragon_alerted', guard.entity_id, f'{guard.entity_id} noticed {s.player_id} on the stairs and blocks the way.',
               milestone=MS_DRAGON_ALERTED)
    elif s.facts['dragon.alert'] and distance > RULES.guard_reset_m + _EPS:
        w.fact('dragon.alert', False)
        w.emit('dragon_calmed', guard.entity_id, f'{guard.entity_id} settled back to idle after {s.player_id} retreated.')


# ---------------------------------------------------------------- objectives

def _satisfied(s: WorldState, predicate) -> bool:
    p = predicate.parameters
    if predicate.type == 'at_cell':
        if p.entity_id == s.player_id:
            position = s.player_position
        else:
            entity = next((e for e in s.entities if e.entity_id == p.entity_id), None)
            if entity is None:
                return False
            position = entity.position
        return nav_lib.cell_of(position[0], position[2]) == tuple(p.cell)
    if predicate.type == 'owns_item':
        if p.owner_id == s.player_id:
            return p.item_id in s.inventory
        return p.item_id == SEAL_ID and s.facts.get('seal.owner') == p.owner_id
    if predicate.type == 'interaction_activated':
        return p.interaction_id in s.activated_interaction_ids
    return False


def _check_objective(w: _Work) -> None:
    s = w.s
    objective = s.active_objective
    if objective is None or not all(_satisfied(s, predicate) for predicate in objective.all_of):
        return
    if objective.objective_id not in s.completed_objective_ids:
        s.completed_objective_ids.append(objective.objective_id)
    s.active_objective = None  # see module docstring: no fabricated exploration objective
    w.changed()
    w.completed.append(objective.objective_id)
    w.emit('objective_completed', s.player_id, f'Objective {objective.objective_id} completed.',
           milestone=ms_objective_completed(objective.objective_id))


# ---------------------------------------------------------------- interactions

def _footprints_of(s: WorldState, entity_id: str) -> list[str]:
    return [f.footprint_id for f in s.navigation.solid_footprints if f.entity_id == entity_id]


def _own_barriers(s: WorldState, entity_id: str) -> list[str]:
    """A mechanism can always reach its own barrier (e.g. the gate lever from either side).

    Without this, a player who closes the gate from the side ramp could never reopen it
    while the guard still blocks the stairs: an unrecoverable soft-lock.
    """
    return [b.barrier_id for b in s.navigation.barriers if b.entity_id == entity_id]


def _lookup(s: WorldState, entity_id: str, interaction_id: str):
    entity = next((e for e in s.entities if e.entity_id == entity_id), None)
    if entity is None:
        return None, None, _rejection('INVALID_TARGET', f'Unknown entity {entity_id}.')
    interaction = next((i for i in entity.interactions if i.interaction_id == interaction_id), None)
    if interaction is None:
        return None, None, _rejection('INVALID_TARGET', f'{entity_id} has no interaction {interaction_id}.')
    if entity.status in ('carried', 'pending'):
        return None, None, _rejection('UNAVAILABLE', f'{entity_id} is not present in the world.')
    if interaction.type == 'place':
        return None, None, _rejection('UNAVAILABLE', 'Placing items is not supported in this scenario.')
    if interaction.type == 'pickup':
        item = interaction.parameters.item_id
        if item in s.inventory or (item == SEAL_ID and s.facts.get('seal.owner') == s.player_id):
            return None, None, _rejection('UNAVAILABLE', f'{item} is already owned.')
    return entity, interaction, None


def _interaction_point(entity: Entity) -> Vec3:
    x, y, z = entity.position
    # The solid dragon occupies two grid cells across; approach its flank.
    return (x, y, z + .85) if entity.entity_id == DRAGON_ID else entity.position


def _reach_problem(s: WorldState, pos: Vec3, entity: Entity) -> str | None:
    target = _interaction_point(entity)
    ignore = _footprints_of(s, entity.entity_id)
    own = _own_barriers(s, entity.entity_id)
    if nav_lib.within_reach(pos, target, s.navigation, ignore_footprint_ids=ignore, ignore_barrier_ids=own):
        return None
    in_range = (math.dist(pos, target) <= RULES.interaction_reach_m + _EPS
                and abs(pos[1] - target[1]) <= RULES.interaction_max_dy_m + _EPS)
    return 'OBSTRUCTED' if in_range else 'OUT_OF_REACH'


def _reach_rejection(code: str, entity: Entity) -> CommandRejection:
    if code == 'OBSTRUCTED':
        return _rejection('OBSTRUCTED', f'Something blocks the way to {entity.entity_id}.')
    return _rejection('OUT_OF_REACH', f'{entity.entity_id} is out of reach.')


def _approach_path(s: WorldState, entity: Entity) -> list[Vec3] | None:
    """Shortest route to a valid use position (cell centre within reach). Ties: path length, x, z."""
    nav = s.navigation
    target = _interaction_point(entity)
    ignore = _footprints_of(s, entity.entity_id)
    own = _own_barriers(s, entity.entity_id)
    reach = RULES.interaction_reach_m
    best = None
    for cx in range(math.floor(target[0] - reach), math.floor(target[0] + reach) + 1):
        for cz in range(math.floor(target[2] - reach), math.floor(target[2] + reach) + 1):
            x, z = cx + 0.5, cz + 0.5
            if not nav_lib.is_standable(x, z, nav):
                continue
            use = (x, nav_lib.surface_height(x, z, nav), z)
            if not nav_lib.within_reach(use, target, nav, ignore_footprint_ids=ignore, ignore_barrier_ids=own):
                continue
            path = nav_lib.find_path(s.player_position, use, nav)
            if path is None or len(path) > RULES.max_route_waypoints:
                continue
            key = (round(sum(_legs(path)), 9), x, z)
            if best is None or key < best[0]:
                best = (key, path)
    return None if best is None else best[1]


def _mark_activated(w: _Work, interaction_id: str) -> None:
    if interaction_id not in w.s.activated_interaction_ids:
        w.s.activated_interaction_ids.append(interaction_id)
        w.changed()


def _apply_effect(w: _Work, entity: Entity, interaction) -> CommandRejection | None:
    """Apply an in-reach interaction. Checks first; mutates only when it will succeed."""
    s = w.s
    player = s.player_id
    if interaction.type == 'inspect':
        if (entity.entity_id == DRAGON_ID and SEAL_ID in s.inventory and s.facts['dragon.alive']
                and not s.facts.get('dragon.freed') and INSPECT_WITH_SEAL not in s.recorded_milestone_ids):
            w.emit('guardian_inspected_with_seal', DRAGON_ID, 'The seal bearer returned to inspect the bound dragon.',
                   milestone=INSPECT_WITH_SEAL)
            return None
        w.emit('entity_inspected', entity.entity_id, f'{player} inspected {entity.entity_id}.')
        return None
    if interaction.type == 'release':
        if (entity.entity_id != SHACKLE_ID or interaction.interaction_id != RELEASE_ID
                or interaction.parameters.target_entity_id != DRAGON_ID or SEAL_ID not in s.inventory
                or INSPECT_WITH_SEAL not in s.recorded_milestone_ids or not s.facts['dragon.alive']
                or s.facts.get('dragon.freed')):
            return _rejection('UNAVAILABLE', 'The royal seal can only unlock the living, bound guardian once.')
        _mark_activated(w, RELEASE_ID)
        w.fact('dragon.freed', True)
        w.fact('dragon.alert', False)
        s.navigation = nav_lib.set_barrier(s.navigation, SCENARIO.guard.barrier_id, True)
        dragon = next(e for e in s.entities if e.entity_id == DRAGON_ID)
        dragon.position = (11.0, 2.0, 14.0)
        for footprint in s.navigation.solid_footprints:
            if footprint.entity_id == DRAGON_ID:
                footprint.x, footprint.z = (10, 12), (13, 15)
        w.emit('guardian_freed', DRAGON_ID, 'The royal seal broke the binding. The dragon stepped away from the stairs.')
        return None
    if interaction.type == 'ring':
        target = interaction.parameters.target_entity_id
        guard = SCENARIO.guard
        _mark_activated(w, interaction.interaction_id)
        if target != guard.entity_id:
            w.notes.append(f'{entity.entity_id} rang; nothing answers.')
        elif not s.facts['dragon.alive']:
            w.notes.append(f'{entity.entity_id} rang; {target} does not respond.')
        elif not s.facts['dragon.can_hear']:
            w.notes.append(f'{entity.entity_id} rang; {target} cannot hear it, so there is no effect.')
        elif s.facts['dragon.distracted']:
            w.notes.append(f'{entity.entity_id} rang; {target} is already distracted.')
        else:
            w.fact('dragon.distracted', True)
            w.fact('dragon.alert', False)
            s.navigation = nav_lib.set_barrier(s.navigation, guard.barrier_id, True)
            w.changed()
            w.emit('dragon_distracted', target, f'{player} rang {entity.entity_id}; {target} turned toward the sound and left the stairs unguarded.',
                   milestone=MS_DRAGON_DISTRACTED)
        return None
    if interaction.type == 'toggle':
        target = interaction.parameters.target_entity_id
        barrier = next((b for b in s.navigation.barriers if b.entity_id == target and b.kind == 'gate'), None)
        if barrier is None:
            return _rejection('INVALID_TARGET', f'{target} is not a gate.')
        x, _, z = s.player_position
        if barrier.open and _xz_dist_to_segment(x, z, barrier.segment) < RULES.player_radius_m - _EPS:
            return _rejection('GATE_OCCUPIED', f'{player} is standing in the gateway; {target} cannot close.')
        opening = not barrier.open
        s.navigation = nav_lib.set_barrier(s.navigation, barrier.barrier_id, opening)
        w.fact('gate.open', opening)
        w.changed()
        _mark_activated(w, interaction.interaction_id)
        if opening:
            w.emit('gate_opened', target, f'{player} opened {target}.', milestone=MS_GATE_OPENED)
        else:
            w.emit('gate_closed', target, f'{player} closed {target}.')
        return None
    if interaction.type == 'pickup':
        item = interaction.parameters.item_id
        s.inventory.append(item)
        if item == SEAL_ID:
            w.fact('seal.owner', player)
        entity.status = 'carried'
        w.changed()
        _mark_activated(w, interaction.interaction_id)
        dragon = 'alive' if s.facts['dragon.alive'] else 'not alive'
        calm = 'distracted' if s.facts['dragon.distracted'] else 'undistracted'
        w.emit('seal_collected', item, f'{player} collected {item}; dragon_1 is {dragon} and {calm}.', milestone=MS_SEAL_COLLECTED)
        return None
    return _rejection('UNAVAILABLE', f'Interaction type {interaction.type} is not supported.')


def _resolve_arrival(w: _Work, command_id: str, ref: InteractionRef) -> None:
    """Approach-before-use: recheck the same target against the newest state; never swap targets."""
    entity, interaction, rejection = _lookup(w.s, ref.entity_id, ref.interaction_id)
    if rejection is None:
        code = _reach_problem(w.s, w.s.player_position, entity)
        rejection = _reach_rejection(code, entity) if code else _apply_effect(w, entity, interaction)
    if rejection is not None:
        w.arrivals.append(ArrivalRejection(command_id=command_id, entity_id=ref.entity_id, interaction_id=ref.interaction_id, rejection=rejection))


# ---------------------------------------------------------------- movement starts

def _anchor(s: WorldState) -> datetime:
    """Start time for a new movement: the current movement's last integrated tick, else now."""
    m = s.movement
    if m is None:
        return s.simulated_at
    return _tick_time(m.started_at, _ticks(m.started_at, s.simulated_at))


def _start_route(w: _Work, command_id: str, path: list[Vec3], pending: InteractionRef | None) -> None:
    s = w.s
    started = _anchor(s)
    last_k = max(1, math.ceil(sum(_legs(path)) * TICK_HZ / RULES.speed_mps - 1e-9))
    w.set_movement(RouteMovement(
        mode='route', movement_seq=s.movement_seq + 1, command_id=command_id,
        path=[(float(x), float(y), float(z)) for x, y, z in path], speed_mps=RULES.speed_mps,
        started_at=started, arrives_at=_tick_time(started, last_k), pending_interaction=pending,
    ))


def _start_direction(w: _Work, command_id: str, direction: tuple[float, float]) -> None:
    s = w.s
    length = math.hypot(*direction)
    unit = (direction[0] / length, direction[1] / length)
    w.set_movement(DirectionMovement(
        mode='direction', movement_seq=s.movement_seq + 1, command_id=command_id, origin=s.player_position,
        direction=unit, speed_mps=RULES.speed_mps, started_at=_anchor(s), expires_at=s.simulated_at + INPUT_EXPIRY,
    ))


# ---------------------------------------------------------------- public API

def _check_now(now: datetime) -> None:
    if now.tzinfo is None or now.utcoffset() != timedelta(0):
        raise ValueError('now must be an aware UTC datetime.')


def advance(state: WorldState, now: datetime) -> RuleResult:
    """Integrate motion to `now` and commit any consequences. Idempotent for the same `now`."""
    _check_now(now)
    w = _Work(state)
    _run(w, now)
    return w.result()


def next_settle_at(state: WorldState) -> datetime | None:
    """When `advance` next has something to commit: the first tick that changes world truth
    (region crossing, guard alert/calm, objective) or ends the motion. None when standing still."""
    if state.movement is None:
        return None
    w = _Work(state)
    end = _movement_end(state.movement)
    hit = _run(w, end, stop_on_change=True)
    return hit if hit is not None else w.s.simulated_at


def apply_command(state: WorldState, cmd: InputCommand, now: datetime) -> RuleResult:
    """Apply an input command (move_to, move_input, stop, interact) at `now` after advancing to it."""
    if not isinstance(cmd, (MoveToCommand, MoveInputCommand, StopCommand, InteractCommand)):
        raise TypeError(f'rules.apply_command handles input commands only, not {getattr(cmd, "type", cmd)!r}.')
    _check_now(now)
    if cmd.input_seq <= state.last_input_seq:
        return RuleResult(state=state.model_copy(deep=True), accepted=False,
                          rejection=_rejection('STALE_INPUT', f'input_seq {cmd.input_seq} is not after {state.last_input_seq}.'),
                          outcomes=[], milestones=[], world_changed=False, movement_changed=False)
    w = _Work(state)
    _run(w, now)
    rejection = _handle(w, cmd)
    if rejection is not None:
        return w.result(accepted=False, rejection=rejection)
    w.s.last_input_seq = cmd.input_seq
    _check_objective(w)
    return w.result()


def _handle(w: _Work, cmd: InputCommand) -> CommandRejection | None:
    s = w.s
    if isinstance(cmd, MoveToCommand):
        path = nav_lib.find_path(s.player_position, cmd.payload.destination, s.navigation)
        if path is None or len(path) > RULES.max_route_waypoints:
            return _rejection('UNREACHABLE', 'That place is not reachable.')
        _start_route(w, cmd.command_id, path, None)
        return None
    if isinstance(cmd, MoveInputCommand):
        _start_direction(w, cmd.command_id, cmd.payload.direction)
        return None
    if isinstance(cmd, StopCommand):
        w.settle()
        return None
    payload = cmd.payload
    entity, interaction, rejection = _lookup(s, payload.entity_id, payload.interaction_id)
    if rejection is not None:
        return rejection
    code = _reach_problem(s, s.player_position, entity)
    if code is None:
        rejection = _apply_effect(w, entity, interaction)
        if rejection is None:
            w.settle()  # a use replaces the movement plan
        return rejection
    if not payload.approach:
        return _reach_rejection(code, entity)
    path = _approach_path(s, entity)
    if path is None:
        return _rejection('UNREACHABLE', f'No reachable place to use {entity.entity_id}.')
    _start_route(w, cmd.command_id, path, InteractionRef(entity_id=entity.entity_id, interaction_id=interaction.interaction_id))
    return None


def activate_continuation(state: WorldState, plan: CandidatePlan, now: datetime) -> RuleResult:
    """Atomically apply a selected plan's navigation patch, new entities and objective at `now`.

    Refuses (accepted=False, state only advanced) when the objective was already completed, a
    precondition no longer holds, the patch is invalid or touches the guard barrier (it follows
    dragon.distracted), an entity ID already exists, a referenced interaction is missing, or the patch
    would remove support/clearance under the player. A moving route that the patch invalidates stops.
    """
    _check_now(now)
    w = _Work(state)
    _run(w, now)
    s = w.s

    def refuse(code: str, message: str) -> RuleResult:
        return w.result(accepted=False, rejection=_rejection(code, message))

    objective = plan.objective
    if objective.objective_id in s.completed_objective_ids:
        return refuse('UNAVAILABLE', f'Objective {objective.objective_id} is already completed and cannot be reissued.')
    if plan.branch_id != s.branch_id:
        return refuse('INVALID_TARGET', 'Plan belongs to another branch.')
    for precondition in plan.preconditions:
        if s.facts.get(precondition.fact_key) != precondition.value:
            return refuse('UNAVAILABLE', f'Precondition {precondition.fact_key} = {precondition.value} no longer holds.')
    barriers = {b.barrier_id: b for b in s.navigation.barriers}
    if any(barriers.get(u.barrier_id) is not None and barriers[u.barrier_id].kind == 'guard' for u in plan.navigation_patch.barrier_updates):
        return refuse('INVALID_TARGET', 'The guard barrier follows dragon.distracted and cannot be patched.')
    try:
        nav = nav_lib.apply_patch(s.navigation, plan.navigation_patch)
    except ValueError as error:
        return refuse('INVALID_TARGET', str(error))
    existing = {e.entity_id for e in s.entities}
    if any(e.entity_id in existing or e.entity_id == s.player_id for e in plan.entities):
        return refuse('INVALID_TARGET', 'Plan entity IDs collide with existing entities.')
    new_entities = [e.model_copy(deep=True, update={'status': 'active'}) for e in plan.entities]
    available = {(i.entity_id, i.interaction_id) for e in [*s.entities, *new_entities] for i in e.interactions}
    missing = [i.interaction_id for i in plan.interactions if (i.entity_id, i.interaction_id) not in available]
    if missing:
        return refuse('INVALID_TARGET', f'Plan references missing interactions: {", ".join(missing)}.')
    x, _, z = s.player_position
    if not nav_lib.is_standable(x, z, nav):
        return refuse('OBSTRUCTED', 'Activation would remove support or clearance under the player.')

    # Apply atomically.
    m = s.movement
    if isinstance(m, RouteMovement):
        k = _ticks(m.started_at, s.simulated_at)
        remaining = _remaining_route(m, s.player_position, k)
        if not all(nav_lib.can_traverse(a, b, nav) for a, b in zip(remaining, remaining[1:])):
            w.settle()
            if m.pending_interaction is not None:
                w.arrivals.append(ArrivalRejection(
                    command_id=m.command_id, entity_id=m.pending_interaction.entity_id,
                    interaction_id=m.pending_interaction.interaction_id,
                    rejection=_rejection('OBSTRUCTED', 'The route changed before arrival.')))
    old_gate = s.facts['gate.open']
    gate_barrier = next((b for b in nav.barriers if b.barrier_id == SCENARIO.side_route.barrier_id), None)
    was_bridge = s.facts['bridge.active']
    s.navigation = nav
    s.entities.extend(new_entities)
    w.changed()
    if gate_barrier is not None and gate_barrier.open != old_gate:
        w.fact('gate.open', gate_barrier.open)
        gate_id = gate_barrier.entity_id
        if gate_barrier.open:
            w.emit('gate_opened', gate_id, f'{gate_id} opened as the scene changed.', milestone=MS_GATE_OPENED)
        else:
            w.emit('gate_closed', gate_id, f'{gate_id} closed as the scene changed.')
    bridge_active = any(r.active for r in nav.regions if r.requires_bridge)
    w.fact('bridge.active', bridge_active)
    if bridge_active and not was_bridge:
        bridge_id = next((e.entity_id for e in new_entities if e.template == 'bridge'), SCENARIO.sockets[0].entity_id)
        w.emit('bridge_activated', bridge_id, f'{bridge_id} now spans the gap to the far landing.', milestone=MS_BRIDGE_ACTIVATED)
    s.active_objective = objective.model_copy(deep=True)
    _check_objective(w)
    return w.result()
