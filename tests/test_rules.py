"""Phase 2A: pure rules engine. Fixed UTC clock, no sleeps; every call checks its input is not mutated."""
import math
from datetime import datetime, timedelta, timezone

import pytest

from app import rules
from app.contracts import (
    CandidatePlan, InteractCommand, MoveInputCommand, MoveToCommand, SetGoalCommand, StopCommand, WorldSnapshot,
)
from app.navigation import within_reach, PLAYER_RADIUS_M, is_standable
from app.rules import activate_continuation, advance, apply_command, next_settle_at
from app.scenario import (
    BELL_ID, DRAGON_ID, GATE_ID, PICKUP_SEAL, RING_BELL, SEAL_ID, SEAL_PLINTH, TOGGLE_GATE, initial_state,
)
from app.state import WorldState, to_snapshot

T0 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
STEP = rules.RULES.speed_mps / rules.TICK_HZ  # metres per tick


def at(seconds: float) -> datetime:
    return T0 + timedelta(microseconds=round(seconds * 1_000_000))


def call(fn, state, *args):
    """Call a rules function and prove it did not mutate its input state."""
    before = state.model_dump()
    result = fn(state, *args)
    assert state.model_dump() == before
    assert result.state is not state
    WorldState.model_validate(result.state.model_dump())  # always a valid state
    to_snapshot(result.state, last_event_id=0, scene_summaries=[], generation_summaries=[])  # projects to a valid snapshot
    return result


class Game:
    """Small driver: issues input commands with increasing input_seq and runs the settle scheduler."""

    def __init__(self, state=None, *, settle_mode='scheduler'):
        self.state = state or initial_state('session_1', 'branch_1', T0)
        self.now = self.state.simulated_at
        self.seq = self.state.last_input_seq
        self.results = []
        self.settle_mode = settle_mode

    @property
    def outcomes(self):
        return [o for r in self.results for o in r.outcomes]

    def kinds(self):
        return [o.kind for o in self.outcomes]

    def _record(self, result):
        self.results.append(result)
        self.state = result.state
        return result

    def send(self, cmd_type, payload, *, seq=None):
        if seq is None:
            self.seq += 1
            seq = self.seq
        model = {'move_to': MoveToCommand, 'move_input': MoveInputCommand, 'stop': StopCommand, 'interact': InteractCommand}[cmd_type]
        cmd = model(command_id=f'cmd_{len(self.results)}', input_seq=seq, type=cmd_type, payload=payload)
        return self._record(call(apply_command, self.state, cmd, self.now))

    def move_to(self, destination):
        return self.send('move_to', {'destination': destination})

    def move_input(self, direction):
        return self.send('move_input', {'direction': direction})

    def interact(self, entity_id, interaction_id, approach=True):
        return self.send('interact', {'entity_id': entity_id, 'interaction_id': interaction_id, 'approach': approach})

    def wait(self, seconds):
        self.now = self.now + timedelta(microseconds=round(seconds * 1_000_000))
        return self._record(call(advance, self.state, self.now))

    def settle(self):
        """Advance to each next_settle_at until motion stops (what the Phase 3 scheduler does)."""
        for _ in range(10_000):
            due = next_settle_at(self.state)
            if due is None:
                return
            assert due >= self.state.simulated_at
            self.now = max(self.now, due)
            self._record(call(advance, self.state, self.now))
        raise AssertionError('motion never settled')


def owned_seals(state):
    return state.inventory.count(SEAL_ID)


# ------------------------------------------------------------------ Member 1's three recipes

def test_recipe_guarded_approach_is_blocked_and_dragon_alerts_then_calms():
    g = Game()
    refused = g.move_to((11.5, 2.0, 12.5))  # straight to the seal: no route while guarded and gated
    assert not refused.accepted and refused.rejection.code == 'UNREACHABLE'
    assert g.interact(SEAL_ID, PICKUP_SEAL).rejection.code == 'UNREACHABLE'

    assert g.move_to((6.5, 1.75, 9.5)).accepted  # walk up the main stairs toward the guard
    g.settle()
    assert g.state.facts['dragon.alert'] is True and g.kinds().count('dragon_alerted') == 1
    alert = next(r for r in g.results if any(o.kind == 'dragon_alerted' for o in r.outcomes))
    assert [m.dedupe_key for m in alert.milestones] == ['ms_dragon_alerted']
    assert 'main_stairs' == g.state.facts['player.region']

    # Keyboard push into the guard edge: blocked, never crosses z=10, no second alert.
    g.move_input((0.0, 1.0))
    g.wait(1.0)
    assert g.state.player_position[2] <= 10 - PLAYER_RADIUS_M + 1e-9
    assert g.kinds().count('dragon_alerted') == 1

    g.move_to((4.5, 0.0, 2.5))  # retreat
    g.settle()
    assert g.state.facts['dragon.alert'] is False and g.kinds().count('dragon_calmed') == 1
    assert owned_seals(g.state) == 0 and g.state.facts['seal.owner'] == SEAL_PLINTH
    assert g.state.facts['dragon.alive'] is True and g.state.facts['dragon.distracted'] is False


def test_recipe_bell_distraction_then_pickup():
    g = Game()
    assert g.interact(BELL_ID, RING_BELL).accepted  # out of reach: approach then ring
    assert g.state.movement.pending_interaction.interaction_id == RING_BELL
    g.settle()
    assert g.state.facts['dragon.distracted'] is True and g.state.facts['dragon.alert'] is False
    assert next(b for b in g.state.navigation.barriers if b.barrier_id == 'guard_edge').open is True

    assert g.interact(SEAL_ID, PICKUP_SEAL).accepted
    g.settle()
    assert g.state.inventory == [SEAL_ID] and g.state.facts['seal.owner'] == 'player_1'
    assert g.state.facts['gate.open'] is False and g.state.facts['route.side_entered'] is False
    assert 'main_stairs' in [o.region_id for o in g.outcomes if o.kind == 'region_entered']
    assert g.kinds().count('dragon_distracted') == 1 and g.kinds().count('seal_collected') == 1
    assert 'dragon_alerted' not in g.kinds()
    seal = next(e for e in g.state.entities if e.entity_id == SEAL_ID)
    assert seal.status == 'carried'
    assert g.state.completed_objective_ids == ['retrieve_seal'] and g.state.active_objective is None
    assert not any(r.arrival_rejections for r in g.results)


def test_recipe_gate_bypass_keeps_dragon_alive_and_undistracted():
    g = Game()
    assert g.interact(GATE_ID, TOGGLE_GATE).accepted
    g.settle()
    assert g.state.facts['gate.open'] is True and g.kinds() == ['gate_opened']

    assert g.interact(SEAL_ID, PICKUP_SEAL).accepted  # routes through the open gate
    g.settle()
    facts = g.state.facts
    assert g.state.inventory == [SEAL_ID] and facts['seal.owner'] == 'player_1'
    assert facts['gate.open'] is True and facts['dragon.distracted'] is False and facts['dragon.alive'] is True
    assert facts['route.side_entered'] is True and g.kinds().count('route_side_entered') == 1
    regions = [o.region_id for o in g.outcomes if o.kind in ('region_entered', 'route_side_entered')]
    assert regions == ['side_ramp', 'side_landing', 'seal_terrace']
    assert 'main_stairs' not in regions and 'dragon_alerted' not in g.kinds()
    keys = [m.dedupe_key for r in g.results for m in r.milestones]
    assert keys == ['ms_gate_opened', 'ms_route_side_entered', 'ms_seal_collected', 'ms_objective_retrieve_seal']
    assert set(keys) <= set(g.state.recorded_milestone_ids)

    # Walking back through the gate and out again never re-emits route discovery.
    g.move_to((1.5, 0.0, 4.5))
    g.settle()
    g.move_to((1.5, 1.0, 8.0))
    g.settle()
    assert g.kinds().count('route_side_entered') == 1
    assert g.kinds()[-1] == 'region_entered' and g.outcomes[-1].region_id == 'side_ramp'


def test_each_commit_bumps_revision_by_one_and_milestones_reference_outcomes():
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.settle()
    g.interact(SEAL_ID, PICKUP_SEAL)
    g.settle()
    revision = 0
    for result in g.results:
        assert result.state.revision == revision + (1 if result.world_changed else 0)
        revision = result.state.revision
        if not result.outcomes or all(o.kind == 'entity_inspected' for o in result.outcomes):
            assert not result.world_changed
        for milestone in result.milestones:
            outcome = result.outcomes[milestone.outcome_index]
            assert outcome.kind == milestone.kind and outcome.entity_id == milestone.entity_id
    # The scheduler commits each crossing on its own tick (fixture-style revisions).
    assert g.state.revision == len([r for r in g.results if r.world_changed]) >= 5


# ------------------------------------------------------------------ bell / guard rules

def test_deaf_dragon_is_not_distracted_by_the_bell():
    deaf = initial_state('session_1', 'branch_1', T0)
    deaf.facts['dragon.can_hear'] = False
    g = Game(deaf)
    g.interact(BELL_ID, RING_BELL)
    g.settle()
    assert not any(r.arrival_rejections for r in g.results)
    rang = g.results[-1]
    assert rang.accepted and any('cannot hear' in note for note in rang.notes)
    assert g.state.facts['dragon.distracted'] is False
    assert next(b for b in g.state.navigation.barriers if b.barrier_id == 'guard_edge').open is False
    assert RING_BELL in g.state.activated_interaction_ids and 'dragon_distracted' not in g.kinds()
    assert g.move_to((11.5, 2.0, 12.5)).rejection.code == 'UNREACHABLE'


def test_distraction_persists_and_suppresses_alerts():
    g = Game()
    g.interact(BELL_ID, RING_BELL)
    g.settle()
    g.move_to((6.5, 1.75, 9.5))
    g.settle()
    g.wait(30)
    assert g.state.facts['dragon.distracted'] is True and g.state.facts['dragon.alert'] is False
    assert 'dragon_alerted' not in g.kinds()


def test_alert_fires_once_per_approach():
    g = Game()
    for _ in range(2):
        g.move_to((6.5, 1.5, 9.0))
        g.settle()
        g.move_to((6.5, 0.0, 5.0))
        g.settle()
    assert g.kinds().count('dragon_alerted') == 2 and g.kinds().count('dragon_calmed') == 2
    assert sum(len(r.milestones) for r in g.results if any(o.kind == 'dragon_alerted' for o in r.outcomes)) == 1


# ------------------------------------------------------------------ keyboard movement

def test_direction_input_expires_after_quarter_second():
    g = Game()
    g.move_input((1.0, 0.0))
    move = g.state.movement
    assert move.mode == 'direction' and move.expires_at - move.started_at == timedelta(seconds=0.25)
    one = call(advance, g.state, at(1)).state
    two = call(advance, g.state, at(2)).state
    assert one.player_position == two.player_position and one.movement is None
    assert one.player_position[0] == pytest.approx(4.5 + 15 * STEP, abs=1e-9)
    assert next_settle_at(g.state) == T0 + timedelta(seconds=0.25)
    partial = call(advance, g.state, at(0.1)).state  # 6 whole ticks
    assert partial.player_position[0] == pytest.approx(4.5 + 6 * STEP, abs=1e-9) and partial.movement is not None


def test_repeated_inputs_extend_motion_without_losing_ticks():
    g = Game()
    for _ in range(10):  # held for one second at 10 Hz
        g.move_input((1.0, 0.0))
        g.wait(0.1)
    g.wait(1.0)
    assert g.state.movement is None
    # Last input at 0.9 s (54 ticks) plus the 15-tick expiry tail; no partial ticks lost to rebasing.
    assert g.state.player_position[0] == pytest.approx(4.5 + 69 * STEP, abs=1e-6)


def test_diagonal_speed_equals_cardinal_speed():
    distances = []
    for direction in ((1.0, 0.0), (0.0, 1.0), (1.0, 1.0), (-0.7, 0.7)):
        g = Game()
        g.move_input(direction)
        g.wait(0.1)
        x, _, z = g.state.player_position
        distances.append(math.hypot(x - 4.5, z - 2.5))
    assert all(abs(d - distances[0]) < 1e-6 for d in distances)
    assert distances[0] == pytest.approx(6 * STEP, abs=1e-9)


def test_stale_input_seq_is_rejected_without_change():
    g = Game()
    g.move_input((1.0, 0.0))
    before = g.state
    cmd = StopCommand(command_id='late', input_seq=1, type='stop', payload={})
    result = call(apply_command, before, cmd, at(0.2))
    assert not result.accepted and result.rejection.code == 'STALE_INPUT'
    assert result.state == before and not result.world_changed and not result.movement_changed
    accepted = call(apply_command, before, StopCommand(command_id='fresh', input_seq=5, type='stop', payload={}), at(0.2))
    assert accepted.accepted and accepted.state.last_input_seq == 5 and accepted.state.movement is None


def test_keyboard_input_cancels_pending_auto_use():
    g = Game()
    g.interact(BELL_ID, RING_BELL)
    assert g.state.movement.pending_interaction is not None
    g.wait(0.2)
    g.move_input((-1.0, 0.0))
    assert g.state.movement.mode == 'direction'
    g.wait(2.0)
    assert g.state.facts['dragon.distracted'] is False and RING_BELL not in g.state.activated_interaction_ids


def test_stop_cancels_route_and_pending_use():
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.wait(0.3)
    stopped = g.send('stop', {})
    assert stopped.movement_changed and g.state.movement is None
    position = g.state.player_position
    g.wait(5)
    assert g.state.player_position == position and g.state.facts['gate.open'] is False


# ------------------------------------------------------------------ interactions

def test_auto_use_rechecks_target_on_arrival():
    g = Game()
    g.interact(BELL_ID, RING_BELL)
    g.settle()
    g.interact(SEAL_ID, PICKUP_SEAL)
    command_id = g.state.movement.command_id
    g.wait(1.0)
    # The seal becomes owned before arrival (e.g. committed by another path): no second item.
    owned = g.state.model_copy(deep=True)
    owned.inventory.append(SEAL_ID)
    owned.facts['seal.owner'] = 'player_1'
    next(e for e in owned.entities if e.entity_id == SEAL_ID).status = 'carried'
    g.state = owned
    g.settle()
    assert owned_seals(g.state) == 1 and 'seal_collected' not in g.kinds()
    rejected = [a for r in g.results for a in r.arrival_rejections]
    assert len(rejected) == 1 and rejected[0].command_id == command_id
    assert rejected[0].entity_id == SEAL_ID and rejected[0].rejection.code == 'UNAVAILABLE'


def test_duplicate_pickup_grants_one_seal():
    g = Game()
    g.interact(BELL_ID, RING_BELL)
    g.settle()
    g.interact(SEAL_ID, PICKUP_SEAL)
    g.settle()
    again = g.interact(SEAL_ID, PICKUP_SEAL)
    assert not again.accepted and again.rejection.code == 'UNAVAILABLE'
    inspect_carried = g.interact(SEAL_ID, 'inspect_seal_1')
    assert inspect_carried.rejection.code == 'UNAVAILABLE'
    assert g.state.inventory == [SEAL_ID] and g.kinds().count('seal_collected') == 1


def test_gate_cannot_close_on_player():
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.settle()
    g.move_to((1.5, 0.0, 6.0))  # standing in the gateway
    g.settle()
    blocked = g.interact(GATE_ID, TOGGLE_GATE, approach=False)
    assert not blocked.accepted and blocked.rejection.code == 'GATE_OCCUPIED'
    assert g.state.facts['gate.open'] is True and is_standable(1.5, 6.0, g.state.navigation)
    g.move_to((1.5, 0.0, 4.5))
    g.settle()
    closed = g.interact(GATE_ID, TOGGLE_GATE, approach=False)
    assert closed.accepted and g.state.facts['gate.open'] is False and closed.outcomes[-1].kind == 'gate_closed'
    assert closed.milestones == []  # gate_closed is not a milestone; ms_gate_opened is one-shot
    g.interact(GATE_ID, TOGGLE_GATE, approach=False)
    assert g.kinds().count('gate_opened') == 2 and g.state.recorded_milestone_ids.count('ms_gate_opened') == 1


def test_through_wall_use_is_rejected():
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.settle()
    g.move_to((1.5, 0.5, 7.0))
    g.settle()
    g.move_to((1.5, 0.25, 6.6))  # just inside the gateway, on the ramp
    g.settle()
    assert g.interact(GATE_ID, TOGGLE_GATE, approach=False).accepted  # closes behind the player
    assert g.state.facts['gate.open'] is False
    # Any other target behind a closed barrier stays obstructed for reach purposes.
    gate = next(e for e in g.state.entities if e.entity_id == GATE_ID)
    assert not within_reach(g.state.player_position, gate.position, g.state.navigation)
    # The gate's own mechanism ignores its own barrier, so closing it behind you is never a soft-lock.
    reopened = g.interact(GATE_ID, TOGGLE_GATE, approach=False)
    assert reopened.accepted and g.state.facts['gate.open'] is True
    far = g.interact(BELL_ID, RING_BELL, approach=False)
    assert far.rejection.code == 'OUT_OF_REACH'


def test_invalid_targets():
    g = Game()
    assert g.interact('ghost_1', 'ring_ghost_1').rejection.code == 'INVALID_TARGET'
    assert g.interact(BELL_ID, PICKUP_SEAL).rejection.code == 'INVALID_TARGET'  # wrong pair
    assert g.interact('bridge_1', 'inspect_bridge_1').rejection.code == 'INVALID_TARGET'
    assert g.state.last_input_seq == 0  # rejected inputs do not advance the sequence
    goal = SetGoalCommand(command_id='goal', expected_revision=0, type='set_goal', payload={'text': 'Find the seal'})
    with pytest.raises(TypeError):
        apply_command(g.state, goal, g.now)


def test_inspect_does_not_bump_revision():
    g = Game()
    g.move_to((6.5, 0.0, 4.5))
    g.settle()
    revision = g.state.revision
    result = g.interact(BELL_ID, 'inspect_bell_1', approach=False)
    assert result.accepted and [o.kind for o in result.outcomes] == ['entity_inspected']
    assert not result.world_changed and result.milestones == [] and g.state.revision == revision
    assert 'inspect_bell_1' not in g.state.activated_interaction_ids


# ------------------------------------------------------------------ determinism

def test_advance_is_idempotent_and_ignores_the_past():
    g = Game()
    g.interact(SEAL_ID, 'inspect_seal_1')  # unreachable target -> rejected; standing still
    g.move_to((7.5, 0.0, 3.5))
    once = call(advance, g.state, at(0.7))
    twice = call(advance, once.state, at(0.7))
    assert twice.state == once.state and not twice.world_changed and not twice.movement_changed and twice.outcomes == []
    back = call(advance, once.state, at(0.1))
    assert back.state == once.state


def _script(g: Game, chunk: float | None):
    """Bypass recipe with explicit command times; `chunk` advances in small steps between commands."""
    plan = [
        (0.0, lambda: g.interact(GATE_ID, TOGGLE_GATE)),
        (3.0, lambda: g.move_input((0.6, 0.8))),
        (3.1, lambda: g.move_input((0.6, 0.8))),
        (3.5, lambda: g.interact(SEAL_ID, PICKUP_SEAL)),
        (20.0, lambda: g.move_to((6.5, 2.0, 11.5))),
        (25.0, None),
    ]
    for when, action in plan:
        target = T0 + timedelta(seconds=when)
        if chunk is not None:
            while g.now + timedelta(seconds=chunk) < target:
                g.wait(chunk)
        g.now = target
        if action is not None:
            action()
        else:
            g.wait(0)
    return g


@pytest.mark.parametrize('chunk', [1 / 60, 0.01, 0.37])
def test_contiguous_and_batched_replays_match(chunk):
    batched = _script(Game(), None)
    contiguous = _script(Game(), chunk)
    ignore = {'revision'}  # revision counts commits, so it depends on commit granularity
    assert contiguous.state.model_dump(exclude=ignore) == batched.state.model_dump(exclude=ignore)
    assert contiguous.outcomes == batched.outcomes
    assert [m.dedupe_key for r in contiguous.results for m in r.milestones] == [m.dedupe_key for r in batched.results for m in r.milestones]
    assert batched.state.inventory == [SEAL_ID] and batched.state.facts['route.side_entered'] is True


def test_next_settle_at_points_at_the_next_consequence():
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.settle()
    g.move_to((2.5, 2.0, 11.5))
    route = g.state.movement
    first = next_settle_at(g.state)
    assert g.state.simulated_at < first < route.arrives_at  # crossing onto the ramp comes first
    crossing = call(advance, g.state, first)
    assert [o.kind for o in crossing.outcomes] == ['route_side_entered'] and crossing.state.movement is not None
    just_before = call(advance, g.state, first - timedelta(microseconds=1))
    assert just_before.outcomes == [] and not just_before.world_changed
    assert next_settle_at(initial_state('s', 'b', T0)) is None


# ------------------------------------------------------------------ continuation activation

def _bridge_plan(**overrides) -> CandidatePlan:
    plan = {
        'candidate_id': 'cand_far_bridge', 'title': 'Bridge the gap to the far landing', 'source_revision': 5,
        'branch_id': 'branch_1',
        'objective': {'objective_id': 'reach_far_landing', 'description': 'Reach the far landing',
                      'all_of': [{'type': 'at_cell', 'parameters': {'entity_id': 'player_1', 'cell': [18, 12]}}]},
        'mechanic_tags': ['bridge_crossing'],
        'preconditions': [{'fact_key': 'seal.owner', 'op': 'eq', 'value': 'player_1'},
                          {'fact_key': 'bridge.active', 'op': 'eq', 'value': False}],
        'entities': [{'entity_id': 'bridge_1', 'template': 'bridge', 'position': [14.5, 2, 12.5], 'yaw': 0,
                      'status': 'pending', 'interactions': []}],
        'interactions': [], 'navigation_patch': {'activate_region_ids': ['bridge_deck', 'far_landing'], 'barrier_updates': []},
        'scene_spec': {'template': 'bridge', 'template_version': 1, 'dimensions_m': [3, 0.4, 3], 'detail': 'railings'},
        'dialogue': [], 'intent_matches': ['no_harm'],
    }
    plan.update(overrides)
    return CandidatePlan.model_validate(plan)


def _seal_owned_game() -> Game:
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.settle()
    g.interact(SEAL_ID, PICKUP_SEAL)
    g.settle()
    return g


def test_bridge_continuation_activates_and_far_landing_completes_once():
    g = _seal_owned_game()
    assert g.move_to((18.5, 2.0, 12.5)).rejection.code == 'UNREACHABLE'
    g.now += timedelta(seconds=1)
    activated = g._record(call(activate_continuation, g.state, _bridge_plan(), g.now))
    assert activated.accepted and activated.world_changed
    state = activated.state
    assert state.facts['bridge.active'] is True
    assert {r.region_id for r in state.navigation.regions if r.active} >= {'bridge_deck', 'far_landing'}
    bridge = next(e for e in state.entities if e.entity_id == 'bridge_1')
    assert bridge.status == 'active'
    assert [o.kind for o in activated.outcomes] == ['bridge_activated']
    assert [m.dedupe_key for m in activated.milestones] == ['ms_bridge_activated']
    assert state.active_objective.objective_id == 'reach_far_landing'
    assert state.inventory == [SEAL_ID] and state.facts['dragon.distracted'] is False

    assert g.move_to((18.5, 2.0, 12.5)).accepted
    g.settle()
    assert g.kinds().count('objective_completed') == 2  # retrieve_seal, then reach_far_landing
    assert g.state.completed_objective_ids == ['retrieve_seal', 'reach_far_landing'] and g.state.active_objective is None
    entered = [o.region_id for o in g.outcomes if o.kind == 'region_entered']
    assert entered[-2:] == ['bridge_deck', 'far_landing']
    assert {'ms_region_bridge_deck', 'ms_region_far_landing', 'ms_objective_reach_far_landing'} <= set(g.state.recorded_milestone_ids)
    completions = [c for r in g.results for c in r.completed_objective_ids]
    assert completions == ['retrieve_seal', 'reach_far_landing']

    g.move_to((17.5, 2.0, 12.5))  # wander off and back: no second completion
    g.settle()
    g.move_to((18.5, 2.0, 12.5))
    g.settle()
    assert g.kinds().count('objective_completed') == 2


def test_continuation_refuses_completed_objective_and_stale_preconditions():
    g = _seal_owned_game()
    retrieve = {'objective_id': 'retrieve_seal', 'description': 'Retrieve the royal seal',
                'all_of': [{'type': 'owns_item', 'parameters': {'owner_id': 'player_1', 'item_id': 'seal_1'}}]}
    refused = call(activate_continuation, g.state, _bridge_plan(objective=retrieve), g.now)
    assert not refused.accepted and refused.rejection.code == 'UNAVAILABLE'
    assert refused.state.facts['bridge.active'] is False and refused.state.revision == g.state.revision
    active = call(activate_continuation, g.state, _bridge_plan(), g.now).state
    again = call(activate_continuation, active, _bridge_plan(objective={**retrieve, 'objective_id': 'other'}), g.now)
    assert again.rejection.code == 'UNAVAILABLE'  # bridge.active precondition no longer holds


def test_continuation_refuses_to_remove_support_or_patch_the_guard():
    g = Game()
    g.interact(GATE_ID, TOGGLE_GATE)
    g.settle()
    g.move_to((1.5, 0.0, 6.0))
    g.settle()
    close_gate = {'activate_region_ids': [], 'barrier_updates': [{'barrier_id': 'gate_edge', 'open': False}]}
    plan = _bridge_plan(preconditions=[], entities=[], navigation_patch=close_gate)
    refused = call(activate_continuation, g.state, plan, g.now)
    assert refused.rejection.code == 'OBSTRUCTED' and refused.state.facts['gate.open'] is True
    guard = {'activate_region_ids': [], 'barrier_updates': [{'barrier_id': 'guard_edge', 'open': True}]}
    assert call(activate_continuation, g.state, _bridge_plan(preconditions=[], entities=[], navigation_patch=guard), g.now).rejection.code == 'INVALID_TARGET'


def test_results_project_to_valid_snapshots():
    g = _seal_owned_game()
    snapshot = to_snapshot(g.state, last_event_id=7, scene_summaries=[], generation_summaries=[])
    WorldSnapshot.model_validate_json(snapshot.model_dump_json())
    assert snapshot.player.inventory == [SEAL_ID] and snapshot.facts['player.region'] == 'seal_terrace'
    assert snapshot.activated_interaction_ids == [TOGGLE_GATE, PICKUP_SEAL]
    legacy = snapshot.model_dump(exclude={'activated_interaction_ids'})
    assert WorldSnapshot.model_validate(legacy).activated_interaction_ids == []


def test_finished_route_with_pending_use_resolves_like_an_arrival():
    """Defensive branch: a stored route already past its arrival time (e.g. reloaded) still resolves
    its pending interaction exactly once instead of silently dropping it."""
    g = Game()
    g.interact(BELL_ID, RING_BELL)
    m = g.state.movement
    assert m.mode == 'route' and m.pending_interaction.interaction_id == RING_BELL
    end = m.path[-1]
    data = g.state.model_dump()
    data['simulated_at'] = m.arrives_at + timedelta(seconds=1)  # integrated past the end, movement still stored
    data['player_position'] = end
    stale = WorldState.model_validate(data)
    result = call(advance, stale, m.arrives_at + timedelta(seconds=2))
    assert result.state.movement is None
    assert result.state.facts['dragon.distracted'] is True and RING_BELL in result.state.activated_interaction_ids
    assert [o.kind for o in result.outcomes].count('dragon_distracted') == 1
    again = call(advance, result.state, m.arrives_at + timedelta(seconds=3))
    assert again.outcomes == [] and not again.world_changed
