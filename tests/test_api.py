import sqlite3
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.run_solver import load_instance
from api.store import Store

N3 = {"instance": "n3", "method": "hybrid"}
M3 = [[0, 1, 2], [1, 0, 3], [2, 3, 0]]
CUSTOM = {"method": "hybrid", "flows": M3, "distances": M3}


def wait(client, headers, job_id, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        job = client.get(f"/jobs/{job_id}", headers=headers).json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.1)
    raise AssertionError("el trabajo no terminó")


def test_requires_secret_to_start(monkeypatch, tmp_path):
    monkeypatch.delenv("API_SECRET", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with pytest.raises(RuntimeError), TestClient(app):
        pass


def test_health_is_public(client):
    assert client.get("/health").json()["status"] == "ok"


@pytest.mark.parametrize("headers", [{}, {"X-Role": "demo"}, {"Authorization": "Bearer otro", "X-Role": "demo"}])
def test_rejects_without_secret(client, headers):
    assert client.post("/jobs", json=N3, headers=headers).status_code == 401
    assert client.post("/custom-jobs", json=CUSTOM, headers=headers).status_code == 401
    assert client.get("/instances", headers=headers).status_code == 401
    assert client.get(f"/jobs/{uuid.uuid4()}", headers=headers).status_code == 401


def test_rejects_wrong_role(client, demo, devops):
    assert client.post("/jobs", json=N3, headers=devops).status_code == 403
    assert client.post("/custom-jobs", json=CUSTOM, headers=devops).status_code == 403
    assert client.post("/jobs", json=N3, headers={**demo, "X-Role": "admin"}).status_code == 403
    assert client.get("/instances", headers={"Authorization": demo["Authorization"]}).status_code == 403


@pytest.mark.parametrize("bad", [
    {"iterations": 0}, {"iterations": 3001}, {"shots": 127}, {"shots": 4097}, {"seed": -1}, {"seed": 2147483648},
    {"instance": "n5"}, {"method": "otro"}, {"extra": 1}, {"target": "ibm", "instance": "n4"},
])
def test_rejects_out_of_range(client, demo, bad):
    assert client.post("/jobs", json={**N3, **bad}, headers=demo).status_code == 422


@pytest.mark.parametrize("bad", [
    {"flows": None}, {"flows": [[0, 1], [1, 0]], "distances": [[0, 1], [1, 0]]},
    {"flows": [[0] * 11] * 11, "distances": [[0] * 11] * 11}, {"flows": [[0, 1, 2], [1, 0, 3], [2, 3]]},
    {"distances": [[0] * 4] * 4}, {"flows": [[0, 1, 2], [9, 0, 3], [2, 3, 0]]},
    {"flows": [[1, 1, 2], [1, 0, 3], [2, 3, 0]]}, {"flows": [[0, -1, 2], [-1, 0, 3], [2, 3, 0]]},
    {"flows": [[0, 1001, 2], [1001, 0, 3], [2, 3, 0]]}, {"target": "ibm"}, {"instance": "n3"},
])
def test_rejects_invalid_matrices(client, demo, bad):
    assert client.post("/custom-jobs", json={**CUSTOM, **bad}, headers=demo).status_code == 422


def test_custom_matrices_run_end_to_end(client, demo):
    qap = load_instance("n3")
    body = {**CUSTOM, "flows": qap.F.tolist(), "distances": qap.D.tolist()}
    created = client.post("/custom-jobs", json=body, headers=demo)
    assert created.status_code == 202
    job_id = created.json()["id"]
    end = time.monotonic() + 60
    while (job := client.get(f"/custom-jobs/{job_id}", headers=demo).json())["status"] not in ("done", "failed"):
        assert time.monotonic() < end, "el trabajo no terminó"
        time.sleep(0.1)
    assert (job["status"], job["result"]["cost"], job["result"]["optimum"], job["result"]["gap_pct"]) == (
        "done", 24, 24, 0)
    assert (job["request"]["flows"], job["request"]["distances"]) == (body["flows"], body["distances"])
    # /jobs conserva su contrato: no devuelve trabajos de matrices propias, ni /custom-jobs los incluidos
    assert client.get(f"/jobs/{job_id}", headers=demo).status_code == 404
    builtin = client.post("/jobs", json=N3, headers=demo).json()["id"]
    assert client.get(f"/custom-jobs/{builtin}", headers=demo).status_code == 404


def test_hardware_is_denied_by_default(client, demo):
    assert client.post("/jobs", json={**N3, "target": "ibm"}, headers=demo).status_code == 403


def test_unknown_job(client, demo):
    assert client.get(f"/jobs/{uuid.uuid4()}", headers=demo).status_code == 404


def test_instances(client, demo):
    assert {i["id"]: i["optimum"] for i in client.get("/instances", headers=demo).json()} == {
        "n3": 24, "n4": 32, "qap10": 340}


def test_n3_runs_end_to_end(client, demo):
    created = client.post("/jobs", json=N3, headers=demo)
    assert created.status_code == 202
    job = wait(client, demo, created.json()["id"])
    assert (job["status"], job["result"]["cost"], job["progress"]) == ("done", 24, 1)
    assert job["provenance"]["seed"] == 7 and job["provenance"]["versions"]["qiskit"]


def test_progress_is_reported(client, demo):
    body = {"instance": "qap10", "method": "hybrid", "iterations": 400}
    job_id = client.post("/jobs", json=body, headers=demo).json()["id"]
    seen = set()
    for _ in range(600):
        job = client.get(f"/jobs/{job_id}", headers=demo).json()
        if job["status"] in ("done", "failed"):
            break
        if job["progress"]:
            seen.add(job["progress"])
        time.sleep(0.05)
    assert job["status"] == "done" and any(0 < p < 1 for p in seen)


def test_full_queue_is_rejected(client, demo):
    slow = {"instance": "qap10", "method": "hybrid", "iterations": 3000}
    codes = [client.post("/jobs", json=slow, headers=demo).status_code for _ in range(7)]
    assert codes == [202] * 6 + [429]


def test_shutdown_is_reported_as_restart(monkeypatch, tmp_path, demo):
    monkeypatch.setenv("API_SECRET", "secreto-de-prueba")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with TestClient(app) as c:
        slow = {"instance": "qap10", "method": "hybrid", "iterations": 3000}
        job_id = c.post("/jobs", json=slow, headers=demo).json()["id"]
        time.sleep(1)
    with TestClient(app) as c:
        job = c.get(f"/jobs/{job_id}", headers=demo).json()
    assert job["status"] == "failed" and "reinició" in job["error"]


def test_ops_status_is_for_devops_only(client, demo, devops, monkeypatch, tmp_path):
    history = tmp_path / "deployments.jsonl"
    history.write_text('{"commit":"a","at":"2026-12-14T00:00:00Z","status":"active"}\n'
                       'línea dañada\n'
                       '{"commit":"b","at":"2026-12-15T00:00:00Z","status":"rolled_back"}\n', encoding="utf-8")
    monkeypatch.setenv("DEPLOYMENTS", str(history))
    assert client.get("/ops/status", headers=demo).status_code == 403
    ops = client.get("/ops/status", headers=devops).json()
    assert [(d["commit"], d["status"]) for d in ops["deployments"]] == [("b", "rolled_back"), ("a", "active")]
    assert ops["qpu"]["consumed_s"] is None and (ops["qpu"]["alert_s"], ops["qpu"]["block_s"]) == (120, 300)


def test_restart_fails_interrupted_jobs(tmp_path):
    store = Store(tmp_path / "qsk.db")
    job = store.enqueue({**N3, "target": "simulator", "iterations": 1, "shots": 128, "seed": 1}, {})
    store.claim_next()
    Store(tmp_path / "qsk.db").fail_interrupted()
    assert store.get(job["id"])["status"] == "failed"


def test_database_before_006_is_migrated(tmp_path):
    db = sqlite3.connect(tmp_path / "qsk.db")
    db.execute("""CREATE TABLE job (
      id TEXT PRIMARY KEY,
      instance TEXT NOT NULL CHECK (instance IN ('n3', 'n4', 'qap10')),
      method TEXT NOT NULL CHECK (method IN ('hybrid', 'local_search', 'lns_exact')),
      target TEXT NOT NULL CHECK (target IN ('simulator', 'ibm')),
      iterations INTEGER NOT NULL, shots INTEGER NOT NULL, seed INTEGER NOT NULL,
      status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed')),
      progress REAL, best_cost REAL, result TEXT, error TEXT, provenance TEXT NOT NULL,
      ibm_job_id TEXT, qpu_reserved_s REAL NOT NULL DEFAULT 0, qpu_used_s REAL,
      created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT)""")
    db.execute("INSERT INTO job (id, instance, method, target, iterations, shots, seed, status, provenance, created_at) "
               "VALUES ('viejo', 'n3', 'hybrid', 'simulator', 1, 128, 1, 'done', '{}', '2026-12-14T00:00:00Z')")
    db.commit()
    db.close()
    store = Store(tmp_path / "qsk.db")
    assert store.get("viejo")["status"] == "done"
    job = store.enqueue({**N3, "instance": "custom", "target": "simulator", "iterations": 1, "shots": 128, "seed": 1,
                         "flows": M3, "distances": M3}, {})
    assert store.get(job["id"])["flows"] == M3
