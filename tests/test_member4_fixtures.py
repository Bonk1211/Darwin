from pathlib import Path
from pydantic import TypeAdapter
from app.contracts import FixtureBundle


def test_member4_cycle_fixtures_use_unmodified_contract():
    path = Path(__file__).resolve().parents[1] / 'frontend/tests/fixtures/evolution-cycle.json'
    frames = TypeAdapter(list[FixtureBundle]).validate_json(path.read_text())
    assert len(frames) == 3
    for frame in frames:
        assert frame.label == 'MOCK'
        assert frame.snapshot.facts['seal.owner'] == frame.snapshot.player.entity_id
        assert frame.snapshot.facts['dragon.alive'] is True
        assert frame.generations[-1].parent_generation_id == frame.generations[0].generation_id
        assert all(e.kind == 'observed' for e in frame.snapshot.evidence)
    assert frames[0].snapshot.active_generation_id is None
    assert frames[1].scene.error_code is not None
    assert frames[2].snapshot.active_generation_id == frames[2].generations[-1].generation_id
