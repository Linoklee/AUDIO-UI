from datetime import UTC, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.auth import session_expired, token_hash
from src.config import Settings
from src.main import create_app
from src.models import AccessSession, Study


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_session_expiry_respects_database_timezone():
    offset = timezone(timedelta(hours=2))
    expired = AccessSession(
        expires_at=(datetime.now(UTC) - timedelta(minutes=10)).astimezone(offset)
    )
    valid = AccessSession(expires_at=(datetime.now(UTC) + timedelta(minutes=10)).astimezone(offset))
    assert session_expired(expired) is True
    assert session_expired(valid) is False


def test_health_requires_migrations(database_url):
    app = create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 503


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/curves",
        "/api/v1/admin/methods",
        "/api/v1/admin/studies",
        "/api/v1/admin/studies/1/statistics",
        "/api/v1/admin/studies/1/feedback",
        "/api/v1/participant/progress",
        "/api/v1/participant/tasks",
    ],
)
def test_anonymous_requests_are_rejected(client, path):
    assert client.get(path).status_code == 401


def test_manager_authentication_logout_and_expiry(client, application):
    assert client.post("/api/v1/admin/session", json={"password": "wrong"}).status_code == 401
    response = client.post("/api/v1/admin/session", json={"password": "test-manager-password"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/admin/studies", headers=headers).status_code == 200
    with application.state.session_factory() as db:
        session = db.get(AccessSession, token_hash(token))
        assert session.token_hash != token
        session.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/v1/admin/studies", headers=headers).status_code == 401
    response = client.post("/api/v1/admin/session", json={"password": "test-manager-password"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    assert client.delete("/api/v1/session", headers=headers).status_code == 204
    assert client.get("/api/v1/admin/studies", headers=headers).status_code == 401


def test_no_default_manager_password(database_url):
    app = create_app(
        Settings(
            database_url=database_url,
            manager_password=None,
            _env_file=None,
        )
    )
    with TestClient(app) as client:
        assert (
            client.post("/api/v1/admin/session", json={"password": "anything"}).status_code == 503
        )


def test_manager_curves_pagination_and_missing_values(admin):
    first = admin.get("/api/v1/curves", params={"limit": 1}).json()
    assert first["total"] == 3
    assert len(first["items"]) == 1
    original = first["items"][0]
    assert original["points"][-1] == {
        "frequency_hz": 4000,
        "value_db": None,
        "origin": "missing",
    }
    second = admin.get("/api/v1/curves", params={"offset": 1, "limit": 1}).json()
    assert second["items"][0]["id"] != original["id"]
    assert admin.get("/api/v1/curves/1").status_code == 404


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"offset": -1}])
def test_invalid_pagination(admin, params):
    assert admin.get("/api/v1/curves", params=params).status_code == 422


def test_participant_cannot_enter_management_or_choose_count(client, study, join):
    headers = join("doctor-01")
    for path in [
        "/api/v1/admin/studies",
        "/api/v1/admin/methods",
        "/api/v1/curves",
        f"/api/v1/admin/studies/{study['id']}/statistics",
        f"/api/v1/admin/studies/{study['id']}/feedback",
    ]:
        assert client.get(path, headers=headers).status_code == 403
    joined = client.post(
        f"/api/v1/studies/{study['id']}/join",
        json={"password": "test-study-password", "uid": "another-doctor", "curve_count": 1},
    )
    assert joined.status_code == 201
    # 请求里多写 curve_count 不会改变服务器给这个人的任务数量。
    participant_headers = {"Authorization": f"Bearer {joined.json()['access_token']}"}
    assert (
        client.get("/api/v1/participant/progress", headers=participant_headers).json()["total"] == 3
    )


def test_study_password_uid_and_hashes(client, study, join, application):
    url = f"/api/v1/studies/{study['id']}/join"
    assert client.post(url, json={"password": "wrong", "uid": "anonymous-01"}).status_code == 401
    assert client.post(url, json={}).status_code == 422
    headers = join("anonymous-01")
    assert (
        client.get("/api/v1/participant/progress", headers=headers).json()["uid"] == "anonymous-01"
    )
    assert (
        client.post(
            url, json={"password": "test-study-password", "uid": "anonymous-01"}
        ).status_code
        == 409
    )
    assert client.post(url, json={"password": "test-study-password"}).status_code == 422
    assert client.post(url, json={"password": "test-study-password", "uid": ""}).status_code == 422
    with application.state.session_factory() as db:
        saved = db.get(Study, study["id"])
        assert saved.password_hash.startswith("scrypt$")
        assert "test-study-password" not in saved.password_hash
        assert db.scalar(select(Study.started_at).where(Study.id == study["id"])) is not None
    assert "password" not in study and "password_hash" not in study


def test_legacy_update_endpoint_has_been_removed(admin):
    assert admin.put("/api/v1/curves/1/ratings/doctor-01", json={"score": 4}).status_code == 404


def test_cors_preflight(client):
    response = client.options(
        "/api/v1/participant/ratings/batch",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,authorization",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_openapi_contract(client):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["version"] == "0.3.0"
    assert "post" in schema["paths"]["/api/v1/participant/ratings/batch"]
    assert "/api/v1/curves/{curve_id}/ratings/{evaluator_id}" not in schema["paths"]
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    assert "/api/v1/statistics/methods" not in schema["paths"]
    assert "/api/v1/admin/studies/{study_id}/status" not in schema["paths"]
    for path in [
        "/api/v1/admin/studies/{study_id}/participants/{uid}/session",
        "/api/v1/admin/methods/import",
        "/api/v1/participant/ratings",
        "/api/v1/participant/next",
    ]:
        assert path not in schema["paths"]
    assert "/api/v1/curves/{curve_id}" not in schema["paths"]
    assert "/api/v1/admin/studies/{study_id}" not in schema["paths"]
    curves = schema["paths"]["/api/v1/curves"]["get"]
    feedback = schema["paths"]["/api/v1/admin/studies/{study_id}/feedback"]["get"]
    assert {p["name"] for p in curves["parameters"]} == {"limit", "offset"}
    assert {p["name"] for p in feedback["parameters"]} == {"study_id", "limit", "offset"}
    stats = schema["paths"]["/api/v1/admin/studies/{study_id}/statistics"]["get"]
    assert [param["name"] for param in stats["parameters"]] == ["study_id"]
    assert "participants" not in schema["components"]["schemas"]["StudyStatistics"]["properties"]


def test_removed_endpoints_are_unavailable(admin, study):
    assert admin.get("/api/v1/statistics/methods").status_code == 404
    assert (
        admin.patch(
            f"/api/v1/admin/studies/{study['id']}/status", json={"active": False}
        ).status_code
        == 404
    )
    url = f"/api/v1/admin/studies/{study['id']}/participants/some-uid/session"
    assert admin.post(url).status_code == 404
    assert admin.post("/api/v1/admin/methods/import").status_code == 404
    assert admin.post("/api/v1/participant/ratings").status_code == 404
    assert admin.get("/api/v1/participant/next").status_code == 404
