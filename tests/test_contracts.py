import copy
import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.contracts import (
    HealthResponse, CandidatePlan, SceneSpec, SceneRecipe, SceneClientResult, Command, CommandReceipt, EngineEvent,
    FixtureBundle, GenerationRecord, InterventionRequest, Movement, Navigation, Player, Precondition, WorldSnapshot,
)
from app.export_contracts import contract_schema
from app.navigation import apply_patch, reachable
from app.scenario import SCENARIO

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / 'contracts/fixtures/demo.json').read_text())
COMMAND = TypeAdapter(Command)
EVENT = TypeAdapter(EngineEvent)


@pytest.fixture(scope='module')
def bundle() -> FixtureBundle:
    return FixtureBundle.model_validate(FIXTURE)


def test_exported_schema_is_current():
    assert json.loads((ROOT / 'contracts/schema.json').read_text()) == contract_schema()


def test_music_payload_survives_event_and_snapshot_roundtrip():
    from app.contracts import MusicReadyPayload

    payload=MusicReadyPayload(music_id='music_1',generation_id='gen_1',branch_id=FIXTURE['snapshot']['branch_id'],
                             requires_revision=FIXTURE['snapshot']['revision'],audio_url='/assets/music_1.mp3')
    event={**FIXTURE['events'][-1], 'type':'music.ready', 'generation_id':'gen_1', 'payload':payload.model_dump()}
    assert EVENT.validate_python(event).payload==payload
    snapshot=WorldSnapshot.model_validate({**FIXTURE['snapshot'],'background_music':payload.model_dump()})
    assert WorldSnapshot.model_validate_json(snapshot.model_dump_json()).background_music==payload


@pytest.mark.parametrize('url',['https://external.invalid/music.mp3','/assets/../music.mp3','/assets/music.wav'])
def test_music_only_uses_registered_mp3_asset_urls(url):
    from app.contracts import MusicReadyPayload

    with pytest.raises(ValidationError):
        MusicReadyPayload(music_id='music_1',generation_id='gen_1',branch_id='branch_1',requires_revision=1,audio_url=url)


def test_contract_version_is_three_everywhere(bundle):
    assert bundle.snapshot.contract_version == 3
    assert all(event.contract_version == 3 for event in bundle.events)
    assert all(generation.contract_version == 3 for generation in bundle.generations)
    assert 'contract_version: 3' in (ROOT / 'contracts/types.ts').read_text()
    assert 'CONTRACT_VERSION = 3' in (ROOT / 'contracts/types.ts').read_text()
    assert 'contract_version !== CONTRACT_VERSION' in (ROOT / 'frontend/src/shared/api.ts').read_text()


def test_fixture_events_are_contiguous_and_phased(bundle):
    snapshot = bundle.snapshot
    ids = [event.event_id for event in bundle.events]
    assert bundle.label == 'MOCK'
    assert ids == list(range(1, snapshot.last_event_id + 1))
    assert all(event.session_id == snapshot.session_id and event.branch_id == snapshot.branch_id for event in bundle.events)
    revisions = [event.revision for event in bundle.events]
    assert revisions == sorted(revisions) and revisions[-1] == snapshot.revision
    assert [event.timestamp for event in bundle.events] == sorted(event.timestamp for event in bundle.events)
    phased = [event_id for phase in bundle.phases for event_id in phase.event_ids]
    assert phased == ids, 'Phases must partition the event history in order.'
    assert [phase.phase_id for phase in bundle.phases] == ['initial_proposals', 'player_discovery', 'supersession', 'fresh_continuation']
    for event in bundle.events:
        if event.type == 'world.changed':
            assert event.payload.revision == event.revision


def test_fixture_tells_the_discovery_story(bundle):
    snapshot = bundle.snapshot
    by_id = {event.event_id: event for event in bundle.events}
    discovery = [by_id[i] for i in bundle.phases[1].event_ids]
    outcomes = [event.payload.kind for event in discovery if event.type == 'outcome.committed']
    assert outcomes.index('gate_opened') < outcomes.index('route_side_entered') < outcomes.index('seal_collected')
    assert not any(event.type == 'command.committed' and 'goal' in event.payload.command_id for event in bundle.events)
    facts = snapshot.facts
    assert facts['seal.owner'] == snapshot.player.entity_id and 'seal_1' in snapshot.player.inventory
    assert facts['dragon.alive'] is True and facts['dragon.distracted'] is False
    assert facts['gate.open'] is True and facts['route.side_entered'] is True and facts['bridge.active'] is False
    assert facts['player.region'] == snapshot.player.region_id
    assert next(e for e in snapshot.entities if e.entity_id == 'seal_1').status == 'carried'
    assert snapshot.active_objective is None and snapshot.active_generation_id is None
    assert {item.source_event_id for item in snapshot.evidence} <= set(by_id)
    barriers = {barrier.barrier_id: barrier.open for barrier in snapshot.navigation.barriers}
    assert barriers == {'gate_edge': True, 'guard_edge': False}


def test_fixture_supersession_and_lineage(bundle):
    by_id = {event.event_id: event for event in bundle.events}
    generations = {generation.generation_id: generation for generation in bundle.generations}
    first, fresh = bundle.generations
    # Summaries mirror the records.
    assert [(s.generation_id, s.parent_generation_id, s.status, s.selected_candidate_id) for s in bundle.snapshot.generation_summaries] == [
        (g.generation_id, g.parent_generation_id, g.status, g.selection.selected_candidate_id if g.selection else None) for g in bundle.generations]
    # Every event generation reference resolves.
    assert {event.generation_id for event in bundle.events if event.generation_id} <= set(generations)
    # Initial plans are superseded with the same concrete reason as the event, after the seal was collected.
    assert first.status == 'superseded' and first.trigger.kind == 'session_start'
    superseded = [e for e in bundle.events if e.type == 'generation.superseded']
    assert len(superseded) == 1 and superseded[0].payload.generation_id == first.generation_id
    assert superseded[0].payload.reason == first.superseded_reason and 'seal_1' in first.superseded_reason
    collected = next(e for e in bundle.events if e.type == 'outcome.committed' and e.payload.kind == 'seal_collected')
    assert superseded[0].event_id > collected.event_id
    assert {'sound_distraction', 'bridge_crossing'} <= {tag for c in first.candidates for tag in c.mechanic_tags}
    # The fresh generation descends from the committed milestones, not a goal.
    assert fresh.parent_generation_id == first.generation_id and fresh.trigger.kind == 'milestone'
    assert fresh.source_revision == bundle.snapshot.revision and fresh.inherited_facts == bundle.snapshot.facts
    assert set(fresh.evidence_ids) == {item.evidence_id for item in bundle.snapshot.evidence}
    milestones = {e.payload.milestone_id: e for e in bundle.events if e.type == 'milestone.recorded'}
    assert [milestones[m].event_id for m in fresh.trigger.milestone_ids] == fresh.trigger.source_event_ids
    assert 'ms_seal_collected' in fresh.trigger.milestone_ids
    for event in milestones.values():
        assert all(source < event.event_id and source in by_id for source in event.payload.source_event_ids)
    started = next(e for e in bundle.events if e.type == 'generation.started' and e.generation_id == fresh.generation_id)
    assert all(source in by_id and source < started.event_id for source in fresh.source_event_ids + fresh.trigger.source_event_ids)
    assert all(by_id[source].type == 'outcome.committed' for source in fresh.source_event_ids)
    assert len(milestones) == len({m.payload.milestone_id for m in milestones.values()})
    # Both continuation candidates are fresh: neither reissues the completed objective.
    completed = {e.payload.objective_id for e in bundle.events if e.type == 'objective.completed'}
    assert len(fresh.candidates) == 2 and not completed & {c.objective.objective_id for c in fresh.candidates}
    for generation in bundle.generations:
        assert set(generation.outcome_event_ids) <= set(by_id)
        assert all(by_id[i].generation_id == generation.generation_id for i in generation.outcome_event_ids)


def test_fixture_selection_scene_and_socket_are_consistent(bundle):
    snapshot, fresh = bundle.snapshot, bundle.generations[-1]
    selected = next(c for c in fresh.candidates if c.candidate_id == fresh.selection.selected_candidate_id)
    recipe = bundle.scenes[0].recipe
    assert selected.candidate_id == recipe.candidate_id
    assert fresh.generation_id == recipe.generation_id
    assert fresh.scene_id == recipe.scene_id == snapshot.scene_summaries[0].scene_id
    assert bundle.scenes[0].status == 'awaiting_client'
    assert recipe.spec == selected.scene_spec and recipe.source_revision == fresh.source_revision
    ready = [e for e in bundle.events if e.type == 'scene.prepared']
    assert ready[-1].payload.scene_id == recipe.scene_id
    regions = {region.region_id: region for region in snapshot.navigation.regions}
    for region_id in selected.navigation_patch.activate_region_ids:
        assert regions[region_id].requires_bridge and not regions[region_id].active
    socket = SCENARIO.sockets[0]
    assert selected.entities[0].entity_id == socket.entity_id and selected.entities[0].position == socket.position
    target = (socket.arrival_cell[0] + 0.5, 2.0, socket.arrival_cell[1] + 0.5)
    assert not reachable(snapshot.player.position, target, snapshot.navigation)
    assert reachable(snapshot.player.position, target, apply_patch(snapshot.navigation, selected.navigation_patch))
    assert 'local_path' not in json.dumps(FIXTURE)


def test_fixture_navigation_matches_authored_scenario(bundle):
    authored = SCENARIO.navigation.model_dump()
    snapshot_nav = bundle.snapshot.navigation.model_dump()
    for barrier in authored['barriers']:
        barrier['open'] = barrier['barrier_id'] == 'gate_edge'
    assert snapshot_nav == authored


INPUT = {'command_id': 'cmd1', 'input_seq': 1}


@pytest.mark.parametrize('payload', [
    {'command_id': 'cmd1', 'expected_revision': 0, 'type': 'set_goal', 'payload': {'text': 'x' * 1001}},
    {'command_id': 'cmd1', 'expected_revision': 0, 'type': 'move', 'payload': {'destination_cell': [1, 0]}},
    {**INPUT, 'type': 'move', 'payload': {'destination_cell': [1, 0]}},
    {**INPUT, 'type': 'move_to', 'payload': {'destination_cell': [1, 0]}},
    {**INPUT, 'type': 'move_to', 'payload': {'destination': [1.5, float('nan'), 2.5]}},
    {**INPUT, 'type': 'move_to', 'payload': {'destination': [float('inf'), 0, 2.5]}},
    {**INPUT, 'type': 'move_to', 'payload': {'destination': [1.5, 2.5]}},
    {**INPUT, 'type': 'move_input', 'payload': {'direction': [0, 0]}},
    {**INPUT, 'type': 'move_input', 'payload': {'direction': [2, 0]}},
    {**INPUT, 'type': 'move_input', 'payload': {'direction': [float('nan'), 1]}},
    {'command_id': 'cmd1', 'input_seq': 0, 'type': 'stop', 'payload': {}},
    {'command_id': 'cmd1', 'input_seq': True, 'type': 'stop', 'payload': {}},
    {'command_id': 'cmd1', 'type': 'stop', 'payload': {}},
    {**INPUT, 'type': 'stop', 'payload': {'now': True}},
    {**INPUT, 'type': 'interact', 'payload': {'entity_id': 'seal_1', 'interaction_id': 'pickup_seal_1', 'approach': False, 'success': True}},
    {**INPUT, 'type': 'interact', 'payload': {'entity_id': 'seal_1', 'interaction_id': 'pickup_seal_1'}},
    {**INPUT, 'type': 'interact', 'payload': {'entity_id': '../etc', 'interaction_id': 'pickup_seal_1', 'approach': False}},
    {'command_id': 'cmd1', 'expected_revision': True, 'type': 'set_goal', 'payload': {'text': 'Retrieve the seal.'}},
    {'command_id': 'cmd1', 'expected_revision': 0, 'type': 'execute', 'payload': {'code': 'print(1)'}},
])
def test_commands_reject_invalid_or_untrusted_payloads(payload):
    with pytest.raises(ValidationError):
        COMMAND.validate_python(payload)


def test_valid_v3_commands():
    for payload in (
        {**INPUT, 'type': 'move_to', 'payload': {'destination': [11.5, 2, 12.5]}},
        {**INPUT, 'type': 'move_input', 'payload': {'direction': [-0.7071, 0.7071]}},
        {**INPUT, 'type': 'stop', 'payload': {}},
        {**INPUT, 'type': 'interact', 'payload': {'entity_id': 'gate_1', 'interaction_id': 'toggle_gate_1', 'approach': True}},
        {'command_id': 'cmd1', 'expected_revision': 4, 'type': 'set_goal', 'payload': {'text': 'Retrieve the seal.'}},
        {'command_id': 'cmd1', 'expected_revision': 4, 'type': 'say', 'payload': {'entity_id': 'dragon_1', 'text': 'Hello.'}},
    ):
        COMMAND.validate_python(payload)
    InterventionRequest(command_id='cmd2', expected_revision=4, fact_key='dragon.can_hear', value=False)


@pytest.mark.parametrize(('key', 'op', 'value'), [
    ('dragon.can_hear', 'eq', 'false'), ('dragon.alive', 'gte', True), ('seal.owner', 'eq', 42), ('seal.owner', 'eq', True),
    ('seal.owner', 'eq', 'import os; os.system("x")'), ('gate.open', 'eq', 1), ('door.open', 'eq', True),
    ('player.health', 'eq', 10), ('arbitrary.python', 'eq', 'code'), ('player.region', 'eq', ''),
])
def test_fact_types_and_operators_are_bounded(key, op, value):
    with pytest.raises(ValidationError):
        Precondition(fact_key=key, op=op, value=value)


def test_snapshot_rejects_unknown_or_mistyped_facts_and_inconsistent_player():
    snapshot = copy.deepcopy(FIXTURE['snapshot'])
    for facts in ({**snapshot['facts'], 'door.open': True}, {**snapshot['facts'], 'bridge.active': 'no'},
                  {**snapshot['facts'], 'dragon.alive': 1}):
        with pytest.raises(ValidationError):
            WorldSnapshot.model_validate({**snapshot, 'facts': facts})
    with pytest.raises(ValidationError):
        Player.model_validate({**snapshot['player'], 'cell': [10, 12]})
    with pytest.raises(ValidationError):
        Player.model_validate({**snapshot['player'], 'position': [11.5, float('nan'), 12.5]})
    with pytest.raises(ValidationError):
        WorldSnapshot.model_validate({**snapshot, 'entities': snapshot['entities'] + [{**snapshot['entities'][0], 'entity_id': 'player_1'}]})
    with pytest.raises(ValidationError):
        WorldSnapshot.model_validate({**snapshot, 'contract_version': 1})


def test_navigation_rejects_overlaps_off_grid_and_diagonal_barriers():
    nav = SCENARIO.navigation.model_dump()
    overlapping = copy.deepcopy(nav)
    overlapping['regions'].append({**nav['regions'][0], 'region_id': 'dup'})
    off_grid = copy.deepcopy(nav)
    off_grid['regions'][0]['x'] = [0, 8.5]
    diagonal = copy.deepcopy(nav)
    diagonal['barriers'][0]['segment'] = [[0, 6], [3, 7]]
    inactive = copy.deepcopy(nav)
    inactive['regions'][0]['active'] = False
    for bad in (overlapping, off_grid, diagonal, inactive):
        with pytest.raises(ValidationError):
            Navigation.model_validate(bad)


def test_movement_and_receipts_are_strict():
    route = {'mode': 'route', 'movement_seq': 1, 'command_id': 'cmd1', 'path': [[4.5, 0, 2.5], [4.5, 0, 3.5]], 'speed_mps': 2.5,
             'started_at': '2026-12-05T10:00:00Z', 'arrives_at': '2026-12-05T10:00:00.400Z', 'pending_interaction': None}
    direction = {'mode': 'direction', 'movement_seq': 2, 'command_id': 'cmd2', 'origin': [4.5, 0, 2.5], 'direction': [1, 0],
                 'speed_mps': 2.5, 'started_at': '2026-12-05T10:00:00Z', 'expires_at': '2026-12-05T10:00:00.250Z'}
    adapter = TypeAdapter(Movement)
    adapter.validate_python(route)
    adapter.validate_python(direction)
    for bad in ({**route, 'path': [[4.5, 0, 2.5]]}, {**route, 'arrives_at': route['started_at']},
                {**route, 'path': [[4.5, 0, 2.5], [4.5, float('nan'), 3.5]]}, {**direction, 'direction': [1, 1]},
                {**direction, 'mode': 'teleport'}, {**route, 'cell_path': []}):
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)
    receipt = {'command_id': 'cmd1', 'status': 'accepted', 'scene_id': None, 'revision': 0, 'movement_seq': 1, 'movement': route, 'rejection': None}
    CommandReceipt.model_validate(receipt)
    CommandReceipt.model_validate({**receipt, 'status': 'rejected', 'movement': None,
                                   'rejection': {'code': 'STALE_INPUT', 'message': 'A newer input was already applied.'}})
    for bad in ({**receipt, 'status': 'rejected'},
                {**receipt, 'rejection': {'code': 'OUT_OF_REACH', 'message': 'Too far.'}},
                {**receipt, 'status': 'rejected', 'rejection': {'code': 'MADE_UP', 'message': 'x'}}):
        with pytest.raises(ValidationError):
            CommandReceipt.model_validate(bad)


@pytest.mark.parametrize(('field', 'value'), [
    ('dimensions_m', [13, 1, 1]), ('dimensions_m', [1, float('nan'), 1]),
    ('detail', 'exec_code'), ('template_version', 2), ('template', 'script'), ('url', 'https://example.com/a.glb'),
])
def test_scene_spec_rejects_unsafe_values(field, value):
    spec = {**FIXTURE['scenes'][0]['recipe']['spec'], field: value}
    with pytest.raises(ValidationError):
        SceneSpec.model_validate(spec)


def test_scene_recipe_has_no_executable_content_or_conflicting_transform():
    for updates in ({'url': 'https://example.com/bridge.glb'}, {'script': 'alert(1)'}, {'transform': {'scale': 2}},
                    {'source_revision': -1}, {'scene_id': '../escape'}):
        with pytest.raises(ValidationError):
            SceneRecipe.model_validate({**FIXTURE['scenes'][0]['recipe'], **updates})


def test_new_events_validate_and_are_discriminated():
    outcome = next(e for e in FIXTURE['events'] if e['type'] == 'outcome.committed')
    milestone = next(e for e in FIXTURE['events'] if e['type'] == 'milestone.recorded')
    EVENT.validate_python(outcome)
    EVENT.validate_python(milestone)
    for bad in ({**outcome, 'type': 'milestone.recorded'}, {**outcome, 'payload': {**outcome['payload'], 'kind': 'dragon_slain'}},
                {**milestone, 'payload': {**milestone['payload'], 'source_event_ids': []}},
                {**milestone, 'payload': {**milestone['payload'], 'kind': 'entity_inspected'}},
                {**FIXTURE['events'][0], 'type': 'asset.ready'}, {**FIXTURE['events'][0], 'timestamp': '2026-12-04T14:00:00'},
                {**FIXTURE['events'][0], 'contract_version': 1}, {**FIXTURE['events'][0], 'event_id': 0}):
        with pytest.raises(ValidationError):
            EVENT.validate_python(bad)


def test_generation_record_lineage_rules():
    first, fresh = FIXTURE['generations']
    for bad in ({**fresh, 'scene_id': None, 'status': 'awaiting_client'}, {**fresh, 'selection': None},
                {**first, 'superseded_reason': None}, {**fresh, 'superseded_reason': 'Not superseded.'},
                {**fresh, 'pre_selection_revision': None}, {**fresh, 'pre_selection_revision': 4},
                {**fresh, 'trigger': {'kind': 'milestone', 'milestone_ids': [], 'source_event_ids': []}},
                {**fresh, 'selection': {**fresh['selection'], 'selected_candidate_id': 'unknown_candidate'}},
                {**fresh, 'candidates': fresh['candidates'][:1]}):
        with pytest.raises(ValidationError):
            GenerationRecord.model_validate(bad)
    patched = copy.deepcopy(fresh)
    patched['candidates'][0]['navigation_patch'] = {'walkable_cells': [[13, 12]], 'blocked_cells': []}
    with pytest.raises(ValidationError):
        GenerationRecord.model_validate(patched)
    patched['candidates'][0]['navigation_patch'] = {'activate_region_ids': ['bridge_deck', 'bridge_deck'], 'barrier_updates': []}
    with pytest.raises(ValidationError):
        GenerationRecord.model_validate(patched)


def test_client_ack_is_consistent():
    with pytest.raises(ValidationError):
        SceneClientResult(command_id='cmd1', client_id='client1', generation_id='gen1', status='ready', error_code='RENDER_FAILED')


def test_typescript_mirrors_public_names_and_enums():
    """TypeScript is hand-maintained; guard against obvious drift (names and enum members)."""
    from typing import get_args

    from app import contracts
    ts = (ROOT / 'contracts/types.ts').read_text()
    for name in ('Region', 'SolidFootprint', 'Barrier', 'Navigation', 'NavigationPatch', 'BarrierUpdate', 'RouteMovement',
                 'DirectionMovement', 'Movement', 'InteractionRef', 'Player', 'Entity', 'CommandReceipt', 'CommandRejection',
                 'Outcome', 'Milestone', 'GenerationTrigger', 'GenerationRecord', 'WorldSnapshot', 'SceneSpec', 'SceneRecipe', 'SceneRecord', 'SceneSummary',
                 'FixturePhase', 'FixtureBundle', 'Command', 'EngineEvent'):
        assert f'interface {name} ' in ts or f'type {name} =' in ts, name
    for alias in (contracts.FactKey, contracts.OutcomeKind, contracts.MilestoneKind, contracts.RejectionCode, contracts.TriggerKind):
        for member in get_args(alias):
            assert f"'{member}'" in ts, member
    for command in ('move_to', 'move_input', 'stop', 'interact', 'set_goal', 'say'):
        assert f"type: '{command}'" in ts
    for event in ('outcome.committed', 'milestone.recorded'):
        assert f"type: '{event}'" in ts and f"'{event}'" in (ROOT / 'frontend/src/shared/api.ts').read_text()


def test_v2_payloads_are_rejected_not_reinterpreted():
    snapshot = copy.deepcopy(FIXTURE['snapshot'])
    v2_snapshot = {**{k: v for k, v in snapshot.items() if k != 'scene_summaries'}, 'contract_version': 2, 'jobs': []}
    with pytest.raises(ValidationError):
        WorldSnapshot.model_validate(v2_snapshot)
    with pytest.raises(ValidationError):
        WorldSnapshot.model_validate({**snapshot, 'contract_version': 2})
    with pytest.raises(ValidationError):  # v2 entity shape
        WorldSnapshot.model_validate({**snapshot, 'entities': [{**snapshot['entities'][0], 'asset_id': None}]})
    candidate = copy.deepcopy(FIXTURE['generations'][1]['candidates'][0])
    spec = candidate.pop('scene_spec')
    legacy = {**candidate, 'asset_spec': {'kind': 'bridge', 'dimensions_m': spec['dimensions_m'], 'color_hex': '#8B643E',
                                          'style': 'low_poly', 'detail': 'railings'}}
    with pytest.raises(ValidationError):
        CandidatePlan.model_validate(legacy)
    generation = copy.deepcopy(FIXTURE['generations'][1])
    with pytest.raises(ValidationError):
        GenerationRecord.model_validate({**generation, 'contract_version': 2})
    ranking = generation['selection']['ranking'][0]
    generation['selection']['ranking'][0] = {k: v for k, v in ranking.items() if k != 'preparation_units'} | {'build_units': 2}
    with pytest.raises(ValidationError):
        GenerationRecord.model_validate(generation)
    for status in ('building',):
        with pytest.raises(ValidationError):
            GenerationRecord.model_validate({**FIXTURE['generations'][1], 'status': status})
    with pytest.raises(ValidationError):
        HealthResponse.model_validate({'status': 'ok', 'contract_version': 2, 'builder_status': 'idle', 'demo_tools_enabled': False,
                                       'director_status': 'configured'})
    HealthResponse.model_validate({'status': 'ok', 'contract_version': 3, 'renderer': 'threejs', 'demo_tools_enabled': False,
                                   'director_status': 'configured'})
    event = FIXTURE['events'][0]
    with pytest.raises(ValidationError):  # v2 envelope carries job_id
        EVENT.validate_python({**{k: v for k, v in event.items() if k != 'scene_id'}, 'job_id': None})
    with pytest.raises(ValidationError):
        CommandReceipt.model_validate({'command_id': 'c', 'status': 'accepted', 'job_id': None, 'revision': 0, 'movement_seq': 0,
                                         'movement': None, 'rejection': None})


def test_scene_events_validate():
    prepared = next(e for e in FIXTURE['events'] if e['type'] == 'scene.prepared')
    EVENT.validate_python(prepared)
    base = {k: v for k, v in prepared.items() if k not in ('type', 'payload')}
    EVENT.validate_python({**base, 'type': 'scene.failed', 'payload': {**prepared['payload'], 'code': 'RENDER_FAILED'}})
    EVENT.validate_python({**base, 'type': 'scene.activated', 'payload': {'generation_id': prepared['generation_id'], 'scene_id': None}})
    for bad in ({**base, 'type': 'scene.prepared', 'payload': {'generation_id': prepared['generation_id']}},
                {**base, 'type': 'scene.failed', 'payload': prepared['payload']},
                {**base, 'type': 'scene.activated', 'payload': {'generation_id': prepared['generation_id'], 'asset_id': None}}):
        with pytest.raises(ValidationError):
            EVENT.validate_python(bad)
