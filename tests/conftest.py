import pytest
from fastapi.testclient import TestClient

from api.main import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("API_SECRET", "secreto-de-prueba")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with TestClient(app) as c:
        yield c


@pytest.fixture
def demo():
    return {"Authorization": "Bearer secreto-de-prueba", "X-Role": "demo"}


@pytest.fixture
def devops(demo):
    return {**demo, "X-Role": "devops"}
