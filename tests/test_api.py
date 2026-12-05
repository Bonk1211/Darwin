"""Phase 3: persistence, HTTP API and SSE. Temp SQLite + FakeClock; no sleeps (settling is driven by tick())."""
import asyncio
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.contracts import FixtureBundle, SetGoalCommand
from app.director import OpenAIDirector
from app.export_contracts import ROOT
from app.main import create_app
from app.navigation import PLAYER_RADIUS_M
from app.scenario import BELL_ID, GATE_ID, PICKUP_SEAL, RING_BELL, SEAL_ID, TOGGLE_GATE, initial_state
from app.store import CommandIdReused, EventDraft, RevisionConflict, Store

from conftest import Api, build_app


def types(events):
    return [e['type'] for e in events]


def outcome_kinds(events):
    return [e['payload']['kind'] for e in events if e['type'] == 'outcome.committed']


def milestone_ids(events):
    return [e['payload']['milestone_id'] for e in events if e['type'] == 'milestone.recorded']


def facts(api: Api) -> dict:
    return api.snapshot()['facts']


def assert_milestones_point_at_outcomes(events):
    by_id = {e['event_id']: e for e in events}
    for event in events:
        if event['type'] == 'milestone.recorded':
            sources = event['payload']['source_event_ids']
            assert len(sources) == 1 and sources[0] < event['event_id']
            source = by_id[sources[0]]
            assert source['type'] == 'outcome.committed' and source['payload']['kind'] == event['payload']['kind']


# ------------------------------------------------------------------ health and sessions

def test_health_reports_real_status_without_secrets(api):
    assert api.client.get('/api/v1/health').json() == {
        'status': 'ok', 'contract_version': 3, 'renderer': 'threejs', 'demo_tools_enabled': False,
        'director_status': 'not_configured'}
    health = api.client.get('/api/v1/health').json()
    assert not {'builder_status', 'worker_state', 'build_status'} & set(health)


def test_health_director_configured_never_leaks_key(settings, clock):
    director = OpenAIDirector(api_key='sk-test-secret', model='model-under-test', client=object())
    with TestClient(build_app(settings, clock, director)) as client:
        response = client.get('/api/v1/health')
    assert response.json()['director_status'] == 'configured'
    assert 'sk-test-secret' not in response.text


def test_session_creation_is_durable_and_idempotent(api):
    created = api.create('cmd_create')
    assert created['revision'] == 0 and created['last_event_id'] == 0 and created['contract_version'] == 3
    assert created['player']['position'] == [4.5, 0.0, 2.5] and created['player']['region_id'] == 'courtyard'
    again = api.client.post('/api/v1/sessions', json={'command_id': 'cmd_create', 'seed': 'dragon_demo'})
    assert again.status_code == 201 and again.json()['session_id'] == created['session_id']
    other = api.client.post('/api/v1/sessions', json={'command_id': 'cmd_other', 'seed': 'dragon_demo'})
    assert other.json()['session_id'] != created['session_id']
    assert api.store.session_ids() == [created['session_id'], other.json()['session_id']]


def test_session_command_id_with_different_body_is_409(api, clock):
    api.store.create_session('cmd_taken', 'different-body-hash', initial_state('s_pre', 'b_pre', clock.now()))
    response = api.client.post('/api/v1/sessions', json={'command_id': 'cmd_taken', 'seed': 'dragon_demo'})
    assert response.status_code == 409 and response.json()['error']['code'] == 'COMMAND_ID_REUSED'
    with pytest.raises(CommandIdReused):
        api.store.create_session('cmd_taken', 'yet-another-hash', initial_state('s_x', 'b_x', clock.now()))


def test_unknown_ids_are_404(api):
    api.create()
    assert api.client.get('/api/v1/sessions/missing').json()['error']['code'] == 'SESSION_NOT_FOUND'
    assert api.client.get(f'{api.base}/generations/nope').status_code == 404
    assert api.client.get(f'{api.base}/scenes/nope').json()['error']['code'] == 'SCENE_NOT_FOUND'
    assert api.client.get(f'{api.base}/jobs/nope').status_code == 404  # contract v2 route removed
    assert api.client.get('/api/v1/sessions/missing/events').status_code == 404
    body = {'command_id': 'c1', 'input_seq': 1, 'type': 'stop', 'payload': {}}
    assert api.client.post('/api/v1/sessions/missing/commands', json=body).status_code == 404


def test_invalid_requests_have_shared_error_envelope(api):
    api.create()
    response = api.post({'command_id': 'bad', 'expected_revision': 0, 'type': 'set_goal', 'payload': {'text': 'x' * 1001}})
    assert response.status_code == 422 and response.json()['error']['code'] == 'INVALID_REQUEST'
    assert 'x' * 1001 not in response.text
    legacy = api.post({'command_id': 'old', 'expected_revision': 0, 'type': 'move', 'payload': {'destination_cell': [1, 1]}})
    assert legacy.status_code == 422


# ------------------------------------------------------------------ commands, settling and events

def test_move_to_settles_at_destination_with_region_outcome(api):
    api.create()
    receipt = api.move_to((6.5, 0.75, 7.5))
    assert receipt['status'] == 'accepted' and receipt['revision'] == 0 and receipt['rejection'] is None
    assert receipt['movement']['mode'] == 'route' and receipt['movement_seq'] == 1
    assert api.events() == []  # motion alone: receipt only, no events
    api.settle()
    snap = api.snapshot()
    assert snap['player']['position'] == [6.5, 0.75, 7.5] and snap['player']['region_id'] == 'main_stairs'
    assert snap['movement'] is None and snap['revision'] == 1 and snap['facts']['player.region'] == 'main_stairs'
    events = api.events()
    assert types(events) == ['outcome.committed', 'world.changed']
    assert events[0]['payload'] == {'kind': 'region_entered', 'entity_id': 'player_1', 'region_id': 'main_stairs',
                                    'detail': 'player_1 entered main_stairs.'}
    assert all(e['command_id'] == receipt['command_id'] for e in events)
    assert events[1]['payload'] == {'revision': 1} and snap['last_event_id'] == events[-1]['event_id']


def test_snapshot_catches_up_without_scheduler_and_cursor_is_consistent(api):
    api.create()
    api.move_to((6.5, 0.75, 7.5))
    api.clock.advance(30)  # no tick(): the snapshot read itself commits what is due
    snap = api.snapshot()
    events = api.events()
    assert snap['player']['position'] == [6.5, 0.75, 7.5]
    assert snap['last_event_id'] == events[-1]['event_id'] == api.store.last_event_id(api.sid)
    assert snap['revision'] == max(e['revision'] for e in events)


def test_snapshot_mid_motion_is_integrated_but_not_committed(api):
    api.create()
    api.move_to((1.5, 0.0, 1.5))
    api.clock.advance(0.5)
    snap = api.snapshot()
    assert snap['movement'] is not None and snap['player']['position'] != [4.5, 0.0, 2.5]
    assert api.store.load_state(api.sid).player_position == (4.5, 0.0, 2.5)  # presentation only, nothing due yet


def test_interact_gate_with_approach_commits_events_in_order(api):
    api.create()
    seen = []

    async def listener(info):
        seen.append(info)

    api.app.state.commit_listeners.append(listener)
    receipt = api.interact(GATE_ID, TOGGLE_GATE)
    assert receipt['status'] == 'accepted' and receipt['movement']['pending_interaction'] == {
        'entity_id': GATE_ID, 'interaction_id': TOGGLE_GATE}
    api.settle()
    events = api.events()
    assert types(events) == ['command.committed', 'outcome.committed', 'milestone.recorded', 'world.changed']
    assert {e['command_id'] for e in events} == {receipt['command_id']}
    assert events[1]['payload']['kind'] == 'gate_opened'
    assert events[2]['payload'] == {'milestone_id': 'ms_gate_opened', 'kind': 'gate_opened', 'source_event_ids': [events[1]['event_id']]}
    assert events[3]['payload'] == {'revision': 1} and all(e['revision'] == 1 for e in events)
    assert facts(api)['gate.open'] is True
    settle_infos = [i for i in seen if i.reason == 'settle' and i.events]
    assert len(settle_infos) == 1 and settle_infos[0].milestone_ids == ['ms_gate_opened']
    assert [e.event_id for e in settle_infos[0].events] == [e['event_id'] for e in events]
    assert [i.reason for i in seen if i.reason == 'command'] == ['command']
    assert api.store.milestone_recorded(api.sid, 'ms_gate_opened')


def test_in_reach_interact_commits_immediately(api):
    api.create()
    api.move_to((1.5, 0.0, 4.5))
    api.settle()
    receipt = api.interact(GATE_ID, TOGGLE_GATE, approach=False)
    assert receipt['status'] == 'accepted' and receipt['revision'] == 1 and receipt['movement'] is None
    assert types(api.events()) == ['command.committed', 'outcome.committed', 'milestone.recorded', 'world.changed']


def test_out_of_reach_without_approach_is_a_rejected_receipt(api):
    api.create()
    receipt = api.interact(GATE_ID, TOGGLE_GATE, approach=False)
    assert receipt['status'] == 'rejected' and receipt['rejection']['code'] == 'OUT_OF_REACH'
    events = api.events()
    assert types(events) == ['command.rejected']
    assert events[0]['payload'] == {'command_id': receipt['command_id'], **receipt['rejection']}


def test_duplicate_command_has_one_effect_and_one_seal(api):
    api.create()
    api.interact(BELL_ID, RING_BELL)
    api.settle()
    original = api.interact(SEAL_ID, PICKUP_SEAL, command_id='cmd_pickup')
    body = {'command_id': 'cmd_pickup', 'input_seq': api.seq, 'type': 'interact',
            'payload': {'entity_id': SEAL_ID, 'interaction_id': PICKUP_SEAL, 'approach': True}}
    events_before = len(api.events())
    duplicate = api.post(body)
    assert duplicate.status_code == 202 and duplicate.json() == {**original, 'status': 'duplicate'}
    assert len(api.events()) == events_before  # no new effect, no new event
    api.settle()
    again = api.post(body)
    assert again.json() == {**original, 'status': 'duplicate'}  # replays the original receipt's data
    assert api.snapshot()['player']['inventory'] == [SEAL_ID]
    assert outcome_kinds(api.events()).count('seal_collected') == 1
    second = api.interact(SEAL_ID, PICKUP_SEAL)  # a new command ID: rules reject a second pickup
    assert second['status'] == 'rejected' and second['rejection']['code'] == 'UNAVAILABLE'
    assert api.snapshot()['player']['inventory'] == [SEAL_ID]


def test_command_id_reuse_with_different_body_is_409(api):
    api.create()
    api.move_to((6.5, 0.75, 7.5), command_id='cmd_same')
    response = api.post({'command_id': 'cmd_same', 'input_seq': api.seq + 1, 'type': 'move_to',
                         'payload': {'destination': [4.5, 0.0, 2.5]}})
    assert response.status_code == 409 and response.json()['error']['code'] == 'COMMAND_ID_REUSED'
    goal = api.world('set_goal', {'text': 'x'}, 0, command_id='cmd_same')
    assert goal.status_code == 409 and goal.json()['error']['code'] == 'COMMAND_ID_REUSED'


def test_stale_input_seq_is_rejected_with_event(api):
    api.create()
    api.move_to((6.5, 0.75, 7.5), seq=5)
    stale = api.move_to((4.5, 0.0, 2.5), seq=3)
    assert stale['status'] == 'rejected' and stale['rejection']['code'] == 'STALE_INPUT'
    assert stale['movement']['command_id'] == api.receipts[0]['command_id']  # the accepted route continues
    events = api.events()
    assert types(events) == ['command.rejected'] and events[0]['payload']['code'] == 'STALE_INPUT'
    assert api.snapshot()['last_input_seq'] == 5


def test_set_goal_checks_revision_and_stores_stated_evidence(api):
    api.create()
    api.interact(GATE_ID, TOGGLE_GATE)
    api.settle()  # revision 1
    stale = api.world('set_goal', {'text': 'Get the seal.'}, 0)
    assert stale.status_code == 409
    assert stale.json()['error'] == {'code': 'STALE_REVISION', 'message': 'Refresh the world snapshot.', 'retryable': True,
                                     'current_revision': 1}
    first = api.world('set_goal', {'text': 'Get the seal.'}, 1)
    assert first.status_code == 202 and first.json()['status'] == 'accepted' and first.json()['revision'] == 2
    second = api.world('set_goal', {'text': 'Do not hurt the dragon.'}, 2)
    assert second.json()['revision'] == 3
    snap = api.snapshot()
    events = api.events()
    goal_ids = (first.json()['command_id'], second.json()['command_id'])
    goal_events = [e for e in events if e['type'] == 'command.committed' and e['command_id'] in goal_ids]
    assert [(e['kind'], e['text'], e['superseded']) for e in snap['evidence']] == [
        ('stated', 'Get the seal.', True), ('stated', 'Do not hurt the dragon.', False)]
    assert [e['source_event_id'] for e in snap['evidence']] == [e['event_id'] for e in goal_events]
    assert types(events)[-2:] == ['command.committed', 'world.changed'] and events[-1]['payload'] == {'revision': 3}
    assert snap['facts']['gate.open'] is True  # stated intent never changes facts


def test_say_is_recorded_without_world_effect(api):
    api.create()
    said = api.world('say', {'entity_id': 'dragon_1', 'text': 'Hello?'}, 0)
    assert said.status_code == 202 and said.json()['status'] == 'accepted' and said.json()['revision'] == 0
    unknown = api.world('say', {'entity_id': 'ghost', 'text': 'Hello?'}, 0)
    assert unknown.json()['status'] == 'rejected' and unknown.json()['rejection']['code'] == 'INVALID_TARGET'
    assert types(api.events()) == ['command.committed', 'command.rejected']
    assert api.snapshot()['revision'] == 0


def test_new_input_replaces_scheduled_settle(api):
    api.create()
    api.move_to((6.5, 0.75, 7.5))
    first_due = api.runtime.next_due(api.sid)
    api.clock.advance(0.5)
    api.send('stop', {})
    assert api.runtime.next_due(api.sid) is None  # timer cancelled, nothing left to settle
    api.move_to((1.5, 0.0, 1.5))
    assert api.runtime.next_due(api.sid) not in (None, first_due)
    api.settle()
    assert api.snapshot()['player']['position'] == [1.5, 0.0, 1.5]


# ------------------------------------------------------------------ Member 1 recipes through HTTP

def test_recipe_guarded_approach_is_blocked_and_dragon_alerts_then_calms(api):
    api.create()
    assert api.move_to((11.5, 2.0, 12.5))['rejection']['code'] == 'UNREACHABLE'
    assert api.interact(SEAL_ID, PICKUP_SEAL)['rejection']['code'] == 'UNREACHABLE'
    assert api.move_to((6.5, 1.75, 9.5))['status'] == 'accepted'
    api.settle()
    assert facts(api)['dragon.alert'] is True
    events = api.events()
    assert outcome_kinds(events).count('dragon_alerted') == 1 and 'ms_dragon_alerted' in milestone_ids(events)
    api.move_input((0.0, 1.0))
    api.wait(1.0)
    snap = api.snapshot()
    assert snap['player']['position'][2] <= 10 - PLAYER_RADIUS_M + 1e-9 and snap['movement'] is None
    api.move_to((4.5, 0.0, 2.5))
    api.settle()
    events = api.events()
    snap = api.snapshot()
    assert snap['facts']['dragon.alert'] is False and outcome_kinds(events).count('dragon_calmed') == 1
    assert outcome_kinds(events).count('dragon_alerted') == 1
    assert snap['player']['inventory'] == [] and snap['facts']['seal.owner'] == 'seal_plinth'
    assert_milestones_point_at_outcomes(events)


def test_recipe_bell_distraction_then_pickup(api):
    api.create()
    assert api.interact(BELL_ID, RING_BELL)['movement']['pending_interaction']['interaction_id'] == RING_BELL
    api.settle()
    snap = api.snapshot()
    assert snap['facts']['dragon.distracted'] is True
    assert next(b for b in snap['navigation']['barriers'] if b['barrier_id'] == 'guard_edge')['open'] is True
    assert api.interact(SEAL_ID, PICKUP_SEAL)['status'] == 'accepted'
    api.settle()
    snap = api.snapshot()
    events = api.events()
    assert snap['player']['inventory'] == [SEAL_ID] and snap['facts']['seal.owner'] == 'player_1'
    assert snap['active_objective'] is None and snap['facts']['route.side_entered'] is False
    kinds = outcome_kinds(events)
    assert kinds.count('dragon_distracted') == 1 and kinds.count('seal_collected') == 1 and 'dragon_alerted' not in kinds
    assert [e['payload']['objective_id'] for e in events if e['type'] == 'objective.completed'] == ['retrieve_seal']
    assert milestone_ids(events) == ['ms_dragon_distracted', 'ms_seal_collected', 'ms_objective_retrieve_seal']
    assert_milestones_point_at_outcomes(events)


def test_recipe_gate_bypass_keeps_dragon_alive_and_undistracted(api):
    api.create()
    api.interact(GATE_ID, TOGGLE_GATE)
    api.settle()
    api.interact(SEAL_ID, PICKUP_SEAL)
    api.settle()
    snap = api.snapshot()
    events = api.events()
    f = snap['facts']
    assert snap['player']['inventory'] == [SEAL_ID] and f['seal.owner'] == 'player_1'
    assert f['gate.open'] is True and f['dragon.alive'] is True and f['dragon.distracted'] is False
    assert f['route.side_entered'] is True
    regions = [e['payload']['region_id'] for e in events if e['type'] == 'outcome.committed'
               and e['payload']['kind'] in ('region_entered', 'route_side_entered')]
    assert regions == ['side_ramp', 'side_landing', 'seal_terrace']
    assert 'dragon_alerted' not in outcome_kinds(events)
    assert milestone_ids(events) == ['ms_gate_opened', 'ms_route_side_entered', 'ms_seal_collected', 'ms_objective_retrieve_seal']
    assert_milestones_point_at_outcomes(events)
    # Event IDs are contiguous, revisions never decrease and every world change is announced once.
    assert [e['event_id'] for e in events] == list(range(1, len(events) + 1))
    assert [e['revision'] for e in events] == sorted(e['revision'] for e in events)
    assert [e['payload']['revision'] for e in events if e['type'] == 'world.changed'] == list(range(1, snap['revision'] + 1))


# ------------------------------------------------------------------ SSE

def parse(frame: str) -> dict:
    lines = frame.rstrip('\n').split('\n')
    assert lines[0].startswith('id: ') and lines[1] == 'event: engine_event' and lines[2].startswith('data: ')
    data = json.loads(lines[2][len('data: '):])
    assert int(lines[0][4:]) == data['event_id'] and frame.endswith('\n\n')
    return data


async def pull(agen, count: int, *, timeout: float = 2.0) -> list[dict]:
    """Next `count` event frames (heartbeat comments skipped) within an overall `timeout`."""
    out = []
    deadline = asyncio.get_running_loop().time() + timeout
    while len(out) < count:
        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError
        frame = await asyncio.wait_for(agen.__anext__(), remaining)
        if frame.startswith(':'):
            assert frame == ': heartbeat\n\n'
            continue
        out.append(parse(frame))
    return out


def gate_events(api: Api) -> list[dict]:
    api.create()
    api.interact(GATE_ID, TOGGLE_GATE)
    api.settle()
    events = api.events()
    assert len(events) == 4
    return events


def goal(api: Api, text: str, revision: int) -> SetGoalCommand:
    api.n += 1
    return SetGoalCommand(command_id=f'cmd_goal_{api.n}', expected_revision=revision, type='set_goal', payload={'text': text})


def inject_event(api: Api, code: str = 'RACE', count: int = 1) -> None:
    state = api.store.load_state(api.sid)
    drafts = [EventDraft('system.error', {'code': code, 'message': 'Injected test event.'}) for _ in range(count)]
    api.runtime.commit(api.sid, state, None, drafts, reason='test', now=api.clock.now())


def test_sse_replays_after_cursor_then_streams_live_without_gap(api):
    events = gate_events(api)
    runtime = api.runtime

    async def scenario():
        agen = runtime.stream(api.sid, 1)
        replay = await pull(agen, 3)
        assert runtime.broker.count(api.sid) == 1
        await runtime.handle_command(api.sid, goal(api, 'live goal', 1))
        live = await pull(agen, 2)
        await agen.aclose()
        return replay, live

    replay, live = api.run(scenario)
    assert replay == events[1:]
    assert types(live) == ['command.committed', 'world.changed'] and [e['event_id'] for e in live] == [5, 6]
    assert runtime.broker.count(api.sid) == 0  # closing the stream unsubscribes


@pytest.mark.parametrize('when', ['before_backlog_read', 'after_backlog_read'])
def test_sse_commit_racing_the_backlog_read_is_delivered_exactly_once(api, when):
    gate_events(api)
    store = api.store
    original = store.events_after
    calls = []

    def racing_events_after(session_id, cursor, limit=500):
        calls.append(cursor)
        if len(calls) == 1 and when == 'before_backlog_read':
            inject_event(api)  # committed after subscribe, before the read: in backlog AND queue
        page = original(session_id, cursor, limit)
        if len(calls) == 1 and when == 'after_backlog_read':
            inject_event(api)  # committed after the read: only in the live queue
        return page

    store.events_after = racing_events_after

    async def scenario():
        agen = api.runtime.stream(api.sid, 0)
        got = await pull(agen, 5)
        try:
            extra = await pull(agen, 1, timeout=0.3)
        except TimeoutError:
            extra = []
        await agen.aclose()
        return got, extra

    try:
        got, extra = api.run(scenario)
    finally:
        store.events_after = original
    assert [e['event_id'] for e in got] == [1, 2, 3, 4, 5] and got[-1]['payload']['code'] == 'RACE'
    assert extra == []  # never delivered twice


def test_sse_stream_ends_on_disconnect_and_on_overflow(api, settings):
    gate_events(api)
    runtime = api.runtime

    async def disconnect():
        async def gone():
            return True
        frames = [frame async for frame in runtime.stream(api.sid, 4, gone)]  # ends at the first heartbeat check
        return frames, runtime.broker.count(api.sid)

    assert api.run(disconnect) == ([], 0)

    async def overflow():
        agen = runtime.stream(api.sid, 4)
        first = asyncio.ensure_future(agen.__anext__())
        await asyncio.sleep(0)  # let the generator subscribe and drain its (empty) backlog
        assert runtime.broker.count(api.sid) == 1
        inject_event(api, 'FLOOD', settings.sse_queue_size + 5)
        with pytest.raises(StopAsyncIteration):
            await first  # closed for falling behind; the client resumes from its cursor
        return runtime.broker.count(api.sid)

    assert api.run(overflow) == 0


def test_sse_http_cursor_validation(api):
    gate_events(api)
    path = f'{api.base}/events'
    assert api.client.get(f'{path}?after=5').json()['error']['code'] == 'SNAPSHOT_REQUIRED'
    assert api.client.get(path, headers={'Last-Event-ID': '5'}).status_code == 409
    assert api.client.get(path, headers={'Last-Event-ID': 'bad'}).status_code == 422
    assert api.client.get(f'{path}?after=-1').status_code == 422


def test_sse_subscribers_are_bounded(api, settings):
    gate_events(api)
    subs = [api.runtime.broker.subscribe(api.sid) for _ in range(settings.sse_max_subscribers)]
    response = api.client.get(f'{api.base}/events?after=4')
    assert response.status_code == 429 and response.json()['error']['code'] == 'TOO_MANY_STREAMS'
    for sub in subs:
        api.runtime.broker.unsubscribe(sub)


# ------------------------------------------------------------------ restart recovery and the store

def fixture_bundle() -> FixtureBundle:
    return FixtureBundle.model_validate_json((ROOT / 'contracts/fixtures/demo.json').read_text())


def save_awaiting_scene(api):
    """Store the fixture's awaiting_client continuation and its immutable recipe in this session."""
    bundle = fixture_bundle()
    record, scene = bundle.generations[1], bundle.scenes[0]
    api.store.save_generation(api.sid, record)
    api.store.save_scene(api.sid, scene)
    return record, scene


def test_restart_restores_state_and_events_and_keeps_awaiting_scenes(settings, clock):
    with TestClient(build_app(settings, clock)) as client:
        api = Api(client=client, clock=clock)
        api.create()
        api.interact(GATE_ID, TOGGLE_GATE)
        api.settle()
        api.move_to((1.5, 1.0, 8.0))  # still walking when the server stops
        before = api.snapshot()
        events_before = api.events()
        _, scene = save_awaiting_scene(api)
        sid = api.sid
    clock.advance(30)
    with TestClient(build_app(settings, clock)) as client:
        api = Api(client=client, clock=clock, sid=sid)
        assert api.runtime.next_due(sid) is not None  # settle timer re-armed from the stored movement
        events = api.events()
        assert events[:len(events_before)] == events_before
        assert not [e for e in events[len(events_before):] if e['type'].startswith('scene.')]  # nothing guessed on restart
        stored = client.get(f'{api.base}/scenes/{scene.recipe.scene_id}').json()
        assert stored == scene.model_dump(mode='json') and stored['status'] == 'awaiting_client'  # never guessed ready
        snap = api.snapshot()
        assert snap['facts']['gate.open'] is True and snap['revision'] > before['revision']  # crossing committed on catch-up
        assert snap['player']['position'] == [1.5, 1.0, 8.0] and snap['player']['region_id'] == 'side_ramp'
        assert snap['last_input_seq'] == before['last_input_seq']
        assert snap['scene_summaries'] == [{'scene_id': scene.recipe.scene_id, 'generation_id': scene.recipe.generation_id,
                                            'status': 'awaiting_client'}]
        final_events = api.events()
    with TestClient(build_app(settings, clock)) as client:  # a further restart adds nothing
        api = Api(client=client, clock=clock, sid=sid)
        assert api.events() == final_events
        assert api.snapshot()['last_event_id'] == final_events[-1]['event_id']


def test_contract_v2_store_is_refused_not_migrated(settings, clock):
    import sqlite3
    from app.store import StoreError
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    conn.execute('CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    conn.execute("INSERT INTO meta VALUES ('schema_version', '1')")
    conn.commit()
    conn.close()
    with pytest.raises(StoreError) as info:
        Store(settings.db_path)
    assert 'DARWIN_DB_PATH' in str(info.value)


def test_store_rejects_stale_commit_and_rolls_back(settings, clock):
    settings.db_path.parent.mkdir(parents=True)
    store = Store(settings.db_path)
    state = initial_state('s_1', 'b_1', clock.now())
    store.create_session('cmd_c', 'hash', state)
    good = EventDraft('system.error', {'code': 'X', 'message': 'y'})
    with pytest.raises(RevisionConflict):
        store.commit('s_1', 5, state, [good], timestamp=clock.now())
    with pytest.raises(Exception):
        store.commit('s_1', 0, state.model_copy(update={'revision': 1}),
                     [good, EventDraft('world.changed', {'revision': 'not-a-number'})], timestamp=clock.now())
    assert store.last_event_id('s_1') == 0 and store.load_state('s_1').revision == 0  # nothing partial persisted
    assert store.record_milestone('s_1', 'ms_x', 'gate_opened', 1) is True
    assert store.record_milestone('s_1', 'ms_x', 'gate_opened', 2) is False
    store.close()
    reopened = Store(settings.db_path)  # schema creation is idempotent
    assert reopened.session_ids() == ['s_1']
    reopened.close()


# ------------------------------------------------------------------ demo tools gate, scene readiness and legacy routes

@pytest.mark.parametrize('enabled', [False, True])
def test_judge_gate_is_backend_controlled(settings, clock, enabled):
    with TestClient(build_app(replace(settings, demo_tools_enabled=enabled), clock)) as client:
        api = Api(client=client, clock=clock)
        api.create()
        body = {'command_id': 'cmd_judge', 'fact_key': 'dragon.can_hear', 'value': False}
        intervention = client.post(f'{api.base}/interventions', json={**body, 'expected_revision': 0})
        replay = client.post(f'{api.base}/replays', json={**body, 'generation_id': 'gen_1'})
        assert client.get('/api/v1/health').json()['demo_tools_enabled'] is enabled
        if not enabled:
            assert intervention.status_code == replay.status_code == 403
            assert intervention.json()['error']['code'] == replay.json()['error']['code'] == 'DEMO_TOOLS_DISABLED'
            # Forbidden regardless of anything else: bad body, unknown session.
            assert client.post(f'{api.base}/interventions', json={'nonsense': True}).status_code == 403
            assert client.post('/api/v1/sessions/missing/replays', json={}).status_code == 403
        else:  # enabled: real handlers (nothing pending to revalidate, no such generation to replay)
            assert intervention.status_code == 409 and intervention.json()['error']['code'] == 'NO_PENDING_GENERATION'
            assert replay.status_code == 404 and replay.json()['error']['code'] == 'GENERATION_NOT_FOUND'
            assert client.post('/api/v1/sessions/missing/interventions', json={**body, 'expected_revision': 0}).status_code == 404


def test_invalid_demo_tools_setting_refuses_to_start(monkeypatch):
    monkeypatch.setenv('DARWIN_DEMO_TOOLS_ENABLED', 'yes')
    with pytest.raises(ValueError):
        create_app()


def test_scene_readiness_is_never_faked_and_v2_bodies_are_rejected(api):
    api.create()
    record, scene = save_awaiting_scene(api)
    scene_id = scene.recipe.scene_id
    good = {'command_id': 'cmd_ready', 'client_id': 'client_1', 'generation_id': record.generation_id, 'status': 'ready', 'error_code': None}
    v2 = {'command_id': 'cmd_loaded', 'client_id': 'client_1', 'asset_id': 'asset_1', 'status': 'loaded', 'error_code': None}
    for bad in (v2, {**good, 'status': 'loaded'}, {**good, 'error_code': 'RENDER_FAILED'}, {**good, 'status': 'failed'},
                {**good, 'status': 'failed', 'error_code': 'MADE_UP'}, {**good, 'asset_id': 'asset_1'}):
        response = api.client.post(f'{api.base}/scenes/{scene_id}/client-result', json=bad)
        assert response.status_code == 422 and response.json()['error']['code'] == 'INVALID_REQUEST'
        assert 'contract v3' in response.json()['error']['message']
    assert api.client.post(f'{api.base}/jobs/job_x/client-result', json=v2).status_code == 404  # v2 route is gone
    assert api.client.post(f'{api.base}/scenes/scene_x/client-result', json=good).json()['error']['code'] == 'SCENE_NOT_FOUND'
    assert api.store.get_scene(api.sid, scene_id).status == 'awaiting_client' and api.events() == []
    # The fixture scene belongs to a different branch than this session: readiness can never activate it.
    response = api.client.post(f'{api.base}/scenes/{scene_id}/client-result', json=good)
    assert response.status_code == 202 and response.json()['status'] == 'rejected'
    assert api.snapshot()['facts']['bridge.active'] is False and api.store.get_scene(api.sid, scene_id).status == 'superseded'


def test_generation_and_scene_reads_come_from_the_store(api):
    bundle = fixture_bundle()
    api.create()
    record = bundle.generations[0]
    api.store.save_generation(api.sid, record)
    _, scene = save_awaiting_scene(api)
    assert api.client.get(f'{api.base}/generations/{record.generation_id}').json() == record.model_dump(mode='json')
    assert api.client.get(f'{api.base}/scenes/{scene.recipe.scene_id}').json() == scene.model_dump(mode='json')
    summaries = api.snapshot()['generation_summaries']
    assert summaries == [{'generation_id': g.generation_id, 'parent_generation_id': g.parent_generation_id, 'status': g.status,
                          'selected_candidate_id': g.selection.selected_candidate_id if g.selection else None}
                         for g in bundle.generations]


def test_legacy_asset_routes_are_removed(api):
    api.create()
    for path in ('/assets/asset_bridge_1.glb', '/assets/audio_1.mp3', '/assets/..%2Fdarwin.sqlite3.glb'):
        response = api.client.get(path)
        assert response.status_code == 404, path
        assert b'SQLite' not in response.content


def test_openapi_exports_all_handoffs(api):
    schema = api.client.get('/openapi.json').json()
    assert '/api/v1/sessions/{session_id}/commands' in schema['paths']
    assert '/api/v1/sessions/{session_id}/scenes/{scene_id}/client-result' in schema['paths']
    assert '/api/v1/sessions/{session_id}/scenes/{scene_id}' in schema['paths']
    assert not [p for p in schema['paths'] if '/jobs' in p or p.startswith('/assets')]
    assert {'SceneRecord', 'SceneClientResult', 'SceneRecipe'} <= set(schema['components']['schemas'])
    assert 'JobRecord' not in schema['components']['schemas'] and 'ClientAssetResult' not in schema['components']['schemas']
    assert 'WorldSnapshot' in schema['components']['schemas']
    assert 'director_status' in schema['components']['schemas']['HealthResponse']['properties']
    for path in schema['paths'].values():
        for operation in path.values():
            assert operation['responses']['422']['description'] == 'Request validation failed.'
