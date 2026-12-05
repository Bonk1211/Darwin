"""Postgres orchestration, scene readiness, legality, replay and recovery."""
import asyncio
from collections import deque
from contextlib import ExitStack
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.director import DirectorError, FakeDirector, rehearsal_drafts
from app import scenes as scene_mod
from app.engine import INTERVENTION_FACTS
from app.scenario import GATE_ID, PICKUP_SEAL, SEAL_ID, TOGGLE_GATE
from app.store import StoreUnavailable

import drafts as d
from conftest import Api, build_app

FAR_LANDING = (18.5, 2.0, 12.5)
TERRACE_SPOT = (5.5, 2.0, 14.5)
LINE_NOW = {'speaker_id': 'dragon_1', 'text': 'The dragon eyes the fresh planks.', 'requires': []}
LINE_FAR = {'speaker_id': 'dragon_1', 'text': 'Across already? Clever.', 'requires': [d.FAR]}


# ---------------------------------------------------------------------------- harness

@pytest.fixture
def make(settings, clock):
    stack = ExitStack()

    def factory(script=(), *, responder=rehearsal_drafts, demo=False, director=None, **overrides):
        cfg = replace(settings, demo_tools_enabled=demo, **overrides)
        director = director or FakeDirector(script, responder=responder)
        client = stack.enter_context(TestClient(build_app(cfg, clock, director=director)))
        api = Api(client=client, clock=clock)
        api.director, api.settings = director, cfg
        return api

    yield factory
    stack.close()


def gens(api):
    return api.run(api.store.list_generations, api.sid)


def gen(api, generation_id):
    return api.run(api.store.get_generation, api.sid, generation_id)


def scene(api, scene_id):
    return api.run(api.store.get_scene, api.sid, scene_id)


def scenes(api, *statuses):
    return api.run(api.store.list_scenes, api.sid, statuses or None)


def of_type(api, kind, after=0):
    return [e for e in api.events(after) if e['type'] == kind]


def last_event_id(api):
    events = api.events()
    return events[-1]['event_id'] if events else 0


def side_route_seal(api):
    """Open the gate, walk the side route and pick up the seal (no goal text, no bell)."""
    api.interact(GATE_ID, TOGGLE_GATE)
    api.settle()
    api.interact(SEAL_ID, PICKUP_SEAL)
    api.settle()


def drain_in_background(api):
    return api.client.portal.start_task_soon(api.engine.drain)


async def _set(event: asyncio.Event):
    event.set()


def load(api, record, command_id='cmd_ready', status='ready', generation_id=None):
    body = {'command_id': command_id, 'client_id': 'client_1', 'status': status,
            'generation_id': generation_id or record.recipe.generation_id,
            'error_code': 'RENDER_FAILED' if status == 'failed' else None}
    return api.client.post(f'{api.base}/scenes/{record.recipe.scene_id}/client-result', json=body)


def intervene(api, value=False, *, command_id='cmd_judge', expected_revision=None, fact_key='dragon.can_hear'):
    revision = api.snapshot()['revision'] if expected_revision is None else expected_revision
    return api.client.post(f'{api.base}/interventions', json={'command_id': command_id, 'expected_revision': revision,
                                                              'fact_key': fact_key, 'value': value})


def awaiting(api):
    """Rehearsal path to a bridge scene awaiting the client: initial bell plan, side route, seal."""
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [ready] = scenes(api, 'awaiting_client')
    return ready


# ---------------------------------------------------------------------------- initial proposals and triggers

@pytest.mark.parametrize(('failures', 'status'), [(1, 'active'), (3, 'failed')])
def test_result_persistence_retries_original_proposal_only(make, monkeypatch, failures, status):
    api = make()
    api.create()
    original = api.store._save_generation
    attempted_candidates = []

    async def fail_selection(db, sid, record):
        if record.status == 'selecting' and len(attempted_candidates) < failures:
            attempted_candidates.append((record.generation_id, record.candidates))
            raise StoreUnavailable('injected pool failure')
        await original(db, sid, record)

    monkeypatch.setattr(api.store, '_save_generation', fail_selection)
    api.drain()
    [record] = gens(api)
    assert len(api.director.calls) == 1 and record.status == status
    assert len(attempted_candidates) == failures
    assert all(attempt == attempted_candidates[0] for attempt in attempted_candidates)
    assert record.generation_id == attempted_candidates[0][0]
    assert len(of_type(api, 'generation.started')) == 1
    if status == 'active':
        assert record.candidates == attempted_candidates[0][1]
        assert len(of_type(api, 'candidates.proposed')) == 1
    else:
        [error] = of_type(api, 'system.error')
        assert error['payload']['code'] == 'PERSISTENCE_FAILED'
        assert of_type(api, 'candidates.proposed') == []


def test_session_start_records_initial_proposals_and_activates_prepared_plan(make):
    api = make()
    api.create()
    assert gens(api) == [] and api.director.calls == []  # nothing runs inside the request
    api.drain()
    [record] = gens(api)
    assert record.trigger.kind == 'session_start' and record.parent_generation_id is None
    assert record.source_revision == record.pre_selection_revision == 0
    assert len(record.candidates) == 2 and len(record.validation) == 2
    winner = next(c for c in record.candidates if c.candidate_id == record.selection.selected_candidate_id)
    assert winner.scene_spec is None and 'sound_distraction' in winner.mechanic_tags  # prepared bell plan: 0 build units
    assert record.status == 'active' and scenes(api) == []
    assert api.run(api.store.get_kv, api.sid, f'presel:{record.generation_id}')['revision'] == 0
    events = api.events()
    assert [e['type'] for e in events] == ['generation.started', 'candidates.proposed', 'selection.completed',
                                          'scene.activated', 'world.changed']
    assert events[3]['payload'] == {'generation_id': record.generation_id, 'scene_id': None}
    assert {e['revision'] for e in events[3:]} == {1}
    snap = api.snapshot()
    assert snap['active_generation_id'] == record.generation_id
    assert [g['generation_id'] for g in snap['generation_summaries']] == [record.generation_id]
    assert set(record.outcome_event_ids) == {events[2]['event_id'], events[3]['event_id']}
    assert len(api.director.calls) == 1 and api.director.calls[0][0].trigger.kind == 'session_start'


def test_generation_route_map_is_read_only_and_reproduces_each_planning_world(make):
    api = make()
    first = api.create()
    api.drain()
    [initial] = gens(api)
    url = f'{api.base}/generations/{initial.generation_id}/route-map'
    before = api.client.get(url)
    assert before.status_code == 200, before.text
    opening = before.json()
    assert opening['candidate_id'] == initial.selection.selected_candidate_id
    assert opening['checkpoint']['player_position'] == opening['path'][0] == first['player']['position']
    assert opening['checkpoint']['navigation'] == first['navigation']
    side_route_seal(api)
    api.drain()
    later = gens(api)[-1]
    assert later.generation_id != initial.generation_id
    event_id = last_event_id(api)
    current = api.snapshot()
    assert api.client.get(url).json() == opening
    new = api.client.get(f'{api.base}/generations/{later.generation_id}/route-map').json()
    assert new['generation_id'] == later.generation_id
    assert new['checkpoint']['revision'] == later.source_revision > initial.source_revision
    assert new['path'][0] == new['checkpoint']['player_position'] != opening['path'][0]
    assert new['candidate_id'] == later.selection.selected_candidate_id
    assert api.snapshot() == current and last_event_id(api) == event_id
    assert api.client.get(f'{api.base}/generations/missing/route-map').status_code == 404


def test_only_meaningful_milestones_start_model_work(make):
    api = make()
    api.create()
    api.drain()
    assert len(api.director.calls) == 1
    # Ordinary steps, inspection, a failed command, refreshes and SSE replays: no Director call.
    api.move_to((3.5, 0.0, 3.5))
    api.settle()
    api.interact(SEAL_ID, 'inspect_seal_1', approach=False)
    assert api.interact(SEAL_ID, PICKUP_SEAL, approach=False)['status'] == 'rejected'
    api.snapshot()
    api.snapshot()

    async def replay_stream():
        agen = api.runtime.stream(api.sid, 0)
        frames = [await agen.__anext__() for _ in range(3)]
        await agen.aclose()
        return frames
    assert len(api.run(replay_stream)) == 3
    api.drain()
    assert len(api.director.calls) == 1
    # Gate opening and side-route entry while the bell plan still owns retrieve_seal: no call.
    api.interact(GATE_ID, TOGGLE_GATE, command_id='cmd_gate')
    api.settle()
    api.drain()
    api.move_to((1.5, 1.0, 8.0))
    api.settle()
    api.drain()
    assert api.run(api.store.milestone_recorded, api.sid, 'ms_route_side_entered') and len(api.director.calls) == 1
    # The seal completes the objective: exactly one fresh generation, whatever is retried afterwards.
    api.seq += 1
    pickup = {'command_id': 'cmd_pickup', 'input_seq': api.seq, 'type': 'interact',
              'payload': {'entity_id': SEAL_ID, 'interaction_id': PICKUP_SEAL, 'approach': True}}
    assert api.post(pickup).status_code == 202
    api.settle()
    api.drain()
    assert len(api.director.calls) == 2
    first, second = gens(api)
    assert second.trigger.kind == 'milestone'
    assert second.trigger.milestone_ids == ['ms_gate_opened', 'ms_route_side_entered', 'ms_seal_collected', 'ms_objective_retrieve_seal']
    retry = api.post(pickup)  # client retry of the same command: original receipt, no second effect
    assert retry.status_code == 202 and retry.json()['status'] == 'duplicate'
    api.snapshot()
    api.drain()
    assert len(api.director.calls) == 2 and len(gens(api)) == 2
    # Each trigger names persisted milestone events; the record also cites their source outcomes.
    by_id = {e['event_id']: e for e in api.events()}
    assert all(by_id[i]['type'] == 'milestone.recorded' for i in second.trigger.source_event_ids)
    outcome_ids = {s for i in second.trigger.source_event_ids for s in by_id[i]['payload']['source_event_ids']}
    assert outcome_ids <= set(second.source_event_ids) and set(second.trigger.source_event_ids) <= set(second.source_event_ids)
    assert second.parent_generation_id == first.generation_id  # the last committed (activated) generation


def test_set_goal_is_an_explicit_trigger_and_is_consumed_once(make):
    api = make()
    created = api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    building = [g for g in gens(api) if g.status == 'awaiting_client']
    assert len(building) == 1 and len(api.director.calls) == 2
    goal = api.world('set_goal', {'text': 'Cross to the far side without hurting the dragon.'}, api.snapshot()['revision'])
    assert goal.status_code == 202
    api.drain()
    assert len(api.director.calls) == 2  # coalesced: a continuation is already pending
    assert created['revision'] == 0 and len(gens(api)) == 2


def test_seal_bypass_replaces_unfinished_bell_objective_once(make):
    distract = {**d.prepared_bell(), 'mechanic_tags': ['sound_distraction'], 'interactions': [d.RING],
                'objective': {'objective_id': 'distract_guard', 'description': 'Ring the old bell',
                              'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': 'ring_bell_1'}}]}}
    api = make([d.draft(distract, d.bridge_to_seal())])
    api.create()
    api.drain()
    assert api.snapshot()['active_objective']['objective_id'] == 'distract_guard'
    side_route_seal(api)
    api.drain()
    opening, fresh = gens(api)
    assert opening.status == 'superseded' and 'undistracted' in opening.superseded_reason
    assert fresh.parent_generation_id == opening.generation_id
    assert fresh.trigger.kind == 'milestone' and 'ms_seal_collected' in fresh.trigger.milestone_ids
    assert not any(e['payload']['objective_id'] == 'distract_guard' for e in of_type(api, 'objective.completed'))
    assert len(api.director.calls) == 2
    opening_ctx, fresh_ctx = [ctx for ctx, _ in api.director.calls]
    assert not opening_ctx.seal_bypass and fresh_ctx.seal_bypass
    assert fresh_ctx.active_objective is None and fresh_ctx.stated_intents == []
    assert fresh_ctx.superseded_plans[-1].generation_id == opening.generation_id
    assert fresh.status == 'awaiting_client'
    assert api.interact(SEAL_ID, PICKUP_SEAL, approach=False)['status'] == 'rejected'
    api.snapshot()
    api.drain()
    assert len(api.director.calls) == 2


@pytest.mark.parametrize('next_action', ['ring-new-bell', 'leave-and-take-seal', 'disable-hearing'])
def test_guarded_stairs_offer_a_playable_bell_once(make, next_action):
    bell = d.built_bell()
    ring = bell['interactions'][0]
    bell.update(mechanic_tags=['sound_distraction'], interactions=[ring],
                objective={'objective_id': 'ring_the_stair_bell', 'description': 'Ring the new bell to distract the dragon',
                           'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': ring['interaction_id']}}]})
    toggle = {'entity_id': GATE_ID, 'interaction_id': TOGGLE_GATE, 'type': 'toggle', 'parameters': {'target_entity_id': GATE_ID}}
    gate = {**d.prepared_bell(), 'title': '[test] Open the gate and retrieve the seal', 'preconditions': [],
            'mechanic_tags': ['switch_door', 'item_retrieval'], 'interactions': [toggle, d.PICKUP]}
    # A playable prepared alternative cannot replace the requested new bell. Give the Director one repair.
    api = make([rehearsal_drafts, d.draft(d.prepared_bell(), d.bridge_far()), d.draft(gate, bell)], demo=True)
    api.create()
    api.drain()
    api.move_to((6.5, 1.25, 8.5))
    api.settle()
    api.drain()
    opening, guard = gens(api)
    assert opening.status == 'superseded' and 'main stairs' in opening.superseded_reason
    assert guard.trigger.milestone_ids == ['ms_dragon_alerted'] and guard.status == 'awaiting_client'
    assert len(api.director.calls) == 3 and api.director.calls[-1][1] is not None
    [prepared] = scenes(api, 'awaiting_client')
    assert prepared.recipe.spec.template == 'bell' and prepared.recipe.entity_id == 'bell_2'
    api.move_to((6.5, 0.0, 5.5))
    api.settle()
    api.move_to((6.5, 1.25, 8.5))
    api.settle()
    api.drain()
    assert len(gens(api)) == 2
    if next_action == 'leave-and-take-seal':
        side_route_seal(api)
        api.drain()
        assert gen(api, guard.generation_id).status == 'superseded'
        assert load(api, prepared).json()['status'] == 'rejected'
        [replacement] = scenes(api, 'awaiting_client')
        assert replacement.recipe.spec.template == 'bridge'
    elif next_action == 'disable-hearing':
        assert intervene(api).json()['status'] == 'accepted'
        assert load(api, prepared).json()['status'] == 'rejected'
        reselected = gen(api, guard.generation_id)
        assert reselected.status == 'active' and reselected.selection.reason.startswith('Reselected')
        assert api.snapshot()['active_objective']['objective_id'] == 'retrieve_seal'
        assert len(api.director.calls) == 3
    else:
        assert load(api, prepared).json()['status'] == 'accepted'
        assert api.snapshot()['active_objective']['objective_id'] == 'ring_the_stair_bell'
        api.interact('bell_2', ring['interaction_id'])
        api.settle()
        assert api.snapshot()['facts']['dragon.distracted']
        assert any(e['payload']['objective_id'] == 'ring_the_stair_bell' for e in of_type(api, 'objective.completed'))


# ---------------------------------------------------------------------------- supersession and coalescing

def test_seal_via_side_route_supersedes_pending_scene_and_late_ready_never_activates(make):
    plan = d.bridge_far(d.pre('seal.owner', 'seal_plinth'), dialogue=[LINE_NOW, LINE_FAR])
    api = make([d.draft(plan, d.bridge_to_seal())])
    api.create()
    api.drain()
    [first], [old_scene] = gens(api), scenes(api)
    assert first.status == old_scene.status == 'awaiting_client'
    side_route_seal(api)
    first = gen(api, first.generation_id)
    assert first.status == 'superseded' and 'seal.owner' in first.superseded_reason
    assert scene(api, old_scene.recipe.scene_id).status == 'superseded'
    assert len(of_type(api, 'dialogue.cancelled')) == 2 and of_type(api, 'dialogue.ready') == []
    api.drain()
    assert len(gens(api)) == 2 and len(api.director.calls) == 2
    late = load(api, old_scene)
    assert late.status_code == 202 and late.json()['status'] == 'rejected'
    assert first.superseded_reason in late.json()['rejection']['message']
    assert all(e['payload']['generation_id'] != first.generation_id for e in of_type(api, 'scene.activated'))
    assert api.snapshot()['facts']['bridge.active'] is False


@pytest.mark.parametrize('ring_first', [False, True])
def test_only_an_undistracted_seal_bypass_replaces_compatible_pending_scene(make, ring_first):
    api = make([d.draft(d.bridge_far(), d.bridge_to_seal())])
    api.create()
    api.drain()
    [pending] = scenes(api, 'awaiting_client')
    if ring_first:
        api.interact('bell_1', 'ring_bell_1')
        api.settle()
    side_route_seal(api)
    api.drain()
    if ring_first:
        assert len(gens(api)) == 1 and scene(api, pending.recipe.scene_id).status == 'awaiting_client'
    else:
        old, fresh = gens(api)
        assert old.status == 'superseded' and 'undistracted' in old.superseded_reason
        assert fresh.trigger.kind == 'milestone' and 'ms_seal_collected' in fresh.trigger.milestone_ids
        assert load(api, pending).json()['status'] == 'rejected'


def test_triggers_during_planning_coalesce_into_one_fresh_generation(make):
    """The player acts while the Director is still thinking: the late proposal is checked against
    the newest state, superseded, and exactly one fresh generation covers everything that happened."""
    director = BlockingDirector()
    api = make(director=director)
    api.create()
    background = drain_in_background(api)
    api.run(director.entered.wait)
    side_route_seal(api)  # gate, side route, seal: several meaningful milestones during planning
    assert [g.status for g in gens(api)] == ['planning'] and len(director.calls) == 0
    api.run(_set, director.gate)
    background.result(timeout=5)
    api.drain()
    first, fresh = gens(api)
    assert first.status == 'superseded' and 'retrieve_seal' in first.superseded_reason
    assert first.selection is not None and first.pre_selection_revision == 0  # proposals still recorded for audit
    assert fresh.trigger.kind == 'milestone' and fresh.source_revision == api.snapshot()['revision']
    assert set(fresh.trigger.milestone_ids) == {'ms_gate_opened', 'ms_route_side_entered', 'ms_seal_collected',
                                                'ms_objective_retrieve_seal'}
    assert len(director.calls) == 2 and len(gens(api)) == 2
    assert of_type(api, 'scene.activated') == []  # the stale bell plan never activated


def test_unrelated_movement_keeps_a_compatible_plan(make):
    api = make()
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    pending = gens(api)[-1]
    [queued] = scenes(api, 'awaiting_client')
    api.move_to(TERRACE_SPOT)
    api.settle()
    assert api.world('say', {'entity_id': 'dragon_1', 'text': 'Nice view.'}, api.snapshot()['revision']).status_code == 202
    api.interact(GATE_ID, 'inspect_gate_1', approach=False)
    api.drain()
    assert gen(api, pending.generation_id).status == 'awaiting_client' and scene(api, queued.recipe.scene_id).status == 'awaiting_client'
    assert of_type(api, 'generation.superseded')[-1]['generation_id'] != pending.generation_id
    assert len(api.director.calls) == 2
    api.drain()
    assert gen(api, pending.generation_id).status == 'awaiting_client'


def test_director_error_fails_generation_with_safe_system_error(make):
    api = make([DirectorError('DIRECTOR_UNAVAILABLE', 'Provider unreachable (test).')], responder=None)
    api.create()
    api.drain()
    [record] = gens(api)
    assert record.status == 'failed' and record.candidates == []
    [error] = of_type(api, 'system.error')
    assert error['payload'] == {'code': 'DIRECTOR_UNAVAILABLE', 'message': 'Provider unreachable (test).'}
    assert error['generation_id'] == record.generation_id and error['event_id'] in record.outcome_event_ids
    assert len(api.director.calls) == 1  # no retry loop
    side_route_seal(api)  # the next meaningful milestones get exactly one more attempt
    api.drain()
    assert len(api.director.calls) == 2 and [g.status for g in gens(api)] == ['failed', 'failed']
    assert api.snapshot()['facts']['bridge.active'] is False


def test_no_eligible_candidate_is_rejected_with_actual_reasons(make):
    api = make(responder=lambda ctx, repair: d.draft(d.bridge_to_seal(), {**d.bridge_to_seal(), 'title': '[test] Another span'}))
    api.create()
    api.drain()
    [record] = gens(api)
    assert record.status == 'rejected' and record.selection is None
    [rejected] = of_type(api, 'generation.rejected')
    assert 'OBJECTIVE_NEW_PLAYABLE' in rejected['payload']['reason'] and 'attempt 2' in rejected['payload']['reason']
    assert len(api.director.calls) == 2 and api.director.calls[1][1] is not None  # one bounded repair, no loop
    assert scenes(api) == [] and api.snapshot()['revision'] == 0
    preview = api.client.get(f'{api.base}/generations/{record.generation_id}/route-map').json()
    assert preview['checkpoint']['revision'] == record.source_revision
    assert preview['candidate_id'] is None and preview['path'] == []


def test_activation_is_one_atomic_commit_and_duplicate_loads_do_nothing(make):
    api = make()
    ready = awaiting(api)
    record = gens(api)[-1]
    before = api.snapshot()
    cursor = last_event_id(api)
    receipt = load(api, ready)
    assert receipt.status_code == 202 and receipt.json()['status'] == 'accepted'
    revision = before['revision'] + 1
    assert receipt.json()['revision'] == revision
    commit = api.events(cursor)
    assert {e['revision'] for e in commit} == {revision}
    assert [e['type'] for e in commit] == ['command.committed', 'scene.activated', 'outcome.committed',
                                          'milestone.recorded', 'world.changed']
    assert commit[1]['payload'] == {'generation_id': record.generation_id, 'scene_id': ready.recipe.scene_id}
    snap = api.snapshot()
    bridge = next(e for e in snap['entities'] if e['entity_id'] == 'bridge_1')
    assert bridge['status'] == 'active'
    assert {r['region_id'] for r in snap['navigation']['regions'] if r['active']} >= {'bridge_deck', 'far_landing'}
    assert snap['active_objective']['objective_id'] == 'reach_far_landing'
    assert snap['active_generation_id'] == record.generation_id and snap['facts']['bridge.active'] is True
    assert gen(api, record.generation_id).status == 'active' and scene(api, ready.recipe.scene_id).status == 'active'
    # Same command again: original receipt; a second, different "loaded": harmless duplicate.
    again = load(api, ready)
    assert again.status_code == 202 and again.json()['status'] == 'duplicate'
    other = load(api, ready, command_id='cmd_load_2')
    assert other.status_code == 202 and other.json()['status'] == 'duplicate'
    assert api.events(cursor) == commit and api.snapshot()['revision'] == revision
    clash = load(api, ready, status='failed')
    assert clash.status_code == 409 and clash.json()['error']['code'] == 'COMMAND_ID_REUSED'


def test_client_failure_keeps_scene_and_wrong_asset_is_refused(make):
    api = make()
    ready = awaiting(api)
    before = api.snapshot()
    wrong = load(api, ready, generation_id='gen_wrong')
    assert wrong.status_code == 409 and wrong.json()['error']['code'] == 'SCENE_MISMATCH'
    assert api.client.post(f'{api.base}/scenes/scene_missing/client-result', json={
        'command_id': 'c', 'client_id': 'c', 'generation_id': 'gen', 'status': 'ready', 'error_code': None}).status_code == 404
    failed = load(api, ready, command_id='cmd_fail', status='failed')
    assert failed.status_code == 202 and failed.json()['status'] == 'accepted'
    assert scene(api, ready.recipe.scene_id).status == 'failed' and scene(api, ready.recipe.scene_id).error_code == 'RENDER_FAILED'
    assert gens(api)[-1].status == 'failed'
    snap = api.snapshot()
    assert snap['revision'] == before['revision'] and snap['entities'] == before['entities']
    assert snap['facts']['bridge.active'] is False and of_type(api, 'scene.activated')[-1]['payload']['scene_id'] is None
    late = load(api, ready, command_id='cmd_late_load')
    assert late.status_code == 202 and late.json()['status'] == 'rejected' and late.json()['rejection']['code'] == 'UNAVAILABLE'
    assert 'RENDER_FAILED' in late.json()['rejection']['message']
    assert api.snapshot()['facts']['bridge.active'] is False


def test_stale_loaded_result_is_revalidated_under_the_lock(make):
    plan = d.bridge_far(d.pre('seal.owner', 'player_1'), d.pre('gate.open', True))
    api = make([rehearsal_drafts, d.draft(plan, d.bridge_to_seal())])
    ready = awaiting(api)
    record = gens(api)[-1]
    # Simulate the race: the world changes before the engine's listener could reconcile it.
    api.runtime.commit_listeners.remove(api.engine.on_commit)
    api.interact(GATE_ID, TOGGLE_GATE)
    api.settle()
    api.runtime.commit_listeners.insert(0, api.engine.on_commit)
    assert api.snapshot()['facts']['gate.open'] is False and gen(api, record.generation_id).status == 'awaiting_client'
    response = load(api, ready)
    assert response.status_code == 202 and response.json()['status'] == 'rejected'
    assert response.json()['rejection']['code'] == 'UNAVAILABLE'
    stale = gen(api, record.generation_id)
    assert stale.status == 'superseded' and 'gate.open' in stale.superseded_reason
    assert scene(api, ready.recipe.scene_id).status == 'superseded'
    assert api.snapshot()['facts']['bridge.active'] is False
    assert all(e['payload']['scene_id'] != ready.recipe.scene_id for e in of_type(api, 'scene.activated'))


def test_dialogue_is_sent_only_after_activation_when_its_requirements_hold(make):
    plan = d.bridge_far(d.pre('seal.owner', 'player_1'), dialogue=[LINE_NOW, LINE_FAR])
    api = make([rehearsal_drafts, d.draft(plan, d.bridge_to_seal())])
    ready = awaiting(api)
    assert of_type(api, 'dialogue.ready') == []  # nothing promises the pending bridge
    receipt = load(api, ready).json()
    [first] = of_type(api, 'dialogue.ready')
    assert first['payload']['text'] == LINE_NOW['text'] and first['payload']['audio_url'] is None
    assert first['payload']['requires_revision'] == receipt['revision'] == first['revision']
    api.move_to(FAR_LANDING)
    api.settle()
    lines = of_type(api, 'dialogue.ready')
    assert [e['payload']['text'] for e in lines] == [LINE_NOW['text'], LINE_FAR['text']]
    assert lines[1]['payload']['requires_revision'] == api.snapshot()['revision']
    assert gens(api)[-1].status == 'completed'
    assert [e['payload']['objective_id'] for e in of_type(api, 'objective.completed')] == ['retrieve_seal', 'reach_far_landing']


# ---------------------------------------------------------------------------- judge interventions

def test_deaf_dragon_rejects_the_selected_sound_plan_and_reselects_the_bridge(make):
    api = make([d.draft(d.built_bell(), d.bridge_far())], demo=True)
    api.create()
    api.drain()
    [record] = gens(api)
    bell = next(c for c in record.candidates if c.scene_spec and c.scene_spec.template == 'bell')
    assert record.selection.selected_candidate_id == bell.candidate_id and record.status == 'awaiting_client'
    [bell_job] = scenes(api, 'awaiting_client')
    stale = intervene(api, command_id='cmd_stale', expected_revision=api.snapshot()['revision'] + 1)
    assert stale.status_code == 409 and stale.json()['error']['code'] == 'STALE_REVISION'
    other_fact = intervene(api, command_id='cmd_gate_fact', fact_key='gate.open', value=True)
    assert other_fact.status_code == 422 and other_fact.json()['error']['code'] == 'FACT_NOT_ALLOWED'
    response = intervene(api)
    assert response.status_code == 202 and response.json()['status'] == 'accepted'
    record = gen(api, record.generation_id)
    bridge = next(c for c in record.candidates if c.candidate_id != bell.candidate_id)
    assert record.selection.selected_candidate_id == bridge.candidate_id and record.status == 'awaiting_client'
    assert record.selection.reason.startswith('Reselected') and 'dragon.can_hear' in record.selection.reason
    assert not next(v for v in record.validation if v.candidate_id == bell.candidate_id).eligible
    assert scene(api, bell_job.recipe.scene_id).status == 'superseded'
    new_job = scene(api, response.json()['scene_id'])
    assert new_job.status == 'awaiting_client' and new_job.recipe.candidate_id == bridge.candidate_id
    forecast = api.client.get(f'{api.base}/generations/{record.generation_id}/route-map').json()
    assert record.reselection_route.revision == record.pre_selection_revision
    assert forecast['candidate_id'] == record.reselection_route.candidate_id == bridge.candidate_id
    assert forecast['path'] == record.reselection_route.model_dump(mode='json')['path']
    assert forecast['checkpoint']['revision'] < record.pre_selection_revision
    assert len(of_type(api, 'selection.completed')) == 2
    snap = api.snapshot()
    assert snap['facts']['dragon.can_hear'] is False
    duplicate = intervene(api, expected_revision=snap['revision'] - 1)
    assert duplicate.status_code == 202 and duplicate.json()['status'] == 'duplicate'
    api.drain()
    assert gen(api, record.generation_id).status == 'awaiting_client' and len(api.director.calls) == 1


def test_irrelevant_intervention_keeps_the_winner(make):
    api = make(demo=True)
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    pending = gens(api)[-1]
    [queued] = scenes(api, 'awaiting_client')
    response = intervene(api)
    assert response.status_code == 202 and response.json()['scene_id'] == queued.recipe.scene_id
    after = gen(api, pending.generation_id)
    assert after.selection == pending.selection and after.status == 'awaiting_client'
    assert scene(api, queued.recipe.scene_id).status == 'awaiting_client' and len(of_type(api, 'selection.completed')) == 2
    evidence = api.run(api.store.load_state, api.sid).evidence[-1]
    assert evidence.kind == 'observed' and evidence.text.startswith('Judge intervention')
    assert len(api.director.calls) == 2


def test_intervention_with_no_eligible_candidate_starts_one_fresh_generation(make):
    api = make([d.draft(d.built_bell(), d.bridge_to_seal())], demo=True)
    api.create()
    api.drain()
    [record] = gens(api)
    response = intervene(api)
    assert response.status_code == 202
    record = gen(api, record.generation_id)
    assert record.status == 'superseded' and 'judge intervention' in record.superseded_reason
    assert scenes(api, 'superseded')[0].recipe.generation_id == record.generation_id
    api.drain()
    fresh = gens(api)[1]
    command_event = next(e for e in api.events() if e['type'] == 'command.committed' and e['command_id'] == 'cmd_judge')
    assert fresh.trigger.kind == 'intervention' and fresh.trigger.source_event_ids == [command_event['event_id']]
    assert len(gens(api)) == 2 and fresh.inherited_facts['dragon.can_hear'] is False


def test_intervention_never_undoes_an_active_encounter(make):
    api = make(demo=True)
    api.create()
    api.drain()
    before = api.snapshot()
    response = intervene(api)
    assert response.status_code == 409 and response.json()['error']['code'] == 'ENCOUNTER_ALREADY_ACTIVE'
    assert 'replays' in response.json()['error']['message']
    assert api.snapshot()['revision'] == before['revision'] and api.snapshot()['facts']['dragon.can_hear'] is True
    [active] = gens(api)
    assert active.status == 'active'
    replay_body = {'command_id': 'cmd_active_replay', 'generation_id': active.generation_id,
                   'fact_key': 'dragon.can_hear', 'value': False}
    replay = api.client.post(f'{api.base}/replays', json=replay_body)
    assert replay.status_code == 201 and replay.json()['session_id'] != api.sid
    assert api.snapshot() == before
    assert INTERVENTION_FACTS == ('dragon.can_hear',)


# ---------------------------------------------------------------------------- replays

def test_replay_refuses_checkpoint_with_generated_bridge_before_creating_branch(make):
    pickup = {**d.prepared_bell(), 'title': 'Collect the seal', 'mechanic_tags': ['item_retrieval'], 'interactions': [d.PICKUP]}
    api = make([d.draft(d.bridge_far(), d.bridge_to_seal()), d.draft(d.prepared_bell(), pickup)], demo=True)
    api.create()
    api.drain()
    [bridge] = scenes(api, 'awaiting_client')
    assert load(api, bridge).json()['status'] == 'accepted'
    assert api.world('set_goal', {'text': 'Retrieve the seal.'}, api.snapshot()['revision']).status_code == 202
    api.drain()
    later = gens(api)[-1]
    checkpoint = api.run(api.store.get_kv, api.sid, f'presel:{later.generation_id}')
    assert checkpoint is not None, str(api.events()[-1]['payload'])
    assert checkpoint['facts']['bridge.active'] and later.generation_id != bridge.recipe.generation_id
    before = api.snapshot()
    body = {'command_id': 'cmd_replay_bridge', 'generation_id': later.generation_id, 'fact_key': 'dragon.can_hear', 'value': False}
    response = api.client.post(f'{api.base}/replays', json=body)
    assert response.status_code == 409 and response.json()['error']['code'] == 'REPLAY_UNAVAILABLE'
    assert 'generated scenery' in response.json()['error']['message']
    assert api.run(api.store.find_replay, api.sid, body['command_id']) is None
    assert api.run(api.store.session_ids) == [api.sid]
    assert api.snapshot() == before


def test_replay_creates_a_separate_labelled_session_and_leaves_the_original_untouched(make):
    api = make(demo=True)
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    initial, pending = gens(api)
    original_events, original_snap = api.events(), api.snapshot()
    body = {'command_id': 'cmd_replay', 'generation_id': pending.generation_id, 'fact_key': 'dragon.can_hear', 'value': False}
    response = api.client.post(f'{api.base}/replays', json=body)
    assert response.status_code == 201
    replay_sid = response.json()['session_id']
    assert replay_sid != api.sid
    assert api.client.post(f'{api.base}/replays', json=body).json()['session_id'] == replay_sid  # idempotent
    assert api.run(api.store.session_label, replay_sid) == f'replay_of:{api.sid}/{pending.generation_id}'
    api.drain()
    assert api.events() == original_events and api.snapshot() == original_snap
    replay = Api(client=api.client, clock=api.clock, sid=replay_sid)
    snap = replay.snapshot()
    assert snap['branch_id'] != original_snap['branch_id'] and snap['facts']['dragon.can_hear'] is False
    assert snap['player']['inventory'] == ['seal_1']
    [record] = replay.run(replay.store.list_generations, replay_sid)
    assert record.trigger.kind == 'replay' and record.branch_id == snap['branch_id']
    assert [c.candidate_id for c in record.candidates] == [c.candidate_id for c in pending.candidates]
    assert record.selection.selected_candidate_id == pending.selection.selected_candidate_id  # bridge does not need hearing
    assert len(api.director.calls) == 2  # stored candidates re-validated, no new Director call
    # A replay of the initial bell plan with a deaf dragon has nothing feasible: one fresh Director call.
    response = api.client.post(f'{api.base}/replays', json={**body, 'command_id': 'cmd_replay_2', 'generation_id': initial.generation_id})
    second = response.json()['session_id']
    api.drain()
    records = api.run(api.store.list_generations, second)
    assert records[0].status == 'rejected' and records[1].trigger.kind == 'replay' and len(api.director.calls) >= 3
    assert api.events() == original_events


# ---------------------------------------------------------------------------- recovery

class BlockingDirector(FakeDirector):
    def __init__(self):
        super().__init__(responder=rehearsal_drafts)
        self.entered = asyncio.Event()
        self.gate = asyncio.Event()

    async def propose(self, ctx, *, repair=None):
        self.entered.set()
        await self.gate.wait()
        return await super().propose(ctx, repair=repair)


def test_restart_marks_inflight_generations_interrupted(settings, clock):
    director = BlockingDirector()
    with TestClient(build_app(settings, clock, director=director)) as client:
        api = Api(client=client, clock=clock)
        api.create()
        future = drain_in_background(api)
        api.run(director.entered.wait)
        [record] = gens(api)
        assert record.status == 'planning'
        future.cancel()  # the process dies mid Director call
        sid = api.sid
    fresh = FakeDirector.rehearsal()
    with TestClient(build_app(settings, clock, director=fresh)) as client:
        api = Api(client=client, clock=clock, sid=sid)
        record = gen(api, record.generation_id)
        assert record.status == 'failed'
        [error] = of_type(api, 'system.error')
        assert error['payload']['code'] == 'INTERRUPTED' and error['generation_id'] == record.generation_id
        api.drain()
        assert fresh.calls == [] and of_type(api, 'scene.activated') == []
        assert client.get('/api/v1/health').json()['renderer'] == 'threejs'


def test_restart_keeps_awaiting_and_active_recipes_retrievable_and_can_still_activate(make, settings, clock):
    api = make()
    prepared = awaiting(api)
    sid, scene_id = api.sid, prepared.recipe.scene_id
    api.client.__exit__(None, None, None)
    director = FakeDirector.rehearsal()
    with TestClient(build_app(settings, clock, director=director)) as client:
        api = Api(client=client, clock=clock, sid=sid)
        assert gens(api)[-1].status == 'awaiting_client' and scene(api, scene_id).status == 'awaiting_client'
        assert client.get(f'{api.base}/scenes/{scene_id}').json() == prepared.model_dump(mode='json')
        assert load(api, prepared).json()['status'] == 'accepted'
        assert gens(api)[-1].status == 'active' and api.snapshot()['facts']['bridge.active'] is True
    with TestClient(build_app(settings, clock, director=director)) as client:  # second restart: active recipe still served
        api = Api(client=client, clock=clock, sid=sid)
        api.drain()
        active = client.get(f'{api.base}/scenes/{scene_id}').json()
        assert active['status'] == 'active' and active['recipe'] == prepared.recipe.model_dump(mode='json')
        assert api.snapshot()['scene_summaries'][0]['status'] == 'active'
        assert director.calls == []  # restarts never call the Director for prepared or active scenes


def test_autorun_mode_runs_engine_work_as_background_tasks(settings, clock):
    """Production mode: work is spawned as asyncio tasks (no manual queue); drain() just awaits them."""
    from app.main import create_app
    from conftest import counter_ids
    app = create_app(clock=clock, settings=settings, id_factory=counter_ids(), director=FakeDirector.rehearsal())
    with TestClient(app) as client:
        api = Api(client=client, clock=clock)
        api.create()
        api.drain()
        assert [g.status for g in gens(api)] == ['active'] and api.engine._work == deque()
        side_route_seal(api)
        api.drain()
        assert [g.status for g in gens(api)] == ['superseded', 'awaiting_client']


def test_activation_failure_rolls_back_readiness_scene_state_receipt_and_events(make):
    api = make()
    ready = awaiting(api)
    before, events = api.snapshot(), api.events()
    original = api.store._mark_scene_result
    async def fail_readiness(*args):
        raise RuntimeError('test rollback before COMMIT')
    api.store._mark_scene_result = fail_readiness
    try:
        with pytest.raises(RuntimeError, match='test rollback'):
            load(api, ready)
    finally:
        api.store._mark_scene_result = original
    assert api.snapshot() == before and api.events() == events
    assert scene(api, ready.recipe.scene_id).status == 'awaiting_client'
    assert api.run(api.store.get_receipt, api.sid, 'cmd_ready') is None
    assert load(api, ready).json()['status'] == 'accepted'


def test_replay_initialization_is_atomic_with_creation_receipt(make):
    api = make(demo=True)
    ready = awaiting(api)
    before = api.run(api.store.session_ids)
    original = api.engine._replay_locked
    async def fail_initialization(*args):
        await original(*args)
        raise RuntimeError('test replay rollback')
    api.engine._replay_locked = fail_initialization
    body = {'command_id': 'cmd_atomic_replay', 'generation_id': ready.recipe.generation_id,
            'fact_key': 'dragon.can_hear', 'value': False}
    try:
        with pytest.raises(RuntimeError, match='test replay rollback'):
            api.client.post(f'{api.base}/replays', json=body)
    finally:
        api.engine._replay_locked = original
    assert api.run(api.store.session_ids) == before
    assert api.run(api.store.find_replay, api.sid, body['command_id']) is None
    response = api.client.post(f'{api.base}/replays', json=body)
    assert response.status_code == 201
    replay_sid = response.json()['session_id']
    assert len(api.run(api.store.list_generations, replay_sid)) == 1
    assert api.client.post(f'{api.base}/replays', json=body).json()['session_id'] == replay_sid


def test_unrenderable_selection_fails_the_generation_without_a_scene(make, monkeypatch):
    """prepare_scene is the last gate before the browser: a refusal is a safe system.error, the failure persists without introducing geometry."""
    def refuse(candidate, generation_id, scene_id):
        raise scene_mod.SceneRejected('SCENE_SOCKET_MISMATCH', 'bridge_1 does not fit its socket (test).')
    monkeypatch.setattr(scene_mod, 'prepare_scene', refuse)
    api = make([rehearsal_drafts])
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    record = gens(api)[-1]
    assert record.status == 'failed' and record.scene_id is None and scenes(api) == []
    [error] = of_type(api, 'system.error')
    assert error['payload'] == {'code': 'SCENE_SOCKET_MISMATCH', 'message': 'bridge_1 does not fit its socket (test).'}
    assert error['generation_id'] == record.generation_id and of_type(api, 'scene.prepared') == []
    assert api.snapshot()['facts']['bridge.active'] is False and api.snapshot()['scene_summaries'] == []


def test_refresh_keeps_the_awaiting_recipe_retrievable_without_new_director_calls(make):
    api = make()
    prepared = awaiting(api)
    calls = len(api.director.calls)
    url = f'{api.base}/scenes/{prepared.recipe.scene_id}'
    first, second = api.client.get(url), api.client.get(url)
    assert first.status_code == 200 and first.json() == second.json() == prepared.model_dump(mode='json')
    assert api.client.get(f'{api.base}/scenes/scene_missing').json()['error']['code'] == 'SCENE_NOT_FOUND'
    api.snapshot()
    api.drain()
    assert len(api.director.calls) == calls and scenes(api) == [prepared]

@pytest.mark.parametrize('repair_succeeds', [True, False])
def test_one_invalid_alternative_gets_one_semantic_repair(make, repair_succeeds):
    def responder(ctx, repair):
        draft = d.draft(d.prepared_bell(), d.bridge_far())
        if repair is None or not repair_succeeds:
            from app.director import ObjectiveDraft
            draft.candidates[1].objective = ObjectiveDraft.model_validate({
                'objective_id': 'unreachable_test', 'description': 'Reach an unavailable cell',
                'all_of': [{'type': 'at_cell', 'parameters': {'entity_id': ctx.player.entity_id, 'cell': [999, 999]}}],
            })
        return draft
    api = make(responder=responder)
    api.create()
    api.drain()
    assert len(api.director.calls) == 2
    assert any('OBJECTIVE_REACHABLE' in reason for reason in api.director.calls[1][1].reasons)
    [record] = gens(api)
    assert record.selection is not None
    assert sum(v.eligible for v in record.validation) == (2 if repair_succeeds else 1)


def test_agents_endpoint_is_read_only(make):
    api=make(); api.create(); api.drain()
    g=gens(api)[0]; before=api.snapshot()['revision']
    url=f'{api.base}/generations/{g.generation_id}/agents'
    r=api.client.get(url)
    assert r.status_code==200 and r.json() is None
    assert api.client.get(f'{api.base}/generations/not_found/agents').status_code==404
    assert api.snapshot()['revision']==before


def test_trace_roundtrip_without_gameplay_revision_change(make):
    from app.contracts import AgentTaskRecord
    api=make(); api.create(); api.drain(); g=gens(api)[0]
    before=api.snapshot()['revision']
    task=AgentTaskRecord(task_id='task_1',role='director',attempt=1,status='succeeded',requested_model='openai/test')
    api.run(api.engine._record_agent_task,api.sid,g.generation_id,task)
    r=api.client.get(f'{api.base}/generations/{g.generation_id}/agents')
    assert r.status_code==200 and r.json()['tasks'][0]['task_id']=='task_1'
    assert api.snapshot()['revision']==before


def test_late_narrative_released_once(make):
    from app.agents import NarrativeBatch
    api=make(); api.create(); api.drain(); g=gens(api)[0]
    idx=next(i for i,c in enumerate(g.candidates) if c.candidate_id==g.selection.selected_candidate_id)
    batch=NarrativeBatch(items=[{'key':('a','b')[idx],'lines':[LINE_NOW]}])
    before=len(of_type(api,'dialogue.ready'))
    api.run(api.engine._accept_agent_narrative,api.sid,g.generation_id,batch)
    api.run(api.engine._accept_agent_narrative,api.sid,g.generation_id,batch)
    assert len(of_type(api,'dialogue.ready'))==before+1


def test_superseded_narrative_never_delivered(make):
    from app.agents import NarrativeBatch
    api=make(); pending=awaiting(api); g=gen(api,pending.recipe.generation_id)
    async def obsolete(state,now):
        return None,[await api.engine._supersede(api.sid,state,now,g,'test')]
    api.run(api.engine._locked,api.sid,obsolete)
    before=len(of_type(api,'dialogue.ready'))
    api.run(api.engine._accept_agent_narrative,api.sid,g.generation_id,NarrativeBatch(items=[{'key':'a','lines':[LINE_NOW]}]))
    assert len(of_type(api,'dialogue.ready'))==before


def test_team_uses_real_engine_selection_and_persists_all_roles(make):
    from app.agents import ActionBatch, BuildBatch, NarrativeBatch
    from app.agent_team import AgentTeam
    from app.model_client import ModelResponse
    from app.model_router import ModelPool
    from test_model_router import answer
    new_bell = d.built_bell()
    new_bell['interactions'] = new_bell['interactions'][:1]
    new_bell['mechanic_tags'] = ['sound_distraction']
    new_bell['objective'] = {'objective_id': 'ring_new_bell', 'description': 'Ring the new bell',
                             'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': 'ring_bell_2'}}]}
    draft = d.draft(d.prepared_bell(), new_bell)
    class Client:
        async def close(self): pass
        async def decide(self,payload,*,deadline): return answer()
        async def generate(self,model,instructions,payload,output_type,*,deadline):
            if issubclass(output_type, ActionBatch):
                items=[]
                for key,c in zip(('a','b'),draft.candidates):
                    x=c.model_dump(exclude={'entities','navigation_patch','scene_spec','dialogue','interactions','mechanic_tags'})
                    actions = ['place_bell_2'] if c.scene_spec else [i.interaction_id for i in c.interactions]
                    x.update(key=key,action_ids=actions,
                             narrative={'speaker_id':'dragon_1','purpose':'Guide player'})
                    items.append(x)
                result=output_type(candidates=items)
            elif output_type is BuildBatch:
                result=BuildBatch(items=[{'key':k,'entities':c.entities,'navigation_patch':c.navigation_patch,'scene_spec':c.scene_spec} for k,c in zip(('a','b'),draft.candidates) if c.scene_spec])
            else: result=NarrativeBatch(items=[{'key':k,'lines':[LINE_NOW]} for k in ('a','b')])
            return ModelResponse(result,model,'test',None)
    api=make();api.engine.team=AgentTeam(Client(),ModelPool());api.create();api.drain()
    g=gens(api)[0]
    assert g.status=='active'
    trace=api.client.get(f'{api.base}/generations/{g.generation_id}/agents').json()
    assert trace['status']=='completed'
    assert {t['role'] for t in trace['tasks']}=={'router','director','builder','narrative'}
    assert any(e['payload']['text']==LINE_NOW['text'] for e in of_type(api,'dialogue.ready'))


def test_restart_marks_abandoned_tasks_cancelled_without_provider_calls(make):
    from app.contracts import AgentTaskRecord
    api=make();api.create();api.drain();g=gens(api)[0]
    api.run(api.engine._record_agent_task,api.sid,g.generation_id,AgentTaskRecord(task_id='t1',role='narrative',attempt=1,status='running',requested_model='test'))
    before=len(api.director.calls)
    api.run(api.engine.start)
    trace=api.client.get(f'{api.base}/generations/{g.generation_id}/agents').json()
    assert trace['status']=='cancelled' and trace['tasks'][0]['status']=='cancelled'
    assert len(api.director.calls)==before


def test_rehearsal_never_constructs_paid_team(monkeypatch):
    from app.agent_team import AgentTeam
    from app.main import create_app
    monkeypatch.setenv('DARWIN_DIRECTOR','rehearsal')
    monkeypatch.setenv('DARWIN_AGENT_TEAM_ENABLED','true')
    monkeypatch.setenv('OPENROUTER_API_KEY','test-key')
    def forbidden(): raise AssertionError('paid team constructed in mock mode')
    monkeypatch.setattr(AgentTeam,'from_env',forbidden)
    app=create_app(autorun=False)
    assert app.state.engine.team is None


def test_replacement_activation_cancels_old_narrative(make):
    api=make();api.create();api.drain();old=gens(api)[0]
    side_route_seal(api);api.drain();[pending]=scenes(api,'awaiting_client')
    class Job:
        cancelled=False
        def signal_cancel(self): self.cancelled=True
        async def cancel(self): self.signal_cancel()
    async def restore_active(state,now):
        from app.engine import rec
        return None,[await api.engine._commit(api.sid,state,None,[],now,reason='agent_trace',generations=[rec(old,status='active')])]
    api.run(api.engine._locked,api.sid,restore_active)
    job=Job();api.engine._team_jobs[(api.sid,old.generation_id)]=job
    assert load(api,pending).status_code==202
    assert job.cancelled
    api.engine._team_jobs.pop((api.sid,old.generation_id),None)


def test_completed_world_suppresses_late_agent_narrative(make):
    from app.agents import NarrativeBatch
    api=make();api.create();api.drain();g=gens(api)[0]
    objective=next(c.objective.objective_id for c in g.candidates if c.candidate_id==g.selection.selected_candidate_id)
    async def finish(state,now):
        updated=state.model_copy(update={'completed_objective_ids':[objective],'active_objective':None,'revision':state.revision+1})
        return None,[await api.engine._commit(api.sid,state,updated,[],now,reason='agent_trace')]
    api.run(api.engine._locked,api.sid,finish)
    before=len(of_type(api,'dialogue.ready'))
    api.run(api.engine._accept_agent_narrative,api.sid,g.generation_id,NarrativeBatch(items=[{'key':'a','lines':[LINE_NOW]},{'key':'b','lines':[LINE_NOW]}]))
    assert len(of_type(api,'dialogue.ready'))==before


def test_seal_inspection_supersedes_pending_escape_and_releases_guardian_once(make):
    from app.scenario import DRAGON_ID, INSPECT_DRAGON, INSPECT_WITH_SEAL, RELEASE_ID, SHACKLE_ID, SHACKLE_POSITION

    rescue = {
        **d.bridge_far(), 'title': 'Free the guardian', 'mechanic_tags': ['guardian_rescue'],
        'objective': {'objective_id': 'free_guardian', 'description': 'Use the royal seal on the binding',
                      'all_of': [{'type': 'interaction_activated', 'parameters': {'interaction_id': RELEASE_ID}}]},
        'preconditions': [], 'navigation_patch': d.NO_PATCH,
        'entities': [{'entity_id': SHACKLE_ID, 'template': 'shackle', 'position': SHACKLE_POSITION, 'yaw': 0}],
        'interactions': [{'interaction_id': RELEASE_ID, 'type': 'release', 'entity_id': SHACKLE_ID,
                          'parameters': {'target_entity_id': DRAGON_ID}}],
        'scene_spec': {'template': 'shackle', 'template_version': 1, 'dimensions_m': [1, 1.2, 1], 'detail': 'none'},
    }
    api = make([rehearsal_drafts, d.draft(d.bridge_far(), d.prepared_bell()), d.draft(d.bridge_far(), rescue)])
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [escape] = scenes(api, 'awaiting_client')
    api.interact(DRAGON_ID, INSPECT_DRAGON)
    api.settle()
    api.drain()
    assert load(api, escape).json()['status'] == 'rejected'
    [binding] = scenes(api, 'awaiting_client')
    assert binding.recipe.spec.template == 'shackle'
    assert INSPECT_WITH_SEAL in gen(api, binding.recipe.generation_id).trigger.milestone_ids
    assert load(api, binding, command_id='cmd_rescue_ready').json()['status'] == 'accepted'
    api.interact(DRAGON_ID, INSPECT_DRAGON)
    api.settle()
    api.drain()
    assert len(gens(api)) == 3
    api.interact(SHACKLE_ID, RELEASE_ID)
    api.settle()
    api.drain()
    world = api.snapshot()
    assert world['facts']['dragon.freed'] and not world['facts']['dragon.distracted']
    assert gen(api, binding.recipe.generation_id).status == 'completed'
    assert world['player']['inventory'] == [SEAL_ID]
    assert [b['open'] for b in world['navigation']['barriers'] if b['kind'] == 'guard'] == [True]
    assert len(gens(api)) == 3
