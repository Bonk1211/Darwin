"""prepare_scene: selected candidate -> immutable, bounded SceneRecipe for trusted Three.js templates.

Pure tests (no network, no database except the recipe-immutability check at the end)."""
import json

import pytest
from pydantic import ValidationError

from app.contracts import MAX_RECIPE_BYTES, CandidatePlan, SceneRecipe, SceneRecord
from app.scenario import SCENARIO
from app.scenes import SceneRejected, prepare_scene
from app.store import Store, StoreError

SOCKET = SCENARIO.sockets[0]
BRIDGE_ENTITY = {'entity_id': SOCKET.entity_id, 'template': 'bridge', 'position': list(SOCKET.position), 'yaw': 0.0,
                 'status': 'pending', 'interactions': []}
BRIDGE_SPEC = {'template': 'bridge', 'template_version': 1, 'dimensions_m': [SOCKET.span_m, 0.4, SOCKET.deck_width_m],
               'detail': 'railings'}
BELL_ENTITY = {'entity_id': 'bell_2', 'template': 'bell', 'position': [2.5, 0.0, 1.5], 'yaw': 0.0, 'status': 'pending',
               'interactions': [{'interaction_id': 'ring_bell_2', 'entity_id': 'bell_2', 'type': 'ring',
                                 'parameters': {'target_entity_id': 'dragon_1'}}]}
BELL_SPEC = {'template': 'bell', 'template_version': 1, 'dimensions_m': [1.0, 1.5, 1.0], 'detail': 'none'}


def candidate(**fields) -> CandidatePlan:
    data = {
        'candidate_id': 'cand_far_bridge', 'title': 'Bridge the gap to the far landing', 'source_revision': 5, 'branch_id': 'branch_1',
        'objective': {'objective_id': 'reach_far_landing', 'description': 'Reach the far landing',
                      'all_of': [{'type': 'at_cell', 'parameters': {'entity_id': 'player_1', 'cell': list(SOCKET.arrival_cell)}}]},
        'mechanic_tags': ['bridge_crossing'], 'preconditions': [{'fact_key': 'bridge.active', 'op': 'eq', 'value': False}],
        'entities': [BRIDGE_ENTITY], 'interactions': [],
        'navigation_patch': {'activate_region_ids': list(SOCKET.activates_region_ids), 'barrier_updates': []},
        'scene_spec': BRIDGE_SPEC, 'dialogue': [], 'intent_matches': [],
    }
    data.update(fields)
    return CandidatePlan.model_validate(data)


def bell_candidate(**fields) -> CandidatePlan:
    return candidate(**{'candidate_id': 'cand_new_bell', 'mechanic_tags': ['sound_distraction'], 'entities': [BELL_ENTITY],
                        'navigation_patch': {'activate_region_ids': [], 'barrier_updates': []}, 'scene_spec': BELL_SPEC, **fields})


def rejected(plan: CandidatePlan) -> str:
    with pytest.raises(SceneRejected) as info:
        prepare_scene(plan, generation_id='gen_1', scene_id='scene_1')
    return info.value.code


def test_prepare_scene_accepts_the_socket_bridge_and_copies_only_candidate_values():
    plan = candidate()
    recipe = prepare_scene(plan, generation_id='gen_7', scene_id='scene_3')
    assert isinstance(recipe, SceneRecipe)
    assert recipe.model_dump(mode='json') == {
        'scene_id': 'scene_3', 'generation_id': 'gen_7', 'candidate_id': 'cand_far_bridge', 'branch_id': 'branch_1',
        'source_revision': 5, 'entity_id': 'bridge_1',
        'spec': {'template': 'bridge', 'template_version': 1, 'dimensions_m': [3.0, 0.4, 3.0], 'detail': 'railings'}}
    assert recipe.spec == plan.scene_spec and recipe.spec is not plan.scene_spec  # a copy, not shared state
    assert plan == candidate()  # the candidate is never mutated
    serialized = recipe.model_dump_json()
    assert len(serialized.encode()) <= MAX_RECIPE_BYTES
    assert not any(word in serialized.lower() for word in ('http', '.glb', 'script', 'shader', 'color', 'url'))


def test_prepare_scene_accepts_a_bell_within_template_bounds():
    recipe = prepare_scene(bell_candidate(), generation_id='gen_1', scene_id='scene_1')
    assert recipe.entity_id == 'bell_2' and recipe.spec.template == 'bell' and recipe.spec.detail == 'none'


def test_prepared_reuse_returns_none():
    plan = candidate(entities=[], scene_spec=None, mechanic_tags=['sound_distraction'],
                     navigation_patch={'activate_region_ids': [], 'barrier_updates': []})
    assert prepare_scene(plan, generation_id='gen_1', scene_id='scene_1') is None


@pytest.mark.parametrize('change,code', [
    ({'scene_spec': {**BRIDGE_SPEC, 'dimensions_m': [4.0, 0.4, 3.0]}}, 'SCENE_SOCKET_MISMATCH'),   # span != socket
    ({'scene_spec': {**BRIDGE_SPEC, 'dimensions_m': [3.0, 0.4, 2.0]}}, 'SCENE_SOCKET_MISMATCH'),   # deck width
    ({'scene_spec': {**BRIDGE_SPEC, 'dimensions_m': [3.0, 1.5, 3.0]}}, 'SCENE_SOCKET_MISMATCH'),   # too thick
    ({'entities': [{**BRIDGE_ENTITY, 'position': [15.0, 2.0, 12.5]}]}, 'SCENE_SOCKET_MISMATCH'),   # off the socket
    ({'entities': [{**BRIDGE_ENTITY, 'yaw': 1.5707963}]}, 'SCENE_SOCKET_MISMATCH'),                # span not along X
    ({'entities': [{**BRIDGE_ENTITY, 'entity_id': 'bridge_9'}]}, 'SCENE_SOCKET_MISMATCH'),         # not an authored socket
    ({'navigation_patch': {'activate_region_ids': ['bridge_deck'], 'barrier_updates': []}}, 'SCENE_SOCKET_MISMATCH'),
    ({'entities': [{**BRIDGE_ENTITY, 'template': 'bell'}]}, 'SCENE_ENTITY_MISMATCH'),              # entity/template mismatch
    ({'entities': [{**BRIDGE_ENTITY, 'status': 'active'}]}, 'SCENE_ENTITY_MISMATCH'),              # must be pending
    ({'entities': []}, 'SCENE_ENTITY_COUNT'),                                                      # no matching entity
    ({'entities': [BRIDGE_ENTITY, {**BELL_ENTITY}]}, 'SCENE_ENTITY_COUNT'),                        # one new entity maximum
    ({'scene_spec': None}, 'SCENE_SPEC_MISSING'),                                                  # entity without a spec
])
def test_prepare_scene_rejects_wrong_socket_entity_or_dimensions(change, code):
    assert rejected(candidate(**change)) == code


def test_prepare_scene_rejects_oversized_bell_and_bell_on_bridge_socket():
    assert rejected(bell_candidate(scene_spec={**BELL_SPEC, 'dimensions_m': [3.0, 1.0, 1.0]})) == 'SCENE_DIMENSIONS_INVALID'
    on_socket = bell_candidate(entities=[{**BELL_ENTITY, 'entity_id': SOCKET.entity_id, 'interactions': []}])
    assert rejected(on_socket) == 'SCENE_SOCKET_MISMATCH'


def test_prepare_scene_rejects_unknown_template_or_version_even_if_validation_was_bypassed():
    plan = candidate()
    for update, code in (({'template_version': 2}, 'SCENE_TEMPLATE_VERSION_UNSUPPORTED'),
                         ({'template': 'castle'}, 'SCENE_TEMPLATE_UNSUPPORTED'),
                         ({'dimensions_m': (3.0, float('inf'), 3.0)}, 'SCENE_DIMENSIONS_INVALID'),
                         ({'dimensions_m': (3.0, 0.01, 3.0)}, 'SCENE_DIMENSIONS_INVALID')):
        bypassed = plan.model_copy(update={'scene_spec': plan.scene_spec.model_copy(update=update)})
        assert rejected(bypassed) == code


def test_prepare_scene_rejects_server_identities_outside_the_contract_grammar():
    with pytest.raises(SceneRejected) as info:
        prepare_scene(candidate(), generation_id='gen 1', scene_id='../scene')
    assert info.value.code == 'SCENE_RECIPE_INVALID'


@pytest.mark.parametrize('field,value', [
    ('url', 'https://example.com/bridge.glb'), ('code', 'eval("x")'), ('color_hex', '#FFFFFF'), ('vertices', [0, 0, 0]),
])
def test_scene_recipe_contract_rejects_code_urls_and_unknown_fields(field, value):
    recipe = prepare_scene(candidate(), generation_id='gen_1', scene_id='scene_1').model_dump(mode='json')
    with pytest.raises(ValidationError):
        SceneRecipe.model_validate({**recipe, field: value})
    with pytest.raises(ValidationError):
        SceneRecipe.model_validate({**recipe, 'spec': {**recipe['spec'], field: value}})


@pytest.mark.parametrize('spec', [
    {**BRIDGE_SPEC, 'template_version': 2}, {**BRIDGE_SPEC, 'template': 'castle'}, {**BRIDGE_SPEC, 'dimensions_m': [3, 0.4]},
    {**BRIDGE_SPEC, 'dimensions_m': [3.0, float('nan'), 3.0]}, {**BRIDGE_SPEC, 'dimensions_m': [12.5, 0.4, 3.0]},
    {**BRIDGE_SPEC, 'dimensions_m': [0.0, 0.4, 3.0]}, {**BELL_SPEC, 'detail': 'railings'},
])
def test_scene_recipe_contract_rejects_out_of_range_specs(spec):
    recipe = prepare_scene(candidate(), generation_id='gen_1', scene_id='scene_1').model_dump(mode='json')
    with pytest.raises(ValidationError):
        SceneRecipe.model_validate({**recipe, 'spec': spec})


def test_recipe_json_is_bounded_to_64_kib():
    recipe = prepare_scene(candidate(), generation_id='gen_1', scene_id='scene_1')
    assert len(recipe.model_dump_json().encode()) < 1024  # bounded fields keep real recipes tiny
    huge = recipe.model_copy(update={'scene_id': 's' * (MAX_RECIPE_BYTES + 1)})  # bypasses validation
    with pytest.raises(ValidationError):
        SceneRecipe.model_validate(json.loads(huge.model_dump_json()))


def test_scene_record_status_and_error_rules():
    recipe = prepare_scene(candidate(), generation_id='gen_1', scene_id='scene_1')
    SceneRecord(recipe=recipe, status='awaiting_client', error_code=None)
    SceneRecord(recipe=recipe, status='failed', error_code='RENDER_FAILED')
    for status, code in (('failed', None), ('active', 'RENDER_FAILED'), ('building', None)):
        with pytest.raises(ValidationError):
            SceneRecord(recipe=recipe, status=status, error_code=code)


def test_stored_recipe_is_immutable_status_is_not(tmp_path):
    """Store and the SQLite trigger both refuse a recipe change; status/error_code may change."""
    from app.contracts import GenerationRecord
    from datetime import datetime, timezone
    from app.scenario import initial_state
    store = Store(tmp_path / 'db.sqlite3')
    state = initial_state('s_1', 'branch_1', datetime(2026, 12, 5, tzinfo=timezone.utc))
    store.create_session('cmd_create', 'hash', state)
    plan = candidate(source_revision=0)
    store.save_generation('s_1', GenerationRecord(
        contract_version=3, generation_id='gen_1', parent_generation_id=None, branch_id='branch_1',
        trigger={'kind': 'session_start', 'milestone_ids': [], 'source_event_ids': []}, source_revision=0,
        pre_selection_revision=0, source_event_ids=[], inherited_facts=dict(state.facts), evidence_ids=[],
        candidates=[plan, plan.model_copy(update={'candidate_id': 'cand_other'})], validation=[],
        selection={'selected_candidate_id': 'cand_far_bridge', 'ranking': [
            {'candidate_id': 'cand_far_bridge', 'goal_match': 0, 'preference_match': 0, 'preparation_units': 2}], 'reason': 'Test.'},
        status='awaiting_client', superseded_reason=None, outcome_event_ids=[], scene_id='scene_1'))
    recipe = prepare_scene(plan, generation_id='gen_1', scene_id='scene_1')
    store.save_scene('s_1', SceneRecord(recipe=recipe, status='awaiting_client', error_code=None))
    store.save_scene('s_1', SceneRecord(recipe=recipe, status='failed', error_code='WEBGL_CONTEXT_LOST'))
    assert store.get_scene('s_1', 'scene_1').status == 'failed' and store.get_scene('s_1', 'scene_1').recipe == recipe
    changed = recipe.model_copy(update={'spec': recipe.spec.model_copy(update={'detail': 'none'})})
    with pytest.raises(StoreError):
        store.save_scene('s_1', SceneRecord(recipe=changed, status='active', error_code=None))
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):  # the database boundary refuses it too
        store._conn.execute("UPDATE scenes SET recipe_json = '{}' WHERE scene_id = 'scene_1'")
    assert store.get_scene('s_1', 'scene_1').recipe == recipe
    assert store.get_scene('s_2', 'scene_1') is None  # scoped by session
    store.close()
