from pathlib import Path
from pydantic import TypeAdapter
from app.contracts import FixtureBundle


def test_member4_cycle_fixtures_use_unmodified_contract():
    path = Path(__file__).resolve().parents[1] / 'frontend/tests/fixtures/evolution-cycle.json'
    frames = TypeAdapter(list[FixtureBundle]).validate_json(path.read_text())
    assert len(frames) == 3
    for frame in frames:
        assert frame.label == 'MOCK'
        assert [e.event_id for e in frame.events] == list(range(1, len(frame.events) + 1))
        for event in frame.events:
            if event.type in ('scene.failed', 'scene.activated'):
                record = next(g for g in frame.generations if g.generation_id == event.generation_id)
                assert event.event_id in record.outcome_event_ids
        assert frame.snapshot.facts['seal.owner'] == frame.snapshot.player.entity_id
        assert frame.snapshot.facts['dragon.alive'] is True
        assert frame.generations[-1].parent_generation_id == frame.generations[0].generation_id
        assert all(e.kind == 'observed' for e in frame.snapshot.evidence)
    assert frames[0].snapshot.active_generation_id is None
    assert [f.scenes[0].status for f in frames] == ['awaiting_client', 'failed', 'active']
    assert frames[1].scenes[0].error_code == 'RENDER_FAILED' and frames[1].events[-1].type == 'scene.failed'
    assert frames[2].events[-1].type == 'scene.activated' and frames[2].events[-1].payload.scene_id == frames[2].scenes[0].recipe.scene_id
    for frame in frames:
        assert [s.model_dump() for s in frame.snapshot.scene_summaries] == [
            {'scene_id': s.recipe.scene_id, 'generation_id': s.recipe.generation_id, 'status': s.status} for s in frame.scenes]
        assert all(e.type not in ('job.updated', 'asset.ready') for e in frame.events)
    assert frames[2].snapshot.active_generation_id == frames[2].generations[-1].generation_id
