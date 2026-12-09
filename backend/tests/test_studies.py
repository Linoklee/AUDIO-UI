import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from src.config import Settings
from src.main import create_app
from src.models import EvaluationTask, Participant


def test_full_study_fixed_assignments_final_ratings_and_statistics(
    client, admin, study, join, application
):
    first = join("doctor-01")
    second = join("doctor-02")
    with application.state.session_factory() as db:
        people = db.scalars(select(Participant).order_by(Participant.uid)).all()
        pools = [
            list(
                db.scalars(
                    select(EvaluationTask.curve_id)
                    .where(EvaluationTask.participant_id == person.id)
                    .order_by(EvaluationTask.position)
                )
            )
            for person in people
        ]
        assert pools[0] == pools[1] == study["curve_ids"]
    task = client.get("/api/v1/participant/next", headers=first).json()
    assert "method" not in task and "external_id" not in task
    assert task["position"] == 1
    assert client.get("/api/v1/participant/next", headers=first).json() == task
    body = {"task_id": task["task_id"], "score": 4, "comment": "Looks plausible"}
    assert client.post("/api/v1/participant/ratings", headers=first, json=body).status_code == 201
    assert client.post("/api/v1/participant/ratings", headers=first, json=body).status_code == 409
    assert (
        client.post(
            "/api/v1/participant/ratings", headers=first, json={**body, "score": 1}
        ).status_code
        == 409
    )
    assert client.post("/api/v1/participant/ratings", headers=second, json=body).status_code == 404
    while (task := client.get("/api/v1/participant/next", headers=first).json()) is not None:
        assert (
            client.post(
                "/api/v1/participant/ratings",
                headers=first,
                json={"task_id": task["task_id"], "score": 4},
            ).status_code
            == 201
        )
    progress = client.get("/api/v1/participant/progress", headers=first).json()
    assert progress["total"] == progress["completed"] == 3
    assert progress["finished"] is True
    assert client.get("/api/v1/participant/progress", headers=second).json()["completed"] == 0
    stats = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics").json()
    assert stats["participant_count"] == 2
    assert sum(row["rating_count"] for row in stats["methods"]) == 3
    assert all(row["mean_score"] == 4 for row in stats["methods"])
    assert stats["participants"][0]["completed_count"] == 3
    assert stats["participants"][1]["mean_score"] is None
    filtered = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics?uid=doctor-02").json()
    assert filtered["participant_count"] == 1
    assert all(row["rating_count"] == 0 for row in filtered["methods"])
    feedback = admin.get(f"/api/v1/admin/studies/{study['id']}/feedback?limit=1").json()
    assert feedback["total"] == 3
    assert feedback["items"][0]["comment"] == "Looks plausible"
    assert feedback["items"][0]["uid"] == "doctor-01"
    assert (
        admin.get(f"/api/v1/admin/studies/{study['id']}/feedback?uid=doctor-02").json()["total"]
        == 0
    )


def test_configuration_changes_only_before_first_join(admin, study, study_payload, join):
    config = {key: value for key, value in study_payload.items() if key != "password"}
    config["title"] = "Updated study"
    url = f"/api/v1/admin/studies/{study['id']}"
    assert admin.put(url, json=config).status_code == 200
    join()
    assert admin.put(url, json=config).status_code == 409
    assert admin.get(url).json()["title"] == "Updated study"


def test_custom_scale_and_no_skipping(client, admin, study_payload, application):
    study_payload["rating_scale"] = [
        {"score": 0, "label": "Unplausibel"},
        {"score": 10, "label": "Plausibel"},
    ]
    study = admin.post("/api/v1/admin/studies", json=study_payload).json()
    session = client.post(
        f"/api/v1/studies/{study['id']}/join",
        json={"password": "test-study-password", "uid": "custom-scale-user"},
    ).json()
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    first = client.get("/api/v1/participant/next", headers=headers).json()
    with application.state.session_factory() as db:
        future_id = db.scalar(select(EvaluationTask.id).where(EvaluationTask.position == 2))
    assert (
        client.post(
            "/api/v1/participant/ratings", headers=headers, json={"task_id": future_id, "score": 10}
        ).status_code
        == 409
    )
    body = {"task_id": first["task_id"], "score": 5}
    assert client.post("/api/v1/participant/ratings", headers=headers, json=body).status_code == 422
    assert (
        client.post(
            "/api/v1/participant/ratings", headers=headers, json={**body, "score": 0}
        ).status_code
        == 201
    )
    stats = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics").json()
    assert all(set(row["distribution"]) == {"0", "10"} for row in stats["methods"])
    assert sum(row["rating_count"] for row in stats["methods"]) == 1


@pytest.mark.parametrize("score", [True, "3", 2.5, None])
def test_non_integer_score_rejected(client, join, score):
    headers = join()
    task = client.get("/api/v1/participant/next", headers=headers).json()
    assert (
        client.post(
            "/api/v1/participant/ratings",
            headers=headers,
            json={"task_id": task["task_id"], "score": score},
        ).status_code
        == 422
    )
    assert client.get("/api/v1/participant/progress", headers=headers).json()["completed"] == 0


@pytest.mark.parametrize(
    "change",
    [
        {"curve_count": 0},
        {"curve_count": 4},
        {"methods": ["not-installed"]},
        {"methods": ["original", "original"]},
        {"rating_scale": [{"score": 1, "label": "Only one"}]},
        {"rating_scale": [{"score": 1, "label": "A"}, {"score": 1, "label": "B"}]},
        {"password": ""},
    ],
)
def test_invalid_study_configuration(admin, study_payload, change):
    assert admin.post("/api/v1/admin/studies", json={**study_payload, **change}).status_code == 422


def test_progress_and_session_survive_app_restart(client, join, application):
    headers = join("persistent-anonymous-uid")
    task = client.get("/api/v1/participant/next", headers=headers).json()
    assert (
        client.post(
            "/api/v1/participant/ratings",
            headers=headers,
            json={"task_id": task["task_id"], "score": 3},
        ).status_code
        == 201
    )
    app = create_app(
        Settings(
            database_url=application.state.engine.url.render_as_string(hide_password=False),
            _env_file=None,
        )
    )
    with TestClient(app) as restarted:
        progress = restarted.get("/api/v1/participant/progress", headers=headers).json()
        assert progress["uid"] == "persistent-anonymous-uid" and progress["completed"] == 1
        assert restarted.get("/api/v1/participant/next", headers=headers).json()["position"] == 2
