"""Map forecasts exercise the same movement, use-range, and activation rules as play."""
from datetime import datetime, timezone

from app import navigation
from app.contracts import CandidatePlan
from app.route_preview import proposal_route
from app.scenario import initial_state


def plan(world, goal, *, uses=(), regions=(), entities=()):
    return CandidatePlan.model_validate(dict(
        candidate_id='candidate_map', title='Proposal', source_revision=world.revision,
        branch_id=world.branch_id, objective=dict(objective_id='map_goal', description='Goal', all_of=[goal]),
        mechanic_tags=['item_retrieval'], preconditions=[], entities=list(entities), interactions=list(uses),
        navigation_patch=dict(activate_region_ids=list(regions), barrier_updates=[]),
        scene_spec=None, dialogue=[], intent_matches=[],
    ))


def starting_world():
    return initial_state('map_session', 'map_branch', datetime(2026, 12, 5, tzinfo=timezone.utc))


def test_selected_gate_or_bell_changes_the_walk_without_touching_the_checkpoint():
    state = starting_world()
    before = state.model_dump_json()
    uses = {i.type: i for e in state.entities for i in e.interactions}
    goal = dict(type='owns_item', parameters=dict(owner_id=state.player_id, item_id='seal_1'))
    bell = proposal_route(state, plan(state, goal, uses=[uses['ring'], uses['pickup']]))
    gate = proposal_route(state, plan(state, goal, uses=[uses['toggle'], uses['pickup']]))
    assert bell and gate and bell[0] == gate[0] == state.player_position
    assert bell != gate
    def crossed(points):
        return {navigation.region_at(x, z, state.navigation).region_id for x, _, z in points}
    assert 'main_stairs' in crossed(bell) and 'side_ramp' not in crossed(bell)
    assert 'side_ramp' in crossed(gate) and 'main_stairs' not in crossed(gate)
    assert state.model_dump_json() == before


def test_pickup_only_proposal_uses_world_mechanism_only_when_its_goal_is_blocked():
    state = starting_world()
    before = state.model_dump_json()
    pickup = next(i for e in state.entities for i in e.interactions if i.type == 'pickup')
    goal = dict(type='owns_item', parameters=dict(owner_id=state.player_id, item_id='seal_1'))
    candidate = plan(state, goal, uses=[pickup])
    path = proposal_route(state, candidate)
    assert len(path) > 1 and path[0] == state.player_position
    assert state.model_dump_json() == before
    # No ring or toggle detour when the seal is already within reach.
    state.player_position = path[-1]
    assert proposal_route(state, candidate) == [path[-1]]
    # Without any world mechanism the same blocked objective has no honest path.
    state = starting_world()
    for e in state.entities:
        e.interactions = [i for i in e.interactions if i.type not in ('toggle', 'ring')]
    assert proposal_route(state, candidate) == []


def test_bridge_and_destination_come_from_selected_candidate():
    state = starting_world()
    state.player_position = (11.5, 2., 12.5)
    state.facts['player.region'] = 'seal_terrace'
    def to_cell(cx, patches=()):
        return proposal_route(state, plan(state, dict(type='at_cell', parameters=dict(
            entity_id=state.player_id, cell=[cx, 12])), regions=patches))
    assert to_cell(18) == []
    patches = ['bridge_deck', 'far_landing']
    paths = [to_cell(x, patches) for x in [17, 18]]
    assert [path[-1] for path in paths] == [(17.5, 2., 12.5), (18.5, 2., 12.5)]
    assert all(path[0] == state.player_position for path in paths)
    assert not next(r for r in state.navigation.regions if r.region_id == 'bridge_deck').active


def test_missing_interaction_and_unreachable_goal_return_no_partial_route():
    state = starting_world()
    goal = dict(type='interaction_activated', parameters=dict(interaction_id='unrecorded'))
    assert proposal_route(state, plan(state, goal)) == []
    goal = dict(type='at_cell', parameters=dict(entity_id=state.player_id, cell=[100, 100]))
    ring = next(i for e in state.entities for i in e.interactions if i.type == 'ring')
    assert proposal_route(state, plan(state, goal, uses=[ring])) == []
