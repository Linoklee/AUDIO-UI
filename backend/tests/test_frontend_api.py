"""前端需要的任务浏览、统一提交和管理员恢复会话。"""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from tests.conftest import BACKEND

BATCH_URL = "/api/v1/participant/ratings/batch"
TASKS_URL = "/api/v1/participant/tasks"


def test_task_list_is_private_ordered_and_blind(client, admin, join):
    first = join("first")
    second = join("second")
    tasks = client.get(TASKS_URL, headers=first).json()
    assert [task["position"] for task in tasks] == [1, 2, 3]
    assert all(task["score"] is None and task["submitted_at"] is None for task in tasks)
    other_tasks = client.get(TASKS_URL, headers=second).json()
    assert {task["task_id"] for task in tasks}.isdisjoint(task["task_id"] for task in other_tasks)
    current = client.get("/api/v1/participant/next", headers=first).json()
    for task in [*tasks, current]:
        assert "method" not in task and "external_id" not in task and "curve_id" not in task
        assert all(set(point) == {"frequency_hz", "value_db"} for point in task["points"])
    assert any(point["value_db"] is None for task in tasks for point in task["points"])
    # 管理员仍然能读取完整数据。
    curves = admin.get("/api/v1/curves").json()["items"]
    assert all("origin" in point for curve in curves for point in curve["points"])


def test_partial_batch_retry_resume_and_statistics(client, admin, study, join):
    headers = join()
    tasks = client.get(TASKS_URL, headers=headers).json()
    ratings = [
        {"task_id": tasks[2]["task_id"], "score": 5, "comment": "Last graph"},
        {"task_id": tasks[0]["task_id"], "score": 2},
    ]
    response = client.post(BATCH_URL, headers=headers, json={"ratings": ratings})
    assert response.status_code == 201
    retry = client.post(BATCH_URL, headers=headers, json={"ratings": ratings})
    assert retry.status_code == 201 and retry.json() == response.json()
    progress = client.get("/api/v1/participant/progress", headers=headers).json()
    assert progress["completed"] == 2 and progress["finished"] is False
    saved = client.get(TASKS_URL, headers=headers).json()
    assert [task["score"] for task in saved] == [2, None, 5]
    assert saved[2]["comment"] == "Last graph" and saved[2]["submitted_at"] is not None
    assert client.get("/api/v1/participant/next", headers=headers).json()["position"] == 2
    # 旧的单条接口仍可完成剩下的任务。
    assert (
        client.post(
            "/api/v1/participant/ratings",
            headers=headers,
            json={"task_id": tasks[1]["task_id"], "score": 3},
        ).status_code
        == 201
    )
    assert client.get("/api/v1/participant/progress", headers=headers).json()["finished"]
    stats = admin.get(f"/api/v1/admin/studies/{study['id']}/statistics").json()
    assert sum(method["rating_count"] for method in stats["methods"]) == 3


@pytest.mark.parametrize("problem", ["foreign", "missing", "score", "duplicate", "final"])
def test_invalid_batch_saves_nothing(client, join, problem):
    headers = join("owner")
    other = join("other")
    tasks = client.get(TASKS_URL, headers=headers).json()
    valid = {"task_id": tasks[0]["task_id"], "score": 3}
    invalid = {"task_id": tasks[1]["task_id"], "score": 4}
    expected_status = 422
    initial_completed = 0
    if problem == "foreign":
        invalid["task_id"] = client.get(TASKS_URL, headers=other).json()[0]["task_id"]
        expected_status = 404
    elif problem == "missing":
        invalid["task_id"] = 999999
        expected_status = 404
    elif problem == "score":
        invalid["score"] = 999
    elif problem == "duplicate":
        invalid["task_id"] = valid["task_id"]
    else:
        assert (
            client.post(BATCH_URL, headers=headers, json={"ratings": [invalid]}).status_code == 201
        )
        invalid["score"] = 1
        expected_status = 409
        initial_completed = 1
    response = client.post(BATCH_URL, headers=headers, json={"ratings": [valid, invalid]})
    assert response.status_code == expected_status
    assert (
        client.get("/api/v1/participant/progress", headers=headers).json()["completed"]
        == initial_completed
    )
    assert client.get(TASKS_URL, headers=headers).json()[0]["score"] is None


@pytest.mark.parametrize("score", ["3", True, 2.5, None])
def test_batch_requires_integer_scores(client, join, score):
    headers = join()
    task = client.get(TASKS_URL, headers=headers).json()[0]
    response = client.post(
        BATCH_URL, headers=headers, json={"ratings": [{"task_id": task["task_id"], "score": score}]}
    )
    assert response.status_code == 422


def test_batch_access_and_empty_input(client, admin, join):
    assert client.post(BATCH_URL, json={"ratings": []}).status_code == 401
    assert admin.post(BATCH_URL, json={"ratings": []}).status_code == 403
    assert client.post(BATCH_URL, headers=join(), json={"ratings": []}).status_code == 422


def test_only_manager_can_recover_session_and_old_tokens_expire(client, admin, study, join):
    original = join("doctor-01")
    task = client.get(TASKS_URL, headers=original).json()[0]
    client.post(
        BATCH_URL, headers=original, json={"ratings": [{"task_id": task["task_id"], "score": 4}]}
    )
    url = f"/api/v1/admin/studies/{study['id']}/participants/doctor-01/session"
    assert client.post(url).status_code == 401
    assert client.post(url, headers=original).status_code == 403
    old_headers = original
    for _ in range(2):
        response = admin.post(url)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert client.get(TASKS_URL, headers=old_headers).status_code == 401
        restored = {"Authorization": f"Bearer {response.json()['access_token']}"}
        progress = client.get("/api/v1/participant/progress", headers=restored).json()
        assert progress["completed"] == 1 and progress["uid"] == "doctor-01"
        old_headers = restored
    assert admin.post(url.replace("doctor-01", "missing")).status_code == 404
    assert admin.post(url.replace(f"/{study['id']}/", "/999999/")).status_code == 404


@pytest.mark.parametrize(
    ("field", "value"),
    [("title", "x" * 201), ("methods", ["x" * 101])],
)
def test_study_length_limits(admin, study_payload, field, value):
    study_payload[field] = value
    assert admin.post("/api/v1/admin/studies", json=study_payload).status_code == 422


def test_comment_length_limit(client, join):
    headers = join()
    task = client.get(TASKS_URL, headers=headers).json()[0]
    rating = {"task_id": task["task_id"], "score": 3, "comment": "x" * 2001}
    assert client.post(BATCH_URL, headers=headers, json={"ratings": [rating]}).status_code == 422
    assert (
        client.post("/api/v1/participant/ratings", headers=headers, json=rating).status_code == 422
    )
    rating["comment"] = "x" * 2000
    assert client.post(BATCH_URL, headers=headers, json={"ratings": [rating]}).status_code == 201


@pytest.mark.parametrize(
    ("section", "field", "length"),
    [
        ("method", "key", 101),
        ("method", "display_name", 201),
        ("method", "description", 2001),
        ("curve", "external_id", 101),
        ("curve", "sample_key", 101),
        ("curve", "method", 101),
    ],
)
def test_import_length_limits(admin, section, field, length):
    package = json.loads((BACKEND / "examples" / "method_package.json").read_text())
    target = package["method"] if section == "method" else package["curves"][0]
    target[field] = "x" * length
    assert admin.post("/api/v1/admin/methods/import", json=package).status_code == 422


def test_batch_uses_custom_scale_and_accepts_retries_with_new_ratings(client, admin, study_payload):
    study_payload["rating_scale"] = [{"score": 0, "label": "No"}, {"score": 10, "label": "Yes"}]
    study = admin.post("/api/v1/admin/studies", json=study_payload).json()
    session = client.post(
        f"/api/v1/studies/{study['id']}/join",
        json={"password": "test-study-password", "uid": "custom-scale"},
    ).json()
    headers = {"Authorization": f"Bearer {session['access_token']}"}
    tasks = client.get(TASKS_URL, headers=headers).json()
    first = {"task_id": tasks[0]["task_id"], "score": 0}
    second = {"task_id": tasks[2]["task_id"], "score": 10}
    assert client.post(BATCH_URL, headers=headers, json={"ratings": [first]}).status_code == 201
    assert (
        client.post(BATCH_URL, headers=headers, json={"ratings": [second, first]}).status_code
        == 201
    )
    assert client.get("/api/v1/participant/progress", headers=headers).json()["completed"] == 2


def test_concurrent_same_uid_join_returns_conflict(application, study):
    barrier = Barrier(2)

    def join_at_once():
        client = TestClient(application)
        barrier.wait(timeout=10)
        return client.post(
            f"/api/v1/studies/{study['id']}/join",
            json={"uid": "same-uid", "password": "test-study-password"},
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: join_at_once(), range(2)))
    assert sorted(results) == [201, 409]


def test_concurrent_identical_batches_are_saved_once(application, client, join):
    headers = join()
    task = client.get(TASKS_URL, headers=headers).json()[0]
    body = {"ratings": [{"task_id": task["task_id"], "score": 3}]}
    barrier = Barrier(2)

    def submit_at_once():
        other_client = TestClient(application)
        barrier.wait(timeout=10)
        return other_client.post(BATCH_URL, headers=headers, json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: submit_at_once(), range(2)))
    assert all(response.status_code == 201 for response in responses)
    assert responses[0].json() == responses[1].json()
    assert client.get("/api/v1/participant/progress", headers=headers).json()["completed"] == 1


def test_join_and_configuration_update_keep_assignments_consistent(
    application, admin, study, study_payload
):
    barrier = Barrier(2)
    config = {key: value for key, value in study_payload.items() if key != "password"}
    config["curve_count"] = 1

    def join_at_once():
        client = TestClient(application)
        barrier.wait(timeout=10)
        return client.post(
            f"/api/v1/studies/{study['id']}/join",
            json={"uid": "concurrent-user", "password": "test-study-password"},
        )

    def update_at_once():
        client = TestClient(application)
        barrier.wait(timeout=10)
        return client.put(
            f"/api/v1/admin/studies/{study['id']}", headers=admin.headers, json=config
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        joining = pool.submit(join_at_once)
        updating = pool.submit(update_at_once)
        session = joining.result()
        changed = updating.result()
    assert session.status_code == 201
    assert changed.status_code in (200, 409)
    headers = {"Authorization": f"Bearer {session.json()['access_token']}"}
    tasks = admin.get(TASKS_URL, headers=headers).json()
    current = admin.get(f"/api/v1/admin/studies/{study['id']}").json()
    assert len(tasks) == current["curve_count"] == (1 if changed.status_code == 200 else 3)
