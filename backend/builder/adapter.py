"""Member 3's single-build boundary; Member 2 owns scheduling and publication."""

from collections.abc import Awaitable, Callable

from app.contracts import BuildFailure, BuildProgress, BuildRequest, BuildResult

ProgressCallback = Callable[[BuildProgress], Awaitable[None]]


class BuilderError(RuntimeError):
    def __init__(self, failure: BuildFailure) -> None:
        super().__init__(failure.message)
        self.failure = failure


async def build_asset(
    request: BuildRequest, emit_progress: ProgressCallback
) -> BuildResult:
    """Build one validated request, or fail without claiming work occurred."""
    raise BuilderError(
        BuildFailure(
            code="BUILDER_NOT_CONFIGURED",
            message="Blender adapter is not configured. Member 3 must connect the builder.",
            worker_state="idle",
        )
    )
