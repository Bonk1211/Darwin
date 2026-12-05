"""PRD core proof, end to end over HTTP, with NO goal text:

session -> initial proposals -> gate, side route, seal (milestones) -> initial retrieval plan bypassed
(superseded with a reason) -> exactly one fresh generation grounded in those events -> bridge selected
-> one immutable bridge scene recipe (contract v3, trusted Three.js template) -> scene.prepared ->
browser ready -> backend recheck -> scene.activated -> walk the bridge to cell [18,12] -> objective.completed once.

The Director is the scripted rehearsal FakeDirector and the test plays the browser's readiness
callback: this proves orchestration, not model or rendering quality.
"""
from fastapi.testclient import TestClient

from app.director import FakeDirector
from app.scenario import GATE_ID, PICKUP_SEAL, SEAL_ID, TOGGLE_GATE

from conftest import Api, build_app

FAR_LANDING = (18.5, 2.0, 12.5)
LIFECYCLE = ('generation.started', 'candidates.proposed', 'selection.completed', 'generation.superseded', 'generation.rejected',
             'scene.prepared', 'scene.failed', 'scene.activated', 'objective.completed')


def preserved(snap):
    f = snap['facts']
    return f['dragon.alive'] is True and f['gate.open'] is True


def lineage(events):
    return [(e['type'], e['generation_id'], e['scene_id']) for e in events if e['type'] in LIFECYCLE]


def test_prd_core_proof_without_goal_text(settings, clock):
    director = FakeDirector.rehearsal()
    with TestClient(build_app(settings, clock, director=director)) as client:
        api = Api(client=client, clock=clock)
        api.create()
        api.drain()

        # 1. Initial internal proposals from the starting snapshot (bell plan: prepared reuse, no recipe).
        snap = api.snapshot()
        [initial_summary] = snap['generation_summaries']
        initial_id = initial_summary['generation_id']
        initial = client.get(f'{api.base}/generations/{initial_id}').json()
        assert initial['trigger']['kind'] == 'session_start' and len(initial['candidates']) == 2
        assert initial['status'] == 'active' and snap['active_objective']['objective_id'] == 'retrieve_seal'
        assert initial['scene_id'] is None and snap['scene_summaries'] == []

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
        assert winner['scene_spec'] == {'template': 'bridge', 'template_version': 1, 'dimensions_m': [3.0, 0.4, 3.0], 'detail': 'railings'}
        assert winner['objective']['objective_id'] == 'reach_far_landing'
        ranking = {r['candidate_id']: r for r in fresh['selection']['ranking']}
        assert ranking[winner_id]['preparation_units'] == 2 and 'build_units' not in ranking[winner_id]
        assert winner_id in fresh['selection']['reason'] and 'OBJECTIVE_NEW_PLAYABLE' in fresh['selection']['reason']
        assert fresh['pre_selection_revision'] == fresh['source_revision']

        # 5. One immutable bridge recipe for the trusted Three.js template, announced; nothing activated yet.
        [summary] = snap['scene_summaries']
        assert summary['generation_id'] == fresh_id and summary['status'] == 'awaiting_client'
        assert fresh['status'] == 'awaiting_client' and fresh['scene_id'] == summary['scene_id']
        scene_id = summary['scene_id']
        [prepared] = [e for e in api.events() if e['type'] == 'scene.prepared']
        assert prepared['payload'] == {'generation_id': fresh_id, 'scene_id': scene_id} and prepared['scene_id'] == scene_id
        record = client.get(f'{api.base}/scenes/{scene_id}').json()
        assert record['status'] == 'awaiting_client' and record['error_code'] is None
        assert record['recipe'] == {'scene_id': scene_id, 'generation_id': fresh_id, 'candidate_id': winner_id,
                                    'branch_id': fresh['branch_id'], 'source_revision': fresh['source_revision'],
                                    'entity_id': 'bridge_1', 'spec': winner['scene_spec']}
        assert snap['facts']['bridge.active'] is False  # nothing is walkable before the browser confirms

        # 6. Browser ready -> backend revalidates under the session lock -> one atomic activation.
        ready = {'command_id': 'cmd_ready', 'client_id': 'client_1', 'generation_id': fresh_id, 'status': 'ready', 'error_code': None}
        accepted = client.post(f'{api.base}/scenes/{scene_id}/client-result', json=ready)
        assert accepted.status_code == 202 and accepted.json()['status'] == 'accepted' and accepted.json()['scene_id'] == scene_id
        activation_events = len(api.events())
        assert client.post(f'{api.base}/scenes/{scene_id}/client-result', json=ready).json()['status'] == 'duplicate'
        assert api.post(pickup).json()['status'] == 'duplicate' and api.post(gate).json()['status'] == 'duplicate'
        assert len(api.events()) == activation_events  # duplicates: no extra effects
        snap = api.snapshot()
        assert snap['facts']['bridge.active'] is True and snap['active_objective']['objective_id'] == 'reach_far_landing'
        assert [e['payload'] for e in api.events() if e['type'] == 'scene.activated'][-1] == {
            'generation_id': fresh_id, 'scene_id': scene_id}
        assert snap['scene_summaries'] == [{'scene_id': scene_id, 'generation_id': fresh_id, 'status': 'active'}]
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
        assert client.get(f'{api.base}/scenes/{scene_id}').json()['status'] == 'active'  # its bridge stays in the world
        final_snap, final_events = snap, api.events()
        sid = api.sid

    # 8. Refresh / reload: a new process reconstructs the same lineage from the snapshot and event log.
    reload_director = FakeDirector.rehearsal()
    with TestClient(build_app(settings, clock, director=reload_director)) as client:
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
        assert [(t, g) for t, g, _ in lineage(events) if g in (initial_id, fresh_id)] == [
            ('generation.started', initial_id), ('candidates.proposed', initial_id), ('selection.completed', initial_id),
            ('scene.activated', initial_id), ('generation.superseded', initial_id),
            ('generation.started', fresh_id), ('candidates.proposed', fresh_id), ('selection.completed', fresh_id),
            ('scene.prepared', fresh_id), ('scene.activated', fresh_id)]
        assert [s for t, g, s in lineage(events) if g == fresh_id and t.startswith('scene.')] == [scene_id, scene_id]
        assert client.get(f'{api.base}/scenes/{scene_id}').json()['recipe']['scene_id'] == scene_id
        assert reload_director.calls == []  # the reload reconstructs everything without the Director
        assert [r['status'] for r in records][:2] == ['superseded', 'completed']
        assert all(r['status'] in ('rejected', 'failed', 'superseded', 'completed') for r in records)
