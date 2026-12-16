"""Cuota y autorización del hardware, sin llamar a IBM."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from api import hardware
from api.main import app

IBM = {"instance": "n3", "method": "hybrid", "target": "ibm"}


class FakeData:
    def __init__(self):
        self.data = self
        self.meas = self

    def get_counts(self):
        return {"100010001": 600, "000000000": 424}  # identidad (válida) y una muestra inválida


class FakeJob:
    def __init__(self):
        self.state, self.cancelled = "QUEUED", False

    def job_id(self):
        return "ibm-123"

    def status(self):
        return self.state

    def cancel(self):
        self.cancelled, self.state = True, "CANCELLED"

    def result(self):
        return [FakeData()]

    def metrics(self):
        return {"usage": {"quantum_seconds": 3}}


class FakeIBM:
    def __init__(self):
        self.consumed, self.broken, self.remote, self.sent = 10.0, False, FakeJob(), 0

    def usage(self):
        if self.broken:
            raise ConnectionError
        return {"usage_consumed_seconds": self.consumed, "usage_limit_seconds": 600}

    def least_busy(self, **_):
        return type("Backend", (), {"name": "ibm_falso"})()

    def job(self, _):
        return self.remote

    def run(self, pubs, shots):
        self.sent += 1
        return self.remote


@pytest.fixture
def ibm(monkeypatch):
    fake = FakeIBM()
    monkeypatch.setattr(hardware, "connect", lambda: fake)
    monkeypatch.setattr(hardware, "make_sampler", lambda backend: fake)
    monkeypatch.setattr(hardware, "transpile", lambda circuit, backend, seed=7: (circuit, {}))
    monkeypatch.setattr(hardware, "POLL_S", 0.05)
    return fake


def grant(client, devops, **body):
    return client.post("/hardware/access", json=body, headers=devops)


def until(client, demo, job_id, check, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        job = client.get(f"/jobs/{job_id}", headers=demo).json()
        if check(job):
            return job
        time.sleep(0.05)
    raise AssertionError(f"el trabajo no llegó al estado esperado: {job}")


def sent(client, demo):
    response = client.post("/jobs", json=IBM, headers=demo)
    assert response.status_code == 202, response.text
    job_id = response.json()["id"]
    until(client, demo, job_id, lambda j: j["provenance"]["ibm_job_id"])
    return job_id


def test_needs_grant(ibm, client, demo, devops):
    assert client.post("/jobs", json=IBM, headers=demo).status_code == 403
    grant(client, devops)
    assert client.delete("/hardware/access", headers=devops).json()["active"] is False
    assert client.post("/jobs", json=IBM, headers=demo).status_code == 403
    assert ibm.sent == 0


def test_expired_grant(ibm, client, demo, devops):
    grant(client, devops)
    with app.state.store.tx() as db:
        db.execute("UPDATE hardware_grant SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert client.get("/hardware/access", headers=demo).json()["active"] is False
    assert client.post("/jobs", json=IBM, headers=demo).status_code == 403


def test_only_devops_manages_access(ibm, client, demo, devops):
    assert grant(client, demo).status_code == 403
    assert client.delete("/hardware/access", headers=demo).status_code == 403
    assert client.get("/hardware/access", headers=demo).status_code == 200
    for minutes in (4, 121):
        assert grant(client, devops, minutes=minutes).status_code == 422
    assert grant(client, devops).json()["active"] is True


def test_one_alert_per_crossing(ibm, client, devops):
    store = app.state.store
    alerts = lambda: client.get("/ops/status", headers=devops).json()["alerts"]
    store.save_usage(115, 600)
    store.save_usage(125, 600)
    store.save_usage(140, 600)
    assert len(alerts()) == 1
    store.save_usage(120, 600)
    store.save_usage(121, 600)
    assert len(alerts()) == 2


@pytest.mark.parametrize("consumed, status", [(270, 202), (271, 409)])
def test_quota_block(ibm, client, demo, devops, consumed, status):
    ibm.consumed = consumed
    grant(client, devops)
    assert client.post("/jobs", json=IBM, headers=demo).status_code == status


def test_unknown_usage_blocks_only_hardware(ibm, client, demo, devops):
    ibm.broken = True
    grant(client, devops)
    assert client.post("/jobs", json=IBM, headers=demo).status_code == 503
    assert client.post("/jobs", json={"instance": "n3", "method": "hybrid"}, headers=demo).status_code == 202


def test_only_one_at_a_time(ibm, client, demo, devops):
    grant(client, devops)
    with ThreadPoolExecutor(2) as pool:
        codes = sorted(pool.map(lambda _: client.post("/jobs", json=IBM, headers=demo).status_code, range(2)))
    assert codes == [202, 409]


def test_result_and_latest(ibm, client, demo, devops):
    assert client.get("/hardware/latest", headers=demo).status_code == 404
    grant(client, devops)
    job_id = sent(client, demo)
    ibm.remote.state = "DONE"
    job = until(client, demo, job_id, lambda j: j["status"] == "done")
    assert job["qpu_seconds"] == 3
    assert job["provenance"]["backend"] == "ibm_falso"
    assert job["result"]["assignment"] == [0, 1, 2]
    assert job["result"]["feasible_fraction"] == 600 / 1024
    assert client.get("/hardware/latest", headers=demo).json()["id"] == job_id
    assert client.get("/ops/status", headers=devops).json()["qpu"]["reserved_s"] == 0


def test_revoke_cancels_queued(ibm, client, demo, devops):
    grant(client, devops)
    job_id = sent(client, demo)
    client.delete("/hardware/access", headers=devops)
    job = until(client, demo, job_id, lambda j: j["status"] == "failed")
    assert ibm.remote.cancelled and "revocó" in job["error"]


def test_revoke_lets_running_finish(ibm, client, demo, devops):
    grant(client, devops)
    job_id = sent(client, demo)
    ibm.remote.state = "RUNNING"
    until(client, demo, job_id, lambda j: j["status"] == "running")
    client.delete("/hardware/access", headers=devops)
    ibm.remote.state = "DONE"
    until(client, demo, job_id, lambda j: j["status"] == "done")
    assert not ibm.remote.cancelled


def test_interrupted_submit_is_not_resent(ibm, client, demo, devops):
    store = app.state.store
    app.state.hardware.stop()
    grant(client, devops)
    job_id = client.post("/jobs", json=IBM, headers=demo).json()["id"]
    assert store.claim_hardware(job_id)  # el proceso "muere" antes de guardar el ID de IBM
    hardware.Hardware(store).step()
    assert store.get(job_id)["status"] == "failed" and ibm.sent == 0
