import json

import pytest
from pydantic import ValidationError

from src.schemas import CurveImport
from src.services import import_curves
from tests.conftest import DEMO


def test_new_method_from_curve_file(admin, application, study, study_payload, tmp_path):
    curve = json.loads(DEMO.read_text(encoding="utf-8"))[1]
    curve.update(method="method_c", external_id="demo-001-method-c")
    path = tmp_path / "curves.json"
    path.write_text(json.dumps([curve]), encoding="utf-8")
    with application.state.session_factory() as db:
        assert import_curves(db, path) == (1, 0)
        assert import_curves(db, path) == (0, 1)
    methods = admin.get("/api/v1/admin/methods").json()
    assert {"key": "method_c", "display_name": "method_c", "description": ""} in methods
    assert admin.get("/api/v1/admin/studies").json() == [study]

    study_payload.update(methods=["method_c"], curve_count=1)
    response = admin.post("/api/v1/admin/studies", json=study_payload)
    assert response.status_code == 201
    assert response.json()["methods"] == ["method_c"]


@pytest.mark.parametrize("field", ["external_id", "sample_key", "method"])
def test_curve_import_length_limits(field):
    curve = json.loads(DEMO.read_text(encoding="utf-8"))[0]
    curve[field] = "x" * 101
    with pytest.raises(ValidationError):
        CurveImport.model_validate(curve)
