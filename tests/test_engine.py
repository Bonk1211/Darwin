"""Phase 4 orchestration: triggers, Director/Darwin pipeline, supersession, the serial build queue,
asset publication, client readiness, activation, dialogue, judge tools and recovery.

FakeClock + FakeDirector (scripted drafts, labelled FAKE) + FakeBuilder (writes a tiny valid GLB).
No sleeps: engine work runs only inside `api.drain()`; a build that must stay in flight runs in a
background drain while the test drives the session over HTTP.
"""
import asyncio
from collections import deque
from contextlib import ExitStack
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import assets
from app.director import DirectorError, FakeDirector, rehearsal_drafts
from app.engine import INTERVENTION_FACTS
from app.scenario import GATE_ID, PICKUP_SEAL, SEAL_ID, TOGGLE_GATE

import drafts as d
from conftest import Api, DeadlineSwitch, FakeBuilder, build_app, check_glb, glb_bytes

FAR_LANDING = (18.5, 2.0, 12.5)
TERRACE_SPOT = (5.5, 2.0, 14.5)
LINE_NOW = {'speaker_id': 'dragon_1', 'text': 'The dragon eyes the fresh planks.', 'requires': []}
LINE_FAR = {'speaker_id': 'dragon_1', 'text': 'Across already? Clever.', 'requires': [d.FAR]}


# ---------------------------------------------------------------------------- harness

@pytest.fixture
def make(settings, clock):
    stack = ExitStack()

    def factory(script=(), *, builder_script=(), responder=rehearsal_drafts, demo=False, hold=False, director=None, **overrides):
        cfg = replace(settings, demo_tools_enabled=demo, **overrides)
        director = director or FakeDirector(script, responder=responder)
        switch = DeadlineSwitch()
        builder = FakeBuilder(cfg.build_dir, builder_script, switch=switch)
        client = stack.enter_context(TestClient(build_app(cfg, clock, director=director, builder=builder)))
        api = Api(client=client, clock=clock)
        api.engine.queue.deadline_sleep = switch
        if hold:
            api.engine.queue.hold()
        api.director, api.builder, api.settings = director, builder, cfg
        return api

    yield factory
    stack.close()


def gens(api):
    return api.store.list_generations(api.sid)


def gen(api, generation_id):
    return api.store.get_generation(api.sid, generation_id)


def job(api, job_id):
    return api.store.get_job(api.sid, job_id)


def jobs(api, *statuses):
    return api.store.list_jobs(api.sid, statuses or ('queued', 'running', 'awaiting_client', 'active', 'failed', 'superseded'))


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


def release(api):
    api.run(_set, api.builder.release)


def load(api, job_record, command_id='cmd_load', status='loaded', asset_id=None):
    body = {'command_id': command_id, 'client_id': 'client_1', 'status': status,
            'asset_id': asset_id or (job_record.manifest.asset_id if job_record.manifest else 'asset_x'),
            'error_code': 'GLTF_PARSE' if status == 'failed' else None}
    return api.client.post(f'{api.base}/jobs/{job_record.job_id}/client-result', json=body)


def intervene(api, value=False, *, command_id='cmd_judge', expected_revision=None, fact_key='dragon.can_hear'):
    revision = api.snapshot()['revision'] if expected_revision is None else expected_revision
    return api.client.post(f'{api.base}/interventions', json={'command_id': command_id, 'expected_revision': revision,
                                                              'fact_key': fact_key, 'value': value})


def awaiting(api):
    """Rehearsal path to a bridge asset awaiting the client: initial bell plan, side route, seal."""
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [ready] = jobs(api, 'awaiting_client')
    return ready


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
    assert winner.asset_spec is None and 'sound_distraction' in winner.mechanic_tags  # prepared bell plan: 0 build units
    assert record.status == 'active' and jobs(api) == []
    assert api.store.get_kv(api.sid, f'presel:{record.generation_id}')['revision'] == 0
    events = api.events()
    assert [e['type'] for e in events] == ['generation.started', 'candidates.proposed', 'selection.completed',
                                          'scene.activated', 'world.changed']
    assert events[3]['payload'] == {'generation_id': record.generation_id, 'asset_id': None}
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
    api = make(hold=True)
    created = api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    building = [g for g in gens(api) if g.status == 'building']
    assert len(building) == 1 and len(api.director.calls) == 2
    goal = api.world('set_goal', {'text': 'Cross to the far side without hurting the dragon.'}, api.snapshot()['revision'])
    assert goal.status_code == 202
    api.drain()
    assert len(api.director.calls) == 2  # coalesced: a continuation is already pending
    assert created['revision'] == 0 and len(gens(api)) == 2


# ---------------------------------------------------------------------------- supersession and coalescing

def test_seal_via_side_route_supersedes_pending_build_and_late_result_never_activates(make):
    plan = d.bridge_far(d.pre('seal.owner', 'seal_plinth'), dialogue=[LINE_NOW, LINE_FAR])
    api = make([d.draft(plan, d.bridge_to_seal())], builder_script=['hold'])
    api.create()
    background = drain_in_background(api)
    api.run(api.builder.started.wait)  # Blender is busy with the bridge
    [first] = gens(api)
    [old_job] = jobs(api)
    assert first.status == 'building' and old_job.status == 'running'
    side_route_seal(api)
    first = gen(api, first.generation_id)
    assert first.status == 'superseded'
    assert 'seal.owner' in first.superseded_reason and 'player_1' in first.superseded_reason
    assert job(api, old_job.job_id).status == 'superseded'
    sup = of_type(api, 'generation.superseded')
    assert [e['payload']['reason'] for e in sup] == [first.superseded_reason]
    cancelled = [e['payload']['dialogue_id'] for e in of_type(api, 'dialogue.cancelled')]
    assert len(cancelled) == 2 and of_type(api, 'dialogue.ready') == []
    api.drain()  # exactly one fresh generation from the newest state (the bridge job is still running)
    assert len(gens(api)) == 2 and len(api.director.calls) == 2
    fresh = gens(api)[1]
    assert fresh.source_revision == api.snapshot()['revision'] and fresh.inherited_facts['seal.owner'] == 'player_1'
    assert fresh.parent_generation_id is None  # superseded proposals are never parents
    assert [p.generation_id for p in api.director.calls[1][0].superseded_plans] == [first.generation_id]
    release(api)  # the old Blender call returns late
    background.result(timeout=5)
    api.drain()
    late = job(api, old_job.job_id)
    assert late.status == 'superseded' and late.manifest is None and late.error.code == 'LATE_RESULT'
    assert [e['job_id'] for e in of_type(api, 'asset.ready')] == [j.job_id for j in jobs(api) if j.job_id != old_job.job_id]
    assert not (api.settings.asset_dir / f'{api.builder.requests[0].asset_id}.glb').exists()
    assert all(e['payload']['generation_id'] != first.generation_id for e in of_type(api, 'scene.activated'))
    assert api.snapshot()['facts']['bridge.active'] is False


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
    api = make(hold=True)
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    pending = gens(api)[-1]
    [queued] = jobs(api, 'queued')
    api.move_to(TERRACE_SPOT)
    api.settle()
    assert api.world('say', {'entity_id': 'dragon_1', 'text': 'Nice view.'}, api.snapshot()['revision']).status_code == 202
    api.interact(GATE_ID, 'inspect_gate_1', approach=False)
    api.drain()
    assert gen(api, pending.generation_id).status == 'building' and job(api, queued.job_id).status == 'queued'
    assert of_type(api, 'generation.superseded')[-1]['generation_id'] != pending.generation_id
    assert len(api.director.calls) == 2
    api.engine.queue.resume()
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
    assert jobs(api) == [] and api.snapshot()['revision'] == 0


# ---------------------------------------------------------------------------- build queue

@pytest.mark.parametrize('unblock', ['call_returns', 'operator_reset'])
def test_build_timeout_marks_worker_unknown_and_blocks_until_return_or_reset(make, unblock):
    api = make(builder_script=['timeout'])
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [timed_out] = jobs(api, 'failed')
    assert timed_out.error.code == 'BUILD_TIMEOUT' and timed_out.worker_state == 'unknown'
    assert gens(api)[-1].status == 'failed'
    assert api.client.get('/api/v1/health').json()['builder_status'] == 'unknown'
    goal = api.world('set_goal', {'text': 'Get across to the far landing.'}, api.snapshot()['revision'])
    assert goal.status_code == 202
    api.drain()
    [blocked] = jobs(api, 'queued')
    assert len(api.builder.requests) == 1  # the next build never starts while Blender's state is unknown
    if unblock == 'operator_reset':
        api.engine.queue.reset()
        api.drain()
        assert job(api, blocked.job_id).status == 'awaiting_client' and len(api.builder.requests) == 2
    release(api)
    api.run(api.engine.queue.wait_orphan)
    api.drain()
    late = job(api, timed_out.job_id)
    assert late.status == 'failed' and late.manifest is None and 'Late' in late.error.message
    assert job(api, blocked.job_id).status == 'awaiting_client' and len(api.builder.requests) == 2
    assert api.client.get('/api/v1/health').json()['builder_status'] == 'idle'
    assert [e['job_id'] for e in of_type(api, 'asset.ready')] == [blocked.job_id]


@pytest.mark.parametrize('mode,blocks', [('unknown', True), ('idle_error', False)])
def test_builder_error_with_unknown_worker_blocks_the_queue(make, mode, blocks):
    api = make(builder_script=[mode])
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [failed] = jobs(api, 'failed')
    assert failed.error.code == 'BLENDER_DISCONNECTED'
    assert gens(api)[-1].status == 'failed'
    errors = of_type(api, 'system.error')
    assert errors[-1]['payload']['code'] == 'BLENDER_DISCONNECTED' and errors[-1]['job_id'] == failed.job_id
    api.world('set_goal', {'text': 'Get across.'}, api.snapshot()['revision'])
    api.drain()
    nxt = jobs(api, 'queued', 'awaiting_client')[-1]
    assert (nxt.status == 'queued') is blocks
    assert api.client.get('/api/v1/health').json()['builder_status'] == ('unknown' if blocks else 'idle')
    if blocks:
        api.engine.queue.reset()
        api.drain()
        assert job(api, nxt.job_id).status == 'awaiting_client'


def test_build_request_is_bounded_and_output_dir_is_server_chosen(make):
    api = make()
    ready = awaiting(api)
    [request] = api.builder.requests
    assert request.limits.max_objects == 30 and request.limits.max_triangles == 20000 and request.limits.max_bytes == 10 * 1024 * 1024
    assert request.deadline_seconds == 30 and request.spec.kind == 'bridge' and request.job_id == ready.job_id
    stages = [e['payload']['stage'] for e in of_type(api, 'job.updated') if e['job_id'] == ready.job_id]
    assert stages == ['queued', 'queued', 'modeling', 'exporting', 'checking', 'loading']
    manifest = ready.manifest
    assert manifest.url == f'/assets/{manifest.asset_id}.glb' and manifest.walkable_region_ids == ['bridge_deck']
    assert manifest.transform.position == tuple(d.SOCKET.position) and manifest.transform.scale == 1
    assert len(manifest.collision) == 2
    served = api.client.get(manifest.url)
    assert served.status_code == 200 and len(served.content) == manifest.byte_size
    check_glb(served.content)


# ---------------------------------------------------------------------------- asset validation

def _ids(result, path):
    return result.model_copy(update={'asset_id': 'asset_other'})


def _magic(result, path):
    path.write_bytes(b'XXXX' + path.read_bytes()[4:])
    return result


def _outside(result, path):
    outside = path.parent.parent / 'outside.glb'
    outside.write_bytes(path.read_bytes())
    return result.model_copy(update={'local_path': str(outside)})


def _triangles(result, path):
    return result.model_copy(update={'triangle_count': 20001})


def _bounds(result, path):
    return type(result).model_validate({**result.model_dump(), 'bounds_m': {'min': (-5.0, -0.4, -1.5), 'max': (5.0, 0.0, 1.5)}})


@pytest.mark.parametrize('mutate,code,overrides', [
    (_ids, 'ASSET_ID_MISMATCH', {}),
    (_magic, 'ASSET_NOT_GLB', {}),
    (_outside, 'ASSET_PATH_INVALID', {}),
    (_triangles, 'ASSET_TOO_MANY_TRIANGLES', {}),
    (_bounds, 'ASSET_BOUNDS_MISMATCH', {}),
    (None, 'ASSET_TOO_LARGE', {'build_max_bytes': 64}),
])
def test_invalid_build_output_is_never_published(make, mutate, code, overrides):
    api = make(builder_script=[mutate] if mutate else [], **overrides)
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    [failed] = jobs(api, 'failed')
    assert failed.error.code == code and failed.manifest is None
    assert gens(api)[-1].status == 'failed' and of_type(api, 'asset.ready') == []
    assert of_type(api, 'system.error')[-1]['payload']['code'] == code
    asset_id = api.builder.requests[0].asset_id
    assert not (api.settings.asset_dir / f'{asset_id}.glb').exists()
    assert api.client.get(f'/assets/{asset_id}.glb').status_code == 404
    assert api.engine.queue.worker_state == 'idle'  # bad output is not a Blender failure


def test_glb_structure_checks():
    data = glb_bytes()
    check_glb(data)
    assert assets.glb_problems(data) == []
    assert assets.glb_problems(b'glTF' + data[4:8] + (len(data) + 4).to_bytes(4, 'little') + data[12:])
    assert assets.glb_problems(data[:4] + (1).to_bytes(4, 'little') + data[8:])
    assert assets.glb_problems(data[:16] + b'XXXX' + data[20:])  # first chunk is not JSON
    assert assets.glb_problems(b'short')


def test_publish_is_atomic_and_immutable(tmp_path):
    first = assets.publish(glb_bytes(), 'asset_1', tmp_path)
    assert (tmp_path / 'asset_1.glb').read_bytes() == glb_bytes() and first.byte_size == len(glb_bytes())
    assert assets.publish(glb_bytes(), 'asset_1', tmp_path) == first  # same bytes: idempotent
    with pytest.raises(assets.AssetRejected) as error:
        assets.publish(glb_bytes((2.0, 1.0, 2.0)), 'asset_1', tmp_path)
    assert error.value.code == 'ASSET_IMMUTABLE'
    assert sorted(p.name for p in tmp_path.iterdir()) == ['asset_1.glb']  # no temp files left behind


# ---------------------------------------------------------------------------- client results and activation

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
    assert [e['type'] for e in commit] == ['command.committed', 'job.updated', 'scene.activated', 'outcome.committed',
                                          'milestone.recorded', 'world.changed']
    assert commit[2]['payload'] == {'generation_id': record.generation_id, 'asset_id': ready.manifest.asset_id}
    snap = api.snapshot()
    bridge = next(e for e in snap['entities'] if e['entity_id'] == 'bridge_1')
    assert bridge['asset_id'] == ready.manifest.asset_id and bridge['status'] == 'active'
    assert {r['region_id'] for r in snap['navigation']['regions'] if r['active']} >= {'bridge_deck', 'far_landing'}
    assert snap['active_objective']['objective_id'] == 'reach_far_landing'
    assert snap['active_generation_id'] == record.generation_id and snap['facts']['bridge.active'] is True
    assert gen(api, record.generation_id).status == 'active' and job(api, ready.job_id).status == 'active'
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
    wrong = load(api, ready, asset_id='asset_999')
    assert wrong.status_code == 409 and wrong.json()['error']['code'] == 'ASSET_MISMATCH'
    assert api.client.post(f'{api.base}/jobs/job_missing/client-result', json={
        'command_id': 'c', 'client_id': 'c', 'asset_id': 'a', 'status': 'loaded', 'error_code': None}).status_code == 404
    failed = load(api, ready, command_id='cmd_fail', status='failed')
    assert failed.status_code == 202 and failed.json()['status'] == 'accepted'
    assert job(api, ready.job_id).status == 'failed' and job(api, ready.job_id).error.code == 'CLIENT_LOAD_FAILED'
    assert gens(api)[-1].status == 'failed'
    snap = api.snapshot()
    assert snap['revision'] == before['revision'] and snap['entities'] == before['entities']
    assert snap['facts']['bridge.active'] is False and of_type(api, 'scene.activated')[-1]['payload']['asset_id'] is None
    late = load(api, ready, command_id='cmd_late_load')
    assert late.status_code == 202 and late.json()['status'] == 'rejected' and late.json()['rejection']['code'] == 'UNAVAILABLE'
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
    assert job(api, ready.job_id).status == 'superseded'
    assert api.snapshot()['facts']['bridge.active'] is False
    assert all(e['payload']['asset_id'] != ready.manifest.asset_id for e in of_type(api, 'scene.activated'))


def test_dialogue_is_sent_only_after_activation_when_its_requirements_hold(make):
    plan = d.bridge_far(d.pre('seal.owner', 'player_1'), dialogue=[LINE_NOW, LINE_FAR])
    api = make([rehearsal_drafts, d.draft(plan, d.bridge_to_seal())])
    ready = awaiting(api)
    assert of_type(api, 'dialogue.ready') == []  # nothing promises the unbuilt bridge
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
    api = make([d.draft(d.built_bell(), d.bridge_far())], demo=True, hold=True)
    api.create()
    api.drain()
    [record] = gens(api)
    bell = next(c for c in record.candidates if c.asset_spec and c.asset_spec.kind == 'bell')
    assert record.selection.selected_candidate_id == bell.candidate_id and record.status == 'building'
    [bell_job] = jobs(api, 'queued')
    stale = intervene(api, command_id='cmd_stale', expected_revision=api.snapshot()['revision'] + 1)
    assert stale.status_code == 409 and stale.json()['error']['code'] == 'STALE_REVISION'
    other_fact = intervene(api, command_id='cmd_gate_fact', fact_key='gate.open', value=True)
    assert other_fact.status_code == 422 and other_fact.json()['error']['code'] == 'FACT_NOT_ALLOWED'
    response = intervene(api)
    assert response.status_code == 202 and response.json()['status'] == 'accepted'
    record = gen(api, record.generation_id)
    bridge = next(c for c in record.candidates if c.candidate_id != bell.candidate_id)
    assert record.selection.selected_candidate_id == bridge.candidate_id and record.status == 'building'
    assert record.selection.reason.startswith('Reselected') and 'dragon.can_hear' in record.selection.reason
    assert not next(v for v in record.validation if v.candidate_id == bell.candidate_id).eligible
    assert job(api, bell_job.job_id).status == 'superseded'
    new_job = job(api, response.json()['job_id'])
    assert new_job.status == 'queued' and new_job.candidate_id == bridge.candidate_id
    assert len(of_type(api, 'selection.completed')) == 2
    snap = api.snapshot()
    assert snap['facts']['dragon.can_hear'] is False
    duplicate = intervene(api, expected_revision=snap['revision'] - 1)
    assert duplicate.status_code == 202 and duplicate.json()['status'] == 'duplicate'
    api.engine.queue.resume()
    api.drain()
    assert [r.spec.kind for r in api.builder.requests] == ['bridge']  # the obsolete bell is never built
    assert gen(api, record.generation_id).status == 'awaiting_client' and len(api.director.calls) == 1


def test_irrelevant_intervention_keeps_the_winner(make):
    api = make(demo=True, hold=True)
    api.create()
    api.drain()
    side_route_seal(api)
    api.drain()
    pending = gens(api)[-1]
    [queued] = jobs(api, 'queued')
    response = intervene(api)
    assert response.status_code == 202 and response.json()['job_id'] == queued.job_id
    after = gen(api, pending.generation_id)
    assert after.selection == pending.selection and after.status == 'building'
    assert job(api, queued.job_id).status == 'queued' and len(of_type(api, 'selection.completed')) == 2
    evidence = api.store.load_state(api.sid).evidence[-1]
    assert evidence.kind == 'observed' and evidence.text.startswith('Judge intervention')
    assert len(api.director.calls) == 2


def test_intervention_with_no_eligible_candidate_starts_one_fresh_generation(make):
    api = make([d.draft(d.built_bell(), d.bridge_to_seal())], demo=True, hold=True)
    api.create()
    api.drain()
    [record] = gens(api)
    response = intervene(api)
    assert response.status_code == 202
    record = gen(api, record.generation_id)
    assert record.status == 'superseded' and 'judge intervention' in record.superseded_reason
    assert jobs(api, 'superseded')[0].generation_id == record.generation_id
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
    api = make(demo=True, hold=True)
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
    with TestClient(build_app(settings, clock, director=director, builder=FakeBuilder(settings.build_dir))) as client:
        api = Api(client=client, clock=clock)
        api.create()
        future = drain_in_background(api)
        api.run(director.entered.wait)
        [record] = gens(api)
        assert record.status == 'planning'
        future.cancel()  # the process dies mid Director call
        sid = api.sid
    fresh = FakeDirector.rehearsal()
    with TestClient(build_app(settings, clock, director=fresh, builder=FakeBuilder(settings.build_dir))) as client:
        api = Api(client=client, clock=clock, sid=sid)
        record = gen(api, record.generation_id)
        assert record.status == 'failed'
        [error] = of_type(api, 'system.error')
        assert error['payload']['code'] == 'INTERRUPTED' and error['generation_id'] == record.generation_id
        api.drain()
        assert fresh.calls == [] and of_type(api, 'scene.activated') == []
        assert client.get('/api/v1/health').json()['builder_status'] == 'idle'


def test_restart_keeps_awaiting_client_assets_and_can_still_activate(make, settings, clock):
    api = make()
    ready = awaiting(api)
    sid = api.sid
    api.client.__exit__(None, None, None)
    with TestClient(build_app(settings, clock, director=FakeDirector.rehearsal(), builder=FakeBuilder(settings.build_dir))) as client:
        api = Api(client=client, clock=clock, sid=sid)
        assert gens(api)[-1].status == 'awaiting_client' and job(api, ready.job_id).status == 'awaiting_client'
        assert client.get(ready.manifest.url).status_code == 200
        assert load(api, job(api, ready.job_id)).json()['status'] == 'accepted'
        assert gens(api)[-1].status == 'active' and api.snapshot()['facts']['bridge.active'] is True


def test_autorun_mode_runs_engine_work_as_background_tasks(settings, clock):
    """Production mode: work is spawned as asyncio tasks (no manual queue); drain() just awaits them."""
    from app.main import create_app
    from conftest import counter_ids
    builder = FakeBuilder(settings.build_dir)
    app = create_app(clock=clock, settings=settings, id_factory=counter_ids(), director=FakeDirector.rehearsal(), builder=builder)
    with TestClient(app) as client:
        api = Api(client=client, clock=clock)
        api.create()
        api.drain()
        assert [g.status for g in gens(api)] == ['active'] and api.engine._work == deque()
        side_route_seal(api)
        api.drain()
        assert [g.status for g in gens(api)] == ['superseded', 'awaiting_client'] and len(builder.requests) == 1
