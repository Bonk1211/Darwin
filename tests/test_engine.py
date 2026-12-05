"""Orchestration on contract v3: triggers, Director/Darwin pipeline, supersession, scene recipes,
browser readiness, atomic activation, dialogue, judge tools and recovery.

FakeClock + FakeDirector (scripted drafts, labelled FAKE). There is no builder: a selected candidate
with a scene_spec becomes an immutable SceneRecipe (awaiting_client) and the test plays the browser
by posting readiness (`ready`). No sleeps: engine work runs only inside `api.drain()`.
"""
import asyncio
from collections import deque
from contextlib import ExitStack
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import scenes as scene_mod
from app.director import DirectorError, FakeDirector, rehearsal_drafts
from app.engine import INTERVENTION_FACTS
from app.scenario import GATE_ID, PICKUP_SEAL, SEAL_ID, TOGGLE_GATE

import drafts as d
from conftest import Api, build_app

FAR_LANDING = (18.5, 2.0, 12.5)
TERRACE_SPOT = (5.5, 2.0, 14.5)
LINE_NOW = {'speaker_id': 'dragon_1', 'text': 'The dragon eyes the fresh planks.', 'requires': []}
LINE_FAR = {'speaker_id': 'dragon_1', 'text': 'Across already? Clever.', 'requires': [d.FAR]}
ACTIVATION = ['command.committed', 'scene.activated', 'outcome.committed', 'milestone.recorded', 'world.changed']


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
    return api.store.list_generations(api.sid)


def gen(api, generation_id):
    return api.store.get_generation(api.sid, generation_id)


def scene(api, scene_id):
    return api.store.get_scene(api.sid, scene_id)


def scenes(api, *statuses):
    return api.store.list_scenes(api.sid, statuses or None)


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


def ready(api, record, command_id='cmd_ready', status='ready', generation_id=None, error_code=None):
    """The browser reports readiness for a prepared scene (SceneRecord)."""
    return api.scene_result(record.recipe.scene_id, generation_id or record.recipe.generation_id, status=status,
                            command_id=command_id, error_code=error_code)


def intervene(api, value=False, *, command_id='cmd_judge', expected_revision=None, fact_key='dragon.can_hear'):
    revision = api.snapshot()['revision'] if expected_revision is None else expected_revision
    return api.client.post(f'{api.base}/interventions', json={'command_id': command_id, 'expected_revision': revision,
                                                              'fact_key': fact_key, 'value': value})


def awaiting(api):
    """Rehearsal path to a bridge scene awaiting the browser: initial bell plan, side route, seal."""
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [prepared] = scenes(api, 'awaiting_client')
    return prepared


# ---------------------------------------------------------------------------- initial proposals and triggers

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
    assert winner.scene_spec is None and 'sound_distraction' in winner.mechanic_tags  # prepared bell plan: 0 preparation units
    assert record.status == 'active' and record.scene_id is None and scenes(api) == []  # prepared reuse: no recipe, no browser ack
    assert api.store.get_kv(api.sid, f'presel:{record.generation_id}')['revision'] == 0
    events = api.events()
    assert [e['type'] for e in events] == ['generation.started', 'candidates.proposed', 'selection.completed',
                                          'scene.activated', 'world.changed']
    assert events[3]['payload'] == {'generation_id': record.generation_id, 'scene_id': None} and events[3]['scene_id'] is None
    assert {e['revision'] for e in events[3:]} == {1}
    snap = api.snapshot()
    assert snap['active_generation_id'] == record.generation_id
    assert [g['generation_id'] for g in snap['generation_summaries']] == [record.generation_id]
    assert set(record.outcome_event_ids) == {events[2]['event_id'], events[3]['event_id']}
    assert len(api.director.calls) == 1 and api.director.calls[0][0].trigger.kind == 'session_start'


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
    # Gate (context only) and side-route entry while the bell plan still owns retrieve_seal: no call.
    api.interact(GATE_ID, TOGGLE_GATE, command_id='cmd_gate')
    api.settle()
    api.drain()
    api.move_to((1.5, 1.0, 8.0))
    api.settle()
    api.drain()
    assert api.store.milestone_recorded(api.sid, 'ms_route_side_entered') and len(api.director.calls) == 1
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
    pending = [g for g in gens(api) if g.status == 'awaiting_client']
    assert len(pending) == 1 and len(api.director.calls) == 2
    goal = api.world('set_goal', {'text': 'Cross to the far side without hurting the dragon.'}, api.snapshot()['revision'])
    assert goal.status_code == 202
    api.drain()
    assert len(api.director.calls) == 2  # coalesced: a continuation is already pending
    assert created['revision'] == 0 and len(gens(api)) == 2


# ---------------------------------------------------------------------------- supersession and coalescing

def test_seal_via_side_route_supersedes_pending_scene_and_late_readiness_never_activates(make):
    plan = d.bridge_far(d.pre('seal.owner', 'seal_plinth'), dialogue=[LINE_NOW, LINE_FAR])
    api = make([d.draft(plan, d.bridge_to_seal())])
    api.create()
    api.drain()
    [first] = gens(api)
    [old_scene] = scenes(api)
    assert first.status == 'awaiting_client' and old_scene.status == 'awaiting_client' and first.scene_id == old_scene.recipe.scene_id
    [prepared] = of_type(api, 'scene.prepared')
    assert prepared['payload'] == {'generation_id': first.generation_id, 'scene_id': old_scene.recipe.scene_id}
    assert prepared['scene_id'] == old_scene.recipe.scene_id and api.snapshot()['revision'] == 0  # preparing changes no world state
    side_route_seal(api)  # the player gets the seal while the browser is still preparing the bridge
    first = gen(api, first.generation_id)
    assert first.status == 'superseded'
    assert 'seal.owner' in first.superseded_reason and 'player_1' in first.superseded_reason
    assert scene(api, old_scene.recipe.scene_id).status == 'superseded'
    assert scene(api, old_scene.recipe.scene_id).recipe == old_scene.recipe  # status changes, the recipe never does
    sup = of_type(api, 'generation.superseded')
    assert [e['payload']['reason'] for e in sup] == [first.superseded_reason] and sup[0]['scene_id'] == old_scene.recipe.scene_id
    cancelled = [e['payload']['dialogue_id'] for e in of_type(api, 'dialogue.cancelled')]
    assert len(cancelled) == 2 and of_type(api, 'dialogue.ready') == []
    api.drain()  # exactly one fresh generation from the newest state
    assert len(gens(api)) == 2 and len(api.director.calls) == 2
    fresh = gens(api)[1]
    assert fresh.source_revision == api.snapshot()['revision'] and fresh.inherited_facts['seal.owner'] == 'player_1'
    assert fresh.parent_generation_id is None  # superseded proposals are never parents
    assert [p.generation_id for p in api.director.calls[1][0].superseded_plans] == [first.generation_id]
    revision = api.snapshot()['revision']
    late = ready(api, old_scene, command_id='cmd_late_ready')  # the old browser reports ready late
    assert late.status_code == 202 and late.json()['status'] == 'rejected' and late.json()['rejection']['code'] == 'UNAVAILABLE'
    assert late.json()['scene_id'] == old_scene.recipe.scene_id and api.snapshot()['revision'] == revision
    assert scene(api, old_scene.recipe.scene_id).status == 'superseded'
    assert all(e['payload']['generation_id'] != first.generation_id for e in of_type(api, 'scene.activated'))
    assert api.snapshot()['facts']['bridge.active'] is False
    assert [s.status for s in scenes(api)] == ['superseded', 'awaiting_client']  # the fresh recipe is unaffected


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
    [prepared] = scenes(api, 'awaiting_client')
    api.move_to(TERRACE_SPOT)
    api.settle()
    assert api.world('say', {'entity_id': 'dragon_1', 'text': 'Nice view.'}, api.snapshot()['revision']).status_code == 202
    api.interact(GATE_ID, 'inspect_gate_1', approach=False)
    api.drain()
    assert gen(api, pending.generation_id).status == 'awaiting_client'
    assert scene(api, prepared.recipe.scene_id).status == 'awaiting_client'
    assert of_type(api, 'generation.superseded')[-1]['generation_id'] != pending.generation_id
    assert len(api.director.calls) == 2
    assert ready(api, prepared).json()['status'] == 'accepted'
    assert gen(api, pending.generation_id).status == 'active' and scene(api, prepared.recipe.scene_id).status == 'active'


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


def test_unrenderable_selection_fails_the_generation_without_a_scene(make, monkeypatch):
    """prepare_scene is the last gate before the browser: a refusal is a safe system.error, nothing persists."""
    def refuse(candidate, *, generation_id, scene_id):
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


# ---------------------------------------------------------------------------- browser readiness and activation

def test_ready_activates_in_one_atomic_commit_and_duplicate_ready_does_nothing(make):
    api = make()
    prepared = awaiting(api)
    record = gens(api)[-1]
    scene_id = prepared.recipe.scene_id
    assert record.status == 'awaiting_client' and record.scene_id == scene_id
    selected = next(c for c in record.candidates if c.candidate_id == record.selection.selected_candidate_id)
    assert prepared.recipe.candidate_id == selected.candidate_id and prepared.recipe.spec == selected.scene_spec
    assert prepared.recipe.source_revision == selected.source_revision and prepared.recipe.entity_id == 'bridge_1'
    before = api.snapshot()
    assert before['scene_summaries'] == [{'scene_id': scene_id, 'generation_id': record.generation_id, 'status': 'awaiting_client'}]
    assert before['facts']['bridge.active'] is False
    cursor = last_event_id(api)
    receipt = ready(api, prepared)
    assert receipt.status_code == 202 and receipt.json()['status'] == 'accepted' and receipt.json()['scene_id'] == scene_id
    revision = before['revision'] + 1
    assert receipt.json()['revision'] == revision
    commit = api.events(cursor)
    assert {e['revision'] for e in commit} == {revision}
    assert [e['type'] for e in commit] == ACTIVATION
    assert commit[1]['payload'] == {'generation_id': record.generation_id, 'scene_id': scene_id}
    assert all(e['scene_id'] == scene_id for e in commit[1:])
    snap = api.snapshot()
    bridge = next(e for e in snap['entities'] if e['entity_id'] == 'bridge_1')
    assert bridge['status'] == 'active' and 'asset_id' not in bridge
    assert {r['region_id'] for r in snap['navigation']['regions'] if r['active']} >= {'bridge_deck', 'far_landing'}
    assert snap['active_objective']['objective_id'] == 'reach_far_landing'
    assert snap['active_generation_id'] == record.generation_id and snap['facts']['bridge.active'] is True
    assert snap['scene_summaries'] == [{'scene_id': scene_id, 'generation_id': record.generation_id, 'status': 'active'}]
    assert gen(api, record.generation_id).status == 'active' and scene(api, scene_id).status == 'active'
    assert scene(api, scene_id).recipe == prepared.recipe
    # Same command again: original receipt; a second, different "ready" (refresh, second tab): harmless duplicate.
    again = ready(api, prepared)
    assert again.status_code == 202 and again.json()['status'] == 'duplicate' and again.json()['revision'] == revision
    other = ready(api, prepared, command_id='cmd_ready_2')
    assert other.status_code == 202 and other.json()['status'] == 'duplicate'
    assert api.events(cursor) == commit and api.snapshot()['revision'] == revision
    assert [(r['command_id'], r['status']) for r in api.store.scene_results(api.sid, scene_id)] == [('cmd_ready_2', 'ready')]  # latest per client
    clash = ready(api, prepared, status='failed')
    assert clash.status_code == 409 and clash.json()['error']['code'] == 'COMMAND_ID_REUSED'


def test_failed_readiness_keeps_the_world_and_wrong_identity_is_refused(make):
    api = make()
    prepared = awaiting(api)
    record = gens(api)[-1]
    scene_id = prepared.recipe.scene_id
    before = api.snapshot()
    wrong = ready(api, prepared, generation_id='gen_999')
    assert wrong.status_code == 409 and wrong.json()['error']['code'] == 'SCENE_GENERATION_MISMATCH'
    missing = api.scene_result('scene_missing', record.generation_id)
    assert missing.status_code == 404 and missing.json()['error']['code'] == 'SCENE_NOT_FOUND'
    cursor = last_event_id(api)
    failed = ready(api, prepared, command_id='cmd_fail', status='failed', error_code='WEBGL_CONTEXT_LOST')
    assert failed.status_code == 202 and failed.json()['status'] == 'accepted'
    assert [e['type'] for e in api.events(cursor)] == ['command.committed', 'scene.failed']
    assert api.events(cursor)[1]['payload'] == {'generation_id': record.generation_id, 'scene_id': scene_id, 'code': 'WEBGL_CONTEXT_LOST'}
    assert scene(api, scene_id).status == 'failed' and scene(api, scene_id).error_code == 'WEBGL_CONTEXT_LOST'
    assert gen(api, record.generation_id).status == 'failed'
    snap = api.snapshot()
    assert snap['revision'] == before['revision'] and snap['entities'] == before['entities']
    assert snap['navigation'] == before['navigation'] and snap['facts']['bridge.active'] is False
    assert all(e['payload']['scene_id'] != scene_id for e in of_type(api, 'scene.activated'))
    late = ready(api, prepared, command_id='cmd_late_ready')
    assert late.status_code == 202 and late.json()['status'] == 'rejected' and late.json()['rejection']['code'] == 'UNAVAILABLE'
    assert api.snapshot()['facts']['bridge.active'] is False and scene(api, scene_id).status == 'failed'


def test_stale_ready_is_revalidated_under_the_lock(make):
    plan = d.bridge_far(d.pre('seal.owner', 'player_1'), d.pre('gate.open', True))
    api = make([rehearsal_drafts, d.draft(plan, d.bridge_to_seal())])
    prepared = awaiting(api)
    record = gens(api)[-1]
    # Simulate the race: the world changes before the engine's listener could reconcile it.
    api.runtime.commit_listeners.remove(api.engine.on_commit)
    api.interact(GATE_ID, TOGGLE_GATE)
    api.settle()
    api.runtime.commit_listeners.insert(0, api.engine.on_commit)
    assert api.snapshot()['facts']['gate.open'] is False and gen(api, record.generation_id).status == 'awaiting_client'
    revision = api.snapshot()['revision']
    response = ready(api, prepared)
    assert response.status_code == 202 and response.json()['status'] == 'rejected'
    assert response.json()['rejection']['code'] == 'UNAVAILABLE'
    stale = gen(api, record.generation_id)
    assert stale.status == 'superseded' and 'gate.open' in stale.superseded_reason
    assert scene(api, prepared.recipe.scene_id).status == 'superseded'
    assert api.snapshot()['facts']['bridge.active'] is False and api.snapshot()['revision'] == revision
    assert of_type(api, 'scene.activated')[-1]['payload']['scene_id'] is None  # only the initial prepared reuse ever activated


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


def test_dialogue_is_sent_only_after_activation_when_its_requirements_hold(make):
    plan = d.bridge_far(d.pre('seal.owner', 'player_1'), dialogue=[LINE_NOW, LINE_FAR])
    api = make([rehearsal_drafts, d.draft(plan, d.bridge_to_seal())])
    prepared = awaiting(api)
    assert of_type(api, 'dialogue.ready') == []  # nothing promises the unactivated bridge
    receipt = ready(api, prepared).json()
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
    assert scene(api, prepared.recipe.scene_id).status == 'active'  # its geometry stays in the world


# ---------------------------------------------------------------------------- judge interventions

def test_deaf_dragon_rejects_the_selected_sound_plan_and_reselects_the_bridge(make):
    api = make([d.draft(d.built_bell(), d.bridge_far())], demo=True)
    api.create()
    api.drain()
    [record] = gens(api)
    bell = next(c for c in record.candidates if c.scene_spec and c.scene_spec.template == 'bell')
    assert record.selection.selected_candidate_id == bell.candidate_id and record.status == 'awaiting_client'
    [bell_scene] = scenes(api, 'awaiting_client')
    assert bell_scene.recipe.spec.template == 'bell' and bell_scene.recipe.candidate_id == bell.candidate_id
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
    assert scene(api, bell_scene.recipe.scene_id).status == 'superseded'
    new_scene = scene(api, response.json()['scene_id'])
    assert new_scene.status == 'awaiting_client' and new_scene.recipe.candidate_id == bridge.candidate_id
    assert record.scene_id == new_scene.recipe.scene_id and new_scene.recipe.spec.template == 'bridge'
    assert len(of_type(api, 'selection.completed')) == 2
    assert [e['payload']['scene_id'] for e in of_type(api, 'scene.prepared')] == [bell_scene.recipe.scene_id, new_scene.recipe.scene_id]
    snap = api.snapshot()
    assert snap['facts']['dragon.can_hear'] is False
    duplicate = intervene(api, expected_revision=snap['revision'] - 1)
    assert duplicate.status_code == 202 and duplicate.json()['status'] == 'duplicate'
    obsolete = ready(api, bell_scene, command_id='cmd_bell_ready')  # the obsolete bell never activates
    assert obsolete.json()['status'] == 'rejected' and api.snapshot()['revision'] == snap['revision']
    assert ready(api, new_scene).json()['status'] == 'accepted'
    assert gen(api, record.generation_id).status == 'active' and len(api.director.calls) == 1


def test_irrelevant_intervention_keeps_the_winner(make):
    api = make(demo=True)
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    pending = gens(api)[-1]
    [prepared] = scenes(api, 'awaiting_client')
    response = intervene(api)
    assert response.status_code == 202 and response.json()['scene_id'] == prepared.recipe.scene_id
    after = gen(api, pending.generation_id)
    assert after.selection == pending.selection and after.status == 'awaiting_client'
    assert scene(api, prepared.recipe.scene_id).status == 'awaiting_client' and len(of_type(api, 'selection.completed')) == 2
    evidence = api.store.load_state(api.sid).evidence[-1]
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
    assert INTERVENTION_FACTS == ('dragon.can_hear',)


# ---------------------------------------------------------------------------- replays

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
    assert api.store.session_label(replay_sid) == f'replay_of:{api.sid}/{pending.generation_id}'
    api.drain()
    assert api.events() == original_events and api.snapshot() == original_snap
    replay = Api(client=api.client, clock=api.clock, sid=replay_sid)
    snap = replay.snapshot()
    assert snap['branch_id'] != original_snap['branch_id'] and snap['facts']['dragon.can_hear'] is False
    assert snap['player']['inventory'] == ['seal_1']
    [record] = replay.store.list_generations(replay_sid)
    assert record.trigger.kind == 'replay' and record.branch_id == snap['branch_id']
    assert [c.candidate_id for c in record.candidates] == [c.candidate_id for c in pending.candidates]
    assert record.selection.selected_candidate_id == pending.selection.selected_candidate_id  # bridge does not need hearing
    assert len(api.director.calls) == 2  # stored candidates re-validated, no new Director call
    # A replay of the initial bell plan with a deaf dragon has nothing feasible: one fresh Director call.
    response = api.client.post(f'{api.base}/replays', json={**body, 'command_id': 'cmd_replay_2', 'generation_id': initial.generation_id})
    second = response.json()['session_id']
    api.drain()
    records = api.store.list_generations(second)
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
        assert ready(api, prepared).json()['status'] == 'accepted'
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
        assert [g.status for g in gens(api)] == ['superseded', 'awaiting_client'] and len(scenes(api, 'awaiting_client')) == 1
