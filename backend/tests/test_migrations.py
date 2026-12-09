from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from src.database import make_engine
from tests.conftest import BACKEND


def test_upgrade_preserves_original_curves_and_legacy_ratings(database_url):
    url = database_url
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "0001")
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO curves (id, external_id, sample_key, method, points, metrics) "
                "VALUES (1, 'legacy-original', 'legacy-sample', 'original', '[]', '{}')"
            )
        )
        connection.execute(
            text("INSERT INTO ratings (curve_id, evaluator_id, score) VALUES (1, 'legacy-user', 4)")
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert (
            connection.scalar(text("SELECT score FROM ratings WHERE evaluator_id='legacy-user'"))
            == 4
        )
        assert (
            connection.scalar(text("SELECT external_id FROM curves WHERE id=1"))
            == "legacy-original"
        )
        assert connection.scalar(text("SELECT key FROM imputation_methods")) == "original"
    engine.dispose()


def test_simplification_preserves_existing_study_progress(database_url):
    url = database_url
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "0002")
    engine = make_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO curves (id, external_id, sample_key, method, points, metrics) "
                "VALUES (1, 'existing', 'sample', 'original', '[]', '{}')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO studies "
                "(id, title, password_hash, curve_count, methods, curve_ids, rating_scale, active) "
                "VALUES (1, 'Existing study', 'existing-hash', 1, '[\"original\"]', '[1]', "
                ":scale, TRUE)"
            ),
            {"scale": '[{"score":1,"label":"A"},{"score":2,"label":"B"}]'},
        )
        connection.execute(
            text("INSERT INTO participants (id, study_id, uid) VALUES (1, 1, 'existing-uid')")
        )
        connection.execute(
            text(
                "INSERT INTO evaluation_tasks (id, participant_id, curve_id, position) "
                "VALUES (1, 1, 1, 1)"
            )
        )
        connection.execute(text("INSERT INTO submissions (task_id, score) VALUES (1, 2)"))
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT uid FROM participants WHERE id=1")) == "existing-uid"
        assert connection.scalar(text("SELECT score FROM submissions WHERE task_id=1")) == 2
        assert connection.scalar(text("SELECT position FROM evaluation_tasks WHERE id=1")) == 1
        assert "active" not in {
            column["name"] for column in inspect(connection).get_columns("studies")
        }
    engine.dispose()
