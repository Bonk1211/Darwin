"""Darwin validation and selection (pure, deterministic, no I/O; never mutates its inputs).

Darwin decides which proposed continuation (CandidatePlan) may run. Hard checks come first; each
check is a `ValidationCheck{code, passed, detail}` with a concrete detail and a plan is eligible only
when every check passes. Among eligible plans the declared policy (PRD §1) ranks by:

1. ``goal_match``: +1 when the plan advances the current unfinished objective (same objective ID,
   or its objective contains every predicate of the unfinished objective), plus one per applicable
   stated *goal* tag (``retrieve_seal``, ``escape``) that the plan claims and that was verified;
2. ``preference_match``: one per applicable stated *preference* tag (``no_harm``) that the plan
   claims and that was verified;
3. for a replan triggered by collecting the seal via the undistracted bypass, a new playable scene;
4. lower ``preparation_units`` (``PREPARATION_UNITS``: prepared reuse 0, bell 1, bridge 2; a workload heuristic,
   not measured time);
5. original candidate order.

"Applicable" stated intents are the non-superseded ones in the SelectionContext. With no unfinished
objective and no stated intent those factors are neutral (0); intent is never invented. Intent
claims (`intent_matches`) are verified independently during validation and a false claim fails the
plan (``INTENT_CLAIMS_VERIFIED``): a dishonest plan is rejected rather than merely down-ranked.

Check codes (stable):

* ``BRANCH_MATCH``: the plan was proposed for the state's branch.
* ``SOURCE_REVISION``: the plan's source revision is not newer than the state.
* ``PRECONDITIONS_HOLD``: every declared precondition equals the current fact.
* ``REFERENCES_EXIST``: every referenced entity/item/interaction/speaker exists in the state or is
  declared by the plan; new entities do not reuse existing IDs; reused interaction IDs match.
* ``MECHANICS_SUPPORTED``: every mechanic tag is in the context's supported set.
* ``MECHANICS_CONSISTENT``: tags are backed by real plan content and current facts (e.g. sound
  distraction needs a ring on a bell aimed at a dragon that is alive and can hear: the deaf-dragon
  rule), interactions have legal owner/target pairs, and no executable content is left undeclared.
* ``OBJECTIVE_NOT_COMPLETED``: the objective was not completed and is not already satisfied.
* ``OBJECTIVE_NEW_PLAYABLE``: the plan changes something playable (route, entity, interaction or
  objective), and a navigation patch or pure location objective adds access that does not exist yet.
* ``OBJECTIVE_REACHABLE``: with the plan's patch and the interactions available to the player,
  every location target is reachable by path and every interaction target is within reach.
* ``PATCH_ALLOWED``: only reserved regions (with their socket's bridge) are activated, only gate
  barriers change, and nothing removes support under, closes a barrier on, or cuts off the player.
* ``SCENE_SPEC_FIT``: at most one new generated scene (bridge/bell), pending until activation;
  bridges fit the reserved socket (span, width, anchors, regions); bells stand on free ground.
* ``INTENT_CLAIMS_VERIFIED``: each claimed intent tag holds for the plan's actual content.
* ``DISTINCT_MECHANISM`` (validate_all only): a later candidate repeating an earlier candidate's
  mechanic tag set is not a real alternative and fails; the earlier one passes.
"""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import get_args

from app import navigation as nav_lib
from app.contracts import (
    SceneLimits, CandidatePlan, CandidateValidation, Entity, Interaction, IntentTag, MechanicTag, Navigation,
    NavigationPatch, Objective, SelectionRanking, SelectionResult, ValidationCheck,
)
from app.scenario import DRAGON_ID, INSPECT_WITH_SEAL, RELEASE_ID, SHACKLE_ID, SHACKLE_POSITION, SCENARIO, SEAL_ID, BridgeSocket
from app.state import WorldState

# --- Policy constants -------------------------------------------------------------------------------

PREPARATION_UNITS: dict[str, int] = {'prepared': 0, 'shackle': 1, 'bell': 1, 'bridge': 2}
SUPPORTED_MECHANICS: frozenset[str] = frozenset(get_args(MechanicTag))
GOAL_INTENTS: frozenset[str] = frozenset({'retrieve_seal', 'escape'})
PREFERENCE_INTENTS: frozenset[str] = frozenset({'no_harm'})
GENERATED_TEMPLATES: tuple[str, ...] = ('bridge', 'bell', 'shackle')
SUPPORTED_TEMPLATE_VERSIONS = {'bridge': (1,), 'bell': (1,), 'shackle': (1,)}
MAX_NEW_ENTITIES = 1
MAX_CANDIDATES = 2
# Placement tolerances and template bounds are proposed defaults, not measured limits.
SOCKET_TOLERANCE_M = 0.05
BRIDGE_MAX_THICKNESS_M = 1.0
BELL_MAX_DIMENSIONS_M = (2.0, 3.0, 2.0)

BRANCH_MATCH = 'BRANCH_MATCH'
SOURCE_REVISION = 'SOURCE_REVISION'
PRECONDITIONS_HOLD = 'PRECONDITIONS_HOLD'
REFERENCES_EXIST = 'REFERENCES_EXIST'
MECHANICS_SUPPORTED = 'MECHANICS_SUPPORTED'
MECHANICS_CONSISTENT = 'MECHANICS_CONSISTENT'
OBJECTIVE_NOT_COMPLETED = 'OBJECTIVE_NOT_COMPLETED'
OBJECTIVE_NEW_PLAYABLE = 'OBJECTIVE_NEW_PLAYABLE'
OBJECTIVE_REACHABLE = 'OBJECTIVE_REACHABLE'
PATCH_ALLOWED = 'PATCH_ALLOWED'
SCENE_SPEC_FIT = 'SCENE_SPEC_FIT'
INTENT_CLAIMS_VERIFIED = 'INTENT_CLAIMS_VERIFIED'
DISTINCT_MECHANISM = 'DISTINCT_MECHANISM'

CANDIDATE_CHECK_CODES: tuple[str, ...] = (
    BRANCH_MATCH, SOURCE_REVISION, PRECONDITIONS_HOLD, REFERENCES_EXIST, MECHANICS_SUPPORTED, MECHANICS_CONSISTENT,
    OBJECTIVE_NOT_COMPLETED, OBJECTIVE_NEW_PLAYABLE, OBJECTIVE_REACHABLE, PATCH_ALLOWED, SCENE_SPEC_FIT,
    INTENT_CLAIMS_VERIFIED,
)
# Activation-time revalidation: everything that depends on the live world. Ordered so that the most
# explanatory failure (a completed objective) comes first in supersession reasons.
REVALIDATION_CODES: tuple[str, ...] = (
    OBJECTIVE_NOT_COMPLETED, BRANCH_MATCH, SOURCE_REVISION, PRECONDITIONS_HOLD, MECHANICS_CONSISTENT,
    REFERENCES_EXIST, PATCH_ALLOWED, SCENE_SPEC_FIT, OBJECTIVE_REACHABLE,
)
MAX_TEXT = 1000


@dataclass(frozen=True)
class StatedIntent:
    """An explicit player statement mapped to a supported intent tag (never inferred from play)."""
    evidence_id: str
    tags: frozenset[IntentTag]
    source_event_id: int
    superseded: bool


@dataclass(frozen=True)
class SelectionContext:
    unfinished_objective: Objective | None
    completed_objective_ids: frozenset[str]
    stated_intents: tuple[StatedIntent, ...]
    supported_mechanics: frozenset[MechanicTag]
    scene_limits: SceneLimits | None = None
    seal_bypass: bool = False
    guard_encounter: bool = False
    rescue: bool = False


def make_context(state: WorldState, *, stated_intents: Sequence[StatedIntent] = (),
                 supported_mechanics: Iterable[str] = SUPPORTED_MECHANICS,
                 scene_limits: SceneLimits | None = None, seal_bypass: bool = False,
                 guard_encounter: bool = False, rescue: bool = False) -> SelectionContext:
    """Convenience: derive the unfinished objective and completed IDs from the state."""
    completed = frozenset(state.completed_objective_ids)
    objective = None if guard_encounter or rescue else state.active_objective
    if objective is not None and (objective.objective_id in completed or _objective_satisfied(objective, state)):
        objective = None
    return SelectionContext(
        unfinished_objective=objective.model_copy(deep=True) if objective else None,
        completed_objective_ids=completed, stated_intents=tuple(stated_intents),
        supported_mechanics=frozenset(supported_mechanics), scene_limits=scene_limits, seal_bypass=seal_bypass,
        guard_encounter=guard_encounter, rescue=rescue,
    )


# --- Formatting --------------------------------------------------------------------------------------

def _clip(text: str) -> str:
    text = text.strip() or 'No detail.'
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 3] + '...'


def _check(code: str, passed: bool, detail: str) -> ValidationCheck:
    return ValidationCheck(code=code, passed=passed, detail=_clip(detail))


def _fmt(value: object) -> str:
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return 'unset' if value is None else str(value)


def _num(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f'{value:g}'


def _pt(point: Sequence[float]) -> str:
    return '[' + ','.join(_num(v) for v in point) + ']'


def _fail_or_pass(code: str, problems: list[str], ok: str) -> ValidationCheck:
    return _check(code, not problems, '; '.join(problems) + '.' if problems else ok)


# --- World helpers -----------------------------------------------------------------------------------

def _state_entities(state: WorldState) -> dict[str, Entity]:
    return {entity.entity_id: entity for entity in state.entities}


def _entity_lookup(state: WorldState, c: CandidatePlan) -> dict[str, Entity]:
    """Existing entities overlaid with entities the plan declares (plan entities never replace existing)."""
    entities = _state_entities(state)
    for entity in c.entities:
        entities.setdefault(entity.entity_id, entity)
    return entities


def _plan_interactions(c: CandidatePlan) -> list[Interaction]:
    """Executable content of the plan: listed interactions plus those on its new entities (deduplicated)."""
    seen: set[tuple[str, str]] = set()
    result: list[Interaction] = []
    for interaction in [*c.interactions, *(i for e in c.entities for i in e.interactions)]:
        key = (interaction.entity_id, interaction.interaction_id)
        if key not in seen:
            seen.add(key)
            result.append(interaction)
    return result


def _world_interactions(state: WorldState) -> list[tuple[Entity, Interaction]]:
    return [(entity, interaction) for entity in state.entities for interaction in entity.interactions]


def _owns(state: WorldState, owner: str, item: str) -> bool:
    if owner == state.player_id and item in state.inventory:
        return True
    return item == SEAL_ID and state.facts.get('seal.owner') == owner


def _predicate_satisfied(predicate, state: WorldState) -> bool:
    params = predicate.parameters
    if predicate.type == 'at_cell':
        if params.entity_id == state.player_id:
            position = state.player_position
        else:
            entity = _state_entities(state).get(params.entity_id)
            if entity is None:
                return False
            position = entity.position
        return nav_lib.cell_of(position[0], position[2]) == tuple(params.cell)
    if predicate.type == 'owns_item':
        return _owns(state, params.owner_id, params.item_id)
    return params.interaction_id in state.activated_interaction_ids


def _objective_satisfied(objective: Objective, state: WorldState) -> bool:
    return all(_predicate_satisfied(p, state) for p in objective.all_of)


def _describe_satisfied(predicate, state: WorldState) -> str:
    params = predicate.parameters
    if predicate.type == 'at_cell':
        return f'{params.entity_id} is already at cell {_pt(params.cell)}'
    if predicate.type == 'owns_item':
        return f'{params.item_id} is already owned by {params.owner_id}'
    return f'interaction {params.interaction_id} was already activated'


def _socket_for_entity(entity_id: str) -> BridgeSocket | None:
    return next((s for s in SCENARIO.sockets if s.entity_id == entity_id), None)


def _socket_for_region(region_id: str) -> BridgeSocket | None:
    return next((s for s in SCENARIO.sockets if region_id in s.activates_region_ids), None)


def _spawn_region_id() -> str | None:
    region = nav_lib.region_at(SCENARIO.spawn[0], SCENARIO.spawn[2], SCENARIO.navigation)
    return region.region_id if region else None


# --- Reachability ------------------------------------------------------------------------------------

@lru_cache(maxsize=128)
def _flood_cached(nav_json: str, start: tuple[float, float, float]) -> tuple[tuple[int, int], ...]:
    nav = Navigation.model_validate_json(nav_json)
    nodes: set[tuple[int, int]] = set()
    for region in nav.regions:
        if not region.active:
            continue
        for cx in range(int(region.x[0]), int(region.x[1])):
            for cz in range(int(region.z[0]), int(region.z[1])):
                if nav_lib.is_standable(cx + 0.5, cz + 0.5, nav):
                    nodes.add((cx, cz))
    if not nav_lib.is_standable(start[0], start[2], nav):
        return ()
    home = nav_lib.cell_of(start[0], start[2])
    seeds = [cell for cell in [home, *((home[0] + dx, home[1] + dz) for dx, dz in nav_lib.NEIGHBOUR_ORDER)]
             if cell in nodes and nav_lib.can_traverse(start, (cell[0] + 0.5, 0.0, cell[1] + 0.5), nav)]
    seen = dict.fromkeys(seeds)
    queue = deque(seeds)
    while queue:
        cell = queue.popleft()
        a = (cell[0] + 0.5, 0.0, cell[1] + 0.5)
        for dx, dz in nav_lib.NEIGHBOUR_ORDER:
            nxt = (cell[0] + dx, cell[1] + dz)
            if nxt in seen or nxt not in nodes:
                continue
            if nav_lib.can_traverse(a, (nxt[0] + 0.5, 0.0, nxt[1] + 0.5), nav):
                seen[nxt] = None
                queue.append(nxt)
    return tuple(seen)


def _reachable_cells(start: Sequence[float], nav: Navigation) -> tuple[tuple[int, int], ...]:
    """Cells whose centres the player can walk to (4-neighbour flood, same edge rule as find_path)."""
    return _flood_cached(nav.model_dump_json(), (float(start[0]), float(start[1]), float(start[2])))


@dataclass(frozen=True)
class _Access:
    """What the player can reach: navigation after every reachable barrier-opening interaction."""
    nav: Navigation
    cells: frozenset[tuple[int, int]]
    positions: tuple[tuple[float, float, float], ...]


def _use_positions(start: Sequence[float], nav: Navigation, cells: Iterable[tuple[int, int]]) -> tuple:
    positions = [tuple(start)]
    for cx, cz in cells:
        height = nav_lib.surface_height(cx + 0.5, cz + 0.5, nav)
        if height is not None:
            positions.append((cx + 0.5, height, cz + 0.5))
    return tuple(positions)


def _usable(entity: Entity, access_nav: Navigation, positions: Sequence[Sequence[float]]) -> bool:
    """Can the player stand somewhere reachable and use `entity` within reach?

    Mirrors rules.py: the target's own footprint and its own barrier (e.g. the gate mechanism
    and the gate edge) are ignored, so Darwin's reachability matches what the game allows.
    """
    own = [f.footprint_id for f in access_nav.solid_footprints if f.entity_id == entity.entity_id]
    own_barriers = [b.barrier_id for b in access_nav.barriers if b.entity_id == entity.entity_id]
    tx, ty, tz = entity.position
    reach = nav_lib.INTERACTION_REACH_M
    for p in positions:
        if abs(p[0] - tx) > reach or abs(p[2] - tz) > reach:
            continue
        if nav_lib.within_reach(tuple(p), (tx, ty, tz), access_nav, ignore_footprint_ids=own,
                                 ignore_barrier_ids=own_barriers):
            return True
    return False


def _opens(interaction: Interaction, entities: dict[str, Entity], nav: Navigation, facts: dict) -> list[str]:
    """Closed barriers this interaction would open under the authored rules (ring distracts a hearing,
    living dragon and opens its guard edge; toggle opens its gate edge)."""
    if interaction.type == 'ring':
        target = entities.get(interaction.parameters.target_entity_id)
        if target is None or target.template != 'dragon' or not (facts.get('dragon.alive') and facts.get('dragon.can_hear')):
            return []
        return [b.barrier_id for b in nav.barriers if b.kind == 'guard' and b.entity_id == target.entity_id and not b.open]
    if interaction.type == 'toggle':
        target_id = interaction.parameters.target_entity_id
        return [b.barrier_id for b in nav.barriers if b.kind == 'gate' and b.entity_id == target_id and not b.open]
    return []


def _access(state: WorldState, nav: Navigation, interactions: list[tuple[Entity, Interaction]],
            entities: dict[str, Entity]) -> _Access:
    start = state.player_position
    while True:
        cells = _reachable_cells(start, nav)
        positions = _use_positions(start, nav, cells)
        opened: list[str] = []
        for entity, interaction in interactions:
            barrier_ids = [b for b in _opens(interaction, entities, nav, state.facts) if b not in opened]
            if barrier_ids and _usable(entity, nav, positions):
                opened.extend(barrier_ids)
        if not opened:
            return _Access(nav=nav, cells=frozenset(cells), positions=positions)
        nav = nav_lib.apply_patch(nav, NavigationPatch(
            activate_region_ids=[], barrier_updates=[{'barrier_id': b, 'open': True} for b in opened]))


def _target_reachable(start: Sequence[float], cell: Sequence[int], nav: Navigation) -> bool:
    x, z = cell[0] + 0.5, cell[1] + 0.5
    height = nav_lib.surface_height(x, z, nav)
    return height is not None and nav_lib.find_path(tuple(start), (x, height, z), nav) is not None


class _Analysis:
    """Per-(candidate, state) lazily computed facts shared by several checks."""

    def __init__(self, c: CandidatePlan, state: WorldState):
        self.c = c
        self.state = state
        self.entities = _entity_lookup(state, c)
        self.plan_interactions = _plan_interactions(c)
        self.world_pairs = _world_interactions(state)
        self.plan_pairs = [(self.entities[i.entity_id], i) for i in self.plan_interactions if i.entity_id in self.entities]
        self._patched: tuple[Navigation | None, str | None] | None = None
        self._with: _Access | None = None
        self._without: _Access | None = None

    @property
    def patched(self) -> tuple[Navigation | None, str | None]:
        if self._patched is None:
            try:
                self._patched = (nav_lib.apply_patch(self.state.navigation, self.c.navigation_patch), None)
            except ValueError as error:
                self._patched = (None, str(error))
        return self._patched

    def access_with(self) -> _Access | None:
        """Plan applied: patched navigation, world plus plan interactions."""
        nav, _ = self.patched
        if nav is None:
            return None
        if self._with is None:
            self._with = _access(self.state, nav, self.world_pairs + self.plan_pairs, self.entities)
        return self._with

    def access_without(self) -> _Access:
        """Plan absent: current navigation and existing world interactions only."""
        if self._without is None:
            self._without = _access(self.state, self.state.navigation, self.world_pairs, _state_entities(self.state))
        return self._without

    def pickup_entity(self, item_id: str) -> Entity | None:
        for entity in self.entities.values():
            for interaction in entity.interactions:
                if interaction.type == 'pickup' and interaction.parameters.item_id == item_id:
                    return entity
        for interaction in self.plan_interactions:
            if interaction.type == 'pickup' and interaction.parameters.item_id == item_id:
                return self.entities.get(interaction.entity_id)
        return None

    def interaction_entity(self, interaction_id: str) -> Entity | None:
        for entity in self.entities.values():
            if any(i.interaction_id == interaction_id for i in entity.interactions):
                return entity
        for interaction in self.plan_interactions:
            if interaction.interaction_id == interaction_id:
                return self.entities.get(interaction.entity_id)
        return None

    def target_ok(self, predicate, access: _Access) -> tuple[bool, str]:
        """Is one unsatisfied objective predicate achievable under `access`? Returns (ok, description)."""
        params = predicate.parameters
        player = self.state.player_id
        if predicate.type == 'at_cell':
            if params.entity_id != player:
                return False, f'only {player} can move; {params.entity_id} cannot be brought to cell {_pt(params.cell)}'
            if _target_reachable(self.state.player_position, params.cell, access.nav):
                return True, f'cell {_pt(params.cell)} is reachable'
            return False, f'cell {_pt(params.cell)} is not reachable from {player} at {_pt(self.state.player_position)}'
        if predicate.type == 'owns_item':
            if params.owner_id != player:
                return False, f'only {player} can acquire items, not {params.owner_id}'
            entity = self.pickup_entity(params.item_id)
            if entity is None:
                return False, f'no pickup interaction exists for {params.item_id}'
            if _usable(entity, access.nav, access.positions):
                return True, f'{params.item_id} can be picked up within reach'
            return False, f'{params.item_id} cannot be reached within {_num(nav_lib.INTERACTION_REACH_M)} m'
        entity = self.interaction_entity(params.interaction_id)
        if entity is None:
            return False, f'interaction {params.interaction_id} does not exist'
        if _usable(entity, access.nav, access.positions):
            return True, f'{params.interaction_id} on {entity.entity_id} is usable within reach'
        return False, f'{params.interaction_id} on {entity.entity_id} cannot be reached within {_num(nav_lib.INTERACTION_REACH_M)} m'

    def open_targets(self) -> list:
        return [p for p in self.c.objective.all_of if not _predicate_satisfied(p, self.state)]


# --- Individual checks -------------------------------------------------------------------------------

def _check_branch(a: _Analysis) -> ValidationCheck:
    c, state = a.c, a.state
    if c.branch_id == state.branch_id:
        return _check(BRANCH_MATCH, True, f'Plan branch {c.branch_id} matches the current branch.')
    return _check(BRANCH_MATCH, False, f'Plan was proposed for branch {c.branch_id} but the world is on branch {state.branch_id}.')


def _check_revision(a: _Analysis) -> ValidationCheck:
    c, state = a.c, a.state
    if c.source_revision <= state.revision:
        return _check(SOURCE_REVISION, True, f'Source revision {c.source_revision} <= current revision {state.revision}.')
    return _check(SOURCE_REVISION, False, f'Source revision {c.source_revision} is newer than current revision {state.revision}.')


def _check_preconditions(a: _Analysis) -> ValidationCheck:
    facts = a.state.facts
    if not a.c.preconditions:
        return _check(PRECONDITIONS_HOLD, True, 'Plan declares no preconditions.')
    problems = [f'{p.fact_key} is {_fmt(facts.get(p.fact_key))} but the plan requires {_fmt(p.value)}'
                for p in a.c.preconditions if facts.get(p.fact_key) != p.value]
    held = ', '.join(f'{p.fact_key}={_fmt(p.value)}' for p in a.c.preconditions)
    return _fail_or_pass(PRECONDITIONS_HOLD, problems, f'All preconditions hold: {held}.')


def _check_references(a: _Analysis) -> ValidationCheck:
    c, state = a.c, a.state
    problems: list[str] = []
    existing = _state_entities(state)
    known = set(existing) | {state.player_id}
    plan_ids = [e.entity_id for e in c.entities]
    for entity_id in sorted({i for i in plan_ids if plan_ids.count(i) > 1}):
        problems.append(f'plan declares entity {entity_id} more than once')
    for entity in c.entities:
        if entity.entity_id in known:
            problems.append(f'new entity {entity.entity_id} reuses an existing world ID')
        for interaction in entity.interactions:
            if interaction.entity_id != entity.entity_id:
                problems.append(f'interaction {interaction.interaction_id} is listed on {entity.entity_id} but names {interaction.entity_id}')
    all_ids = known | set(plan_ids)
    existing_interactions = {i.interaction_id: i for e in state.entities for i in e.interactions}
    declared: dict[str, Interaction] = {}
    for interaction in [*c.interactions, *(i for e in c.entities for i in e.interactions)]:
        iid = interaction.interaction_id
        if interaction.entity_id == state.player_id:
            problems.append(f'interaction {iid} is attached to the player, which has no interactions')
        elif interaction.entity_id not in all_ids:
            problems.append(f'interaction {iid} references unknown entity {interaction.entity_id}')
        if iid in existing_interactions and existing_interactions[iid] != interaction:
            problems.append(f'interaction {iid} already exists with a different owner or definition')
        if iid in declared and declared[iid] != interaction:
            problems.append(f'plan defines interaction {iid} twice with different content')
        declared.setdefault(iid, interaction)
        params = interaction.parameters
        for label in ('target_entity_id', 'item_id'):
            ref = getattr(params, label, None)
            if ref is not None and ref not in all_ids:
                problems.append(f'interaction {iid} {label} references unknown entity {ref}')
    interaction_ids = set(existing_interactions) | set(declared)
    predicates = [*c.objective.all_of, *(p for d in c.dialogue for p in d.requires)]
    for predicate in predicates:
        params = predicate.parameters
        if predicate.type == 'at_cell' and params.entity_id not in all_ids:
            problems.append(f'at_cell references unknown entity {params.entity_id}')
        elif predicate.type == 'owns_item':
            if params.owner_id not in all_ids:
                problems.append(f'owns_item references unknown owner {params.owner_id}')
            if params.item_id not in all_ids:
                problems.append(f'owns_item references unknown item {params.item_id}')
        elif predicate.type == 'interaction_activated' and params.interaction_id not in interaction_ids:
            problems.append(f'interaction_activated references unknown interaction {params.interaction_id}')
    for dialogue in c.dialogue:
        if dialogue.speaker_id not in all_ids:
            problems.append(f'dialogue speaker {dialogue.speaker_id} does not exist')
    return _fail_or_pass(REFERENCES_EXIST, problems,
                         f'All referenced entities, items and interactions exist or are declared by the plan ({len(predicates)} predicates, {len(declared)} interactions).')


def _check_supported(a: _Analysis, ctx: SelectionContext) -> ValidationCheck:
    tags = list(dict.fromkeys(a.c.mechanic_tags))
    unsupported = [t for t in tags if t not in ctx.supported_mechanics]
    if unsupported:
        return _check(MECHANICS_SUPPORTED, False, f'Unsupported mechanic tags: {", ".join(unsupported)}; supported: {", ".join(sorted(ctx.supported_mechanics)) or "none"}.')
    return _check(MECHANICS_SUPPORTED, True, f'All mechanic tags are supported: {", ".join(tags)}.')


def _check_consistent(a: _Analysis) -> ValidationCheck:
    c, state, entities = a.c, a.state, a.entities
    facts = state.facts
    tags = set(c.mechanic_tags)
    problems: list[str] = []
    backing: list[str] = []
    rings, toggles, pickups = [], [], []

    def template(entity_id: str) -> str | None:
        entity = entities.get(entity_id)
        return entity.template if entity else None

    for interaction in a.plan_interactions:
        iid, owner = interaction.interaction_id, interaction.entity_id
        if interaction.type == 'ring':
            target = interaction.parameters.target_entity_id
            if template(owner) != 'bell' or template(target) != 'dragon':
                problems.append(f'ring {iid} must be on a bell and target a dragon ({owner} -> {target})')
            else:
                rings.append(interaction)
        elif interaction.type == 'toggle':
            if template(owner) != 'gate' or interaction.parameters.target_entity_id != owner:
                problems.append(f'toggle {iid} must be a gate toggling itself')
            else:
                toggles.append(interaction)
        elif interaction.type == 'pickup':
            if interaction.parameters.item_id != owner or template(owner) != 'seal':
                problems.append(f'pickup {iid} must pick up its own seal entity')
            else:
                pickups.append(interaction)
        elif interaction.type == 'place':
            problems.append(f'place interaction {iid} is not supported by the ruin_v1 rules')

    rescue = is_rescue(c)
    if ('guardian_rescue' in tags or any(i.type == 'release' for i in a.plan_interactions)
            or (c.scene_spec and c.scene_spec.template == 'shackle')):
        if (not rescue or INSPECT_WITH_SEAL not in state.recorded_milestone_ids or SEAL_ID not in state.inventory
                or not facts['dragon.alive'] or facts.get('dragon.freed')):
            problems.append('Rescue requires inspecting the living, bound dragon with the seal and unlocking its own shackle.')

    if 'sound_distraction' in tags:
        if not rings:
            problems.append('sound_distraction is declared but the plan has no ring interaction on a bell aimed at a dragon')
        for ring in rings:
            target = ring.parameters.target_entity_id
            if facts.get('dragon.can_hear') is not True:
                problems.append(f'dragon.can_hear is false: {target} cannot hear {ring.entity_id}, so sound distraction is impossible')
            if facts.get('dragon.alive') is not True:
                problems.append(f'dragon.alive is false: {target} cannot be distracted')
        if not rings and facts.get('dragon.can_hear') is not True:
            problems.append('dragon.can_hear is false, so sound distraction is impossible')
        if any(p.fact_key == 'dragon.can_hear' and p.value is False for p in c.preconditions):
            problems.append('plan requires dragon.can_hear=false, which contradicts sound distraction')
        if rings and not problems:
            backing.append(f'{rings[0].interaction_id} distracts {rings[0].parameters.target_entity_id} (alive, can hear)')
    elif rings:
        problems.append(f'ring {rings[0].interaction_id} is a sound distraction but sound_distraction is not declared')
    if c.scene_spec is not None and c.scene_spec.template == 'bell' and 'sound_distraction' not in tags:
        problems.append('a bell scene only serves sound_distraction, which is not declared')

    bridges = [e for e in c.entities if e.template == 'bridge']
    activates = bool(c.navigation_patch.activate_region_ids)
    if 'bridge_crossing' in tags:
        if not bridges or c.scene_spec is None or c.scene_spec.template != 'bridge':
            problems.append('bridge_crossing requires a new bridge entity with a bridge scene_spec')
        if not activates:
            problems.append('bridge_crossing requires activating reserved crossing regions')
        if facts.get('bridge.active') is True:
            problems.append('bridge.active is already true; another bridge crossing cannot be built')
        if bridges and activates:
            backing.append(f'{bridges[0].entity_id} activates {", ".join(c.navigation_patch.activate_region_ids)}')
    elif bridges or activates or (c.scene_spec is not None and c.scene_spec.template == 'bridge'):
        problems.append('the plan prepares or activates a bridge crossing but bridge_crossing is not declared')

    gate_updates = [u for u in c.navigation_patch.barrier_updates
                    if any(b.barrier_id == u.barrier_id and b.kind == 'gate' for b in state.navigation.barriers)]
    if 'switch_door' in tags:
        if not toggles and not gate_updates:
            problems.append('switch_door is declared but the plan has no gate toggle or gate barrier update')
        else:
            backing.append(f'{toggles[0].interaction_id if toggles else gate_updates[0].barrier_id} switches a gate')
    elif toggles or gate_updates:
        problems.append('the plan operates a gate but switch_door is not declared')

    owns = [p for p in c.objective.all_of if p.type == 'owns_item']
    if 'item_retrieval' in tags:
        if not pickups and not owns:
            problems.append('item_retrieval is declared but the plan has no pickup interaction or item objective')
        else:
            backing.append(f'{pickups[0].interaction_id if pickups else "objective"} retrieves an item')
    elif pickups:
        problems.append(f'pickup {pickups[0].interaction_id} retrieves an item but item_retrieval is not declared')

    return _fail_or_pass(MECHANICS_CONSISTENT, problems,
                         'Every declared mechanic is backed by plan content and current facts' + (f': {"; ".join(backing)}.' if backing else '.'))


def _check_not_completed(a: _Analysis, ctx: SelectionContext) -> ValidationCheck:
    objective, state = a.c.objective, a.state
    completed = set(state.completed_objective_ids) | set(ctx.completed_objective_ids)
    if objective.objective_id in completed:
        held = [_describe_satisfied(p, state) for p in objective.all_of if _predicate_satisfied(p, state)]
        return _check(OBJECTIVE_NOT_COMPLETED, False,
                      f'Objective {objective.objective_id} was already completed' + (f' ({"; ".join(held)})' if held else '')
                      + '; completed objectives are never reissued.')
    if _objective_satisfied(objective, state):
        satisfied = '; '.join(_describe_satisfied(p, state) for p in objective.all_of)
        return _check(OBJECTIVE_NOT_COMPLETED, False,
                      f'{satisfied}: objective {objective.objective_id} is already satisfied and would be a reissue.')
    return _check(OBJECTIVE_NOT_COMPLETED, True, f'Objective {objective.objective_id} is not completed and not yet satisfied.')


def _check_new_playable(a: _Analysis) -> ValidationCheck:
    c, state = a.c, a.state
    patch = c.navigation_patch
    elements: list[str] = []
    if patch.activate_region_ids:
        elements.append(f'activates {", ".join(patch.activate_region_ids)}')
    if patch.barrier_updates:
        elements.append('updates ' + ', '.join(f'{u.barrier_id}={"open" if u.open else "closed"}' for u in patch.barrier_updates))
    elements += [f'adds {e.template} {e.entity_id}' for e in c.entities]
    existing = {(e.entity_id, i.interaction_id) for e in state.entities for i in e.interactions}
    for interaction in a.plan_interactions:
        if (interaction.entity_id, interaction.interaction_id) not in existing:
            elements.append(f'adds interaction {interaction.interaction_id}')
        elif interaction.type in ('ring', 'toggle', 'pickup'):
            elements.append(f'uses {interaction.interaction_id}')
    active = state.active_objective
    if active is None or active.objective_id != c.objective.objective_id:
        elements.append(f'sets objective {c.objective.objective_id}')
    if not elements:
        return _check(OBJECTIVE_NEW_PLAYABLE, False,
                      'The plan changes no objective, route, entity or interaction; dialogue or text alone is not a playable change.')

    targets = a.open_targets()
    pure_location = all(p.type == 'at_cell' for p in c.objective.all_of)
    patch_used = bool(patch.activate_region_ids or patch.barrier_updates)
    if targets and (patch_used or pure_location):
        without = a.access_without()
        if all(a.target_ok(p, without)[0] for p in targets):
            described = '; '.join(a.target_ok(p, without)[1] for p in targets)
            if patch_used:
                return _check(OBJECTIVE_NEW_PLAYABLE, False,
                              f'The navigation patch does not change access to the objective: without the plan {described}.')
            return _check(OBJECTIVE_NEW_PLAYABLE, False,
                          f'Without the plan {described} already; the location objective adds no new progress.')
    return _check(OBJECTIVE_NEW_PLAYABLE, True, f'Playable change: {"; ".join(elements)}.')


def _check_reachable(a: _Analysis) -> ValidationCheck:
    c = a.c
    nav, error = a.patched
    if nav is None:
        return _check(OBJECTIVE_REACHABLE, False, f'The navigation patch cannot be applied: {error}')
    access = a.access_with()
    problems: list[str] = []
    found: list[str] = []
    for predicate in a.open_targets():
        ok, text = a.target_ok(predicate, access)
        (found if ok else problems).append(text)
    for interaction in a.plan_interactions:
        entity = a.entities.get(interaction.entity_id)
        if entity is None:
            problems.append(f'interaction {interaction.interaction_id} has no entity to use')
        elif not _usable(entity, access.nav, access.positions):
            problems.append(f'{interaction.interaction_id} on {entity.entity_id} at {_pt(entity.position)} cannot be reached within {_num(nav_lib.INTERACTION_REACH_M)} m')
        else:
            found.append(f'{interaction.interaction_id} is usable')
    scope = 'with the plan\'s patch' if c.navigation_patch.activate_region_ids or c.navigation_patch.barrier_updates else 'with current navigation'
    if problems:
        return _check(OBJECTIVE_REACHABLE, False, f'{"; ".join(problems)} ({scope} and available interactions).')
    return _check(OBJECTIVE_REACHABLE, True,
                  f'From {a.state.player_id} at {_pt(a.state.player_position)} {scope}: {"; ".join(found) or "objective targets are already satisfied"}.')


def _check_patch(a: _Analysis) -> ValidationCheck:
    c, state = a.c, a.state
    patch = c.navigation_patch
    nav = state.navigation
    regions = {r.region_id: r for r in nav.regions}
    barriers = {b.barrier_id: b for b in nav.barriers}
    problems: list[str] = []
    for region_id in patch.activate_region_ids:
        region = regions.get(region_id)
        if region is None:
            problems.append(f'region {region_id} does not exist')
            continue
        if not region.requires_bridge:
            problems.append(f'region {region_id} is authored ground, not a reserved region; patches may only activate reserved regions')
            continue
        if region.active:
            problems.append(f'reserved region {region_id} is already active')
        socket = _socket_for_region(region_id)
        if socket is None:
            problems.append(f'reserved region {region_id} belongs to no socket')
        elif not any(e.entity_id == socket.entity_id and e.template == socket.kind for e in c.entities):
            problems.append(f'activating {region_id} requires the {socket.kind} entity {socket.entity_id} for socket {socket.socket_id} in the same plan')
    px, _, pz = state.player_position
    closing: list[str] = []
    for update in patch.barrier_updates:
        barrier = barriers.get(update.barrier_id)
        if barrier is None:
            problems.append(f'barrier {update.barrier_id} does not exist')
            continue
        if barrier.kind != 'gate':
            problems.append(f'{barrier.barrier_id} is a {barrier.kind} edge controlled by its rule (dragon.distracted), not by patches')
            continue
        if not update.open and barrier.open:
            closing.append(barrier.barrier_id)
            if _segment_distance(px, pz, *barrier.segment) < nav_lib.PLAYER_RADIUS_M:
                problems.append(f'closing {barrier.barrier_id} would close it on {state.player_id} at {_pt(state.player_position)}')
    if not problems:
        patched, error = a.patched
        if patched is None:
            problems.append(f'patch cannot be applied: {error}')
        else:
            if nav_lib.is_standable(px, pz, nav) and not nav_lib.is_standable(px, pz, patched):
                problems.append(f'the patch removes support under {state.player_id} at {_pt(state.player_position)}')
            elif closing:
                before = a.access_without().cells
                after = _access(state, patched, a.world_pairs, _state_entities(state)).cells
                lost = sorted(before - after)
                if lost:
                    problems.append(f'closing {", ".join(closing)} would cut {state.player_id} off from {len(lost)} cells (e.g. {_pt(lost[0])})')
    if not patch.activate_region_ids and not patch.barrier_updates:
        return _fail_or_pass(PATCH_ALLOWED, problems, 'The plan does not change navigation.')
    return _fail_or_pass(PATCH_ALLOWED, problems,
                         'Patch only activates reserved socket regions or updates gate barriers and keeps the player supported and connected.')


def _segment_distance(x: float, z: float, a: Sequence[float], b: Sequence[float]) -> float:
    vx, vz = b[0] - a[0], b[1] - a[1]
    length2 = vx * vx + vz * vz
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((x - a[0]) * vx + (z - a[1]) * vz) / length2))
    return math.hypot(x - (a[0] + t * vx), z - (a[1] + t * vz))


def _rect_distance(x: float, z: float, rx: Sequence[float], rz: Sequence[float]) -> float:
    return math.hypot(max(rx[0] - x, 0.0, x - rx[1]), max(rz[0] - z, 0.0, z - rz[1]))


def _rect_overlaps(ax: tuple[float, float], az: tuple[float, float], bx: Sequence[float], bz: Sequence[float]) -> bool:
    return ax[0] < bx[1] and bx[0] < ax[1] and az[0] < bz[1] and bz[0] < az[1]


def bridge_fit_problems(entity: Entity, c: CandidatePlan) -> list[str]:
    spec = c.scene_spec
    problems: list[str] = []
    socket = _socket_for_entity(entity.entity_id)
    if socket is None:
        names = ', '.join(s.entity_id for s in SCENARIO.sockets)
        return [f'bridge entity {entity.entity_id} must use a reserved socket entity ID ({names})']
    tol = SOCKET_TOLERANCE_M
    length, thickness, width = spec.dimensions_m
    if abs(length - socket.span_m) > tol:
        problems.append(f'bridge length {_num(length)} m does not match socket {socket.socket_id} span {_num(socket.span_m)} m (tolerance {_num(tol)} m)')
    if abs(width - socket.deck_width_m) > tol:
        problems.append(f'bridge width {_num(width)} m does not match the {_num(socket.deck_width_m)} m walkable deck of {socket.deck_region_id}')
    if thickness > BRIDGE_MAX_THICKNESS_M:
        problems.append(f'bridge thickness {_num(thickness)} m exceeds {_num(BRIDGE_MAX_THICKNESS_M)} m')
    if any(abs(p - q) > tol for p, q in zip(entity.position, socket.position)):
        problems.append(f'bridge position {_pt(entity.position)} is not the socket position {_pt(socket.position)}')
    if abs(math.sin(entity.yaw)) > 1e-3:
        problems.append(f'bridge yaw {_num(entity.yaw)} rad does not keep the span along X')
    x, y, z = entity.position
    entry, exit_ = (x - length / 2, y, z), (x + length / 2, y, z)
    for name, got, want in (('entry', entry, socket.entry), ('exit', exit_, socket.exit)):
        if any(abs(p - q) > tol for p, q in zip(got, want)):
            problems.append(f'bridge {name} {_pt(got)} does not align with socket anchor {_pt(want)}')
    missing = [r for r in socket.activates_region_ids if r not in c.navigation_patch.activate_region_ids]
    if missing:
        problems.append(f'bridge socket {socket.socket_id} must activate {", ".join(socket.activates_region_ids)} (missing {", ".join(missing)})')
    return problems


def bell_dimension_problems(dimensions_m: Sequence[float]) -> list[str]:
    if any(v > m for v, m in zip(dimensions_m, BELL_MAX_DIMENSIONS_M)):
        return [f'bell dimensions {_pt(dimensions_m)} exceed {_pt(BELL_MAX_DIMENSIONS_M)} m']
    return []


def _bell_fit(entity: Entity, c: CandidatePlan, state: WorldState) -> list[str]:
    dimensions = c.scene_spec.dimensions_m
    problems = bell_dimension_problems(dimensions)
    if _socket_for_entity(entity.entity_id) is not None:
        problems.append(f'{entity.entity_id} is a reserved bridge socket')
    return problems + _bell_position_problems(state, entity.position, dimensions)


def _bell_position_problems(state: WorldState, position: Sequence[float], dimensions: Sequence[float]) -> list[str]:
    nav = state.navigation
    w, _, d = dimensions
    x, y, z = position
    problems = []
    region = nav_lib.region_at(x, z, nav)
    if region is None or region.requires_bridge:
        problems.append(f'bell at {_pt(position)} is not on active authored ground')
        return problems
    height = nav_lib.surface_height(x, z, nav)
    if height is None or abs(height - y) > SOCKET_TOLERANCE_M:
        problems.append(f'bell height {_num(y)} m does not sit on the surface ({_num(height) if height is not None else "none"} m)')
    rx, rz = (x - w / 2, x + w / 2), (z - d / 2, z + d / 2)
    samples = [(rx[0] + (rx[1] - rx[0]) * i / 4, rz[0] + (rz[1] - rz[0]) * j / 4) for i in range(5) for j in range(5)]
    if any(nav_lib.region_at(min(sx, rx[1] - 1e-6), min(sz, rz[1] - 1e-6), nav) is None for sx, sz in samples):
        problems.append(f'bell footprint x{_pt(rx)} z{_pt(rz)} extends off active walkable ground')
    for footprint in nav.solid_footprints:
        if _rect_overlaps(rx, rz, footprint.x, footprint.z):
            problems.append(f'bell footprint overlaps solid footprint {footprint.footprint_id}')
    for barrier in nav.barriers:
        (ax, az), (bx, bz) = barrier.segment
        if _rect_overlaps(rx, rz, (min(ax, bx) - 1e-6, max(ax, bx) + 1e-6), (min(az, bz) - 1e-6, max(az, bz) + 1e-6)):
            problems.append(f'bell footprint blocks barrier {barrier.barrier_id}')
    px, _, pz = state.player_position
    if _rect_distance(px, pz, rx, rz) < nav_lib.PLAYER_RADIUS_M:
        problems.append(f'bell footprint overlaps {state.player_id} at {_pt(state.player_position)}')
    return problems


def suggested_bell_position(state: WorldState) -> tuple[float, float, float] | None:
    """Find nearby reachable, level ground that can fit even the largest supported bell."""
    x, _, z = state.player_position
    cells = sorted(_reachable_cells(state.player_position, state.navigation),
                   key=lambda cell: ((cell[0] + .5 - x) ** 2 + (cell[1] + .5 - z) ** 2, cell))
    width, _, depth = BELL_MAX_DIMENSIONS_M
    bells = [e for e in state.entities if e.template == 'bell']
    for cell in cells:
        cx, cz = nav_lib.cell_center(cell)
        region = nav_lib.region_at(cx, cz, state.navigation)
        if not region or region.requires_bridge or region.grade_z:
            continue
        if not (region.x[0] <= cx - width / 2 and cx + width / 2 <= region.x[1]
                and region.z[0] <= cz - depth / 2 and cz + depth / 2 <= region.z[1]):
            continue
        if any(abs(cx - e.position[0]) < width and abs(cz - e.position[2]) < depth for e in bells):
            continue
        position = (cx, nav_lib.region_height(region, cz), cz)
        if not _bell_position_problems(state, position, BELL_MAX_DIMENSIONS_M):
            return position
    return None


def _check_scene(a: _Analysis, ctx: SelectionContext) -> ValidationCheck:
    c, state = a.c, a.state
    problems: list[str] = []
    generated = [e for e in c.entities if e.template in GENERATED_TEMPLATES]
    for entity in c.entities:
        if entity.template not in GENERATED_TEMPLATES:
            problems.append(f'new entity {entity.entity_id} uses template {entity.template}; only {"/".join(GENERATED_TEMPLATES)} scenes can be prepared')
        if entity.status != 'pending':
            problems.append(f'new entity {entity.entity_id} must stay pending until activation (status {entity.status})')
    if len(c.entities) > MAX_NEW_ENTITIES:
        problems.append(f'plan adds {len(c.entities)} new entities; at most {MAX_NEW_ENTITIES} is allowed')
    spec = c.scene_spec
    if spec is None:
        if generated:
            problems.append(f'new {generated[0].template} {generated[0].entity_id} requires a scene_spec')
        return _fail_or_pass(SCENE_SPEC_FIT, problems, 'No new scene: the plan reuses prepared world content.')
    if spec.template_version not in SUPPORTED_TEMPLATE_VERSIONS.get(spec.template, ()):
        problems.append(f'scene template {spec.template} version {spec.template_version} is not supported')
    matching = [e for e in generated if e.template == spec.template]
    if not matching:
        problems.append(f'scene_spec template {spec.template} has no matching new {spec.template} entity')
    else:
        entity = matching[0]
        if spec.template == 'shackle':
            if entity.position != SHACKLE_POSITION or tuple(spec.dimensions_m) != (1, 1.2, 1) or entity.yaw != 0:
                problems.append('The shackle must fit its terrace anchor at [8.5,2,12.5] with dimensions [1,1.2,1] and yaw 0.')
        else:
            problems += bridge_fit_problems(entity, c) if spec.template == 'bridge' else _bell_fit(entity, c, state)
    if spec.template == 'bridge' and matching:
        socket = _socket_for_entity(matching[0].entity_id)
        ok = (f'{_num(spec.dimensions_m[0])} m bridge {matching[0].entity_id} (template v{spec.template_version}) fits socket '
              f'{socket.socket_id} (entry {_pt(socket.entry)}, exit {_pt(socket.exit)}).') if socket else ''
    else:
        ok = (f'{spec.template} {matching[0].entity_id if matching else ""} (template v{spec.template_version}) stands on free '
              'authored ground within template bounds.')
    return _fail_or_pass(SCENE_SPEC_FIT, problems, ok)


def _intent_holds(tag: str, a: _Analysis) -> tuple[bool, str]:
    c, state = a.c, a.state
    player = state.player_id
    if tag == 'retrieve_seal':
        wants = any(p.type == 'owns_item' and p.parameters.owner_id == player and p.parameters.item_id == SEAL_ID
                    for p in c.objective.all_of)
        if not wants:
            return False, f'retrieve_seal claimed but the objective does not require {player} to own {SEAL_ID}'
        if _owns(state, player, SEAL_ID):
            return False, f'retrieve_seal claimed but {SEAL_ID} is already owned by {player}'
        return True, f'objective requires {player} to obtain {SEAL_ID}'
    if tag == 'no_harm':
        if any(p.fact_key == 'dragon.alive' and p.value is False for p in c.preconditions):
            return False, 'no_harm claimed but the plan requires dragon.alive=false'
        return True, 'no precondition or effect requires dragon.alive=false'
    # escape
    nav, _ = a.patched
    nav = nav or state.navigation
    spawn_region = _spawn_region_id()
    current = nav_lib.region_at(state.player_position[0], state.player_position[2], state.navigation)
    current_id = current.region_id if current else None
    for p in c.objective.all_of:
        if p.type == 'at_cell' and p.parameters.entity_id == player:
            region = nav_lib.region_at(p.parameters.cell[0] + 0.5, p.parameters.cell[1] + 0.5, nav)
            if region is not None and region.region_id not in (spawn_region, current_id):
                return True, f'objective leads {player} to {region.region_id}, outside {spawn_region} and {current_id}'
    return False, f'escape claimed but no objective location lies outside the starting chamber {spawn_region} and the current region {current_id}'


def _check_intents(a: _Analysis) -> ValidationCheck:
    claims = list(dict.fromkeys(a.c.intent_matches))
    if not claims:
        return _check(INTENT_CLAIMS_VERIFIED, True, 'The plan makes no intent claims.')
    results = [(tag, *_intent_holds(tag, a)) for tag in claims]
    problems = [text for _, ok, text in results if not ok]
    return _fail_or_pass(INTENT_CLAIMS_VERIFIED, problems,
                         'Verified intent claims: ' + '; '.join(f'{tag} ({text})' for tag, _, text in results) + '.')


_CHECKS = {
    BRANCH_MATCH: lambda a, ctx: _check_branch(a),
    SOURCE_REVISION: lambda a, ctx: _check_revision(a),
    PRECONDITIONS_HOLD: lambda a, ctx: _check_preconditions(a),
    REFERENCES_EXIST: lambda a, ctx: _check_references(a),
    MECHANICS_SUPPORTED: _check_supported,
    MECHANICS_CONSISTENT: lambda a, ctx: _check_consistent(a),
    OBJECTIVE_NOT_COMPLETED: _check_not_completed,
    OBJECTIVE_NEW_PLAYABLE: lambda a, ctx: _check_new_playable(a),
    OBJECTIVE_REACHABLE: lambda a, ctx: _check_reachable(a),
    PATCH_ALLOWED: lambda a, ctx: _check_patch(a),
    SCENE_SPEC_FIT: _check_scene,
    INTENT_CLAIMS_VERIFIED: lambda a, ctx: _check_intents(a),
}


def _run(codes: Sequence[str], c: CandidatePlan, state: WorldState, ctx: SelectionContext) -> list[ValidationCheck]:
    analysis = _Analysis(c, state)
    return [_CHECKS[code](analysis, ctx) for code in codes]


# --- Public API --------------------------------------------------------------------------------------

def validate_candidate(c: CandidatePlan, state: WorldState, ctx: SelectionContext) -> CandidateValidation:
    """Run every single-candidate hard check against the current state."""
    checks = _run(CANDIDATE_CHECK_CODES, c, state, ctx)
    return CandidateValidation(candidate_id=c.candidate_id, eligible=all(ch.passed for ch in checks), checks=checks)


def _signature(c: CandidatePlan) -> frozenset[str]:
    return frozenset(c.mechanic_tags)


def validate_all(cands: Sequence[CandidatePlan], state: WorldState, ctx: SelectionContext) -> list[CandidateValidation]:
    """Validate each candidate and add DISTINCT_MECHANISM. Raises ValueError on duplicate candidate IDs."""
    ids = [c.candidate_id for c in cands]
    if len(ids) != len(set(ids)):
        raise ValueError('Candidate IDs must be distinct.')
    results: list[CandidateValidation] = []
    for index, c in enumerate(cands):
        validation = validate_candidate(c, state, ctx)
        earlier = next((p for p in cands[:index] if _signature(p) == _signature(c)), None)
        tags = ', '.join(sorted(_signature(c)))
        if earlier is not None:
            distinct = _check(DISTINCT_MECHANISM, False,
                              f'Mechanic tags ({tags}) repeat {earlier.candidate_id}; a duplicate mechanism is not a real alternative.')
        elif len(cands) == 1:
            distinct = _check(DISTINCT_MECHANISM, True, 'Only one candidate; there is no alternative to compare.')
        else:
            others = [p.candidate_id for p in cands if p is not c]
            distinct = _check(DISTINCT_MECHANISM, True, f'Mechanic tags ({tags}) differ from {", ".join(others)}.')
        checks = [*validation.checks, distinct]
        results.append(CandidateValidation(candidate_id=c.candidate_id, eligible=all(ch.passed for ch in checks), checks=checks))
    return results


def _applicable_tags(ctx: SelectionContext) -> set[str]:
    return {tag for intent in ctx.stated_intents if not intent.superseded for tag in intent.tags}


def _goal_applicable(ctx: SelectionContext) -> Objective | None:
    objective = ctx.unfinished_objective
    if objective is None or objective.objective_id in ctx.completed_objective_ids:
        return None
    return objective


def _score(c: CandidatePlan, ctx: SelectionContext) -> SelectionRanking:
    stated = _applicable_tags(ctx)
    claimed = set(c.intent_matches)  # claims are only scored for eligible plans, where every claim was verified
    goal = 0
    objective = _goal_applicable(ctx)
    if objective is not None and (c.objective.objective_id == objective.objective_id
                                  or all(p in c.objective.all_of for p in objective.all_of)):
        goal += 1
    goal += len(stated & GOAL_INTENTS & claimed)
    preference = len(stated & PREFERENCE_INTENTS & claimed)
    units = PREPARATION_UNITS[c.scene_spec.template] if c.scene_spec is not None else PREPARATION_UNITS['prepared']
    return SelectionRanking(candidate_id=c.candidate_id, goal_match=goal, preference_match=preference, preparation_units=units)


def is_rescue(c: CandidatePlan) -> bool:
    interactions = _plan_interactions(c)
    return bool(c.scene_spec and c.scene_spec.template == 'shackle'
                and [e.entity_id for e in c.entities] == [SHACKLE_ID]
                and c.mechanic_tags == ['guardian_rescue']
                and len(interactions) == 1 and interactions[0].type == 'release'
                and interactions[0].interaction_id == RELEASE_ID and interactions[0].entity_id == SHACKLE_ID
                and interactions[0].parameters.target_entity_id == DRAGON_ID
                and len(c.objective.all_of) == 1 and c.objective.all_of[0].type == 'interaction_activated'
                and c.objective.all_of[0].parameters.interaction_id == RELEASE_ID)


def uses_generated_bell(c: CandidatePlan) -> bool:
    if c.scene_spec is None or c.scene_spec.template != 'bell':
        return False
    bell_ids = {entity.entity_id for entity in c.entities if entity.template == 'bell'}
    new_rings = {i.interaction_id for i in _plan_interactions(c) if i.entity_id in bell_ids and i.type == 'ring'}
    return any(p.type == 'interaction_activated' and p.parameters.interaction_id in new_rings for p in c.objective.all_of)


def guard_bell_objective(c: CandidatePlan) -> bool:
    return uses_generated_bell(c) and len(c.objective.all_of) == 1


def _objective_uses_scene(c: CandidatePlan) -> bool:
    # An eligible bridge opens access to an objective target.
    return (c.scene_spec is not None and c.scene_spec.template == 'bridge') or uses_generated_bell(c)


def rank(cands: Sequence[CandidatePlan], validations: Sequence[CandidateValidation], ctx: SelectionContext) -> list[SelectionRanking]:
    """Rank eligible candidates by goal, preference, route response, and cost. Ties retain proposal order."""
    eligible = {v.candidate_id for v in validations if v.eligible}
    scored = [(c, _score(c, ctx)) for c in cands if c.candidate_id in eligible]
    scored.sort(key=lambda item: (ctx.rescue and not is_rescue(item[0]), -item[1].goal_match, -item[1].preference_match,
                                  ctx.guard_encounter and not guard_bell_objective(item[0]),
                                  ctx.seal_bypass and not _objective_uses_scene(item[0]), item[1].preparation_units))
    return [ranking for _, ranking in scored]


def _triple(r: SelectionRanking) -> str:
    return f'{r.candidate_id} {r.goal_match}/{r.preference_match}/{r.preparation_units}'


def _reason(cands: Sequence[CandidatePlan], validations: Sequence[CandidateValidation], ranking: list[SelectionRanking],
            ctx: SelectionContext) -> str:
    win = ranking[0]
    parts = [f'Selected {win.candidate_id}.']
    by_id = {v.candidate_id: v for v in validations}
    for c in cands:
        v = by_id.get(c.candidate_id)
        if v is None or not v.eligible:
            failed = [ch.code for ch in (v.checks if v else []) if not ch.passed] or ['NOT_VALIDATED']
            parts.append(f'{c.candidate_id} was rejected by hard checks ({", ".join(failed)}).')
    if len(ranking) == 1:
        parts.append(f'{win.candidate_id} is the only eligible candidate.')
    else:
        runner = ranking[1]
        scene_ids = {c.candidate_id for c in cands if ctx.seal_bypass and _objective_uses_scene(c)}
        bell_ids = {c.candidate_id for c in cands if ctx.guard_encounter and guard_bell_objective(c)}
        if ctx.rescue and any(c.candidate_id == win.candidate_id and is_rescue(c) for c in cands):
            parts.append('The player returned to the guardian with the seal. Unlocking its shackle follows that action.')
        elif win.goal_match != runner.goal_match:
            parts.append(f'It has the higher goal match ({win.goal_match} vs {runner.goal_match} for {runner.candidate_id}).')
        elif win.preference_match != runner.preference_match:
            parts.append(f'Goal match ties at {win.goal_match}; it has the higher preference match '
                         f'({win.preference_match} vs {runner.preference_match} for {runner.candidate_id}).')
        elif win.candidate_id in bell_ids and runner.candidate_id not in bell_ids:
            parts.append('The dragon spotted the player on the main stairs. Ringing the new bell distracts it and opens the guarded route.')
        elif ctx.seal_bypass and win.candidate_id in scene_ids and runner.candidate_id not in scene_ids:
            parts.append('The player took the seal through the side passage while the dragon was undistracted. '
                         'Goal and preference scores tie, so the bypass favors a new playable scene that the objective uses.')
        elif win.preparation_units != runner.preparation_units:
            parts.append(f'Goal ({win.goal_match}) and preference ({win.preference_match}) match tie; it needs fewer estimated '
                         f'preparation units ({win.preparation_units} vs {runner.preparation_units} for {runner.candidate_id}).')
        else:
            parts.append(f'All factors tie (goal {win.goal_match}, preference {win.preference_match}, preparation units '
                         f'{win.preparation_units}); the earlier candidate order decides.')
    if _goal_applicable(ctx) is None and not _applicable_tags(ctx):
        parts.append('No unfinished objective or stated intent applies, so goal and preference scores are neutral (0).')
    parts.append('Scores (goal/preference/preparation units): ' + '; '.join(_triple(r) for r in ranking) + '.')
    parts.append('Preparation units are an estimated preparation complexity (prepared 0, bell 1, shackle 1, bridge 2), not measured time.')
    return _clip(' '.join(parts))


def select(cands: Sequence[CandidatePlan], validations: Sequence[CandidateValidation], ctx: SelectionContext) -> SelectionResult | None:
    """Apply the declared policy. None when no candidate is eligible (never relaxes a check)."""
    if len(cands) > MAX_CANDIDATES:
        raise ValueError(f'A generation has at most {MAX_CANDIDATES} candidates.')
    ranking = rank(cands, validations, ctx)
    if not ranking:
        return None
    return SelectionResult(selected_candidate_id=ranking[0].candidate_id, ranking=ranking,
                           reason=_reason(cands, validations, ranking, ctx))


def check_still_valid(c: CandidatePlan, state: WorldState, ctx: SelectionContext) -> list[ValidationCheck]:
    """Activation-time revalidation against the latest state. The plan may activate only when every
    returned check passed. Movement or fact changes the plan does not depend on leave it valid."""
    return _run(REVALIDATION_CODES, c, state, ctx)


def supersession_reason(c: CandidatePlan, state: WorldState, ctx: SelectionContext) -> str | None:
    """Concrete reason why a pending plan is obsolete under the latest state, or None if compatible."""
    failed = [ch for ch in check_still_valid(c, state, ctx) if not ch.passed]
    if not failed:
        return None
    return _clip(f'{c.candidate_id} is obsolete: ' + ' '.join(ch.detail for ch in failed))


def semantic_reasons(cands: Sequence[CandidatePlan], state: WorldState, ctx: SelectionContext) -> list[str]:
    """Failed checks as '<candidate_id> <CODE>: <detail>' strings for the Director's single repair
    attempt (empty list = every candidate passed)."""
    ids = [c.candidate_id for c in cands]
    if len(ids) != len(set(ids)):
        return ['Candidate IDs must be distinct.']
    reasons: list[str] = []
    for validation in validate_all(cands, state, ctx):
        reasons += [f'{validation.candidate_id} {ch.code}: {ch.detail}' for ch in validation.checks if not ch.passed]
    return reasons
