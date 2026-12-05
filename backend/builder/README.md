# Member 3: Blender builder

Start here: [implementation guide](../../implementation/MEMBER_3_BLENDER_BUILDER.md)
and [shared contract](../../implementation/SHARED_CONTRACT_AND_INTEGRATION.md).

`adapter.py` exports the agreed boundary:

```python
from builder import BuilderError, build_asset
from app.contracts import BuildProgress

async def emit_progress(progress: BuildProgress) -> None:
    # Member 2 adds job IDs/timestamps and persists the event.
    ...

try:
    result = await build_asset(request, emit_progress)
except BuilderError as exc:
    failure = exc.failure
```

The current stub always raises `BUILDER_NOT_CONFIGURED` with `worker_state="idle"`.
It emits no fake progress, writes no file and does not require Blender to import.
The shared fixture's build metadata is mock data, not an exported GLB.

## Implementation boundary

- Replace the body of `build_asset`; preserve its signature and shared models.
- Member 2 owns the sole serial queue, lifecycle, timeout handling, job persistence,
  asset registry and activation. Do not add another queue or HTTP service here.
- Emit awaited `BuildProgress` values only for actual `modeling`, `exporting` and
  `checking` stages. Return the same job/asset IDs as the request.
- Inject the output root from trusted server setup when wiring the real adapter.
  No request field supplies a filesystem path. `BuildResult.local_path` is internal;
  Member 2 publishes a validated manifest with a same-origin URL.
- Use approved bridge/bell operations and typed values, never model-written Python.
  Export a job-specific temporary GLB, validate budgets/bounds, then finalize it.
- Translate failures to `BuilderError(BuildFailure(...))`. If a timed-out or
  disconnected operation may still be running, use `worker_state="unknown"`;
  Member 2 must block subsequent work until the operator confirms it stopped.

## First integration check

1. Record exact working Blender, add-on, MCP server and SDK versions. Request
   Python dependencies through Member 2's backend lockfile.
2. Export an asymmetric marker. With Member 1, check metre scale, +Y up,
   bridge long axis +X, local entry/exit anchors and scale 1. Convert Blender's
   Z-up once through the exporter.
3. Run one bridge build and one intentional failure. Verify the browser loads the
   exact asset ID; navigation activates only after the backend's final commit.
4. Disconnect during a build. Keep previous assets/world intact, observe the
   failure, stop or finish the old operation, reconnect and explicitly clear the
   backend's unknown-worker gate. Never assume a timeout cancelled Blender.
5. Run five fresh builds and record elapsed time, failures and browser readiness.
   Also switch Demo → Inspect → Play mid-build and verify one job/export/activation.

No Blender/MCP version, transport, credential or successful round trip has been
assumed by this scaffold. These checks remain Member 3's first implementation work.
