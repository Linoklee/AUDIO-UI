"""Exercise a running development API using synthetic data only.

Run from backend/: .venv/Scripts/python.exe -m scripts.verify_docker
Creates a demo study and writes its access information under ignored data/.
Never prints manager passwords or bearer tokens.
"""

import argparse
import json
import secrets
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.config import Settings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    def call(method, path, body=None, token=None, expected=200):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(
            base + path,
            data=json.dumps(body).encode() if body is not None else None,
            method=method,
            headers=headers,
        )
        try:
            with urlopen(request, timeout=20) as response:
                status, raw = response.status, response.read()
        except HTTPError as exc:
            status, raw = exc.code, exc.read()
        if status != expected:
            raise RuntimeError(f"{method} {path}: expected {expected}, got {status}")
        return json.loads(raw) if raw else None

    assert call("GET", "/health")["status"] == "ok"
    call("GET", "/api/v1/curves", expected=401)
    password = Settings().manager_password
    if not password:
        raise RuntimeError("Configure MANAGER_PASSWORD in backend/.env first")
    admin = call("POST", "/api/v1/admin/session", {"password": password.get_secret_value()})
    token = admin["access_token"]
    try:
        package = json.loads(Path("examples/method_package.json").read_text(encoding="utf-8"))
        call("POST", "/api/v1/admin/methods/import", package, token)
        installed = call("GET", "/api/v1/admin/methods", token=token)
        assert any(method["key"] == package["method"]["key"] for method in installed)
        config = json.loads(Path("examples/study.json").read_text(encoding="utf-8"))
        config.update(
            title="Docker v0.3 verification (synthetic)", password=secrets.token_urlsafe(18)
        )
        config["methods"].append(package["method"]["key"])
        config["curve_count"] = 4
        study = call("POST", "/api/v1/admin/studies", config, token, expected=201)
        join_path = f"/api/v1/studies/{study['id']}/join"
        call("POST", join_path, {"password": "incorrect", "uid": "smoke-user-a"}, expected=401)
        user = call(
            "POST", join_path, {"password": config["password"], "uid": "smoke-user-a"}, expected=201
        )
        second = call(
            "POST", join_path, {"password": config["password"], "uid": "smoke-user-b"}, expected=201
        )
        call("GET", "/api/v1/admin/studies", token=user["access_token"], expected=403)
        edit = {key: value for key, value in config.items() if key != "password"}
        call("PUT", f"/api/v1/admin/studies/{study['id']}", edit, token, expected=409)
        while (
            task := call("GET", "/api/v1/participant/next", token=user["access_token"])
        ) is not None:
            body = {
                "task_id": task["task_id"],
                "score": 4,
                "comment": "Synthetic Docker verification",
            }
            call("POST", "/api/v1/participant/ratings", body, user["access_token"], expected=201)
            call(
                "POST",
                "/api/v1/participant/ratings",
                {**body, "score": 1},
                user["access_token"],
                expected=409,
            )
        progress = call("GET", "/api/v1/participant/progress", token=user["access_token"])
        assert progress["completed"] == progress["total"] == 4 and progress["finished"]
        other = call("GET", "/api/v1/participant/progress", token=second["access_token"])
        assert other["total"] == 4 and other["completed"] == 0
        stats = call("GET", f"/api/v1/admin/studies/{study['id']}/statistics", token=token)
        assert stats["participant_count"] == 2
        assert sum(method["rating_count"] for method in stats["methods"]) == 4
        assert all(method["mean_score"] == 4 for method in stats["methods"])
        Path("data").mkdir(exist_ok=True)
        Path("data/docker-demo-access.json").write_text(
            json.dumps(
                {
                    "study_id": study["id"],
                    "study_password": config["password"],
                    "completed_participant_token": user["access_token"],
                    "pending_participant_token": second["access_token"],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            json.dumps(
                {
                    "status": "passed",
                    "study_id": study["id"],
                    "participants": 2,
                    "curves_per_participant": 4,
                    "submitted_ratings": 4,
                    "access_details": "data/docker-demo-access.json",
                }
            )
        )
    finally:
        call("DELETE", "/api/v1/session", token=token, expected=204)


if __name__ == "__main__":
    main()
