"""Pure scene recipes: trusted templates, authored placement, bounded data and no side effects."""
import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.contracts import CandidatePlan, SceneClientResult, SceneSpec
from app.scenario import initial_state
from app.scenes import prepare_scene
from app import darwin
import drafts as d


def candidate():
    plan = d.bridge_far()
    plan.pop('grounded_in_event_ids')
    plan['entities'][0].update(status='pending', interactions=[])
    return CandidatePlan(candidate_id='candidate', source_revision=0, branch_id='b', **plan)


def test_recipe_copies_only_validated_identity_and_spec():
    plan = candidate()
    before = plan.model_dump()
    recipe = prepare_scene(plan, 'generation', 'scene')
    assert recipe.entity_id == plan.entities[0].entity_id
    assert recipe.spec == plan.scene_spec and recipe.spec is not plan.scene_spec
    assert plan.model_dump() == before
    assert len(recipe.model_dump_json().encode()) <= 65536
    assert set(json.loads(recipe.model_dump_json())) == {
        'scene_id', 'generation_id', 'candidate_id', 'branch_id', 'source_revision', 'entity_id', 'spec'}
    state = initial_state('s', 'b', datetime.now(timezone.utc))
    assert darwin.validate_candidate(plan, state, darwin.make_context(state)).eligible
    assert not state.facts['bridge.active']


def test_preparation_rejects_socket_mismatch():
    plan = candidate()
    plan.entities[0].position = (15.5, 2.0, 12.5)
    with pytest.raises(ValueError, match='socket position'):
        prepare_scene(plan, 'generation', 'scene')


def test_prepared_reuse_has_no_fake_scene():
    plan = d.prepared_bell()
    plan.pop('grounded_in_event_ids')
    plan = CandidatePlan(candidate_id='candidate', source_revision=0, branch_id='b', **plan)
    assert prepare_scene(plan, 'generation', 'scene') is None


@pytest.mark.parametrize('updates', [
    {'template_version': 2}, {'template_version': True}, {'dimensions_m': [float('inf'), 1, 1]},
    {'dimensions_m': [0.09, 1, 1]}, {'dimensions_m': [12.01, 1, 1]},
    {'template': 'bell', 'detail': 'railings'}, {'javascript': 'fetch("private")'},
])
def test_spec_rejects_unsupported_or_unbounded_data(updates):
    with pytest.raises(ValidationError):
        SceneSpec.model_validate({**candidate().scene_spec.model_dump(), **updates})


@pytest.mark.parametrize(('status', 'code'), [('ready', 'RENDER_FAILED'), ('failed', None), ('failed', 'ARBITRARY_CODE')])
def test_readiness_error_codes_are_allowlisted(status, code):
    with pytest.raises(ValidationError):
        SceneClientResult(command_id='cmd', client_id='client', generation_id='gen', status=status, error_code=code)
