import json

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from src.models import Curve
from src.schemas import CurveImport
from src.services import import_csv, import_curves
from tests.conftest import BACKEND, DEMO


def test_repeat_import_is_idempotent(application):
    with application.state.session_factory() as db:
        assert import_curves(db, DEMO) == (0, 3)


def test_conflicting_import_rolls_back_whole_batch(application, tmp_path):
    data = json.loads(DEMO.read_text())
    new = dict(data[0], external_id="new-original", sample_key="new-sample")
    data[1]["points"][-1]["value_db"] = 99
    path = tmp_path / "conflict.json"
    path.write_text(json.dumps([new, data[1]]))
    with application.state.session_factory() as db:
        with pytest.raises(ValueError, match="differs"):
            import_curves(db, path)
        assert db.scalar(select(func.count()).select_from(Curve)) == 3


def test_repeated_record_does_not_create_two_curves(application, tmp_path):
    curve = json.loads(DEMO.read_text())[0]
    curve.update(external_id="new-original", sample_key="new-sample")
    path = tmp_path / "repeated.json"
    path.write_text(json.dumps([curve, curve]))
    with application.state.session_factory() as db:
        assert import_curves(db, path) == (1, 1)
        assert db.scalar(select(func.count()).select_from(Curve)) == 4


def test_import_requires_curve_points():
    with pytest.raises(ValidationError):
        CurveImport(external_id="x", sample_key="s", method="original", points=[])


def test_csv_import_preserves_frequencies_values_and_missing_points(application):
    with application.state.session_factory() as db:
        path = BACKEND / "examples" / "demo_curves.csv"
        assert import_csv(db, path) == (2, 0)
        assert import_csv(db, path) == (0, 2)
        curves = db.scalars(
            select(Curve).where(Curve.external_id.like("csv-row-%")).order_by(Curve.sample_key)
        ).all()
        assert len(curves) == 2
        assert curves[0].method == "original"
        assert [point["frequency_hz"] for point in curves[0].points] == [
            125,
            250,
            500,
            1000,
            2000,
            4000,
        ]
        assert [point["value_db"] for point in curves[0].points] == [30, 40, 45, 50, None, None]
        assert curves[0].points[-1]["origin"] == "missing"
        assert curves[1].points[0]["value_db"] == 0
        assert curves[1].points[0]["origin"] == "measured"


def test_csv_import_command(application, monkeypatch, capsys):
    from src import cli
    from src.config import Settings

    settings = Settings(
        database_url=application.state.engine.url.render_as_string(hide_password=False),
        _env_file=None,
    )
    monkeypatch.setattr(cli, "Settings", lambda: settings)
    monkeypatch.setattr(
        "sys.argv",
        [
            "src.cli",
            "import-csv",
            str(BACKEND / "examples" / "demo_curves.csv"),
        ],
    )
    cli.main()
    assert "Imported 2 curves; skipped 0" in capsys.readouterr().out
    with application.state.session_factory() as db:
        assert (
            db.scalar(select(Curve).where(Curve.external_id == "csv-row-000001-original"))
            is not None
        )
