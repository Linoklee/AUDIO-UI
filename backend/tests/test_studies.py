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
    tasks = client.get("/api/v1/participant/tasks", headers=first).json()
    ratings = [{"task_id": task["task_id"], "score": 4} for task in tasks]
    ratings[0]["comment"] = "Looks plausible"
    url = "/api/v1/participant/ratings/batch"
    body = {"ratings": ratings}
    assert client.post(url, headers=second, json=body).status_code == 404
    response = client.post(url, headers=first, json=body)
    assert response.status_code == 201
    assert client.post(url, headers=first, json=body).json() == response.json()
    ratings[0]["comment"] = "Changed"
    assert client.post(url, headers=first, json=body).status_code == 409
    progress = client.get("/api/v1/participant/progress", headers=first).json()
    assert progress["total"] == progress["completed"] == 3
    assert progress["finished"] is True
    assert client.get("/api/v1/participant/progress", headers=second).json()["completed"] == 0
    stats = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics").json()
    assert stats["participant_count"] == 2
    assert sum(row["rating_count"] for row in stats["methods"]) == 3
    assert all(row["mean_score"] == 4 for row in stats["methods"])
    assert "participants" not in stats
    for row in stats["methods"]:
        assert set(row) == {"method", "curve_count", "rating_count", "mean_score"}
        assert row["curve_count"] == 1
    feedback = admin.get(f"/api/v1/admin/studies/{study['id']}/feedback?limit=1").json()
    assert feedback["total"] == 3
    assert feedback["items"][0]["comment"] == "Looks plausible"
    assert feedback["items"][0]["uid"] == "doctor-01"
    page = admin.get(f"/api/v1/admin/studies/{study['id']}/feedback?offset=1").json()
    assert page["total"] == 3
    assert len(page["items"]) == 2


def test_study_is_listed_and_cannot_be_edited(admin, study, study_payload):
    url = f"/api/v1/admin/studies/{study['id']}"
    assert admin.get(url).status_code == 404
    assert admin.put(url, json=study_payload).status_code == 404
    assert admin.get("/api/v1/admin/studies").json() == [study]


def test_two_ratings_for_one_curve(client, admin, study, join):
    for uid, score in [("first", 2), ("second", 5)]:
        headers = join(uid)
        task = client.get("/api/v1/participant/tasks", headers=headers).json()[0]
        body = {"ratings": [{"task_id": task["task_id"], "score": score}]}
        response = client.post("/api/v1/participant/ratings/batch", headers=headers, json=body)
        assert response.status_code == 201

    stats = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics").json()
    assert stats["methods"][0] == {
        "method": "original",
        "curve_count": 1,
        "rating_count": 2,
        "mean_score": 3.5,
    }


def test_statistics_before_anyone_joins(admin, study):
    stats = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics").json()
    assert stats["participant_count"] == 0
    assert len(stats["methods"]) == 3
    for method in stats["methods"]:
        assert method["rating_count"] == 0
        assert method["mean_score"] is None
        assert method["curve_count"] == 1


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
    task = client.get("/api/v1/participant/tasks", headers=headers).json()[0]
    assert (
        client.post(
            "/api/v1/participant/ratings/batch",
            headers=headers,
            json={"ratings": [{"task_id": task["task_id"], "score": 3}]},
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
        tasks = restarted.get("/api/v1/participant/tasks", headers=headers).json()
        assert [item["score"] for item in tasks] == [3, None, None]
