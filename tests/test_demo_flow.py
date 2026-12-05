"""PRD core proof, end to end over HTTP, with NO goal text:

session -> initial proposals -> gate, side route, seal (milestones) -> initial retrieval plan bypassed
(superseded with a reason) -> exactly one fresh generation grounded in those events -> bridge selected
-> one build job -> FAKE build (tiny GLB, labelled test double) -> asset.ready -> client loaded ->
scene.activated -> walk the bridge to cell [18,12] -> objective.completed once.

The Director is the scripted rehearsal FakeDirector and the builder is the test FakeBuilder: this
proves orchestration, not model or Blender quality.
"""
from fastapi.testclient import TestClient

from app.director import FakeDirector
from app.scenario import GATE_ID, PICKUP_SEAL, SEAL_ID, TOGGLE_GATE

from conftest import Api, FakeBuilder, build_app, check_glb

FAR_LANDING = (18.5, 2.0, 12.5)
LIFECYCLE = ('generation.started', 'candidates.proposed', 'selection.completed', 'generation.superseded', 'generation.rejected',
             'job.updated', 'asset.ready', 'scene.activated', 'objective.completed')


def preserved(snap):
    f = snap['facts']
    return f['dragon.alive'] is True and f['gate.open'] is True


def lineage(events):
    return [(e['type'], e['generation_id'], e['job_id']) for e in events if e['type'] in LIFECYCLE]


def test_prd_core_proof_without_goal_text(settings, clock):
    director = FakeDirector.rehearsal()
    builder = FakeBuilder(settings.build_dir)
    with TestClient(build_app(settings, clock, director=director, builder=builder)) as client:
        api = Api(client=client, clock=clock)
        api.create()
        api.drain()

        # 1. Initial internal proposals from the starting snapshot (bell plan: prepared, no build).
        snap = api.snapshot()
        [initial_summary] = snap['generation_summaries']
        initial_id = initial_summary['generation_id']
        initial = client.get(f'{api.base}/generations/{initial_id}').json()
        assert initial['trigger']['kind'] == 'session_start' and len(initial['candidates']) == 2
        assert initial['status'] == 'active' and snap['active_objective']['objective_id'] == 'retrieve_seal'

        # 2. The player ignores the bell: opens the gate, walks the side route, takes the seal.
        api.seq += 1
        gate = {'command_id': 'cmd_gate', 'input_seq': api.seq, 'type': 'interact',
                'payload': {'entity_id': GATE_ID, 'interaction_id': TOGGLE_GATE, 'approach': True}}
        assert api.post(gate).status_code == 202
        api.settle()
        api.drain()
        assert preserved(api.snapshot())
        api.seq += 1
        pickup = {'command_id': 'cmd_pickup', 'input_seq': api.seq, 'type': 'interact',
                  'payload': {'entity_id': SEAL_ID, 'interaction_id': PICKUP_SEAL, 'approach': True}}
        assert api.post(pickup).status_code == 202
        api.settle()
        api.drain()
        events = api.events()
        milestones = {e['payload']['milestone_id']: e for e in events if e['type'] == 'milestone.recorded'}
        assert set(milestones) == {'ms_gate_opened', 'ms_route_side_entered', 'ms_seal_collected', 'ms_objective_retrieve_seal'}
        assert api.snapshot()['player']['inventory'] == [SEAL_ID] and 'dragon_distracted' not in str(events)

        # 3. The initial retrieval plan was bypassed: superseded with a concrete reason, history intact.
        initial = client.get(f'{api.base}/generations/{initial_id}').json()
        assert initial['status'] == 'superseded'
        reason = initial['superseded_reason']
        assert 'ring_bell_1' in reason and 'retrieve_seal' in reason and 'seal.owner' in reason

        # 4. Exactly one fresh generation, grounded in the persisted milestone and outcome events.
        snap = api.snapshot()
        assert [g['generation_id'] for g in snap['generation_summaries']][0] == initial_id
        [fresh_summary] = snap['generation_summaries'][1:]
        fresh_id = fresh_summary['generation_id']
        fresh = client.get(f'{api.base}/generations/{fresh_id}').json()
        assert len(director.calls) == 2 and fresh['trigger']['kind'] == 'milestone'
        assert fresh['parent_generation_id'] == initial_id
        assert fresh['trigger']['source_event_ids'] == sorted(m['event_id'] for m in milestones.values())
        sources = {s for m in milestones.values() for s in m['payload']['source_event_ids']}
        assert sources <= set(fresh['source_event_ids'])
        assert fresh['inherited_facts']['seal.owner'] == 'player_1' and fresh['inherited_facts']['route.side_entered'] is True
        assert len(fresh['candidates']) == 2 and len(fresh['validation']) == 2
        checks = {v['candidate_id']: {c['code']: c['passed'] for c in v['checks']} for v in fresh['validation']}
        winner_id = fresh['selection']['selected_candidate_id']
        winner = next(c for c in fresh['candidates'] if c['candidate_id'] == winner_id)
        loser_id = next(c for c in checks if c != winner_id)
        assert all(checks[winner_id].values()) and checks[loser_id]['OBJECTIVE_NEW_PLAYABLE'] is False
        assert winner['asset_spec']['kind'] == 'bridge' and winner['objective']['objective_id'] == 'reach_far_landing'
        assert winner_id in fresh['selection']['reason'] and 'OBJECTIVE_NEW_PLAYABLE' in fresh['selection']['reason']
        assert fresh['pre_selection_revision'] == fresh['source_revision']

        # 5. One bridge job, built by the (fake) builder, published and announced.
        [job] = [j for j in snap['jobs']]
        assert job['generation_id'] == fresh_id and job['status'] == 'awaiting_client' and len(builder.requests) == 1
        [ready] = [e for e in api.events() if e['type'] == 'asset.ready']
        manifest = ready['payload']['manifest']
        assert manifest == job['manifest'] and manifest['walkable_region_ids'] == ['bridge_deck']
        glb = client.get(manifest['url'])
        assert glb.status_code == 200
        check_glb(glb.content)
        assert snap['facts']['bridge.active'] is False  # nothing is walkable before the client confirms

        # 6. Client loaded -> backend revalidates -> one atomic activation.
        load = {'command_id': 'cmd_load', 'client_id': 'client_1', 'asset_id': manifest['asset_id'], 'status': 'loaded', 'error_code': None}
        accepted = client.post(f'{api.base}/jobs/{job["job_id"]}/client-result', json=load)
        assert accepted.status_code == 202 and accepted.json()['status'] == 'accepted'
        activation_events = len(api.events())
        assert client.post(f'{api.base}/jobs/{job["job_id"]}/client-result', json=load).json()['status'] == 'duplicate'
        assert api.post(pickup).json()['status'] == 'duplicate' and api.post(gate).json()['status'] == 'duplicate'
        assert len(api.events()) == activation_events  # duplicates: no extra effects
        snap = api.snapshot()
        assert snap['facts']['bridge.active'] is True and snap['active_objective']['objective_id'] == 'reach_far_landing'
        assert [e['payload'] for e in api.events() if e['type'] == 'scene.activated'][-1] == {
            'generation_id': fresh_id, 'asset_id': manifest['asset_id']}
        assert preserved(snap) and snap['player']['inventory'] == [SEAL_ID]

        # 7. Walk the bridge to the far landing: the new objective completes exactly once.
        api.move_to(FAR_LANDING)
        api.settle()
        api.drain()
        api.move_to((17.5, 2.0, 12.5))
        api.settle()
        api.move_to(FAR_LANDING)
        api.settle()
        api.drain()
        snap = api.snapshot()
        assert snap['player']['cell'] == [18, 12] and snap['player']['region_id'] == 'far_landing'
        completed = [e['payload']['objective_id'] for e in api.events() if e['type'] == 'objective.completed']
        assert completed == ['retrieve_seal', 'reach_far_landing']
        assert preserved(snap) and snap['player']['inventory'] == [SEAL_ID] and snap['facts']['seal.owner'] == 'player_1'
        assert client.get(f'{api.base}/generations/{fresh_id}').json()['status'] == 'completed'
        assert len(builder.requests) == 1
        final_snap, final_events = snap, api.events()
        sid = api.sid

    # 8. Refresh / reload: a new process reconstructs the same lineage from the snapshot and event log.
    with TestClient(build_app(settings, clock, director=FakeDirector.rehearsal(), builder=FakeBuilder(settings.build_dir))) as client:
        api = Api(client=client, clock=clock, sid=sid)
        snap = api.snapshot()
        events = api.events()
        assert events == final_events and snap['generation_summaries'] == final_snap['generation_summaries']
        records = [client.get(f'{api.base}/generations/{g["generation_id"]}').json() for g in snap['generation_summaries']]
        by_id = {e['event_id']: e for e in events}
        for record in records:
            for event_id in record['outcome_event_ids']:
                event = by_id[event_id]  # its own lifecycle events, or the player's objective completion it explains
                assert event['generation_id'] == record['generation_id'] or event['type'] == 'objective.completed'
        assert [(t, g) for t, g, _ in lineage(events) if g in (initial_id, fresh_id) and t != 'job.updated'] == [
            ('generation.started', initial_id), ('candidates.proposed', initial_id), ('selection.completed', initial_id),
            ('scene.activated', initial_id), ('generation.superseded', initial_id),
            ('generation.started', fresh_id), ('candidates.proposed', fresh_id), ('selection.completed', fresh_id),
            ('asset.ready', fresh_id), ('scene.activated', fresh_id)]
        assert [r['status'] for r in records][:2] == ['superseded', 'completed']
        assert all(r['status'] in ('rejected', 'failed', 'superseded', 'completed') for r in records)
