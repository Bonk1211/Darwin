import asyncio
import json
from pathlib import Path

import pytest

from app.contracts import BuildProgress, BuildRequest
from builder import BuilderError, build_asset


def test_unconfigured_builder_has_no_progress_or_output() -> None:
    fixture_path = Path(__file__).parents[1] / "contracts/fixtures/demo.json"
    fixture = json.loads(fixture_path.read_text())
    request = BuildRequest.model_validate(fixture["build_request"])
    progress: list[BuildProgress] = []

    async def emit_progress(update: BuildProgress) -> None:
        progress.append(update)

    with pytest.raises(BuilderError) as error:
        asyncio.run(build_asset(request, emit_progress))

    assert error.value.failure.code == "BUILDER_NOT_CONFIGURED"
    assert error.value.failure.worker_state == "idle"
    assert str(error.value) == error.value.failure.message
    assert progress == []
