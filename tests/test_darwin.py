import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import darwin
from app.contracts import CandidatePlan, FixtureBundle
from app.darwin import (
    SCENE_SPEC_FIT, PREPARATION_UNITS, CANDIDATE_CHECK_CODES, DISTINCT_MECHANISM, INTENT_CLAIMS_VERIFIED, MECHANICS_CONSISTENT,
    MECHANICS_SUPPORTED, OBJECTIVE_NEW_PLAYABLE, OBJECTIVE_NOT_COMPLETED, OBJECTIVE_REACHABLE, PATCH_ALLOWED,
    PRECONDITIONS_HOLD, REFERENCES_EXIST, SUPPORTED_MECHANICS, SelectionContext, StatedIntent, check_still_valid,
    make_context, rank, select, semantic_reasons, supersession_reason, validate_all, validate_candidate,
)
from app.navigation import set_barrier
from app.scenario import GATE_BARRIER, RETRIEVE_SEAL_OBJECTIVE, SCENARIO, initial_state
from app.state import WorldState

NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
FIXTURE = Path(__file__).resolve().parents[1] / 'contracts' / 'fixtures' / 'demo.json'
EMPTY_PATCH = {'activate_region_ids': [], 'barrier_updates': []}
OWN_SEAL = {'type': 'owns_item', 'parameters': {'owner_id': 'player_1', 'item_id': 'seal_1'}}
RING = {'interaction_id': 'ring_bell_1', 'entity_id': 'bell_1', 'type': 'ring', 'parameters': {'target_entity_id': 'dragon_1'}}
PICKUP = {'interaction_id': 'pickup_seal_1', 'entity_id': 'seal_1', 'type': 'pickup', 'parameters': {'item_id': 'seal_1'}}
TOGGLE = {'interaction_id': 'toggle_gate_1', 'entity_id': 'gate_1', 'type': 'toggle', 'parameters': {'target_entity_id': 'gate_1'}}
BRIDGE_ENTITY = {'entity_id': 'bridge_1', 'template': 'bridge', 'position': (14.5, 2.0, 12.5), 'yaw': 0.0,
                 'status': 'pending', 'interactions': []}
BRIDGE_SPEC = {'template': 'bridge', 'template_version': 1, 'dimensions_m': (3.0, 0.4, 3.0), 'detail': 'railings'}


# --- builders ----------------------------------------------------------------------------------------

def base_state(branch: str = 'branch_1') -> WorldState:
    return initial_state('sess_1', branch, NOW)


def evolve(state: WorldState, *, facts: dict | None = None, **update) -> WorldState:
    data = state.model_dump()
    data.update(update)
    if facts:
        data['facts'] = {**state.facts, **facts}
    return WorldState.model_validate(data)


def deaf(state: WorldState) -> WorldState:
    return evolve(state, facts={'dragon.can_hear': False})


def gate_open(state: WorldState) -> WorldState:
    return evolve(state, facts={'gate.open': True}, navigation=set_barrier(state.navigation, GATE_BARRIER, True))


def seal_owned(branch: str = 'branch_1') -> WorldState:
    """Seal collected via the side route: gate open, dragon alive, hearing and undistracted."""
    state = gate_open(base_state(branch))
    entities = [e.model_copy(update={'status': 'carried'}) if e.entity_id == 'seal_1' else e for e in state.entities]
    return evolve(state, facts={'seal.owner': 'player_1', 'route.side_entered': True, 'player.region': 'seal_terrace'},
                  revision=5, inventory=['seal_1'], player_position=(11.5, 2.0, 12.5), entities=entities,
                  active_objective=None, completed_objective_ids=[RETRIEVE_SEAL_OBJECTIVE],
                  activated_interaction_ids=['toggle_gate_1', 'pickup_seal_1'])


def plan(candidate_id: str, **fields) -> CandidatePlan:
    data = {
        'candidate_id': candidate_id, 'title': f'Plan {candidate_id}', 'source_revision': 0, 'branch_id': 'branch_1',
        'objective': {'objective_id': RETRIEVE_SEAL_OBJECTIVE, 'description': 'Retrieve the royal seal', 'all_of': [OWN_SEAL]},
        'mechanic_tags': ['item_retrieval'], 'preconditions': [], 'entities': [], 'interactions': [],
        'navigation_patch': EMPTY_PATCH, 'scene_spec': None, 'dialogue': [], 'intent_matches': [],
    }
    data.update(fields)
    return CandidatePlan.model_validate(data)


def bell_plan(candidate_id: str = 'cand_bell', **fields) -> CandidatePlan:
    base = {
        'mechanic_tags': ['sound_distraction', 'item_retrieval'],
        'preconditions': [{'fact_key': 'dragon.can_hear', 'op': 'eq', 'value': True},
                          {'fact_key': 'dragon.alive', 'op': 'eq', 'value': True},
                          {'fact_key': 'seal.owner', 'op': 'eq', 'value': 'seal_plinth'}],
        'interactions': [RING, PICKUP], 'intent_matches': ['retrieve_seal', 'no_harm'],
    }
    return plan(candidate_id, **{**base, **fields})


def gate_plan(candidate_id: str = 'cand_gate', **fields) -> CandidatePlan:
    base = {'mechanic_tags': ['switch_door', 'item_retrieval'], 'interactions': [TOGGLE, PICKUP],
            'intent_matches': ['retrieve_seal', 'no_harm']}
    return plan(candidate_id, **{**base, **fields})


def bridge_plan(candidate_id: str = 'cand_bridge', **fields) -> CandidatePlan:
    base = {
        'objective': {'objective_id': 'reach_far_landing', 'description': 'Reach the far landing',
                      'all_of': [{'type': 'at_cell', 'parameters': {'entity_id': 'player_1', 'cell': (18, 12)}}]},
        'mechanic_tags': ['bridge_crossing'],
        'preconditions': [{'fact_key': 'bridge.active', 'op': 'eq', 'value': False},
                          {'fact_key': 'dragon.alive', 'op': 'eq', 'value': True}],
        'entities': [BRIDGE_ENTITY],
        'navigation_patch': {'activate_region_ids': ['bridge_deck', 'far_landing'], 'barrier_updates': []},
        'scene_spec': BRIDGE_SPEC, 'intent_matches': ['no_harm'],
    }
    return plan(candidate_id, **{**base, **fields})


def ctx(state: WorldState | None = None, *, objective=True, intents=(), mechanics=SUPPORTED_MECHANICS) -> SelectionContext:
    state = state or base_state()
    context = make_context(state, stated_intents=intents, supported_mechanics=mechanics)
    if not objective:
        context = SelectionContext(None, context.completed_objective_ids, context.stated_intents, context.supported_mechanics)
    return context


def check(validation, code):
    return next(item for item in validation.checks if item.code == code)


def failed(validation) -> set[str]:
    return {item.code for item in validation.checks if not item.passed}


# --- eligibility and the deaf-dragon rule ------------------------------------------------------------

def test_initial_bell_and_bridge_plans_pass_every_check():
    state = base_state()
    for candidate in (bell_plan(), bridge_plan()):
        validation = validate_candidate(candidate, state, ctx(state))
        assert [item.code for item in validation.checks] == list(CANDIDATE_CHECK_CODES)
        assert validation.eligible, [(c.code, c.detail) for c in validation.checks if not c.passed]
        assert all(item.detail for item in validation.checks)


def test_goal_match_selects_bell_for_unfinished_retrieval():
    state = base_state()
    cands = [bridge_plan(), bell_plan()]
    result = select(cands, validate_all(cands, state, ctx(state)), ctx(state))
    assert result.selected_candidate_id == 'cand_bell'
    assert [(r.candidate_id, r.goal_match, r.preference_match, r.preparation_units) for r in result.ranking] == [
        ('cand_bell', 1, 0, 0), ('cand_bridge', 0, 0, 2)]
    assert 'higher goal match (1 vs 0 for cand_bridge)' in result.reason


def test_deaf_dragon_rejects_sound_plan_and_unaffected_plan_stays_selectable():
    state = deaf(base_state())
    cands = [bell_plan(), bridge_plan()]
    validations = validate_all(cands, state, ctx(state))
    bell, bridge = validations
    assert not bell.eligible and bridge.eligible
    assert {MECHANICS_CONSISTENT, PRECONDITIONS_HOLD} <= failed(bell)
    assert 'dragon.can_hear is false: dragon_1 cannot hear bell_1, so sound distraction is impossible' in check(bell, MECHANICS_CONSISTENT).detail
    assert 'dragon.can_hear is false but the plan requires true' in check(bell, PRECONDITIONS_HOLD).detail
    result = select(cands, validations, ctx(state))
    assert result.selected_candidate_id == 'cand_bridge'
    assert 'cand_bell was rejected by hard checks' in result.reason


def test_deaf_rule_applies_even_without_a_hearing_precondition():
    state = deaf(base_state())
    validation = validate_candidate(bell_plan(preconditions=[]), state, ctx(state))
    assert failed(validation) == {MECHANICS_CONSISTENT}


def test_irrelevant_gate_toggle_keeps_the_same_winner():
    before, after = base_state(), gate_open(base_state())
    cands = [bridge_plan(), bell_plan()]
    results = []
    for state in (before, after):
        validations = validate_all(cands, state, ctx(state))
        assert all(v.eligible for v in validations)
        results.append(select(cands, validations, ctx(state)))
    assert results[0].selected_candidate_id == results[1].selected_candidate_id == 'cand_bell'
    assert results[0].ranking == results[1].ranking


# --- completed objective and supersession -------------------------------------------------------------

def test_completed_seal_rejects_retrieval_and_gives_a_concrete_supersession_reason():
    state = seal_owned()
    retrieval = bell_plan()
    validation = validate_candidate(retrieval, state, ctx(state))
    assert OBJECTIVE_NOT_COMPLETED in failed(validation)
    assert 'retrieve_seal was already completed' in check(validation, OBJECTIVE_NOT_COMPLETED).detail
    # A disguised reissue under a new ID is caught because the seal is already owned.
    disguised = bell_plan(objective={'objective_id': 'grab_seal_again', 'description': 'Grab the seal', 'all_of': [OWN_SEAL]})
    detail = check(validate_candidate(disguised, state, ctx(state)), OBJECTIVE_NOT_COMPLETED).detail
    assert 'seal_1 is already owned by player_1' in detail
    assert INTENT_CLAIMS_VERIFIED in failed(validate_candidate(disguised, state, ctx(state)))
    reason = supersession_reason(retrieval, state, ctx(state))
    assert reason is not None and reason.startswith('cand_bell is obsolete:') and 'already completed' in reason
    assert 'seal.owner is player_1 but the plan requires seal_plinth' in reason
    assert supersession_reason(bridge_plan(source_revision=5), state, ctx(state)) is None


def test_continuation_bridge_is_selected_after_seal_route():
    state = seal_owned()
    context = ctx(state)
    assert context.unfinished_objective is None
    descent = plan('cand_descent', source_revision=5, mechanic_tags=['sound_distraction'], interactions=[RING],
                   objective={'objective_id': 'return_to_courtyard', 'description': 'Carry the seal back',
                              'all_of': [{'type': 'at_cell', 'parameters': {'entity_id': 'player_1', 'cell': (4, 2)}}]})
    cands = [bridge_plan(source_revision=5), descent]
    validations = validate_all(cands, state, context)
    assert validations[0].eligible
    assert failed(validations[1]) == {OBJECTIVE_NEW_PLAYABLE}
    assert 'adds no new progress' in check(validations[1], OBJECTIVE_NEW_PLAYABLE).detail
    result = select(cands, validations, context)
    assert result.selected_candidate_id == 'cand_bridge'
    assert 'neutral (0)' in result.reason


# --- reachability, patches and sockets ----------------------------------------------------------------

def test_far_landing_is_reachable_only_with_the_bridge_patch():
    state = seal_owned()
    good = validate_candidate(bridge_plan(source_revision=5), state, ctx(state))
    assert check(good, OBJECTIVE_REACHABLE).passed
    assert 'cell [18,12] is reachable' in check(good, OBJECTIVE_REACHABLE).detail
    no_patch = bridge_plan(source_revision=5, navigation_patch=EMPTY_PATCH, entities=[], scene_spec=None)
    bad = validate_candidate(no_patch, state, ctx(state))
    assert 'cell [18,12] is not reachable from player_1' in check(bad, OBJECTIVE_REACHABLE).detail
    half = bridge_plan(source_revision=5, navigation_patch={'activate_region_ids': ['bridge_deck'], 'barrier_updates': []})
    half_validation = validate_candidate(half, state, ctx(state))
    assert {OBJECTIVE_REACHABLE, SCENE_SPEC_FIT} <= failed(half_validation)
    assert 'missing far_landing' in check(half_validation, SCENE_SPEC_FIT).detail


def test_patch_rules():
    state = base_state()
    courtyard = bridge_plan(navigation_patch={'activate_region_ids': ['bridge_deck', 'far_landing', 'courtyard'], 'barrier_updates': []})
    detail = check(validate_candidate(courtyard, state, ctx(state)), PATCH_ALLOWED).detail
    assert 'region courtyard is authored ground, not a reserved region' in detail
    guard = gate_plan(navigation_patch={'activate_region_ids': [], 'barrier_updates': [{'barrier_id': 'guard_edge', 'open': True}]})
    assert 'guard_edge is a guard edge controlled by its rule' in check(validate_candidate(guard, state, ctx(state)), PATCH_ALLOWED).detail
    without_bridge = plan('cand_x', mechanic_tags=['bridge_crossing'],
                          navigation_patch={'activate_region_ids': ['bridge_deck', 'far_landing'], 'barrier_updates': []})
    assert 'requires the bridge entity bridge_1' in check(validate_candidate(without_bridge, state, ctx(state)), PATCH_ALLOWED).detail
    # Closing the gate on the player standing in its opening.
    on_gate = evolve(gate_open(state), player_position=(1.5, 0.0, 6.0))
    closer = gate_plan(navigation_patch={'activate_region_ids': [], 'barrier_updates': [{'barrier_id': GATE_BARRIER, 'open': False}]})
    assert 'would close it on player_1' in check(validate_candidate(closer, on_gate, ctx(on_gate)), PATCH_ALLOWED).detail
    # Closing the gate behind a player on the side ramp is not a cut-off: the gate's own mechanism
    # ignores its own barrier (same rule as rules.py), so the player can always reopen it.
    beyond = evolve(gate_open(state), player_position=(1.5, 0.5, 7.0))
    behind = check(validate_candidate(closer, beyond, ctx(beyond)), PATCH_ALLOWED)
    assert behind.passed, behind.detail


@pytest.mark.parametrize(('change', 'expected'), [
    ({'scene_spec': {**BRIDGE_SPEC, 'dimensions_m': (4.0, 0.4, 3.0)}}, 'bridge length 4 m does not match socket bridge_1 span 3 m'),
    ({'scene_spec': {**BRIDGE_SPEC, 'dimensions_m': (3.0, 0.4, 2.0)}}, 'bridge width 2 m does not match'),
    ({'entities': [{**BRIDGE_ENTITY, 'position': (15.0, 2.0, 12.5)}]}, 'does not align with socket anchor [13,2,12.5]'),
    ({'entities': [{**BRIDGE_ENTITY, 'yaw': 1.5707963}]}, 'does not keep the span along X'),
    ({'entities': [{**BRIDGE_ENTITY, 'entity_id': 'bridge_9'}]}, 'must use a reserved socket entity ID'),
    ({'entities': [{**BRIDGE_ENTITY, 'status': 'active'}]}, 'must stay pending until activation'),
])
def test_bridge_socket_fit_rejections(change, expected):
    state = base_state()
    validation = validate_candidate(bridge_plan(**change), state, ctx(state))
    assert not check(validation, SCENE_SPEC_FIT).passed
    assert expected in check(validation, SCENE_SPEC_FIT).detail


def new_bell(position, dims=(1.0, 1.5, 1.0)) -> CandidatePlan:
    entity = {'entity_id': 'bell_2', 'template': 'bell', 'position': position, 'yaw': 0.0, 'status': 'pending',
              'interactions': [{'interaction_id': 'ring_bell_2', 'entity_id': 'bell_2', 'type': 'ring',
                                'parameters': {'target_entity_id': 'dragon_1'}}]}
    spec = {'template': 'bell', 'template_version': 1, 'dimensions_m': dims, 'detail': 'none'}
    return bell_plan('cand_new_bell', entities=[entity], interactions=[PICKUP], scene_spec=spec)


def test_bell_site_for_stair_encounter_fits_and_is_reachable():
    from app import navigation
    from app.darwin import BELL_MAX_DIMENSIONS_M, suggested_bell_position

    state = base_state()
    state.player_position = (6.5, 1.25, 8.5)
    site = suggested_bell_position(state)
    assert site is not None and navigation.reachable(state.player_position, site, state.navigation)
    assert navigation.region_at(site[0], site[2], state.navigation).grade_z == 0
    assert all(entity.position != site for entity in state.entities if entity.template == 'bell')
    plan = new_bell(site, dims=BELL_MAX_DIMENSIONS_M)
    assert check(validate_candidate(plan, state, ctx(state)), SCENE_SPEC_FIT).passed


def test_bell_placement():
    state = base_state()
    good = validate_candidate(new_bell((2.5, 0.0, 1.5)), state, ctx(state))
    assert good.eligible, [(c.code, c.detail) for c in good.checks if not c.passed]
    for position, expected in [((7.5, 0.0, 4.5), 'overlaps solid footprint bell_base'), ((4.5, 0.0, 2.5), 'overlaps player_1'),
                               ((14.5, 2.0, 12.5), 'not on active authored ground'), ((2.5, 1.0, 1.5), 'does not sit on the surface')]:
        detail = check(validate_candidate(new_bell(position), state, ctx(state)), SCENE_SPEC_FIT).detail
        assert expected in detail
    assert 'exceed' in check(validate_candidate(new_bell((2.5, 0.0, 1.5), dims=(3.0, 1.0, 1.0)), state, ctx(state)), SCENE_SPEC_FIT).detail


# --- references, mechanics, playability, intents ------------------------------------------------------

def test_invalid_references_are_rejected():
    state = base_state()
    ghost = bell_plan(interactions=[{**RING, 'parameters': {'target_entity_id': 'ghost_1'}}, PICKUP],
                      objective={'objective_id': 'x', 'description': 'x', 'all_of': [
                          {'type': 'owns_item', 'parameters': {'owner_id': 'player_1', 'item_id': 'crown_1'}}]})
    detail = check(validate_candidate(ghost, state, ctx(state)), REFERENCES_EXIST).detail
    assert 'references unknown entity ghost_1' in detail and 'unknown item crown_1' in detail
    clash = bridge_plan(entities=[{**BRIDGE_ENTITY, 'entity_id': 'bell_1'}])
    assert 'new entity bell_1 reuses an existing world ID' in check(validate_candidate(clash, state, ctx(state)), REFERENCES_EXIST).detail
    redefined = bell_plan(interactions=[{**RING, 'entity_id': 'gate_1'}, PICKUP])
    assert 'ring_bell_1 already exists with a different owner' in check(validate_candidate(redefined, state, ctx(state)), REFERENCES_EXIST).detail


def test_unsupported_and_undeclared_mechanics():
    state = base_state()
    context = ctx(state, mechanics=SUPPORTED_MECHANICS - {'bridge_crossing'})
    assert not check(validate_candidate(bridge_plan(), state, context), MECHANICS_SUPPORTED).passed
    undeclared = bell_plan(mechanic_tags=['item_retrieval'])
    assert 'sound_distraction is not declared' in check(validate_candidate(undeclared, state, ctx(state)), MECHANICS_CONSISTENT).detail
    hollow = plan('cand_hollow', mechanic_tags=['sound_distraction', 'item_retrieval'], interactions=[PICKUP])
    assert 'has no ring interaction' in check(validate_candidate(hollow, state, ctx(state)), MECHANICS_CONSISTENT).detail


def test_text_only_and_irrelevant_patch_plans_are_not_playable_changes():
    state = base_state()
    text_only = plan('cand_text', dialogue=[{'speaker_id': 'dragon_1', 'text': 'Go get it.', 'requires': []}])
    assert 'text alone is not a playable change' in check(validate_candidate(text_only, state, ctx(state)), OBJECTIVE_NEW_PLAYABLE).detail
    # Fixture idea: a bridge that adds no approach to the seal does not help the retrieval objective.
    seal_bridge = bridge_plan('cand_bridge_seal', mechanic_tags=['bridge_crossing', 'item_retrieval'],
                              objective={'objective_id': RETRIEVE_SEAL_OBJECTIVE, 'description': 'Retrieve', 'all_of': [OWN_SEAL]})
    detail = check(validate_candidate(seal_bridge, state, ctx(state)), OBJECTIVE_NEW_PLAYABLE).detail
    assert 'navigation patch does not change access to the objective' in detail


def test_intent_claims_are_verified_independently():
    state = base_state()
    false_claim = bridge_plan(intent_matches=['retrieve_seal'])
    validation = validate_candidate(false_claim, state, ctx(state))
    assert failed(validation) == {INTENT_CLAIMS_VERIFIED}
    assert 'does not require player_1 to own seal_1' in check(validation, INTENT_CLAIMS_VERIFIED).detail
    assert validate_candidate(bridge_plan(intent_matches=['escape', 'no_harm']), state, ctx(state)).eligible
    assert 'escape claimed' in check(validate_candidate(bell_plan(intent_matches=['escape']), state, ctx(state)), INTENT_CLAIMS_VERIFIED).detail
    harmful = bell_plan(preconditions=[{'fact_key': 'dragon.alive', 'op': 'eq', 'value': False}])
    assert 'requires dragon.alive=false' in check(validate_candidate(harmful, state, ctx(state)), INTENT_CLAIMS_VERIFIED).detail


def test_duplicate_mechanisms_are_flagged():
    state = base_state()
    cands = [bell_plan('cand_a'), bell_plan('cand_b')]
    first, second = validate_all(cands, state, ctx(state))
    assert check(first, DISTINCT_MECHANISM).passed and first.eligible
    assert not check(second, DISTINCT_MECHANISM).passed and not second.eligible
    assert 'repeat cand_a' in check(second, DISTINCT_MECHANISM).detail
    reasons = semantic_reasons(cands, state, ctx(state))
    assert len(reasons) == 1 and reasons[0].startswith('cand_b DISTINCT_MECHANISM:')
    assert semantic_reasons([bell_plan(), bridge_plan()], state, ctx(state)) == []
    with pytest.raises(ValueError):
        validate_all([bell_plan(), bell_plan()], state, ctx(state))


# --- ranking -----------------------------------------------------------------------------------------

def test_ties_break_by_preparation_units_then_original_order():
    state = base_state()
    neutral = ctx(state, objective=False)
    cands = [bridge_plan(), bell_plan()]
    result = select(cands, validate_all(cands, state, neutral), neutral)
    assert result.selected_candidate_id == 'cand_bell'
    assert 'fewer estimated preparation units (0 vs 2 for cand_bridge)' in result.reason
    for order in ([bell_plan(), gate_plan()], [gate_plan(), bell_plan()]):
        validations = validate_all(order, state, neutral)
        assert all(v.eligible for v in validations)
        tied = select(order, validations, neutral)
        assert tied.selected_candidate_id == order[0].candidate_id
        assert 'earlier candidate order decides' in tied.reason
        assert [r.candidate_id for r in rank(order, validations, neutral)] == [c.candidate_id for c in order]


def test_seal_bypass_favors_a_valid_new_scene_only_for_the_replan():
    state = seal_owned()
    distract = plan('distract', mechanic_tags=['sound_distraction'], interactions=[RING],
                    objective={'objective_id': 'distract_guard', 'description': 'Ring the existing bell',
                               'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': 'ring_bell_1'}}]},
                    intent_matches=['no_harm'])
    bridge = bridge_plan(intent_matches=[])
    cands = [distract, bridge]
    bypass = make_context(state, seal_bypass=True)
    validations = validate_all(cands, state, bypass)
    assert all(v.eligible for v in validations)
    result = select(cands, validations, bypass)
    assert result.selected_candidate_id == bridge.candidate_id
    assert 'bypass favors a new playable scene' in result.reason
    assert [r.preparation_units for r in result.ranking] == [2, 0]

    # The seal is still owned on future generations, but the route preference is spent.
    assert select(cands, validations, make_context(state)).selected_candidate_id == distract.candidate_id
    # An explicit preference remains ahead of the route tie-breaker.
    stated = make_context(state, seal_bypass=True, stated_intents=[StatedIntent('ev_1', frozenset({'no_harm'}), 7, False)])
    assert select(cands, validations, stated).selected_candidate_id == distract.candidate_id
    # Generating geometry cannot rescue an unplayable proposal.
    bad_bridge = bridge_plan(scene_spec={**BRIDGE_SPEC, 'dimensions_m': (4.0, 0.4, 3.0)})
    cands = [distract, bad_bridge]
    result = select(cands, validate_all(cands, state, bypass), bypass)
    assert result.selected_candidate_id == distract.candidate_id and SCENE_SPEC_FIT in result.reason


@pytest.mark.parametrize(('ring_id', 'winner'), [('ring_bell_1', 'cand_bridge'), ('ring_bell_2', 'cand_new_bell')])
def test_bypass_credits_a_generated_bell_only_when_its_own_ring_advances_the_objective(ring_id, winner):
    state = seal_owned()
    bell = new_bell((2.5, 0.0, 1.5))
    bell = CandidatePlan.model_validate({
        **bell.model_dump(), 'mechanic_tags': ['sound_distraction'], 'preconditions': [], 'intent_matches': [],
        'interactions': [RING], 'objective': {'objective_id': 'distract', 'description': 'Ring the bell',
            'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': ring_id}}]},
    })
    cands = [bell, bridge_plan()]
    context = make_context(state, seal_bypass=True)
    validations = validate_all(cands, state, context)
    assert all(v.eligible for v in validations)
    result = select(cands, validations, context)
    assert result.selected_candidate_id == winner
    assert ('bypass favors a new playable scene' in result.reason) == (winner == 'cand_bridge')


def test_no_goal_or_intent_gives_neutral_scores():
    state = base_state()
    neutral = ctx(state, objective=False)
    cands = [bell_plan(), bridge_plan()]
    ranking = rank(cands, validate_all(cands, state, neutral), neutral)
    assert all(r.goal_match == 0 and r.preference_match == 0 for r in ranking)
    assert 'neutral (0)' in select(cands, validate_all(cands, state, neutral), neutral).reason


def test_stated_intents_rank_by_goal_then_preference_and_superseded_intents_are_ignored():
    state = base_state()
    harmless = StatedIntent('ev_1', frozenset({'no_harm'}), 3, False)
    neutral = ctx(state, objective=False, intents=(harmless,))
    cands = [gate_plan(intent_matches=['retrieve_seal']), bell_plan(intent_matches=['retrieve_seal', 'no_harm'])]
    result = select(cands, validate_all(cands, state, neutral), neutral)
    assert result.selected_candidate_id == 'cand_bell'
    assert 'higher preference match (1 vs 0 for cand_gate)' in result.reason
    stale = ctx(state, objective=False, intents=(StatedIntent('ev_1', frozenset({'no_harm'}), 3, True),))
    assert select(cands, validate_all(cands, state, stale), stale).selected_candidate_id == 'cand_gate'
    goal = ctx(state, objective=False, intents=(StatedIntent('ev_2', frozenset({'escape'}), 4, False),))
    cands = [bell_plan(), bridge_plan(intent_matches=['escape'])]
    result = select(cands, validate_all(cands, state, goal), goal)
    assert result.selected_candidate_id == 'cand_bridge' and result.ranking[0].goal_match == 1


def test_select_returns_none_when_nothing_is_eligible():
    state = deaf(base_state())
    cands = [bell_plan(), bridge_plan(branch_id='other_branch')]
    validations = validate_all(cands, state, ctx(state))
    assert not any(v.eligible for v in validations)
    assert rank(cands, validations, ctx(state)) == []
    assert select(cands, validations, ctx(state)) is None


def test_reason_reports_the_actual_ranking_numbers():
    state = base_state()
    cands = [bell_plan(), bridge_plan()]
    result = select(cands, validate_all(cands, state, ctx(state)), ctx(state))
    for r in result.ranking:
        assert f'{r.candidate_id} {r.goal_match}/{r.preference_match}/{r.preparation_units}' in result.reason
    assert PREPARATION_UNITS == {'prepared': 0, 'bell': 1, 'shackle': 1, 'bridge': 2}
    assert '%' not in result.reason
    assert select(cands, validate_all(cands, state, ctx(state)), ctx(state)) == result  # reproducible


# --- activation-time revalidation ---------------------------------------------------------------------

def test_check_still_valid_ignores_movement_but_fails_when_a_relevant_fact_flips():
    state = base_state()
    moved = evolve(state, player_position=(2.5, 0.0, 1.5), revision=3)
    assert all(c.passed for c in check_still_valid(bell_plan(), moved, ctx(moved)))
    assert supersession_reason(bell_plan(), gate_open(moved), ctx(moved)) is None
    flipped = deaf(moved)
    failures = [c for c in check_still_valid(bell_plan(), flipped, ctx(flipped)) if not c.passed]
    assert {c.code for c in failures} == {PRECONDITIONS_HOLD, MECHANICS_CONSISTENT}
    assert 'sound distraction is impossible' in supersession_reason(bell_plan(), flipped, ctx(flipped))
    # The bridge continuation survives the player wandering back to the courtyard.
    owned = seal_owned()
    wandered = evolve(owned, player_position=(6.5, 0.0, 2.5))
    assert all(c.passed for c in check_still_valid(bridge_plan(source_revision=5), wandered, ctx(wandered)))
    other_branch = evolve(owned, branch_id='branch_2')
    assert 'branch_2' in supersession_reason(bridge_plan(source_revision=5), other_branch, ctx(other_branch))
    activated = evolve(owned, facts={'bridge.active': True},
                       navigation=owned.navigation.model_copy(update={'regions': [
                           r.model_copy(update={'active': True}) for r in owned.navigation.regions]}))
    assert 'already active' in supersession_reason(bridge_plan(source_revision=5), activated, ctx(activated))


def test_inputs_are_never_mutated():
    state = seal_owned()
    cands = [bridge_plan(source_revision=5), bell_plan()]
    context = ctx(state)
    before = (state.model_dump_json(), [c.model_dump_json() for c in cands])
    validations = validate_all(cands, state, context)
    validation_json = [v.model_dump_json() for v in validations]
    select(cands, validations, context)
    check_still_valid(cands[0], state, context)
    supersession_reason(cands[1], state, context)
    semantic_reasons(cands, state, context)
    assert (state.model_dump_json(), [c.model_dump_json() for c in cands]) == before
    assert [v.model_dump_json() for v in validations] == validation_json
    assert SCENARIO.navigation.regions[-1].active is False


# --- fixture parity -----------------------------------------------------------------------------------

def test_fixture_generations_agree_with_darwin():
    bundle = FixtureBundle.model_validate(json.loads(FIXTURE.read_text()))
    initial, continuation = bundle.generations
    start = base_state(initial.branch_id)
    context = ctx(start)
    validations = validate_all(initial.candidates, start, context)
    assert [v.eligible for v in validations] == [v.eligible for v in initial.validation]
    assert select(initial.candidates, validations, context).selected_candidate_id == initial.selection.selected_candidate_id
    owned = seal_owned(continuation.branch_id)
    context = ctx(owned)
    validations = validate_all(continuation.candidates, owned, context)
    assert [v.eligible for v in validations] == [v.eligible for v in continuation.validation]
    assert select(continuation.candidates, validations, context).selected_candidate_id == continuation.selection.selected_candidate_id
    for candidate in initial.candidates:
        if candidate.objective.objective_id == RETRIEVE_SEAL_OBJECTIVE:
            assert supersession_reason(candidate, owned, context) is not None


def test_darwin_module_is_pure():
    imports = [line for line in Path(darwin.__file__).read_text().splitlines() if line.startswith(('import ', 'from '))]
    for line in imports:
        assert not any(name in line for name in ('sqlite3', 'fastapi', 'random', 'time', 'datetime', 'os', 'openai')), line


def test_second_new_entity_is_rejected_at_contract_boundary():
    with pytest.raises(ValidationError):
        bridge_plan(entities=[BRIDGE_ENTITY, {**BRIDGE_ENTITY, 'entity_id': 'bridge_2'}])


def test_scene_spec_limits():
    """Unknown template/version, invalid dimensions and unsafe socket reject; valid bridge/bell accepted."""
    state = seal_owned()
    bridge = bridge_plan(source_revision=5, preconditions=[{'fact_key': 'bridge.active', 'op': 'eq', 'value': False}])
    assert validate_candidate(bridge, state, ctx(state)).eligible
    assert check(validate_candidate(bridge, state, ctx(state)), SCENE_SPEC_FIT).detail.startswith('3 m bridge bridge_1 (template v1)')
    bell_state = base_state()
    assert validate_candidate(new_bell((2.5, 0.0, 1.5)), bell_state, ctx(bell_state)).eligible
    for bad in ({**BRIDGE_SPEC, 'template_version': 2}, {**BRIDGE_SPEC, 'template': 'castle'},
                {**BRIDGE_SPEC, 'dimensions_m': (3.0, float('nan'), 3.0)}, {**BRIDGE_SPEC, 'dimensions_m': (0.05, 0.4, 3.0)},
                {**BRIDGE_SPEC, 'dimensions_m': (13.0, 0.4, 3.0)}, {**BRIDGE_SPEC, 'color_hex': '#8B643E'},
                {**BRIDGE_SPEC, 'url': '/assets/x.glb'}, {'kind': 'bridge', 'dimensions_m': (3.0, 0.4, 3.0), 'detail': 'none'},
                {'template': 'bell', 'template_version': 1, 'dimensions_m': (1.0, 1.0, 1.0), 'detail': 'railings'}):
        with pytest.raises(ValidationError):
            bridge_plan(scene_spec=bad)
    # A template version the contract cannot express (defence in depth if a record bypassed validation).
    future = bridge.model_copy(update={'scene_spec': bridge.scene_spec.model_copy(update={'template_version': 2})})
    assert 'version 2 is not supported' in check(validate_candidate(future, state, ctx(state)), SCENE_SPEC_FIT).detail
    unsafe = bridge_plan(source_revision=5, entities=[{**BRIDGE_ENTITY, 'position': (14.5, 3.0, 12.5)}])
    assert 'is not the socket position' in check(validate_candidate(unsafe, state, ctx(state)), SCENE_SPEC_FIT).detail
    no_spec = bridge_plan(source_revision=5, scene_spec=None)
    assert 'requires a scene_spec' in check(validate_candidate(no_spec, state, ctx(state)), SCENE_SPEC_FIT).detail


def test_selection_order_stable_with_preparation_units():
    """Equal scores keep proposal order; preparation_units prepared=0/bell=1/bridge=2, no measured-time claim."""
    state = base_state()
    context = ctx(state, objective=False)
    a, b = bell_plan('cand_a'), gate_plan('cand_b')
    result = select([a, b], validate_all([a, b], state, context), context)
    assert [r.candidate_id for r in result.ranking] == ['cand_a', 'cand_b'] and result.ranking[0].preparation_units == 0
    result = select([b, a], validate_all([b, a], state, context), context)
    assert [r.candidate_id for r in result.ranking] == ['cand_b', 'cand_a']
    assert 'not measured time' in result.reason and 'build' not in result.reason.lower()
    bell = new_bell((2.5, 0.0, 1.5))
    assert select([bell], validate_all([bell], state, context), context).ranking[0].preparation_units == 1
