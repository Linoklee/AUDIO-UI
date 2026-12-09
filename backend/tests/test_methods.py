import json

from tests.conftest import BACKEND


def test_json_method_discovery_and_study_selection(admin, study_payload):
    package = json.loads((BACKEND / "examples" / "method_package.json").read_text())
    response = admin.post("/api/v1/admin/methods/import", json=package)
    assert response.status_code == 200
    assert response.json()["imported"] == 1
    installed = admin.get("/api/v1/admin/methods").json()
    assert package["method"] in installed
    assert admin.post("/api/v1/admin/methods/import", json=package).json()["skipped"] == 1
    study_payload.update(methods=[package["method"]["key"]], curve_count=1)
    study = admin.post("/api/v1/admin/studies", json=study_payload)
    assert study.status_code == 201
    assert study.json()["methods"] == ["demo_method_c_v1"]


def test_bad_method_import_is_atomic(admin):
    package = json.loads((BACKEND / "examples" / "method_package.json").read_text())
    conflicting = dict(package["curves"][0], external_id="another-id-for-the-same-curve")
    package["curves"].append(conflicting)
    assert admin.post("/api/v1/admin/methods/import", json=package).status_code == 409
    assert all(
        method["key"] != "demo_method_c_v1" for method in admin.get("/api/v1/admin/methods").json()
    )
    assert admin.get("/api/v1/curves").json()["total"] == 3


def test_mismatched_method_key_rejected(admin):
    package = json.loads((BACKEND / "examples" / "method_package.json").read_text())
    package["curves"][0]["method"] = "another-method"
    assert admin.post("/api/v1/admin/methods/import", json=package).status_code == 422


def test_import_does_not_change_an_existing_study_pool(admin, study):
    package = json.loads((BACKEND / "examples" / "method_package.json").read_text())
    assert admin.post("/api/v1/admin/methods/import", json=package).status_code == 200
    current = admin.get(f"/api/v1/admin/studies/{study['id']}").json()
    assert current["curve_ids"] == study["curve_ids"]
    assert current["methods"] == study["methods"]
