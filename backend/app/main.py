"""Read-only MOCK API scaffold (contract v2 fixture). Member 2 replaces fixture reads with SQLite state."""

import asyncio
import os
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException

from app.contracts import (
    ClientAssetResult,
    Command,
    CommandReceipt,
    CreateSessionRequest,
    ErrorResponse,
    FixtureBundle,
    GenerationRecord,
    HealthResponse,
    InterventionRequest,
    JobRecord,
    ReplayRequest,
    ReplayResponse,
    WorldSnapshot,
)

FIXTURE_PATH = Path(__file__).resolve().parents[2] / "contracts/fixtures/demo.json"


def api_error(status: int, code: str, message: str, retryable: bool = False):
    raise HTTPException(status, detail={"code": code, "message": message, "retryable": retryable})


def fixture_frames(fixture: FixtureBundle, after: int):
    for event in fixture.events:
        if event.event_id > after:
            yield f"id: {event.event_id}\nevent: engine_event\ndata: {event.model_dump_json()}\n\n"


def create_app() -> FastAPI:
    app = FastAPI(
        title="Darwin Engine — MOCK scaffold",
        version="1.0.0",
        description="Read-only fixture transport. Gameplay, persistence, AI and asset publication are not implemented.",
        # Python versions use different default reason phrases for HTTP 422.
        responses={code: {"model": ErrorResponse} for code in (403, 404, 409, 429, 503)}
        | {422: {"model": ErrorResponse, "description": "Request validation failed."}},
    )
    fixture = FixtureBundle.model_validate_json(FIXTURE_PATH.read_text())
    gate = os.getenv("DARWIN_DEMO_TOOLS_ENABLED", "false").lower()
    if gate not in {"true", "false"}:
        raise ValueError("DARWIN_DEMO_TOOLS_ENABLED must be true or false")
    app.state.demo_tools_enabled = gate == "true"

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {
            "code": "HTTP_ERROR", "message": str(exc.detail), "retryable": False,
        }
        return JSONResponse({"error": detail}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        # Do not echo raw request bodies, which may eventually contain private player input.
        return JSONResponse({"error": {"code": "INVALID_REQUEST", "message": "Request does not match contract v2.", "retryable": False}}, status_code=422)

    def require_session(session_id: str):
        if session_id != fixture.snapshot.session_id:
            api_error(404, "SESSION_NOT_FOUND", "Unknown session ID.")

    def require_job(session_id: str, job_id: str):
        require_session(session_id)
        if job_id != fixture.job.job_id:
            api_error(404, "JOB_NOT_FOUND", "Unknown job ID.")

    def not_implemented():
        api_error(503, "NOT_IMPLEMENTED", "MOCK scaffold: this operation has not been implemented.")

    @app.get("/api/v1/health", response_model=HealthResponse)
    async def health():
        return {"status": "mock", "contract_version": 2, "builder_status": "not_configured", "demo_tools_enabled": app.state.demo_tools_enabled}

    @app.post("/api/v1/sessions", response_model=WorldSnapshot, status_code=201)
    async def create_session(body: CreateSessionRequest):
        # shortcut: every request opens the same immutable MOCK session; replace with durable creation before live use.
        return fixture.snapshot

    @app.get("/api/v1/sessions/{session_id}", response_model=WorldSnapshot)
    async def get_session(session_id: str):
        require_session(session_id)
        return fixture.snapshot

    @app.post("/api/v1/sessions/{session_id}/commands", response_model=CommandReceipt, status_code=202)
    async def command(session_id: str, body: Command):
        require_session(session_id)
        not_implemented()

    @app.get("/api/v1/sessions/{session_id}/generations/{generation_id}", response_model=GenerationRecord)
    async def generation(session_id: str, generation_id: str):
        require_session(session_id)
        record = next((item for item in fixture.generations if item.generation_id == generation_id), None)
        if record is None:
            api_error(404, "GENERATION_NOT_FOUND", "Unknown generation ID.")
        return record

    @app.get("/api/v1/sessions/{session_id}/jobs/{job_id}", response_model=JobRecord)
    async def job(session_id: str, job_id: str):
        require_job(session_id, job_id)
        return fixture.job

    @app.post("/api/v1/sessions/{session_id}/jobs/{job_id}/client-result", response_model=CommandReceipt, status_code=202)
    async def client_result(session_id: str, job_id: str, body: ClientAssetResult):
        require_job(session_id, job_id)
        not_implemented()

    @app.post("/api/v1/sessions/{session_id}/interventions", response_model=CommandReceipt, status_code=202)
    async def intervention(session_id: str, body: InterventionRequest):
        if not app.state.demo_tools_enabled:
            api_error(403, "DEMO_TOOLS_DISABLED", "Judge tools are disabled by backend configuration.")
        require_session(session_id)
        not_implemented()

    @app.post("/api/v1/sessions/{session_id}/replays", response_model=ReplayResponse, status_code=201)
    async def replay(session_id: str, body: ReplayRequest):
        if not app.state.demo_tools_enabled:
            api_error(403, "DEMO_TOOLS_DISABLED", "Judge tools are disabled by backend configuration.")
        require_session(session_id)
        not_implemented()

    @app.get("/api/v1/sessions/{session_id}/events", response_class=StreamingResponse, responses={200: {"content": {"text/event-stream": {}}, "description": "MOCK event replay followed by heartbeat comments."}})
    async def events(
        session_id: str,
        request: Request,
        after: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[str | None, Header()] = None,
    ):
        require_session(session_id)
        if last_event_id is not None:
            if not last_event_id.isascii() or not last_event_id.isdigit() or len(last_event_id) > 18:
                api_error(422, "INVALID_CURSOR", "Last-Event-ID must be a nonnegative integer.")
            after = max(after, int(last_event_id))
        if after > fixture.snapshot.last_event_id:
            api_error(409, "SNAPSHOT_REQUIRED", "Event cursor is unavailable; reload the snapshot.", True)

        async def stream():
            for frame in fixture_frames(fixture, after):
                yield frame
            yield ": MOCK fixture replay; no live engine is connected\n\n"
            while not await request.is_disconnected():
                await asyncio.sleep(15)
                yield ": heartbeat\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/assets/{asset_id}.glb")
    async def asset(asset_id: str):
        api_error(404, "ASSET_NOT_FOUND", "Fixture manifests are examples; no GLB is published yet.")

    @app.get("/assets/{audio_id}.mp3")
    async def audio(audio_id: str):
        api_error(404, "ASSET_NOT_FOUND", "No TTS audio is published yet.")

    return app


app = create_app()
