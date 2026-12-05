import json

import pytest
from fastapi.testclient import TestClient

from app.contracts import FixtureBundle
from app.main import FIXTURE_PATH, create_app, fixture_frames


@pytest.fixture
def bundle():
    return FixtureBundle.model_validate_json(FIXTURE_PATH.read_text())


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DARWIN_DEMO_TOOLS_ENABLED", "false")
    with TestClient(create_app()) as client:
        yield client


def test_read_routes_share_one_mock_session(client, bundle):
    health = client.get("/api/v1/health").json()
    assert health == {"status": "mock", "contract_version": 2, "builder_status": "not_configured", "demo_tools_enabled": False}
    body = {"command_id": "cmd_create", "seed": "dragon_demo"}
    created = client.post("/api/v1/sessions", json=body)
    assert created.status_code == 201
    base = f"/api/v1/sessions/{bundle.snapshot.session_id}"
    assert created.json() == bundle.snapshot.model_dump(mode="json")
    assert client.post("/api/v1/sessions", json=body).json() == created.json()
    assert client.get(base).json() == created.json()
    for generation in bundle.generations:
        assert client.get(f"{base}/generations/{generation.generation_id}").json() == generation.model_dump(mode="json")
    assert client.get(f"{base}/jobs/{bundle.job.job_id}").json() == bundle.job.model_dump(mode="json")


def test_commands_never_claim_mock_success(client, bundle):
    base = f"/api/v1/sessions/{bundle.snapshot.session_id}"
    command = {"command_id": "cmd_goal", "expected_revision": bundle.snapshot.revision, "type": "set_goal", "payload": {"text": "Retrieve the seal."}}
    response = client.post(f"{base}/commands", json=command)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"
    callback = {"command_id": "cmd_loaded", "client_id": "client_1", "asset_id": bundle.manifest.asset_id, "status": "loaded", "error_code": None}
    assert client.post(f"{base}/jobs/{bundle.job.job_id}/client-result", json=callback).status_code == 503
    assert client.get(base).json() == bundle.snapshot.model_dump(mode="json")


@pytest.mark.parametrize("enabled,expected", [(False, 403), (True, 503)])
def test_judge_gate_is_backend_controlled(monkeypatch, bundle, enabled, expected):
    monkeypatch.setenv("DARWIN_DEMO_TOOLS_ENABLED", str(enabled).lower())
    with TestClient(create_app()) as client:
        base = f"/api/v1/sessions/{bundle.snapshot.session_id}"
        body = {"command_id": "cmd_judge", "fact_key": "dragon.can_hear", "value": False}
        intervention = client.post(f"{base}/interventions", json={**body, "expected_revision": bundle.snapshot.revision})
        replay = client.post(f"{base}/replays", json={**body, "generation_id": bundle.generations[-1].generation_id})
        assert intervention.status_code == replay.status_code == expected
        assert intervention.json()["error"]["code"] == ("NOT_IMPLEMENTED" if enabled else "DEMO_TOOLS_DISABLED")


def test_invalid_requests_have_shared_error_envelope(client, bundle):
    base = f"/api/v1/sessions/{bundle.snapshot.session_id}"
    response = client.post(f"{base}/commands", json={"command_id": "bad", "expected_revision": 0, "type": "set_goal", "payload": {"text": "x" * 1001}})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert "x" * 1001 not in response.text
    assert client.get("/api/v1/sessions/missing").status_code == 404
    assert client.get(bundle.manifest.url).status_code == 404


def test_sse_frames_are_ordered_and_resume_strictly_after_cursor(bundle):
    assert bundle.events
    cursor = bundle.events[0].event_id
    frames = list(fixture_frames(bundle, cursor))
    payloads = [json.loads(frame.split("data: ", 1)[1]) for frame in frames]
    assert [event["event_id"] for event in payloads] == [event.event_id for event in bundle.events if event.event_id > cursor]
    assert all("event: engine_event\n" in frame and frame.endswith("\n\n") for frame in frames)
    assert list(fixture_frames(bundle, bundle.snapshot.last_event_id)) == []


def test_sse_invalid_cursor_requests_snapshot_reset(client, bundle):
    path = f"/api/v1/sessions/{bundle.snapshot.session_id}/events"
    future = bundle.snapshot.last_event_id + 1
    assert client.get(f"{path}?after={future}").json()["error"]["code"] == "SNAPSHOT_REQUIRED"
    assert client.get(path, headers={"Last-Event-ID": str(future)}).status_code == 409
    assert client.get(path, headers={"Last-Event-ID": "bad"}).status_code == 422
    assert client.get(f"{path}?after=-1").status_code == 422


def test_openapi_exports_all_handoffs(client):
    schema = client.get("/openapi.json").json()
    assert "/api/v1/sessions/{session_id}/commands" in schema["paths"]
    assert "/api/v1/sessions/{session_id}/jobs/{job_id}/client-result" in schema["paths"]
    assert "WorldSnapshot" in schema["components"]["schemas"]
    for path in schema["paths"].values():
        for operation in path.values():
            assert operation["responses"]["422"]["description"] == "Request validation failed."
