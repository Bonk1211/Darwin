import copy
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contracts import (
    AssetManifest, BuildRequest, BuildResult, ClientAssetResult, Command, EngineEvent,
    FixtureBundle, GenerationRecord, InterventionRequest, Precondition,
)
from app.export_contracts import contract_schema

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / 'contracts/fixtures/demo.json').read_text())


def test_exported_schema_is_current():
    assert json.loads((ROOT / 'contracts/schema.json').read_text()) == contract_schema()


def test_mock_fixture_references_and_uncommitted_navigation():
    bundle = FixtureBundle.model_validate(FIXTURE)
    snapshot, generation = bundle.snapshot, bundle.generation
    assert bundle.label == 'MOCK'
    assert [event.event_id for event in bundle.events] == list(range(1, snapshot.last_event_id + 1))
    assert all(event.session_id == snapshot.session_id and event.branch_id == snapshot.branch_id for event in bundle.events)
    assert generation.source_revision == snapshot.revision
    assert {item.source_event_id for item in snapshot.evidence} <= {item.event_id for item in bundle.events}
    assert generation.selection.selected_candidate_id == bundle.build_request.candidate_id == bundle.manifest.candidate_id
    assert bundle.job.manifest == bundle.manifest
    assert snapshot.active_generation_id is None
    assert set(bundle.manifest.walkable_cells).isdisjoint(snapshot.navigation.walkable_cells)
    assert 'local_path' not in json.dumps(FIXTURE)
    BuildResult.model_validate_json((ROOT / 'contracts/fixtures/build-result.internal.json').read_text())


@pytest.mark.parametrize('payload', [
    {'command_id':'cmd1','expected_revision':0,'type':'set_goal','payload':{'text':'x' * 1001}},
    {'command_id':'cmd1','expected_revision':0,'type':'move','payload':{'destination_cell':[1.5,0]}},
    {'command_id':'cmd1','expected_revision':True,'type':'move','payload':{'destination_cell':[1,0]}},
    {'command_id':'cmd1','expected_revision':0,'type':'interact','payload':{'entity_id':'seal','interaction_id':'take','success':True}},
    {'command_id':'cmd1','expected_revision':0,'type':'execute','payload':{'code':'print(1)'}},
])
def test_commands_reject_invalid_or_untrusted_payloads(payload):
    with pytest.raises(ValidationError):
        TypeAdapter(Command).validate_python(payload)


@pytest.mark.parametrize(('key','op','value'), [
    ('dragon.can_hear','eq','false'), ('dragon.alive','gte',True),
    ('seal.owner','eq',42), ('arbitrary.python','eq','code'), ('player.health','gte',False),
])
def test_fact_types_and_operators_are_bounded(key, op, value):
    with pytest.raises(ValidationError):
        Precondition(fact_key=key, op=op, value=value)


def test_valid_commands_and_numeric_precondition():
    TypeAdapter(Command).validate_python({'command_id':'cmd1','expected_revision':4,'type':'set_goal','payload':{'text':'Retrieve the seal.'}})
    Precondition(fact_key='player.health', op='gte', value=10)
    InterventionRequest(command_id='cmd2', expected_revision=4, fact_key='dragon.can_hear', value=False)


@pytest.mark.parametrize(('field','value'), [('dimensions_m',[13,1,1]), ('dimensions_m',[1,float('nan'),1]), ('detail','exec_code'), ('color_hex','red;import os')])
def test_builder_spec_rejects_unsafe_values(field, value):
    request = copy.deepcopy(FIXTURE['build_request'])
    request['spec'][field] = value
    with pytest.raises(ValidationError):
        BuildRequest.model_validate(request)


def test_manifest_rejects_external_url_and_local_path():
    for updates in ({'url':'https://example.com/bridge.glb'}, {'local_path':'/tmp/private.glb'}, {'url':'/assets/different_id.glb'}):
        with pytest.raises(ValidationError):
            AssetManifest.model_validate({**FIXTURE['manifest'], **updates})


def test_event_payload_is_discriminated_and_timestamp_requires_utc():
    event = copy.deepcopy(FIXTURE['events'][0])
    event['type'] = 'asset.ready'
    with pytest.raises(ValidationError):
        TypeAdapter(EngineEvent).validate_python(event)
    event = {**FIXTURE['events'][0], 'timestamp':'2026-12-04T14:00:00'}
    with pytest.raises(ValidationError):
        TypeAdapter(EngineEvent).validate_python(event)


def test_client_ack_and_generation_references_are_consistent():
    with pytest.raises(ValidationError):
        ClientAssetResult(command_id='cmd1', client_id='client1', asset_id='asset1', status='loaded', error_code='FAILED')
    data = copy.deepcopy(FIXTURE['generation'])
    data['selection']['selected_candidate_id'] = 'unknown_candidate'
    with pytest.raises(ValidationError):
        GenerationRecord.model_validate(data)
