from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.core import config
from app.main import create_app
from app.storage import db


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data_dir = tmp_path / "data"
    ws_dir = data_dir / "workspaces"
    db_path = data_dir / "test.db"
    monkeypatch.setattr(config, "DATA_DIR", data_dir)
    monkeypatch.setattr(config, "WORKSPACES_DIR", ws_dir)
    monkeypatch.setattr(config, "DB_PATH", db_path)
    monkeypatch.setattr(db, "DB_PATH", db_path)
    monkeypatch.setattr("app.ingestion.service.WORKSPACES_DIR", ws_dir)
    routes.import_limiter.reset()
    routes.analyse_limiter.reset()
    app = create_app()
    with TestClient(app) as tc:
        yield tc


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_invalid_url_rejected(client: TestClient) -> None:
    res = client.post("/api/repositories/import-url", json={"url": "file:///etc/passwd"})
    assert res.status_code == 400
    res2 = client.post("/api/repositories/import-url", json={"url": "http://localhost:8000/repo.git"})
    assert res2.status_code == 400


def test_zip_traversal_reports_failed_job(client: TestClient) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../outside.py", "print(1)")
    res = client.post(
        "/api/repositories/upload",
        files={"file": ("evil.zip", buf.getvalue(), "application/zip")},
    )
    assert res.status_code == 202
    job_id = res.json()["job"]["id"]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "failed"
    assert job["stage"] == "failed"
    assert "traversal" in job["error_message"].lower()


def test_oversized_zip_upload_rejected(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routes, "MAX_ARCHIVE_BYTES", 50)
    res = client.post(
        "/api/repositories/upload",
        files={"file": ("big.zip", b"x" * 100, "application/zip")},
    )
    assert res.status_code == 413


def test_non_zip_upload_rejected(client: TestClient) -> None:
    res = client.post(
        "/api/repositories/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res.status_code == 400


def test_end_to_end_fixture_import_search_node_impact_source_and_reanalyse(client: TestClient) -> None:
    created = client.post("/api/repositories/import-fixture", json={"fixture_id": "small_python_project"})
    assert created.status_code == 202
    repo_id = created.json()["repository"]["id"]
    job_id = created.json()["job"]["id"]

    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "complete"
    assert job["stage"] == "complete"

    repo = client.get(f"/api/repositories/{repo_id}").json()
    assert repo["status"] == "ready"
    assert repo["counts"]["python_files"] == 17
    assert repo["counts"]["circular_groups"] == 1
    assert repo["counts"]["unresolved_imports"] == 1

    # Search for a known function
    search = client.get(f"/api/repositories/{repo_id}/search?q=place_order").json()
    assert search["total"] >= 1
    fn = search["results"][0]
    assert fn["label"] == "place_order"
    assert fn["node_type"] == "method"

    # Node details & containing file
    detail = client.get(f"/api/nodes/{fn['id']}").json()
    assert detail["containing_file"]["path"] == "app/services/order_service.py"

    # Impact analysis on containing file
    impact = client.get(f"/api/nodes/{fn['id']}/impact").json()
    dep_paths = {d["path"] for d in impact["direct_dependants"]}
    assert "app/api/routes.py" in dep_paths
    assert "app/main.py" in dep_paths

    # Graph views
    g_file = client.get(f"/api/repositories/{repo_id}/graph?view=file").json()
    assert g_file["meta"]["total_nodes"] > 0
    g_sym = client.get(f"/api/repositories/{repo_id}/graph?view=symbol").json()
    assert any(n["node_type"] == "method" for n in g_sym["nodes"])
    g_dir = client.get(f"/api/repositories/{repo_id}/graph?view=directory").json()
    assert any(n["node_type"] == "directory" for n in g_dir["nodes"])
    g_imp = client.get(f"/api/repositories/{repo_id}/graph?view=impact&node_id={detail['containing_file']['id']}&depth=2").json()
    assert g_imp["meta"]["total_nodes"] >= 3

    # Files tree & symbols list & insights
    files = client.get(f"/api/repositories/{repo_id}/files").json()
    assert files["total_files"] == 19
    syms = client.get(f"/api/repositories/{repo_id}/symbols?kind=class").json()
    assert syms["total"] >= 7
    insights = client.get(f"/api/repositories/{repo_id}/insights").json()
    assert insights["summary"]["circular_groups_count"] == 1

    # Source viewer & traversal rejection
    src = client.get(f"/api/repositories/{repo_id}/source?path=app/services/order_service.py")
    assert src.status_code == 200
    assert "class OrderService" in src.json()["content"]
    # Never leak absolute paths
    assert "Users" not in str(repo)
    assert "workspaces" not in str(repo)

    bad_src = client.get(f"/api/repositories/{repo_id}/source?path=../../etc/passwd")
    assert bad_src.status_code == 400

    # Re-run analysis keeps stable IDs
    rerun = client.post(f"/api/repositories/{repo_id}/analyse")
    assert rerun.status_code == 202
    assert client.get(f"/api/jobs/{rerun.json()['id']}").json()["status"] == "complete"
    detail_after = client.get(f"/api/nodes/{fn['id']}").json()
    assert detail_after["node"]["id"] == fn["id"]

    # Delete repository cleans up
    del_res = client.delete(f"/api/repositories/{repo_id}")
    assert del_res.status_code == 204
    assert client.get(f"/api/repositories/{repo_id}").status_code == 404
