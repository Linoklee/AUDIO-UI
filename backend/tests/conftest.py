import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from src.config import Settings
from src.database import make_engine
from src.main import create_app
from src.services import import_curves

BACKEND = Path(__file__).resolve().parents[1]
DEMO = BACKEND / "examples" / "demo_curves.json"


@pytest.fixture
def database_url():
    # Each test owns a fresh schema in the dedicated PostgreSQL test database.
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.fail("Set TEST_DATABASE_URL to a dedicated PostgreSQL test database")
    engine = make_engine(url)
    schema = f"test_{uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    isolated_url = make_url(url).update_query_dict({"options": f"-csearch_path={schema}"})
    try:
        yield isolated_url.render_as_string(hide_password=False)
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()


@pytest.fixture
def application(database_url):
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")
    app = create_app(
        Settings(
            database_url=database_url, manager_password="test-manager-password", _env_file=None
        )
    )
    with app.state.session_factory() as db:
        import_curves(db, DEMO)
    try:
        yield app
    finally:
        app.state.engine.dispose()


@pytest.fixture
def client(application):
    with TestClient(application) as client:
        yield client


@pytest.fixture
def admin(application):
    with TestClient(application) as client:
        response = client.post("/api/v1/admin/session", json={"password": "test-manager-password"})
        assert response.status_code == 200
        client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
        yield client


@pytest.fixture
def study_payload():
    return {
        "title": "Test study",
        "password": "test-study-password",
        "curve_count": 3,
        "methods": ["original", "demo_method_a", "demo_method_b"],
        "rating_scale": [{"score": score, "label": f"Rating {score}"} for score in range(1, 6)],
    }


@pytest.fixture
def study(admin, study_payload):
    response = admin.post("/api/v1/admin/studies", json=study_payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def join(client, study):
    def enroll(uid="test-participant"):
        body = {"password": "test-study-password", "uid": uid}
        response = client.post(f"/api/v1/studies/{study['id']}/join", json=body)
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return enroll
